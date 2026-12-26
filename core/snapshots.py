"""Append-only snapshot store + diff (Gold Master blueprint §A.3).

Documents are versioned, never overwritten: re-fetching a URL whose content
changed stores a new row and a line-level diff, so deleted posts and
exit-scammed sites remain searchable forever. Re-storing identical content
is idempotent (UNIQUE(url, sha256)). Deterministic, stdlib-only.
"""

import difflib
import hashlib
import sqlite3
import time
from pathlib import Path
from typing import Dict, List, Optional

_SCHEMA = """
CREATE TABLE IF NOT EXISTS document_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    title TEXT,
    body TEXT NOT NULL,
    supersedes_id INTEGER,
    observed_at REAL NOT NULL,
    UNIQUE(url, content_hash)
);
CREATE INDEX IF NOT EXISTS idx_doc_versions_url
    ON document_versions(url, observed_at);
"""


def sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8", "ignore")).hexdigest()


def diff_texts(old: str, new: str, max_lines: int = 50) -> Dict:
    """Line-level diff: {added, removed, added_count, removed_count}."""
    old_lines = (old or "").splitlines()
    new_lines = (new or "").splitlines()
    sm = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
    added: List[str] = []
    removed: List[str] = []
    added_count = removed_count = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "insert"):
            added_count += j2 - j1
            added.extend(new_lines[j1:j2])
        if tag in ("replace", "delete"):
            removed_count += i2 - i1
            removed.extend(old_lines[i1:i2])
    return {
        "added": added[:max_lines], "removed": removed[:max_lines],
        "added_count": added_count, "removed_count": removed_count,
        "truncated": len(added) > max_lines or len(removed) > max_lines,
    }


class SnapshotStore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(db_path) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
            db.executescript(_SCHEMA)

    def store(self, url: str, body: str, title: str = "",
              now: Optional[float] = None) -> Dict:
        """Store a snapshot. Returns {version_id, is_new, content_hash, diff}
        where diff compares against the previous version (None if first)."""
        now = time.time() if now is None else now
        body = body or ""
        h = sha256_text(body)
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            prev = db.execute(
                "SELECT id, body FROM document_versions WHERE url=?"
                " ORDER BY observed_at DESC, id DESC LIMIT 1", (url,)).fetchone()
            existing = db.execute(
                "SELECT id FROM document_versions WHERE url=? AND content_hash=?",
                (url, h)).fetchone()
            if existing:
                return {"version_id": existing["id"], "is_new": False,
                        "content_hash": h, "diff": None}
            cur = db.execute(
                "INSERT INTO document_versions"
                " (url, content_hash, title, body, supersedes_id, observed_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (url, h, title, body, prev["id"] if prev else None, now))
            db.commit()
            diff = diff_texts(prev["body"], body) if prev else None
            return {"version_id": cur.lastrowid, "is_new": True,
                    "content_hash": h, "diff": diff}

    def versions(self, url: str) -> List[Dict]:
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT id, url, content_hash, title, supersedes_id, observed_at"
                " FROM document_versions WHERE url=? ORDER BY observed_at, id",
                (url,)).fetchall()
        return [dict(r) for r in rows]

    def get(self, version_id: int) -> Optional[Dict]:
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            row = db.execute(
                "SELECT * FROM document_versions WHERE id=?",
                (version_id,)).fetchone()
        return dict(row) if row else None

    def latest(self, url: str) -> Optional[Dict]:
        versions = self.versions(url)
        return self.get(versions[-1]["id"]) if versions else None
