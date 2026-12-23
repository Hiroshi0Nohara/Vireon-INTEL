"""
Seed .onion discovery loader. Parses the bundled seed list into onion_sites.
"""

import re
import sqlite3
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from urllib.parse import urlparse

from config import Config

logger = logging.getLogger(__name__)

_ONION_URL_RE = re.compile(r"https?://[a-z2-7]{16,56}\.onion(?:[/?#][^\s\"']*)?",
                           re.IGNORECASE)
# Cross-verified against onioff: accept bare .onion hosts without a scheme too.
_BARE_ONION_RE = re.compile(r"\b[a-z2-7]{16,56}\.onion\b", re.IGNORECASE)

# Keyword -> standard category mapping so the onion directory is browsable by
# meaningful categories instead of one-per-site noise.
_CATEGORY_RULES = [
    (["market", "shop", "store", "bazaar", "vendor"], "marketplace"),
    (["forum", "dread", "discussion", "board", "community"], "forum"),
    (["search", "engine", "crawler", "index"], "search"),
    (["directory", "links", "hidden wiki", "wiki"], "directory"),
    (["mail", "email", "protonmail", "secmail", "jabber"], "communication"),
    (["crypto", "bitcoin", "monero", "wallet", "mixer", "tumbler", "exchange", "btc"], "crypto"),
    (["news", "media", "journal", "times"], "news"),
    (["whistle", "leak", "drop", "globaleaks", "securedrop"], "whistleblowing"),
    (["privacy", "vpn", "tor", "tails", "whonix", "secure"], "privacy"),
    (["host", "hosting", "web", "paste", "upload", "file"], "hosting"),
    (["card", "credit", "fraud", "cc"], "fraud"),
    (["hack", "exploit", "malware", "breach"], "hacking"),
    (["drug", "pharma", "cannabis", "weed", "substance"], "drugs"),
]


def _classify_category(heading: str, name: str) -> str:
    """Map a section heading / site name to a standard category."""
    hay = f"{heading} {name}".lower()
    for kws, cat in _CATEGORY_RULES:
        if any(k in hay for k in kws):
            return cat
    return "other"


def extract_onion_urls(text: str) -> List[str]:
    found = {m.rstrip(".,;:)]}>").lower() for m in _ONION_URL_RE.findall(text)}
    return sorted(found)


def _extract_onions_in_line(line: str):
    """Yield onion URLs in a line, normalizing bare .onion hosts to http://."""
    for m in _ONION_URL_RE.findall(line):
        yield m.rstrip(".,;:)]}>").lower()
    # Bare hostnames (onioff tolerance): only when they are standalone tokens,
    # not already part of an http URL.
    for m in _BARE_ONION_RE.finditer(line):
        start = max(0, m.start() - 6)
        before = line[start:m.start()]
        if "://" in before or "http" in before.lower():
            continue
        yield "http://" + m.group(0).lower()


def parse_seed_file(path: str) -> List[Dict[str, str]]:
    """Parse an onion seed file (plain-text or HTML, e.g. tormarks-style).
    HTML files: extracts <a href> anchors using their link text as names."""
    entries = []
    seen = set()
    path = Path(path)
    if not path.is_file():
        return entries
    content = path.read_text(errors="replace")

    # HTML seed files (e.g. exported bookmarks/tormarks).
    if "<html" in content.lower() or "<a " in content.lower() or "<a>" in content.lower():
        from bs4 import BeautifulSoup
        try:
            soup = BeautifulSoup(content, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a.get("href", "")
                url = None
                for u in _ONION_URL_RE.findall(href):
                    url = u.rstrip(".,;:)]}>").lower()
                    break
                if not url:
                    for u in _BARE_ONION_RE.findall(href):
                        url = "http://" + u.lower()
                        break
                if url and url not in seen:
                    seen.add(url)
                    name = a.get_text(" ", strip=True)
                    entries.append({"url": url, "name": name,
                                    "category": _classify_category("", name)})
            return entries
        except Exception:
            pass

    # Plain-text seed list.
    heading = ""
    for raw in content.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#") or line.startswith("##"):
            h = line.lstrip("#").strip().strip("*")
            if h:
                heading = h
            continue
        for url in _extract_onions_in_line(line):
            url = url.rstrip(".,;:)]}>").lower()
            if url in seen:
                continue
            seen.add(url)
            name = ""
            before = line.split(url)[0]
            m = re.search(r"([A-Za-z0-9][A-Za-z0-9 _\-.&']+)", before)
            if m:
                name = m.group(1).strip().strip(":#-|").strip()
            entries.append({"url": url, "name": name,
                            "category": _classify_category(heading, name)})
    return entries


def normalize_onion_url(url: str) -> str:
    url = url.strip().lower()
    if not url:
        return ""
    parsed = urlparse(url if "://" in url else f"http://{url}")
    if not parsed.hostname or not parsed.hostname.endswith(".onion"):
        return ""
    scheme = parsed.scheme or "http"
    port = f":{parsed.port}" if parsed.port else ""
    return f"{scheme}://{parsed.hostname}{port}{parsed.path or '/'}"


class SeedLoader:
    def __init__(self, db_path: Optional[str] = None):
        self.config = Config()
        self.db_path = db_path or self.config.DATABASE_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        # Self-initialize schema so the seed loader works standalone.
        try:
            from utils.database import init_db_sync
            init_db_sync(self.db_path)
        except Exception:
            pass

    def load_file(self, path, source="seedlist"):
        return self.add_entries(parse_seed_file(path), source=source)

    def load_bundled_seedlist(self):
        repo = Path(__file__).resolve().parent.parent.parent
        return self.load_file(str(repo / "attached_assets" / "onion web sites links.txt"),
                              source="bundled-seedlist")

    def add_entries(self, entries, source="manual"):
        added = skipped = 0
        with sqlite3.connect(self.db_path) as db:
            for e in entries:
                url = normalize_onion_url(e.get("url",""))
                if not url:
                    continue
                try:
                    db.execute(
                        """INSERT INTO onion_sites (url,name,category,source,status,added_at)
                           VALUES (?,?,?,?,'seed',CURRENT_TIMESTAMP) ON CONFLICT(url) DO NOTHING""",
                        (url, e.get("name",""), e.get("category","uncategorized"), source))
                    added += 1
                except sqlite3.Error:
                    skipped += 1
            db.commit()
        return {"added": added, "skipped": skipped}

    def list_sites(self, category=None, limit=1000):
        q = "SELECT id,url,name,category,source,status,added_at FROM onion_sites"
        params = ()
        if category:
            q += " WHERE category=?"
            params = (category,)
        q += " ORDER BY added_at DESC LIMIT ?"
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute(q, params + (limit,)).fetchall()]

    def categories(self):
        with sqlite3.connect(self.db_path) as db:
            return [r[0] for r in db.execute(
                "SELECT DISTINCT category FROM onion_sites ORDER BY category").fetchall()]

    def count(self):
        with sqlite3.connect(self.db_path) as db:
            return db.execute("SELECT COUNT(*) FROM onion_sites").fetchone()[0]
