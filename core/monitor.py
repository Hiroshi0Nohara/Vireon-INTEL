"""Continuous monitoring engine: keyword scan over collected content -> alerts."""

import sqlite3
import logging
import threading
from pathlib import Path
from typing import Dict, List, Any, Optional

from config import Config

logger = logging.getLogger(__name__)


class MonitoringEngine:
    def __init__(self, db_path: Optional[str] = None):
        self.config = Config()
        self.db_path = db_path or self.config.DATABASE_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def add_keyword(self, keyword, category="general"):
        keyword = keyword.strip()
        if not keyword:
            return False
        try:
            with sqlite3.connect(self.db_path) as db:
                db.execute("INSERT OR IGNORE INTO monitor_keywords (keyword, category) VALUES (?,?)",
                           (keyword.lower(), category))
                db.commit()
            return True
        except Exception as exc:
            logger.error("add_keyword failed: %s", exc)
            return False

    def remove_keyword(self, keyword):
        try:
            with sqlite3.connect(self.db_path) as db:
                db.execute("DELETE FROM monitor_keywords WHERE keyword=?", (keyword.lower(),))
                db.commit()
            return True
        except Exception:
            return False

    def list_keywords(self):
        try:
            with sqlite3.connect(self.db_path) as db:
                db.row_factory = sqlite3.Row
                return [dict(r) for r in db.execute(
                    "SELECT id,keyword,category,enabled,created_at FROM monitor_keywords ORDER BY keyword")]
        except Exception:
            return []

    def _record_alert(self, keyword, url, title, snippet, severity="info"):
        try:
            with sqlite3.connect(self.db_path) as db:
                if db.execute("SELECT id FROM alerts WHERE keyword=? AND url=? AND date(created_at)=date('now') LIMIT 1",
                              (keyword, url)).fetchone():
                    return False
                db.execute("INSERT INTO alerts (keyword,url,title,snippet,severity,status) VALUES (?,?,?,?,?,'new')",
                           (keyword, url, title, snippet[:500], severity))
                db.commit()
            return True
        except Exception as exc:
            logger.error("_record_alert failed: %s", exc)
            return False

    def list_alerts(self, status=None, limit=100):
        try:
            with sqlite3.connect(self.db_path) as db:
                db.row_factory = sqlite3.Row
                if status:
                    return [dict(r) for r in db.execute(
                        "SELECT * FROM alerts WHERE status=? ORDER BY created_at DESC LIMIT ?",
                        (status, limit))]
                return [dict(r) for r in db.execute(
                    "SELECT * FROM alerts ORDER BY created_at DESC LIMIT ?", (limit,))]
        except Exception:
            return []

    def mark_alerts(self, status, alert_ids=None):
        try:
            with sqlite3.connect(self.db_path) as db:
                if alert_ids:
                    ph = ",".join("?" * len(alert_ids))
                    cur = db.execute(f"UPDATE alerts SET status=? WHERE id IN ({ph})", [status, *alert_ids])
                else:
                    cur = db.execute("UPDATE alerts SET status=?", (status,))
                db.commit()
                return cur.rowcount
        except Exception:
            return 0

    def scan_collected_content(self):
        keywords = [k["keyword"] for k in self.list_keywords() if k["enabled"]]
        if not keywords:
            return {"checked": 0, "alerts_raised": 0}
        alerts = checked = 0
        try:
            with sqlite3.connect(self.db_path) as db:
                db.row_factory = sqlite3.Row
                rows = db.execute("SELECT url,title,body FROM documents").fetchall()
            for row in rows:
                hay = f"{(row['title'] or '').lower()}\n{(row['body'] or '').lower()}"
                checked += 1
                for kw in keywords:
                    if kw in hay:
                        idx = hay.find(kw)
                        snippet = (row["body"] or "")[max(0, idx-60):max(0, idx-60)+200]
                        if self._record_alert(kw, row["url"], row["title"] or row["url"], snippet):
                            alerts += 1
        except Exception as exc:
            logger.error("scan_collected_content failed: %s", exc)
        return {"checked": checked, "alerts_raised": alerts}

    def run_cycle(self):
        with self._lock:
            local = self.scan_collected_content()
            return {"content_checked": local["checked"], "content_alerts": local["alerts_raised"],
                    "seed_checked": 0, "seed_alerts": 0}


class MonitorScheduler:
    def __init__(self, interval_seconds=300, engine=None):
        self.engine = engine or MonitoringEngine()
        self.interval_seconds = interval_seconds
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="monitor")
        self._thread.start()
        logger.info("Monitoring scheduler started (every %ss)", self.interval_seconds)

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None

    def _loop(self):
        self._safe()
        while not self._stop.wait(self.interval_seconds):
            self._safe()

    def _safe(self):
        try:
            self.engine.run_cycle()
        except Exception as exc:
            logger.error("Monitoring cycle error: %s", exc)


_monitor_engine = MonitoringEngine()
_monitor_scheduler = MonitorScheduler(engine=_monitor_engine)


def get_monitor():
    return _monitor_engine


def get_scheduler():
    return _monitor_scheduler
