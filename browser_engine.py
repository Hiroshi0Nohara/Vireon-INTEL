"""Patchright browser engine with HITL challenge solving (Gold Pass 2).

Design contract:
  * Default driver is Patchright (Playwright-compatible API, stealth
    patched Chromium). The window is VISIBLE by default (`headless=False`)
    so a human can solve challenges in it — that is the HITL path.
  * Sessions recycle by hard caps: max pages per context, max MB fetched
    per context, max context lifetime — `should_recycle()` is checked
    before every navigation.
  * The engine talks to a minimal page/session protocol
    (goto/content/title | new_page/cookies/close), so tests inject fakes
    and production injects Patchright. No browser binary is required to
    import or unit-test this module.
  * `solve_challenge_hitl` navigates, then polls (1s) until an injected
    challenge test clears or the timeout expires, then captures cookies.
"""

import logging

log = logging.getLogger(__name__)

import json
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

MB = 1024 * 1024
DEFAULT_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36")


class BrowserUnavailableError(RuntimeError):
    """Raised when no browser driver/binary is available."""


@dataclass
class BrowserConfig:
    headless: bool = False            # visible window: HITL challenges need it
    max_pages_per_context: int = 8
    max_page_mb: float = 25.0         # cumulative MB per context
    context_lifetime_s: float = 900.0
    user_agent: str = DEFAULT_UA
    solve_timeout_s: float = 180.0
    record_requests: bool = True      # capture per-page network responses
    max_network_entries: int = 1000   # ring cap for the network log
    disable_webrtc: bool = True       # no UDP leak past the Tor proxy
    disable_quic: bool = True


class _PatchrightSession:
    """Adapts a Patchright browser/context/page trio to session protocol."""

    def __init__(self, config: BrowserConfig):
        try:
            from patchright.sync_api import sync_playwright
        except Exception as exc:  # pragma: no cover - env dependent
            raise BrowserUnavailableError(
                "patchright is not installed; run: pip install patchright "
                "&& patchright install chromium") from exc
        self._pw = sync_playwright().start()
        args = ["--no-first-run"]
        if config.disable_webrtc:
            # UDP/WebRTC must never bypass the Tor proxy.
            args.append("--force-webrtc-ip-handling-policy=disable_non_proxied_udp")
        if config.disable_quic:
            args.append("--disable-quic")
        self._browser = self._pw.chromium.launch(headless=config.headless, args=args)
        self._context = self._browser.new_context(user_agent=config.user_agent)
        self.network_log: List[Dict] = []
        self._self_recorders = True  # engine must not double-attach
        self._max_network = max(1, int(config.max_network_entries))
        self._page = self._context.new_page()
        if config.record_requests:
            self._attach_recorder(self._page)

    def _attach_recorder(self, page) -> None:
        try:
            page.on("response", self._on_response)
        except Exception:
            return

    def _on_response(self, response) -> None:
        try:
            req = getattr(response, "request", None)
            self.network_log.append({
                "url": getattr(response, "url", "") or "",
                "status": getattr(response, "status", 0),
                "resource_type": getattr(req, "resource_type", "") if req else "",
            })
            while len(self.network_log) > self._max_network:
                self.network_log.pop(0)
        except Exception:
            return

    def new_page(self):
        self._page = self._context.new_page()
        if hasattr(self, "network_log"):
            self._attach_recorder(self._page)
        return self._page

    def cookies(self) -> List[Dict]:
        try:
            return self._context.cookies()
        except Exception:
            return []

    def close(self) -> None:
        for obj in (self._context, self._browser):
            try:
                obj.close()
            except Exception:
                log.debug("suppressed exception (law-4c)", exc_info=True)
        try:
            self._pw.stop()
        except Exception:
            log.debug("suppressed exception (law-4c)", exc_info=True)


class BrowserEngine:
    """One recyclable browser session + HITL challenge solver."""

    def __init__(self, config: Optional[BrowserConfig] = None,
                 session_factory: Optional[Callable] = None):
        self.config = config or BrowserConfig()
        self._factory = session_factory or (lambda: _PatchrightSession(self.config))
        self._session = None
        self._page = None
        self._contexts_created = 0
        self._pages_created = 0
        self._bytes_fetched = 0
        self._context_started_at = 0.0
        self._context_pages = 0
        self._context_bytes = 0
        self.recycled = 0
        self._captured_network: List[Dict] = []

    # -- session lifecycle ----------------------------------------------------
    def _ensure_session(self):
        if self._session is None:
            self._session = self._factory()
            self._contexts_created += 1
            self._context_started_at = time.time()
            self._context_pages = 0
            self._context_bytes = 0
            self._page = self._session.new_page()
            self._pages_created += 1
            self._context_pages += 1
            self._maybe_attach_recorder(self._page)
        return self._session

    def _maybe_attach_recorder(self, page) -> None:
        """Attach a response recorder unless the session self-records
        (real Patchright sessions attach their own; fakes don't)."""
        if not self.config.record_requests:
            return
        if getattr(self._session, "_self_recorders", False):
            return
        try:
            page.on("response", self._on_page_response)
        except Exception:
            return

    def _on_page_response(self, response) -> None:
        try:
            req = getattr(response, "request", None)
            self._captured_network.append({
                "url": getattr(response, "url", "") or "",
                "status": getattr(response, "status", 0),
                "resource_type": getattr(req, "resource_type", "") if req else "",
            })
            while len(self._captured_network) > max(1, int(self.config.max_network_entries)):
                self._captured_network.pop(0)
        except Exception:
            return

    def should_recycle(self) -> bool:
        if self._session is None:
            return False
        return (self._context_pages >= self.config.max_pages_per_context
                or self._context_bytes >= self.config.max_page_mb * MB
                or (time.time() - self._context_started_at) >= self.config.context_lifetime_s)

    def recycle(self) -> None:
        if self._session is not None:
            try:
                self._session.close()
            except Exception:
                log.debug("suppressed exception (law-4c)", exc_info=True)
            self.recycled += 1
        self._session = None
        self._page = None
        self._ensure_session()

    def maybe_recycle(self) -> bool:
        if self.should_recycle():
            self.recycle()
            return True
        return False

    def new_page(self):
        self._ensure_session()
        page = self._session.new_page()
        self._pages_created += 1
        self._context_pages += 1
        self._page = page
        self._maybe_attach_recorder(page)
        return page

    @property
    def network_log(self) -> List[Dict]:
        """Responses captured by the active session (record_requests):
        the session's own log plus any engine-attached captures."""
        own = list(getattr(self._session, "network_log", []) or [])
        return own + list(self._captured_network)

    def pop_network_log(self) -> List[Dict]:
        log = self.network_log
        sess = self._session
        if sess is not None and hasattr(sess, "network_log"):
            sess.network_log = []
        return log

    # -- navigation ------------------------------------------------------------
    def navigate(self, url: str, page=None) -> Dict:
        self._ensure_session()
        self.maybe_recycle()
        page = page or self._page
        page.goto(url)
        html = page.content() or ""
        self._bytes_fetched += len(html.encode("utf-8", "ignore"))
        self._context_bytes += len(html.encode("utf-8", "ignore"))
        try:
            title = page.title() or ""
        except Exception:
            title = ""
        return {"url": url, "title": title, "html": html,
                "bytes": len(html.encode("utf-8", "ignore"))}

    def capture_cookies(self) -> List[Dict]:
        self._ensure_session()
        try:
            return list(self._session.cookies() or [])
        except Exception:
            return []

    def cookies_json(self) -> str:
        return json.dumps(self.capture_cookies())

    # -- HITL -------------------------------------------------------------------
    def solve_challenge_hitl(self, url: str,
                               is_challenge: Callable[[str], bool],
                               timeout_s: Optional[float] = None) -> Dict:
        """Open `url` in the visible window and wait for a human to clear
        the challenge. Returns {solved, cookies, html, waited_s}."""
        timeout_s = self.config.solve_timeout_s if timeout_s is None else timeout_s
        started = time.time()
        snap = self.navigate(url)
        html = snap["html"]
        while is_challenge(html) and (time.time() - started) < timeout_s:
            time.sleep(1.0)
            try:
                html = self._page.content() or ""
            except Exception:
                break
        solved = not is_challenge(html)
        return {"solved": solved, "cookies": self.capture_cookies(),
                "html": html, "waited_s": round(time.time() - started, 1),
                "url": url}

    def harvest(self, urls: List[str]) -> Dict:
        """Warm-cookie burst: visit URLs, merging cookies (dedupe name+domain)."""
        merged: Dict[tuple, Dict] = {}
        visited = 0
        for url in urls or []:
            self.navigate(url)
            visited += 1
            for c in self.capture_cookies():
                merged[(c.get("name", ""), c.get("domain", ""))] = c
        cookies = list(merged.values())
        return {"visited": visited, "cookies": cookies,
                "cookies_json": json.dumps(cookies)}

    def health(self) -> Dict:
        return {
            "session_active": self._session is not None,
            "contexts_created": self._contexts_created,
            "pages_created": self._pages_created,
            "bytes_fetched": self._bytes_fetched,
            "recycled": self.recycled,
            "headless": self.config.headless,
            "max_pages_per_context": self.config.max_pages_per_context,
            "max_page_mb": self.config.max_page_mb,
            "record_requests": self.config.record_requests,
            "network_entries": len(self.network_log),
            "disable_webrtc": self.config.disable_webrtc,
            "disable_quic": self.config.disable_quic,
        }

    def close(self) -> None:
        if self._session is not None:
            try:
                self._session.close()
            except Exception:
                log.debug("suppressed exception (law-4c)", exc_info=True)
        self._session = None
        self._page = None
