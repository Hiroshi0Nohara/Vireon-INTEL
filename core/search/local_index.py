"""
Local full-text search index (offline 'Perplexity' over collected content).

Uses SQLite FTS5 (stdlib). Content-hash dedup uses the native vireon_native
library when available (fast FNV-1a 64), falling back to hashlib otherwise.
"""

import re
import sqlite3
import hashlib
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional

from config import Config

logger = logging.getLogger(__name__)

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_FTS_SPECIAL = re.compile(r'("[^"]*"|\*|[()]|NOT|AND|OR|NEAR|\^)')


def _clean_text(raw: Optional[str]) -> str:
    if not raw:
        return ""
    return _WS_RE.sub(" ", _TAG_RE.sub(" ", raw)).strip()


def _escape_fts(query: str) -> str:
    if not query:
        return ""
    tokens = [t for t in _FTS_SPECIAL.split(query) if t and not t.isspace()]
    return " ".join('"{}"'.format(t) if not t.startswith('"') else t for t in tokens)


def _fts_or(query: str) -> str:
    """Recall fallback: degrade the query to OR across terms.

    FTS5 treats whitespace-separated quoted terms as implicit AND, so a
    multi-term query silently returns nothing unless every term co-occurs in a
    single document. For a discovery/research index that is a recall hole: a
    partially-matching document is still a candidate. This builds an OR of the
    same tokens so the caller can retry when the AND pass yields no rows.
    """
    tokens = re.findall(r'"[^"]*"|\S+', query or "")
    if not tokens:
        return ""
    quoted = []
    for t in tokens:
        if t.startswith('"'):
            quoted.append(t)
        else:
            quoted.append('"{}"'.format(t.strip().strip('"')))
    return " OR ".join(quoted)


def _content_hash(text: str) -> str:
    """Prefer native FNV-1a 64 (via vireon_native) when present."""
    try:
        from core.native import native_fnv1a
        return native_fnv1a(text)
    except Exception:
        return hashlib.sha256(text.encode("utf-8", "ignore")).hexdigest()


class LocalIndex:
    def __init__(self, db_path: Optional[str] = None):
        self.config = Config()
        self.db_path = db_path or self.config.DATABASE_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        # Self-initialize schema so the index works standalone (scripts/CLI/tests).
        try:
            from utils.database import init_db_sync
            init_db_sync(self.db_path)
        except Exception:
            pass

    @staticmethod
    def _upsert(db, url, title, body, category, source):
        ch = _content_hash(_clean_text(body))
        db.execute(
            """INSERT INTO documents (url, title, body, category, content_hash, source)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(url) DO UPDATE SET title=excluded.title,
                   body=excluded.body, category=excluded.category,
                   content_hash=excluded.content_hash, source=excluded.source,
                   fetched_at=CURRENT_TIMESTAMP""",
            (url, _clean_text(title), _clean_text(body), category, ch, source))

    def index_document(self, url, title="", body="", category="", source="manual"):
        try:
            with sqlite3.connect(self.db_path) as db:
                self._upsert(db, url, title, body, category, source)
                db.commit()
            return True
        except Exception as exc:
            logger.error("index_document failed: %s", exc)
            return False

    def index_many(self, documents):
        """Batch-index in ONE transaction (was: one connect+commit per doc,
        an fsync per file during directory imports)."""
        ok = failed = 0
        try:
            with sqlite3.connect(self.db_path) as db:
                for d in documents:
                    try:
                        self._upsert(db, d.get("url", ""), d.get("title", ""),
                                     d.get("body", ""), d.get("category", ""),
                                     d.get("source", "manual"))
                        ok += 1
                    except Exception:
                        failed += 1
                db.commit()
        except Exception as exc:
            logger.error("index_many failed: %s", exc)
            failed += max(0, len(documents) - ok - failed)
        return {"indexed": ok, "failed": failed}

    def remove_document(self, url):
        try:
            with sqlite3.connect(self.db_path) as db:
                db.execute("DELETE FROM documents WHERE url=?", (url,))
                db.commit()
            return True
        except Exception:
            return False

    def import_directory(self, directory, category="", source="filesystem",
                         file_patterns=("*.html","*.htm","*.txt","*.json","*.xml","*.md")):
        base = Path(directory)
        if not base.is_dir():
            return {"indexed": 0, "failed": 0, "files_scanned": 0}
        files = [p for pat in file_patterns for p in base.rglob(pat)]
        ok = failed = 0
        for path in files:
            try:
                raw = path.read_bytes()
                try:
                    text = raw.decode("utf-8")
                except UnicodeDecodeError:
                    text = raw.decode("latin-1")
                if path.suffix.lower() in (".html", ".htm"):
                    from bs4 import BeautifulSoup
                    soup = BeautifulSoup(text, "html.parser")
                    title = soup.title.get_text(strip=True) if soup.title else path.stem
                    body = soup.get_text(" ", strip=True)
                else:
                    title = path.stem
                    body = text
                if not body:
                    continue
                if self.index_document(str(path.resolve()), title, body,
                                       category or "imported", source):
                    ok += 1
                else:
                    failed += 1
            except Exception:
                failed += 1
        return {"indexed": ok, "failed": failed, "files_scanned": len(files)}

    def search(self, query, limit=50):
        if not query:
            return []
        results = []
        try:
            with sqlite3.connect(self.db_path) as db:
                db.row_factory = sqlite3.Row
                def _consume(rows):
                    out = []
                    for r in rows:
                        body = r["body"] or ""
                        out.append({"url": r["url"], "title": r["title"] or r["url"],
                                    "category": r["category"], "source": r["source"],
                                    "fetched_at": r["fetched_at"],
                                    "snippet_title": r["st"] or "",
                                    "snippet": r["sb"] or "",
                                    "body": body[:200000],  # full text for extraction
                                    "score": round(float(r["rank"]),4)})
                    return out

                _SELECT = """SELECT doc.id, doc.url, doc.title, doc.category, doc.source, doc.fetched_at,
                                  snippet(docs_fts,1,'[',']','…',24) AS st,
                                  snippet(docs_fts,2,'[',']','…',40) AS sb,
                                  bm25(docs_fts) AS rank, doc.body AS body
                           FROM docs_fts JOIN documents doc ON doc.id=docs_fts.rowid"""
                try:
                    rows = db.execute(
                        _SELECT + " WHERE docs_fts MATCH ? ORDER BY rank LIMIT ?",
                        (_escape_fts(query), limit)).fetchall()
                    results = _consume(rows)
                    # AND yielded nothing: retry with OR recall so a partially
                    # matching document is still returned as a candidate instead
                    # of silently vanishing (discovery/index recall fix).
                    if not results:
                        or_query = _fts_or(query)
                        if or_query:
                            try:
                                rows = db.execute(
                                    _SELECT + " WHERE docs_fts MATCH ? ORDER BY rank LIMIT ?",
                                    (or_query, limit)).fetchall()
                                results = _consume(rows)
                            except sqlite3.OperationalError:
                                pass
                except sqlite3.OperationalError:
                    like = f"%{query}%"
                    rows = db.execute(
                        """SELECT id,url,title,category,source,fetched_at,body FROM documents
                           WHERE title LIKE ? OR body LIKE ? ORDER BY fetched_at DESC LIMIT ?""",
                        (like, like, limit)).fetchall()
                    for r in rows:
                        body = r["body"] or ""
                        idx = body.lower().find(query.lower())
                        start = max(0, idx - 80)
                        results.append({"url": r["url"], "title": r["title"] or r["url"],
                                        "category": r["category"], "source": r["source"],
                                        "fetched_at": r["fetched_at"], "snippet_title": "",
                                        "snippet": body[start:start+200] or "", "score": 0.0})
            return results
        except Exception as exc:
            logger.error("local search failed: %s", exc)
            return []

    def stats(self):
        try:
            with sqlite3.connect(self.db_path) as db:
                return {"documents": db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]}
        except Exception:
            return {"documents": 0}
