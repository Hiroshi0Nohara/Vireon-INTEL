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
        pass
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
        pass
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
    pagination = [u for u in links if _PAGINATION_RE.search(u)]
    replies = []
    for node in soup.select("[class*=post], [class*=reply], [class*=comment], [id*=post]")[:200]:
        body = node.get_text(" ", strip=True)
        if len(body) >= 20:
            replies.append({"text": body[:4000]})
    forms = []
    for f in soup.find_all("form")[:20]:
        forms.append({
            "action": urljoin(url, f.get("action", "")),
            "method": (f.get("method") or "GET").upper(),
            "inputs": [{"name": i.get("name", ""), "type": (i.get("type") or "text").lower()}
                       for i in f.find_all("input")],
        })
    challenge = detect_challenge(html)
    return ParsedPage(url=url, title=title, text=text, links=links,
                      pagination_links=pagination, replies=replies, forms=forms,
                      challenge=challenge, is_lobby=is_lobby_page(html, text))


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
