"""Persisted acquisition frontier (Gold Master blueprint §A.2/A.5, Dec-2026 rev).

The state machine the blueprint demands and the old codebase lacked:

    DISCOVERED -> QUEUED -> FETCHING -> PARSING | WAITING_LOBBY |
    CHALLENGE_REQUIRED | RETRY_PENDING | BACKOFF | AUTH_REQUIRED |
    OFFLINE | TIMEOUT | PARSER_FAILURE | DONE

Failure states are never silently converted into "no evidence exists":
every transition is persisted in SQLite (WAL) so a crash mid-crawl resumes
deterministically (`recover_stale_leases`). Waiting lobbies are *parked*
with a resume timestamp — a worker never sleeps on a countdown; it claims
the next domain instead. Per-domain Tor circuit pinning uses deterministic
socks5h credentials (`vireon_<host_hash12>_<epoch>`) so cookies earned on a
circuit stay bound to it; bumping the epoch rotates cleanly.

All time-dependent methods accept an explicit `now` (epoch seconds) so the
behavior is fully deterministic under test — the 12-gate harness drives
this module with a fake clock against a local mock onion ecosystem.
"""

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

STATES = (
    "DISCOVERED", "QUEUED", "FETCHING", "PARSING", "WAITING_LOBBY",
    "CHALLENGE_REQUIRED", "RETRY_PENDING", "BACKOFF", "AUTH_REQUIRED",
    "OFFLINE", "TIMEOUT", "PARSER_FAILURE", "DONE",
)

MAX_BACKOFF_SEC = 3600.0
LEASE_SEC = 120.0


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def circuit_username(host: str, epoch: int = 0) -> str:
    """Deterministic IsolateSOCKSAuth credential for one onion host."""
    digest = hashlib.sha256(host.lower().encode()).hexdigest()[:12]
    return f"vireon_{digest}_{int(epoch)}"


def circuit_proxy_url(host_or_url: str, epoch: int = 0, port: int = 9050) -> str:
    """socks5h (remote DNS inside Tor) URL pinned to one host's circuit."""
    host = host_of(host_or_url) if "://" in (host_or_url or "") else (host_or_url or "").lower()
    return f"socks5h://{circuit_username(host, epoch)}:x@127.0.0.1:{int(port)}"


def onion_checksum_ok(url_or_host: str) -> bool:
    """True if not an .onion host, or a `.onion` host with a valid v3 checksum."""
    host = host_of(url_or_host) if "://" in (url_or_host or "") else (url_or_host or "").lower()
    if not host.endswith(".onion"):
        return True
    from core.tor.v3_address import address_checksum_ok
    return address_checksum_ok(host)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS frontier (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE,
    host TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'QUEUED',
    priority REAL NOT NULL DEFAULT 0,
    circuit_epoch INTEGER NOT NULL DEFAULT 0,
    cookies_json TEXT,
    user_agent TEXT,
    resume_at REAL,
    lease_until REAL,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_frontier_claim
    ON frontier(state, priority DESC, created_at ASC);
CREATE TABLE IF NOT EXISTS domain_sessions (
    host TEXT PRIMARY KEY,
    circuit_epoch INTEGER NOT NULL DEFAULT 0,
    cookies_json TEXT,
    user_agent TEXT,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS host_health (
    host TEXT PRIMARY KEY,
    failures INTEGER NOT NULL DEFAULT 0,
    dead_until REAL,
    last_success REAL
);
"""


class AcquisitionFrontier:
    """SQLite-WAL frontier with lobby parking, challenge sessions, recovery."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or os.environ.get(
            "VIREON_DB_PATH", "data/vireon_intel.db")
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=NORMAL")
        db.execute("PRAGMA busy_timeout=5000")
        return db

    # -- queueing ---------------------------------------------------------
    def enqueue(self, url: str, priority: float = 0.0,
                now: Optional[float] = None) -> Optional[int]:
        """Queue a URL. Returns row id, or None if the v3 checksum is invalid
        or the host is in dead-host cooldown (the guillotine)."""
        now = time.time() if now is None else now
        url = (url or "").strip()
        if not url or not onion_checksum_ok(url):
            return None
        host = host_of(url)
        with self._connect() as db:
            row = db.execute(
                "SELECT dead_until FROM host_health WHERE host=?", (host,)).fetchone()
            if row and row["dead_until"] and row["dead_until"] > now:
                return None
            cur = db.execute(
                "INSERT OR IGNORE INTO frontier"
                " (url, host, state, priority, created_at, updated_at)"
                " VALUES (?, ?, 'QUEUED', ?, ?, ?)", (url, host, priority, now, now))
            db.commit()
            if cur.lastrowid and cur.rowcount:
                return cur.lastrowid
            existing = db.execute(
                "SELECT id FROM frontier WHERE url=?", (url,)).fetchone()
            return existing["id"] if existing else None

    # -- claiming ----------------------------------------------------------
    def _promote_due(self, db: sqlite3.Connection, now: float) -> None:
        db.execute(
            "UPDATE frontier SET state='QUEUED', resume_at=NULL, updated_at=?"
            " WHERE state IN ('WAITING_LOBBY','RETRY_PENDING')"
            " AND resume_at IS NOT NULL AND resume_at<=?", (now, now))

    def claim_next(self, now: Optional[float] = None,
                   lease_sec: float = LEASE_SEC) -> Optional[Dict]:
        """Promote due parked rows, then claim the highest-priority QUEUED row
        under a lease. Parked lobbies whose timer has not fired are skipped,
        so the worker moves on to another domain immediately."""
        now = time.time() if now is None else now
        with self._connect() as db:
            self._promote_due(db, now)
            row = db.execute(
                "SELECT * FROM frontier WHERE state='QUEUED'"
                " ORDER BY priority DESC, created_at ASC, id ASC LIMIT 1").fetchone()
            if not row:
                db.commit()
                return None
            db.execute(
                "UPDATE frontier SET state='FETCHING', lease_until=?, updated_at=?"
                " WHERE id=?", (now + lease_sec, now, row["id"]))
            db.commit()
            claimed = dict(row)
            claimed["state"] = "FETCHING"
            claimed["lease_until"] = now + lease_sec
            claimed["proxy_url"] = circuit_proxy_url(
                claimed["host"], claimed["circuit_epoch"])
            sess = self.session_for(claimed["host"])
            if sess and sess.get("cookies"):
                claimed["cookies"] = sess["cookies"]
            elif claimed.get("cookies_json"):
                claimed["cookies"] = json.loads(claimed["cookies_json"])
            else:
                claimed["cookies"] = sess["cookies"] if sess else None
            claimed["user_agent"] = (sess or {}).get("user_agent") or claimed.get("user_agent")
            return claimed

    # -- parking / challenges ---------------------------------------------
    def park_lobby(self, row_id: int, wait_sec: float, cookies=None,
                   user_agent: Optional[str] = None,
                   now: Optional[float] = None) -> None:
        """Park a row through a 1-3 min DDoS lobby without blocking a worker.
        Warm cookies/UA earned so far travel with the row for the resume."""
        now = time.time() if now is None else now
        with self._connect() as db:
            db.execute(
                "UPDATE frontier SET state='WAITING_LOBBY', resume_at=?,"
                " cookies_json=?, user_agent=COALESCE(?, user_agent), updated_at=?"
                " WHERE id=?",
                (now + max(0.0, float(wait_sec)),
                 json.dumps(cookies) if cookies is not None else None,
                 user_agent, now, row_id))
            db.commit()

    def require_challenge(self, row_id: int, now: Optional[float] = None) -> None:
        now = time.time() if now is None else now
        with self._connect() as db:
            db.execute(
                "UPDATE frontier SET state='CHALLENGE_REQUIRED', updated_at=?"
                " WHERE id=?", (now, row_id))
            db.commit()

    def solve_challenge(self, host: str, cookies, user_agent: Optional[str] = None,
                        now: Optional[float] = None) -> int:
        """Record a human-solved session (cookies + UA + current circuit epoch)
        and burst-requeue every challenged row for that host. Returns the
        number of rows requeued."""
        now = time.time() if now is None else now
        host = host.lower()
        with self._connect() as db:
            epoch_row = db.execute(
                "SELECT circuit_epoch FROM domain_sessions WHERE host=?",
                (host,)).fetchone()
            epoch = epoch_row["circuit_epoch"] if epoch_row else 0
            db.execute(
                "INSERT INTO domain_sessions"
                " (host, circuit_epoch, cookies_json, user_agent, updated_at)"
                " VALUES (?, ?, ?, ?, ?)"
                " ON CONFLICT(host) DO UPDATE SET cookies_json=excluded.cookies_json,"
                " user_agent=excluded.user_agent, updated_at=excluded.updated_at",
                (host, epoch, json.dumps(cookies or []), user_agent, now))
            cur = db.execute(
                "UPDATE frontier SET state='QUEUED', circuit_epoch=?, updated_at=?"
                " WHERE host=? AND state='CHALLENGE_REQUIRED'", (epoch, now, host))
            db.commit()
            return cur.rowcount

    def session_for(self, host: str) -> Optional[Dict]:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM domain_sessions WHERE host=?",
                ((host or "").lower(),)).fetchone()
        if not row:
            return None
        return {
            "host": row["host"], "circuit_epoch": row["circuit_epoch"],
            "cookies": json.loads(row["cookies_json"] or "[]"),
            "user_agent": row["user_agent"],
            "proxy_url": circuit_proxy_url(row["host"], row["circuit_epoch"]),
        }

    def rotate_circuit(self, host: str, now: Optional[float] = None) -> int:
        """Bump a host's circuit epoch (fresh Tor circuit after block/timeout)
        and requeue its in-flight rows. Returns the new epoch."""
        now = time.time() if now is None else now
        host = host.lower()
        with self._connect() as db:
            row = db.execute(
                "SELECT circuit_epoch FROM domain_sessions WHERE host=?",
                (host,)).fetchone()
            epoch = (row["circuit_epoch"] + 1) if row else 1
            db.execute(
                "INSERT INTO domain_sessions (host, circuit_epoch, updated_at)"
                " VALUES (?, ?, ?)"
                " ON CONFLICT(host) DO UPDATE SET circuit_epoch=excluded.circuit_epoch,"
                " updated_at=excluded.updated_at", (host, epoch, now))
            db.execute(
                "UPDATE frontier SET circuit_epoch=?, updated_at=?"
                " WHERE host=? AND state IN ('FETCHING','CHALLENGE_REQUIRED','WAITING_LOBBY')",
                (epoch, now, host))
            db.commit()
            return epoch

    # -- resolution ---------------------------------------------------------
    def complete(self, row_id: int, now: Optional[float] = None) -> None:
        now = time.time() if now is None else now
        with self._connect() as db:
            host_row = db.execute(
                "SELECT host FROM frontier WHERE id=?", (row_id,)).fetchone()
            db.execute(
                "UPDATE frontier SET state='DONE', lease_until=NULL, updated_at=?"
                " WHERE id=?", (now, row_id))
            if host_row:
                db.execute(
                    "INSERT INTO host_health (host, failures, last_success)"
                    " VALUES (?, 0, ?)"
                    " ON CONFLICT(host) DO UPDATE SET failures=0, dead_until=NULL,"
                    " last_success=excluded.last_success",
                    (host_row["host"], now))
            db.commit()

    def fail(self, row_id: int, error: str, retryable: bool = True,
             now: Optional[float] = None) -> str:
        """Record a failure: exponential per-host cooldown (guillotine) plus
        per-row backoff. Returns the new state."""
        now = time.time() if now is None else now
        with self._connect() as db:
            row = db.execute(
                "SELECT host, attempts FROM frontier WHERE id=?", (row_id,)).fetchone()
            if not row:
                return "DONE"
            attempts = row["attempts"] + 1
            host = row["host"]
            hrow = db.execute(
                "SELECT failures FROM host_health WHERE host=?", (host,)).fetchone()
            failures = (hrow["failures"] if hrow else 0) + 1
            dead_until = now + min(MAX_BACKOFF_SEC, 30.0 * (2 ** min(failures, 7)))
            db.execute(
                "INSERT INTO host_health (host, failures, dead_until)"
                " VALUES (?, ?, ?)"
                " ON CONFLICT(host) DO UPDATE SET failures=excluded.failures,"
                " dead_until=excluded.dead_until", (host, failures, dead_until))
            if not retryable or attempts >= 5:
                state, resume_at = "BACKOFF", None
            else:
                state = "RETRY_PENDING"
                resume_at = now + min(600.0, 15.0 * (2 ** attempts))
            db.execute(
                "UPDATE frontier SET state=?, attempts=?, resume_at=?,"
                " lease_until=NULL, last_error=?, updated_at=? WHERE id=?",
                (state, attempts, resume_at, str(error)[:500], now, row_id))
            db.commit()
            return state

    # -- crash recovery ------------------------------------------------------
    def recover_stale_leases(self, now: Optional[float] = None) -> int:
        """Reset FETCHING rows whose lease expired (process died mid-crawl)
        back to QUEUED. Idempotent; returns rows recovered."""
        now = time.time() if now is None else now
        with self._connect() as db:
            cur = db.execute(
                "UPDATE frontier SET state='QUEUED', lease_until=NULL, updated_at=?"
                " WHERE state='FETCHING' AND lease_until IS NOT NULL AND lease_until<?",
                (now, now))
            db.commit()
            return cur.rowcount

    # -- introspection ---------------------------------------------------------
    def get(self, row_id: int) -> Optional[Dict]:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM frontier WHERE id=?", (row_id,)).fetchone()
        return dict(row) if row else None

    def stats(self) -> Dict[str, int]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT state, COUNT(*) c FROM frontier GROUP BY state").fetchall()
        counts = {s: 0 for s in STATES}
        for r in rows:
            counts[r["state"]] = r["c"]
        return counts

    def host_dead_until(self, host: str) -> Optional[float]:
        with self._connect() as db:
            row = db.execute(
                "SELECT dead_until FROM host_health WHERE host=?",
                ((host or "").lower(),)).fetchone()
        return row["dead_until"] if row else None


def classify_fetch(status_code: int, html: str = "", title: str = "") -> Dict:
    """Map a fetch result onto frontier actions using the existing challenge
    detector. Returns {action: ok|lobby|challenge, wait_s, kind}."""
    from core.crawlers.challenges import detect_challenge
    det = detect_challenge(html or "", title or "")
    if det.get("challenged"):
        wait = det.get("wait_hint_s")
        if det.get("kind") in ("ddos-guard", "browser-check", "cloudflare") or status_code in (429, 503):
            if wait is None:
                wait = 60.0
            return {"action": "lobby", "wait_s": float(wait), "kind": det.get("kind")}
        return {"action": "challenge", "wait_s": wait, "kind": det.get("kind")}
    if status_code in (429, 503):
        return {"action": "lobby", "wait_s": 60.0, "kind": "http-%d" % status_code}
    return {"action": "ok", "wait_s": None, "kind": None}
