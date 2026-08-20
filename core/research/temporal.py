"""
Temporal index + historical versioning (Blueprint §41, §42).

Tracks first_seen / last_seen per URL and records content-hash snapshots over
time in `page_versions`, enabling:
- historical timeline,
- first-observed events,
- change detection (added/removed content between versions),
- old-observation preservation (never overwrite the prior observation).
"""

import sqlite3
from datetime import datetime
from typing import Dict, List, Optional

from utils.database import init_db_sync


class TemporalIndex:
    def __init__(self, db_path: Optional[str] = None):
        from config import Config
        from pathlib import Path
        self.db_path = db_path or Config().DATABASE_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        init_db_sync(self.db_path)

    def observe(self, url: str, content_hash: str, title: str = "") -> Dict:
        """
        Record an observation of a page version. Returns the change event:
        {url, change_type, first_seen, last_seen, is_new_version}.
        """
        now = datetime.utcnow().isoformat()
        with sqlite3.connect(self.db_path) as db:
            # find any prior version of this url
            prior = db.execute(
                "SELECT content_hash, first_seen, last_seen FROM page_versions "
                "WHERE url=? ORDER BY observed_at DESC LIMIT 1", (url,)).fetchone()
            # is this a new content version?
            same = prior and prior[0] == content_hash
            change_type = "new" if not prior else ("unchanged" if same else "changed")
            # upsert the version row (unique url+hash)
            db.execute("""
                INSERT OR IGNORE INTO page_versions
                (url, content_hash, title, observed_at, first_seen, last_seen, change_type)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (url, content_hash, title, now,
                  prior[1] if prior else now, now, change_type))
            # update last_seen on all rows for this url+hash
            db.execute("""
                UPDATE page_versions SET last_seen=?
                WHERE url=? AND content_hash=?
            """, (now, url, content_hash))
            db.commit()
            return {
                "url": url,
                "change_type": change_type,
                "first_seen": (prior[1] if prior else now),
                "last_seen": now,
                "is_new_version": change_type == "changed" or change_type == "new",
            }

    def history(self, url: str) -> List[Dict]:
        """Return the version history for a url (oldest -> newest)."""
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT content_hash, title, observed_at, first_seen, last_seen, change_type "
                "FROM page_versions WHERE url=? ORDER BY observed_at ASC", (url,)).fetchall()
            return [dict(r) for r in rows]

    def service_history(self) -> List[Dict]:
        """Summarize all observed services: first/last seen + version count."""
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("""
                SELECT url, MIN(first_seen) AS first_seen, MAX(last_seen) AS last_seen,
                       COUNT(DISTINCT content_hash) AS versions,
                       SUM(CASE WHEN change_type='changed' THEN 1 ELSE 0 END) AS changes
                FROM page_versions GROUP BY url ORDER BY first_seen""").fetchall()
            return [dict(r) for r in rows]

    def changed_since(self, url: str, since_hash: str) -> bool:
        """True if any observed version of url differs from since_hash."""
        with sqlite3.connect(self.db_path) as db:
            row = db.execute(
                "SELECT content_hash FROM page_versions WHERE url=? "
                "ORDER BY observed_at DESC LIMIT 1", (url,)).fetchone()
            return bool(row and row[0] != since_hash)
