"""Async acquisition frontier over GoldDB (Gold Master Pass 2).

Semantics carried over from the committed `core/acquisition.py` state
machine, re-homed on the root `db.GoldDB` schema:
  * 13-state frontier persisted in SQLite (QUEUED/FETCHING/DONE/PARKED/
    CHALLENGE/FAILED...), leases recovered on boot via
    `GoldDB.recover_stale_leases()`.
  * Dispatch is a real `asyncio.Queue` drained by N concurrent workers.
  * Lobby pages PARK (resume_at = now + park_seconds) — they never block
    the queue; the run loop re-queues them when due.
  * Challenge pages route to the HITL browser engine (in a worker thread)
    or an injected async `on_challenge` hook; solved cookies persist to
    `domain_sessions` and are replayed on the retry (warm-cookie burst:
    every later URL on that host reuses them automatically).
  * Per-host Tor circuit proxy via `TorManager.proxy_for(host)`.
  * Depth is tracked per-run (frontier table has no depth column);
    children = valid v3 onions, same-host links, and seed-host links.

Transport is injectable for deterministic tests; the default is httpx.
Parsing is `forum_parser` (Scrapling recipes + bs4 fallback); PDFs go
through pypdf text extraction.
"""

import logging

log = logging.getLogger(__name__)

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Dict, List, Optional
from urllib.parse import urlparse

from db import GoldDB
from entities_dedup import is_valid_v3_onion, onion_host
import forum_parser

LEASE_S = 120.0
# Challenge kinds that always route to solving; weaker/generic kinds
# (e.g. core detector "wait") yield to lobby parking instead.
_STRONG_CHALLENGES = {"cloudflare", "turnstile", "recaptcha", "hcaptcha",
                      "captcha", "pow", "generic_captcha"}


@dataclass
class FetchResult:
    ok: bool
    status: int = 0
    url: str = ""
    final_url: str = ""
    content_type: str = ""
    body: bytes = b""
    headers: Dict = field(default_factory=dict)
    error: str = ""

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "ignore")


def _cookies_to_dict(cookies_json: Optional[str]) -> Dict[str, str]:
    if not cookies_json:
        return {}
    try:
        raw = json.loads(cookies_json)
    except Exception:
        return {}
    if isinstance(raw, dict):
        return {str(k): str(v) for k, v in raw.items()}
    out = {}
    for c in raw or []:
        if isinstance(c, dict) and c.get("name"):
            out[str(c["name"])] = str(c.get("value", ""))
    return out


async def httpx_transport(url: str, proxy_url: Optional[str] = None,
                          cookies_json: Optional[str] = None,
                          timeout_s: float = 30.0) -> FetchResult:
    """Default transport: real HTTP(S) via httpx, per-host proxy + cookies."""
    import httpx
    cookies = _cookies_to_dict(cookies_json)
    kwargs = {"timeout": timeout_s, "follow_redirects": True,
              "headers": {"User-Agent": "Vireon-INTEL/2026 gold crawler"}}
    if proxy_url:
        kwargs["proxy"] = proxy_url
    try:
        async with httpx.AsyncClient(**kwargs) as client:
            resp = await client.get(url, cookies=cookies)
        return FetchResult(
            ok=200 <= resp.status_code < 400, status=resp.status_code, url=url,
            final_url=str(resp.url),
            content_type=resp.headers.get("content-type", ""),
            body=resp.content, headers=dict(resp.headers))
    except Exception as exc:
        return FetchResult(ok=False, url=url, error=f"{type(exc).__name__}: {exc}")


async def scrapling_transport(url: str, proxy_url: Optional[str] = None,
                              cookies_json: Optional[str] = None,
                              timeout_s: float = 30.0) -> FetchResult:
    """Tier-1 transport: real Scrapling FetcherSession.

    Scrapling's fetcher API is synchronous, so the fetch runs in the
    default executor; the acquisition loop stays async. Response uses
    `.status` / `.body` (bytes) per the installed Scrapling version.
    """
    def _fetch() -> FetchResult:
        try:
            from scrapling.fetchers import FetcherSession
        except Exception as exc:
            return FetchResult(ok=False, url=url,
                               error=f"scrapling unavailable: {type(exc).__name__}: {exc}")
        cookies = _cookies_to_dict(cookies_json)
        kwargs = {"timeout": timeout_s, "follow_redirects": True}
        if proxy_url:
            kwargs["proxy"] = proxy_url
        try:
            with FetcherSession(**kwargs) as session:
                resp = session.get(url, cookies=cookies or None)
            body = resp.body
            if not isinstance(body, (bytes, bytearray)):
                body = bytes(body or b"")
            try:
                headers = dict(getattr(resp, "headers", None) or {})
            except Exception:
                headers = {}
            return FetchResult(
                ok=200 <= int(resp.status) < 400, status=int(resp.status), url=url,
                final_url=getattr(resp, "url", url) or url,
                content_type=str(headers.get("content-type", "") or ""),
                body=bytes(body), headers={str(k): str(v) for k, v in headers.items()})
        except Exception as exc:
            return FetchResult(ok=False, url=url,
                               error=f"{type(exc).__name__}: {exc}")

    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _fetch)


async def default_transport(url: str, proxy_url: Optional[str] = None,
                            cookies_json: Optional[str] = None,
                            timeout_s: float = 30.0) -> FetchResult:
    """Tier-1 Scrapling with httpx fallback on engine-level failure only.

    An HTTP response (even an error status) is a real answer and passes
    through untouched; only a transport/engine exception falls back.
    """
    result = await scrapling_transport(url, proxy_url, cookies_json, timeout_s)
    if result.error:
        return await httpx_transport(url, proxy_url, cookies_json, timeout_s)
    return result


class AcquisitionEngine:
    def __init__(self, db: GoldDB, transport: Optional[Callable] = None,
                 tor_manager=None, browser_engine=None,
                 max_depth: int = 2, workers: int = 4,
                 park_seconds: float = 30.0, lease_s: float = LEASE_S,
                 on_challenge: Optional[Callable[[str, str], Awaitable[Optional[str]]]] = None,
                 on_event: Optional[Callable[[Dict], None]] = None,
                 queue_maxsize: int = 10000):
        self.db = db
        # Tier-1 Scrapling (httpx fallback inside default_transport);
        # injected transports (tests / unlocked worker) still win.
        self.transport = transport or default_transport
        self.on_event = on_event
        self.queue_maxsize = max(1, int(queue_maxsize))
        with self.db.connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS host_health (host TEXT PRIMARY KEY,"
                " failures INTEGER NOT NULL DEFAULT 0, dead_until REAL,"
                " updated_at REAL)")
            conn.commit()
        self.tor = tor_manager
        self.browser = browser_engine
        self.max_depth = int(max_depth)
        self.workers = max(1, int(workers))
        self.park_seconds = float(park_seconds)
        self.lease_s = float(lease_s)
        self.on_challenge = on_challenge
        self._depth: Dict[str, int] = {}
        self._seed_hosts: set = set()
        self.stats = {"fetched": 0, "stored_new": 0, "stored_dup": 0,
                      "parked": 0, "challenged": 0, "failed": 0, "pdf": 0,
                      "document": 0, "dead_host_skipped": 0, "queue_dropped": 0}

    # -- frontier helpers (raw SQL over GoldDB schema) -------------------------
    def _host_of(self, url: str) -> str:
        return onion_host(url) or urlparse(url).hostname or ""

    def enqueue(self, url: str, depth: int = 0, priority: float = 100.0) -> bool:
        host = self._host_of(url)
        now = time.time()
        with self.db.connect() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO frontier (url, host, state, priority,"
                " created_at, updated_at) VALUES (?, ?, 'QUEUED', ?, ?, ?)",
                (url, host, float(priority), now, now))
            conn.commit()
            added = cur.rowcount > 0
        if added:
            self._depth[url] = depth
            if host:
                self._seed_hosts.add(host)
        return added

    def _set_state(self, url: str, state: str, **kw) -> None:
        now = time.time()
        cols = ["state=?", "updated_at=?"]
        params: list = [state, now]
        for key, col in (("resume_at", "resume_at"), ("lease", "lease_expires_at"),
                         ("error", "last_error"), ("cookies", "cookies_json"),
                         ("epoch", "circuit_epoch")):
            if key in kw:
                cols.append(f"{col}=?")
                params.append(kw[key])
        if state == "FETCHING":
            cols.append("attempts=attempts+1")
        params.append(url)
        with self.db.connect() as conn:
            conn.execute(f"UPDATE frontier SET {', '.join(cols)} WHERE url=?", params)
            conn.commit()
        self._emit("frontier.state", url=url, state=state)

    def _domain_cookies(self, host: str) -> Optional[str]:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT cookies_json FROM domain_sessions WHERE host=?", (host,)).fetchone()
        return row[0] if row else None

    def _save_domain_cookies(self, host: str, cookies_json: str, epoch: int = 0) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO domain_sessions (host, circuit_epoch, cookies_json, updated_at)"
                " VALUES (?, ?, ?, ?) ON CONFLICT(host) DO UPDATE SET"
                " cookies_json=excluded.cookies_json, circuit_epoch=excluded.circuit_epoch,"
                " updated_at=excluded.updated_at",
                (host, int(epoch), cookies_json, time.time()))
            conn.commit()

    # -- dead-host guillotine + events + priority --------------------------------
    def _emit(self, type_: str, **kw) -> None:
        if self.on_event is not None:
            try:
                self.on_event({"type": type_, "ts": time.time(), **kw})
            except Exception:
                return

    def _host_dead_until(self, host: str) -> Optional[float]:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT dead_until FROM host_health WHERE host=?", (host,)).fetchone()
        return row[0] if row and row[0] else None

    def _record_host_success(self, host: str) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO host_health (host, failures, dead_until, updated_at)"
                " VALUES (?, 0, NULL, ?) ON CONFLICT(host) DO UPDATE SET"
                " failures=0, dead_until=NULL, updated_at=excluded.updated_at",
                (host, time.time()))
            conn.commit()

    def _record_host_failure(self, host: str) -> None:
        now = time.time()
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT failures FROM host_health WHERE host=?", (host,)).fetchone()
            failures = ((row[0] if row else 0) or 0) + 1
            dead_until = now + min(3600.0, 30.0 * (2 ** min(failures, 7)))
            conn.execute(
                "INSERT INTO host_health (host, failures, dead_until, updated_at)"
                " VALUES (?, ?, ?, ?) ON CONFLICT(host) DO UPDATE SET"
                " failures=excluded.failures, dead_until=excluded.dead_until,"
                " updated_at=excluded.updated_at",
                (host, failures, dead_until, now))
            conn.commit()

    @staticmethod
    def compute_priority(depth: int = 0, host_failures: int = 0,
                         parked: bool = False) -> float:
        """Blueprint priority formula (deterministic): shallower and
        healthier hosts first; parked rows resume slightly ahead."""
        p = 100.0 - (10.0 * int(depth)) - (5.0 * int(host_failures))
        if parked:
            p += 2.0
        return max(0.0, p)

    def save_recipe(self, host: str, recipe: Dict, source: str = "learned") -> None:
        forum_parser.save_recipe(self.db, host, recipe, source=source)

    def load_recipe(self, host: str) -> Optional[Dict]:
        return forum_parser.load_recipe(self.db, host)

    # -- link policy -------------------------------------------------------------
    def _accept_child(self, url: str, parent_host: str) -> bool:
        host = self._host_of(url)
        if not host:
            return False
        if is_valid_v3_onion(host):
            return True
        if host == parent_host or host in self._seed_hosts:
            return True
        return False

    # -- one URL ------------------------------------------------------------------
    async def _fetch(self, url: str, host: str, cookies_json: Optional[str]) -> FetchResult:
        proxy_url = self.tor.proxy_for(host) if self.tor else None
        try:
            result = await self.transport(url, proxy_url, cookies_json)
        except TypeError:  # transport with narrower signature (tests)
            result = await self.transport(url)
        return result

    async def _solve(self, url: str, html: str) -> Optional[str]:
        """Return cookies_json after HITL/hook solving, else None."""
        if self.on_challenge is not None:
            try:
                return await self.on_challenge(url, html)
            except Exception:
                return None
        if self.browser is not None:
            loop = asyncio.get_running_loop()
            def _is_ch(html_text: str) -> bool:
                from forum_parser import detect_challenge
                return detect_challenge(html_text) is not None
            result = await loop.run_in_executor(
                None, lambda: self.browser.solve_challenge_hitl(url, _is_ch))
            if result.get("solved"):
                return json.dumps(result.get("cookies") or [])
        return None

    async def process_one(self, url: str) -> str:
        """Full lifecycle for one URL. Returns terminal-ish state name."""
        host = self._host_of(url)
        depth = self._depth.get(url, 0)
        now = time.time()
        dead_until = self._host_dead_until(host)
        if dead_until and dead_until > now:
            # Guillotine: host is in exponential cooldown; park without
            # touching the network and resume when the cooldown ends.
            self.stats["dead_host_skipped"] += 1
            self._set_state(url, "PARKED", resume_at=dead_until, lease=None,
                            error="dead-host cooldown (guillotine)")
            return "PARKED"
        cookies_json = self._domain_cookies(host)
        self._set_state(url, "FETCHING", lease=now + self.lease_s)
        result = await self._fetch(url, host, cookies_json)
        html = result.text if result.body else ""

        # Challenge? Strong kinds always solve; weak kinds yield to lobby
        # parking (a "please wait" page should park, not burn HITL time).
        _is_pdf = forum_parser.is_pdf(url, result.content_type)
        _kind = forum_parser.detect_challenge(html) if (result.body and not _is_pdf) else None
        _lobby = forum_parser.is_lobby_page(html) if result.body else False
        if _kind and (_kind in _STRONG_CHALLENGES or not _lobby):
            self.stats["challenged"] += 1
            solved_cookies = await self._solve(url, html)
            if solved_cookies:
                epoch = self.tor.circuit_epoch(host) if self.tor else 0
                self._save_domain_cookies(host, solved_cookies, epoch)
                self._set_state(url, "FETCHING", cookies=solved_cookies,
                                lease=time.time() + self.lease_s)
                result = await self._fetch(url, host, solved_cookies)
                html = result.text if result.body else ""
            else:
                self._set_state(url, "CHALLENGE", error="challenge unsolved",
                                lease=None)
                return "CHALLENGE"

        if not result.ok or not result.body:
            self.stats["failed"] += 1
            self._record_host_failure(host)
            self._set_state(url, "FAILED", error=result.error or f"HTTP {result.status}",
                            lease=None)
            return "FAILED"
        self.stats["fetched"] += 1
        self._record_host_success(host)

        # Non-HTML document path (PDF / txt / JSON / CSV / XML / image-OCR)
        _doc_kind = forum_parser.detect_document_kind(url, result.content_type, result.body)
        if _doc_kind != "html":
            doc = forum_parser.parse_document(result.body, url, result.content_type)
            if _doc_kind == "pdf":
                self.stats["pdf"] += 1
            else:
                self.stats["document"] += 1
            text = doc["text"] or f"[{_doc_kind} no text extracted: {url}]"
            stored = self.db.add_document(url, text, raw_html=result.body)
            self.stats["stored_new" if stored["is_new"] else "stored_dup"] += 1
            self._emit("document.stored", url=url, kind=_doc_kind,
                       is_new=stored["is_new"])
            self._set_state(url, "DONE", lease=None)
            return "DONE"

        recipe = self.load_recipe(host)
        parsed = forum_parser.parse_page(html, url, recipe=recipe)
        if parsed.is_lobby:
            self.stats["parked"] += 1
            self._set_state(url, "PARKED", resume_at=time.time() + self.park_seconds,
                            lease=None, error="lobby")
            return "PARKED"

        if not parsed.recipe_used:
            learned = forum_parser.learn_recipe(html, url)
            if learned.get("content") and learned["content"] != "body":
                self.save_recipe(host, learned, source="learned")

        stored = self.db.add_document(
            url, parsed.text or parsed.title or html[:2000],
            raw_html=result.body)
        self.stats["stored_new" if stored["is_new"] else "stored_dup"] += 1

        if depth < self.max_depth:
            for link in parsed.links:
                if self._accept_child(link, host):
                    self.enqueue(link, depth=depth + 1,
                                 priority=self.compute_priority(depth=depth + 1))
        self._set_state(url, "DONE", lease=None)
        return "DONE"

    # -- run loop -------------------------------------------------------------------
    async def run(self, timeout_s: float = 300.0) -> Dict:
        self.db.recover_stale_leases()
        deadline = time.time() + timeout_s
        queue: asyncio.Queue = asyncio.Queue(maxsize=self.queue_maxsize)

        def _drain_now() -> int:
            now = time.time()
            with self.db.connect() as conn:
                rows = conn.execute(
                    "SELECT url FROM frontier WHERE state='QUEUED'"
                    " OR (state='PARKED' AND (resume_at IS NULL OR resume_at<=?))"
                    " ORDER BY priority DESC, created_at ASC", (now,)).fetchall()
            urls = [r[0] for r in rows]
            queued = 0
            for u in urls:
                try:
                    queue.put_nowait(u)
                    queued += 1
                except asyncio.QueueFull:
                    self.stats["queue_dropped"] += 1
                    self._emit("queue.dropped", url=u)
                    break
            return queued

        async def _worker() -> None:
            while True:
                try:
                    url = await asyncio.wait_for(queue.get(), timeout=0.5)
                except asyncio.TimeoutError:
                    return
                try:
                    await self.process_one(url)
                except Exception as exc:  # never kill the run on one bad URL
                    self.stats["failed"] += 1
                    try:
                        self._set_state(url, "FAILED",
                                        error=f"{type(exc).__name__}: {exc}", lease=None)
                    except Exception:
                        log.debug("suppressed exception (law-4c)", exc_info=True)
                finally:
                    queue.task_done()

        _drain_now()
        while time.time() < deadline:
            workers = [asyncio.create_task(_worker()) for _ in range(self.workers)]
            await asyncio.gather(*workers, return_exceptions=True)
            n = _drain_now()
            if n == 0:
                # Parked rows may become due before the deadline: wait
                # for the earliest resume_at instead of exiting early.
                with self.db.connect() as conn:
                    row = conn.execute(
                        "SELECT MIN(resume_at) FROM frontier WHERE state='PARKED'").fetchone()
                nxt = row[0] if row else None
                now = time.time()
                if nxt is None or now >= deadline or nxt > deadline:
                    break
                await asyncio.sleep(max(0.05, min(nxt - now + 0.05, deadline - now)))
                continue
            await asyncio.sleep(min(0.5, max(0.05, self.park_seconds / 4)))
        self.db.audit("acquisition.run", {"stats": dict(self.stats)})
        return self.health()

    def health(self) -> Dict:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT state, COUNT(*) FROM frontier GROUP BY state").fetchall()
        return {"states": {s: c for s, c in rows}, "stats": dict(self.stats),
                "depths_tracked": len(self._depth)}

    # sync convenience wrapper for CLI/tests
    def run_sync(self, timeout_s: float = 300.0) -> Dict:
        return asyncio.run(self.run(timeout_s=timeout_s))
