"""Universal forum/page parser (Gold Master Pass 2).

Primary extraction engine is Scrapling's `Selector` with adaptive
`css(..., adaptive=True, auto_save=True)` recipes persisted per-host in
`domain_recipes`; BeautifulSoup is the zero-dependency fallback. When no
recipe exists for a host, `learn_recipe` heuristically derives one, and
`compile_recipe_via_llm` can refine it (validated before persistence —
a recipe that extracts nothing is never saved).

Also provides: challenge/lobby detectors (wrapping the committed
`core.crawlers.challenges` detector when importable), main-content
extraction, reply-block parsing, pagination discovery, and PDF text
extraction via pypdf.
"""

import logging

log = logging.getLogger(__name__)

import io
import json
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional
from urllib.parse import urljoin, urlparse

try:  # Scrapling is the primary engine; bs4 fallback keeps it optional.
    from scrapling import Selector as _ScraplingSelector
except Exception:  # pragma: no cover
    _ScraplingSelector = None

try:
    from bs4 import BeautifulSoup as _BeautifulSoup
except Exception:  # pragma: no cover
    _BeautifulSoup = None

# --------------------------------------------------------------------------
# Challenge detectors
# --------------------------------------------------------------------------

_CHALLENGE_MARKERS = [
    ("cloudflare", ("just a moment", "cf-chl", "cloudflare", "checking your browser")),
    ("turnstile", ("turnstile", "challenges.cloudflare.com", "cf-turnstile")),
    ("recaptcha", ("g-recaptcha", "recaptcha/api2", "i'm not a robot")),
    ("hcaptcha", ("h-captcha", "hcaptcha.com")),
    ("pow", ("proof of work", "pow-challenge", "solving the puzzle", "hashcash")),
    ("js_required", ("javascript is required", "enable javascript", "you must enable js")),
    ("generic_captcha", ("enter the code", "type the characters", "captcha", "security check")),
]
_LOBBY_MARKERS = ("waiting room", "in the lobby", "you are in queue", "queue position",
                  "in queue", "please wait", "admission")
_PAGINATION_RE = re.compile(r"(page[=/]|/page\d|&page=|p=\d|offset=|start=\d|next|older|newer)", re.I)


def detect_challenge(html: str) -> Optional[str]:
    """Return a challenge kind string, or None for a normal page.

    Local markers run first (precise kinds); the committed core detector
    (dict-returning: {'challenged': bool, 'kind': ...}) is the fallback.
    """
    low = (html or "")[:200_000].lower()
    for kind, markers in _CHALLENGE_MARKERS:
        if any(m in low for m in markers):
            return kind
    # login wall: password form + almost no readable body
    if 'type="password"' in low or "type='password'" in low:
        text_len = len(re.sub(r"<[^>]+>", " ", low).split())
        if text_len < 40:
            return "login_wall"
    try:
        from core.crawlers.challenges import detect_challenge as _core_detect
        res = _core_detect(html or "")
        if isinstance(res, dict) and res.get("challenged"):
            return str(res.get("kind") or "challenge")
        if isinstance(res, str) and res:
            return res
    except Exception:
        log.debug("suppressed exception (law-4c)", exc_info=True)
    return None


def is_lobby_page(html: str, text: str = "") -> bool:
    """Waiting-lobby pages: short body that talks about waiting/queueing.

    Guards: total words < 300, no paragraph-sized block of real content,
    and a genuine waiting marker (bare word 'lobby' in a link label does
    not qualify)."""
    body = (text or re.sub(r"<[^>]+>", " ", html or ""))[:4000].lower()
    if len(body.split()) > 300:
        return False
    for block in body.split("\n"):
        if len(block.split()) >= 25:
            return False
    return any(m in body for m in _LOBBY_MARKERS)


# --------------------------------------------------------------------------
# Parsed page
# --------------------------------------------------------------------------

@dataclass
class ParsedPage:
    url: str
    title: str = ""
    text: str = ""
    links: List[str] = field(default_factory=list)
    pagination_links: List[str] = field(default_factory=list)
    replies: List[Dict] = field(default_factory=list)
    forms: List[Dict] = field(default_factory=list)
    challenge: Optional[str] = None
    is_lobby: bool = False
    recipe_used: bool = False
    next_page_url: str = ""              # rel="next" target, resolved absolute
    rel_next_links: List[str] = field(default_factory=list)


def _abs_links(soup, base_url: str) -> List[str]:
    out, seen = [], set()
    for a in soup.find_all("a", href=True):
        absolute = urljoin(base_url, a["href"].strip())
        if absolute.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        if absolute not in seen:
            seen.add(absolute)
            out.append(absolute)
    return out


def _md_lite(node) -> str:
    """Markdown-lite rendering of a post node (headers, links, bold, lists)."""
    parts: List[str] = []

    def _walk(n) -> None:
        if isinstance(n, str):
            t = n.strip()
            if t:
                parts.append(t)
            return
        name = getattr(n, "name", None)
        if name in ("script", "style", "noscript"):
            return
        if name in ("h1", "h2", "h3", "h4", "h5", "h6"):
            parts.append("\n" + "#" * int(name[1]) + " ")
        elif name in ("b", "strong"):
            parts.append("**")
        elif name in ("i", "em"):
            parts.append("*")
        elif name == "blockquote":
            parts.append("\n> ")
        elif name == "li":
            parts.append("\n- ")
        elif name == "br":
            parts.append("\n")
        for child in n.children:
            _walk(child)
        if name in ("b", "strong"):
            parts.append("**")
        elif name in ("i", "em"):
            parts.append("*")
        elif name == "a":
            href = n.get("href", "")
            if href and not href.startswith(("#", "javascript:")):
                parts.append(f"({href})")
        elif name in ("p", "div", "section", "article", "pre", "tr"):
            parts.append("\n")

    _walk(node)
    md = re.sub(r"[ \t]+", " ", "".join(parts))
    return re.sub(r"\n{3,}", "\n\n", md).strip()


def _post_record(node, page_url: str) -> Dict:
    """Full post-tree record for one reply node (blueprint post fields)."""
    def _attr(names) -> str:
        for cand in [node] + list(node.parents):
            if not hasattr(cand, "get"):
                continue
            for nm in names:
                v = cand.get(nm)
                if v:
                    return str(v)
        return ""

    thread_id = _attr(["data-thread-id", "data-thread", "data-topic-id"])
    if not thread_id:
        m = re.search(r"/thread/([^/?#]+)|thread[_-]?id[=/]([A-Za-z0-9_-]+)",
                      page_url or "", re.I)
        thread_id = next((g for g in m.groups() if g), "") if m else ""
    author = str(node.get("data-author") or "")
    if not author:
        for sel in ("[class*=author]", "[class*=user]", "[rel=author]"):
            hit = node.select_one(sel)
            if hit:
                author = hit.get_text(" ", strip=True)[:120]
                break
    timestamp = ""
    time_el = node.find("time")
    if time_el is not None:
        timestamp = str(time_el.get("datetime")
                        or time_el.get_text(" ", strip=True)[:40])
    if not timestamp:
        timestamp = _attr(["data-timestamp", "data-ts", "datetime"])
    quote_parent = ""
    bq = node.find("blockquote")
    if bq is not None:
        quote_parent = bq.get_text(" ", strip=True)[:2000]
    return {
        "text": node.get_text(" ", strip=True)[:4000],
        "body_md": _md_lite(node)[:8000],
        "thread_id": thread_id,
        "post_id": _attr(["data-post-id", "data-post", "data-id", "id"]),
        "author": author,
        "timestamp": timestamp,
        "quote_parent": quote_parent,
        "url": page_url,
    }


def _rel_next_links(soup, base_url: str) -> List[str]:
    """Pagination via rel="next" (anchors and <link> in head)."""
    out: List[str] = []
    for tag in soup.find_all(["a", "link"], href=True):
        rel = tag.get("rel") or []
        if isinstance(rel, str):
            rel = rel.split()
        if "next" in [str(r).lower() for r in rel]:
            u = urljoin(base_url, tag["href"].strip())
            if u not in out:
                out.append(u)
    return out


def _hidden_inputs(form) -> Dict[str, str]:
    """Preserve hidden fields (CSRF tokens etc.) with their values."""
    out: Dict[str, str] = {}
    for i in form.find_all("input"):
        if (i.get("type") or "").lower() == "hidden" and i.get("name"):
            out[str(i["name"])] = str(i.get("value") or "")
    return out


def _main_text(soup) -> str:
    """Readability-lite: pick the container whose <p> text is densest."""
    best, best_len = None, 0
    for cand in soup.find_all(["article", "main", "div", "section"]):
        ps = cand.find_all("p")
        if not ps:
            continue
        score = sum(len(p.get_text(" ", strip=True)) for p in ps)
        if score > best_len:
            best, best_len = cand, score
    node = best if best is not None else (soup.body or soup)
    for tag in node.find_all(["script", "style", "noscript"]):
        tag.decompose()
    return re.sub(r"[ \t]+", " ", node.get_text("\n", strip=True)).strip()


def _recipe_text(html: str, selector: str) -> str:
    """Extract text via a Scrapling adaptive recipe (auto_save=True)."""
    if _ScraplingSelector is None or not selector:
        return ""
    try:
        sel = _ScraplingSelector(html)
        nodes = sel.css(selector, adaptive=True, auto_save=True)
        texts = [n.get_all_text(separator=" ").strip() if hasattr(n, "get_all_text")
                 else str(n).strip() for n in nodes]
        return re.sub(r"\s+", " ", " ".join(t for t in texts if t)).strip()
    except Exception:
        return ""


def _recipe_title(html: str, selector: str) -> str:
    if _ScraplingSelector is None or not selector:
        return ""
    try:
        sel = _ScraplingSelector(html)
        nodes = sel.css(selector, adaptive=True, auto_save=False)
        for n in nodes:
            t = n.get_all_text(separator=" ").strip() if hasattr(n, "get_all_text") else str(n).strip()
            if t:
                return t[:300]
    except Exception:
        log.debug("suppressed exception (law-4c)", exc_info=True)
    return ""


def apply_recipe(html: str, url: str, recipe: Dict) -> Optional[ParsedPage]:
    """Apply a stored recipe; returns None if it extracts nothing useful."""
    if not recipe:
        return None
    text = _recipe_text(html, recipe.get("content", ""))
    title = _recipe_title(html, recipe.get("title", "title"))
    if not text and not title:
        return None
    page = parse_page(html, url, recipe=None)
    if text:
        page.text = text
    if title:
        page.title = title
    page.recipe_used = True
    return page


def parse_page(html: str, url: str, recipe: Optional[Dict] = None) -> ParsedPage:
    html = html or ""
    if recipe:
        applied = apply_recipe(html, url, recipe)
        if applied is not None:
            return applied
    if _BeautifulSoup is None:
        raise RuntimeError("forum_parser needs scrapling or beautifulsoup4")
    soup = _BeautifulSoup(html, "html.parser")
    title_el = soup.title
    title = (title_el.get_text(strip=True) if title_el else "")[:300]
    text = _main_text(soup)
    links = _abs_links(soup, url)
    rel_next = _rel_next_links(soup, url)
    pagination = list(rel_next)
    for u in links:
        if _PAGINATION_RE.search(u) and u not in pagination:
            pagination.append(u)
    replies = []
    for node in soup.select("[class*=post], [class*=reply], [class*=comment], [id*=post]")[:200]:
        if len(node.get_text(" ", strip=True)) >= 20:
            replies.append(_post_record(node, url))
    forms = []
    for f in soup.find_all("form")[:20]:
        forms.append({
            "action": urljoin(url, f.get("action", "")),
            "method": (f.get("method") or "GET").upper(),
            "inputs": [{"name": i.get("name", ""), "type": (i.get("type") or "text").lower(),
                        "value": (i.get("value") or "") if (i.get("type") or "").lower() == "hidden" else ""}
                       for i in f.find_all("input")],
            "hidden_inputs": _hidden_inputs(f),
        })
    challenge = detect_challenge(html)
    return ParsedPage(url=url, title=title, text=text, links=links,
                      pagination_links=pagination, replies=replies, forms=forms,
                      challenge=challenge, is_lobby=is_lobby_page(html, text),
                      next_page_url=rel_next[0] if rel_next else "",
                      rel_next_links=rel_next)


def extract_links(html: str, base_url: str) -> List[str]:
    return parse_page(html, base_url).links


def extract_pagination_links(html: str, base_url: str) -> List[str]:
    return parse_page(html, base_url).pagination_links


# --------------------------------------------------------------------------
# Recipes: learn / compile / persist
# --------------------------------------------------------------------------

def learn_recipe(html: str, url: str) -> Dict:
    """Heuristic recipe derivation from a live page (no LLM cost)."""
    if _BeautifulSoup is None:
        return {}
    soup = _BeautifulSoup(html or "", "html.parser")
    host_part = urlparse(url).netloc
    content_sel = "body"
    best_len = -1
    for cand in soup.find_all(["article", "main", "div"]):
        classes = " ".join(cand.get("class", []))
        score = sum(len(p.get_text(strip=True)) for p in cand.find_all("p"))
        if score > best_len and len(cand.find_all("p")) >= 2:
            best_len = score
            if cand.name == "article":
                content_sel = "article"
            elif cand.name == "main":
                content_sel = "main"
            elif classes:
                content_sel = f".{classes.split()[0]}"
            elif cand.get("id"):
                content_sel = f"#{cand['id']}"
    return {
        "host": host_part,
        "title": "title",
        "content": content_sel,
        "replies": "[class*=post], [class*=reply], [class*=comment]",
        "pagination": "a[href*=page]",
        "source": "heuristic",
        "learned_at": time.time(),
    }


def compile_recipe_via_llm(llm: Callable, html_sample: str, url: str) -> Dict:
    """Ask an LLM for a recipe, then VALIDATE it against the sample page.
    Returns {} when the compiled recipe extracts nothing (never persisted)."""
    prompt = (
        "You write CSS selectors for a forum scraper. Given HTML from "
        f"{url}, reply with ONLY a JSON object with keys: title, content, "
        "replies, pagination. Values are CSS selectors. HTML:\n"
        + (html_sample or "")[:6000]
    )
    raw = llm([{"role": "user", "content": prompt}]) or ""
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return {}
    try:
        recipe = json.loads(m.group(0))
    except Exception:
        return {}
    if not isinstance(recipe, dict):
        return {}
    applied = apply_recipe(html_sample, url, recipe)
    if applied is None or not (applied.text or applied.title):
        return {}
    recipe.update({"host": urlparse(url).netloc, "source": "llm",
                   "learned_at": time.time()})
    return recipe


def save_recipe(db, host: str, recipe: Dict, source: str = "llm") -> None:
    now = time.time()
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO domain_recipes (host, recipe_json, source, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?) ON CONFLICT(host) DO UPDATE SET"
            " recipe_json=excluded.recipe_json, source=excluded.source,"
            " updated_at=excluded.updated_at",
            (host, json.dumps(recipe), source, now, now))
        conn.commit()


def load_recipe(db, host: str) -> Optional[Dict]:
    with db.connect() as conn:
        row = conn.execute("SELECT recipe_json FROM domain_recipes WHERE host=?",
                           (host,)).fetchone()
    if not row:
        return None
    try:
        return json.loads(row[0])
    except Exception:
        return None


# --------------------------------------------------------------------------
# PDF
# --------------------------------------------------------------------------

def is_pdf(url: str, content_type: str = "") -> bool:
    return (content_type or "").lower().startswith("application/pdf") or \
        urlparse(url).path.lower().endswith(".pdf")


def parse_pdf(pdf_bytes: bytes) -> str:
    """Text extraction via pypdf. Returns '' when pypdf is unavailable."""
    try:
        from pypdf import PdfReader
    except Exception:
        return ""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes or b""))
        return "\n".join((p.extract_text() or "") for p in reader.pages).strip()
    except Exception:
        return ""


# --------------------------------------------------------------------------
# OCR + multi-format document parsers
# --------------------------------------------------------------------------

_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff")


def parse_image_ocr(img_bytes: bytes) -> Dict:
    """OCR an image via RapidOCR (onnxruntime), pytesseract fallback.

    Returns {"text", "engine", "confidence"}. Both engines are optional:
    with neither installed the result is empty text, engine "none" —
    never an exception.
    """
    data = img_bytes or b""
    if not data:
        return {"text": "", "engine": "none", "confidence": 0.0}
    try:
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
        try:
            result, _elapse = engine(data)
        except Exception:
            from PIL import Image as _PILImage
            import numpy as _np
            arr = _np.array(_PILImage.open(io.BytesIO(data)).convert("RGB"))
            result, _elapse = engine(arr)
        lines, confs = [], []
        for item in result or []:
            try:
                lines.append(str(item[1]))
                confs.append(float(item[2]))
            except Exception:
                continue
        avg = sum(confs) / len(confs) if confs else 0.0
        return {"text": "\n".join(lines), "engine": "rapidocr",
                "confidence": round(avg, 4)}
    except Exception:
        log.debug("suppressed exception (law-4c)", exc_info=True)
    try:
        import pytesseract  # type: ignore
        from PIL import Image as _PILImage2
        text = pytesseract.image_to_string(_PILImage2.open(io.BytesIO(data)))
        return {"text": text.strip(), "engine": "pytesseract", "confidence": 0.0}
    except Exception:
        return {"text": "", "engine": "none", "confidence": 0.0}


def parse_json_document(text: str) -> str:
    """Flatten JSON to searchable `path: value` lines."""
    try:
        data = json.loads(text or "")
    except Exception:
        return text or ""
    lines: List[str] = []

    def _walk(obj, prefix: str = "") -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                _walk(v, f"{prefix}{k}.")
        elif isinstance(obj, list):
            for idx, v in enumerate(obj):
                _walk(v, f"{prefix}{idx}.")
        elif obj is not None:
            lines.append(f"{prefix.rstrip('.')}: {obj}")

    _walk(data)
    return "\n".join(lines)[:200_000]


def parse_csv_document(text: str) -> str:
    """CSV → pipe-joined row lines (header row preserved first)."""
    import csv as _csv
    try:
        rows = [" | ".join(c.strip() for c in row)
                for row in _csv.reader(io.StringIO(text or ""))]
    except Exception:
        return text or ""
    return "\n".join(rows)[:200_000]


def parse_xml_document(text: str) -> str:
    """XML/RSS/Atom → `path: value` lines (tag-strip fallback)."""
    import xml.etree.ElementTree as _ET
    try:
        root = _ET.fromstring(text or "")
    except Exception:
        return re.sub(r"<[^>]+>", "\n", text or "").strip()
    lines: List[str] = []

    def _walk(el, path: str = "") -> None:
        here = f"{path}/{el.tag}"
        if el.text and el.text.strip():
            lines.append(f"{here}: {el.text.strip()}")
        for k, v in el.attrib.items():
            lines.append(f"{here}@{k}: {v}")
        for child in el:
            _walk(child, here)

    _walk(root)
    return "\n".join(lines)[:200_000]


def decode_text(body: bytes) -> str:
    for enc in ("utf-8", "latin-1"):
        try:
            return (body or b"").decode(enc)
        except Exception:
            continue
    return ""


def detect_document_kind(url: str, content_type: str = "", body: bytes = b"") -> str:
    path = urlparse(url).path.lower()
    ctype = (content_type or "").lower()
    head = (body or b"")[:1024].lstrip()
    if "text/html" in ctype:
        return "html"
    if ctype.startswith("application/pdf") or path.endswith(".pdf") or head.startswith(b"%PDF"):
        return "pdf"
    if path.endswith(_IMAGE_EXTS) or ctype.startswith("image/"):
        return "image"
    if path.endswith(".json") or "json" in ctype or head[:1] in (b"{", b"["):
        return "json"
    if path.endswith(".csv") or "text/csv" in ctype:
        return "csv"
    if path.endswith((".xml", ".rss", ".atom")) or "xml" in ctype or head.startswith(b"<?xml"):
        return "xml"
    if path.endswith((".txt", ".md")) or ctype.startswith("text/plain"):
        return "txt"
    if b"<html" in head.lower() or b"<!doctype" in head.lower():
        return "html"
    return "txt"


def parse_document(body: bytes, url: str = "", content_type: str = "") -> Dict:
    """Dispatch by detected kind.

    Returns {"kind", "text", "ocr_engine", "ocr_confidence"}; PDF via
    pypdf, images via OCR, html via the Scrapling parser, everything
    else via the format parsers above.
    """
    kind = detect_document_kind(url, content_type, body)
    out: Dict = {"kind": kind, "text": "", "ocr_engine": "", "ocr_confidence": 0.0}
    if kind == "pdf":
        out["text"] = parse_pdf(body)
    elif kind == "image":
        ocr = parse_image_ocr(body)
        out.update(text=ocr["text"], ocr_engine=ocr["engine"],
                   ocr_confidence=ocr["confidence"])
    elif kind == "json":
        out["text"] = parse_json_document(decode_text(body))
    elif kind == "csv":
        out["text"] = parse_csv_document(decode_text(body))
    elif kind == "xml":
        out["text"] = parse_xml_document(decode_text(body))
    elif kind == "html":
        out["text"] = parse_page(decode_text(body), url).text
    else:
        out["text"] = decode_text(body)
    return out
