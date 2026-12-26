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

import json
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

MB = 1024 * 1024
DEFAULT_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36")


class BrowserUnavailableError(RuntimeError):
    pass


@dataclass
class BrowserConfig:
    headless: bool = False            # visible window: HITL challenges need it
    max_pages_per_context: int = 8
    max_page_mb: float = 25.0         # cumulative MB per context
    context_lifetime_s: float = 900.0
    user_agent: str = DEFAULT_UA
    solve_timeout_s: float = 180.0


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
        self._browser = self._pw.chromium.launch(headless=config.headless,
                                                  args=["--no-first-run"])
        self._context = self._browser.new_context(user_agent=config.user_agent)
        self._page = self._context.new_page()

    def new_page(self):
        self._page = self._context.new_page()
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
                pass
        try:
            self._pw.stop()
        except Exception:
            pass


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
        return self._session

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
                pass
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
        return page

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
        }

    def close(self) -> None:
        if self._session is not None:
            try:
                self._session.close()
            except Exception:
                pass
        self._session = None
        self._page = None
