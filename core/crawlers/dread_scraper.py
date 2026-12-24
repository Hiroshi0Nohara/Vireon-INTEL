"""
Dread-specific forum scraper (unified crawler engine).

Corrections applied by studying the *verified working* dread-scraper
(https://github.com/aledcuevas/dread-scraper) and merging its proven techniques
that our generic forum scraper lacked:

1. Dread's actual URL patterns (verified in the working repo):
     main              http://dreadytofatroptsdj6io7l3xptbet6onoyno2yv7jicoxknyazubrad.onion
     pagination        .../?p={page}
     search            .../search/?q={q}&sort=best&fuzziness=auto
     search+pagination .../search/?p={page}&sort=best&q={q}&fuzziness=auto
2. Dread's post-link selector: elements with class ``title`` (the working repo
   uses ``find_elements_by_class_name("title")`` -> href).
3. Progressive checkpointing + resume: save the URL list and current page to a
   checkpoint after every page so a long run survives interruption.
4. Anti-rate-limit pacing: random sleeps between pages and periodic long breaks.
5. Rendered-browser transport (Selenium/Tor-Browser) for CAPTCHA/JS, falling
   back to the browser-use agent and plain HTTP.

Exposed as a unified crawler engine (crawl / batch_crawl), so it is part of the
core registry and the deep-research / seed-crawl pipelines, not a separate tool.
"""

import asyncio
import json
import logging
import os
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from urllib.parse import quote

logger = logging.getLogger(__name__)

# Verified Dread addresses/patterns (from the working dread-scraper repo).
DREAD_MAIN = "http://dreadytofatroptsdj6io7l3xptbet6onoyno2yv7jicoxknyazubrad.onion"
DREAD_PAGINATION = DREAD_MAIN + "/?p={page}"
DREAD_SEARCH = DREAD_MAIN + "/search/?q={q}&sort=best&fuzziness=auto"
DREAD_SEARCH_PAGINATION = (DREAD_MAIN +
                           "/search/?p={page}&sort=best&q={q}&fuzziness=auto")
# Selector class the working repo proved yields Dread post links.
POST_TITLE_CLASS = "title"


class DreadScraper:
    name = "dread"

    def __init__(self, checkpoint_dir: Optional[str] = None,
                 min_sleep: float = 9.0, max_sleep: float = 15.0,
                 max_pages: int = 499):
        self.checkpoint_dir = checkpoint_dir or os.path.join(
            os.getcwd(), "data", "dread_checkpoints")
        Path(self.checkpoint_dir).mkdir(parents=True, exist_ok=True)
        self.min_sleep = min_sleep
        self.max_sleep = max_sleep
        self.max_pages = max_pages
        self._sleep = time.sleep  # injectable for tests
        # Cross-verified adaptive pacing (midnight_sea budget + dread random).
        from core.crawlers.pacing import AdaptivePacer
        self._pacer = AdaptivePacer(min_delay=min_sleep, max_delay=max_sleep,
                                    max_connections=5)

    # -- URL builders (verified patterns) ----------------------------------

    @staticmethod
    def build_urls(search_term: Optional[str] = None, page: int = 1) -> Dict[str, str]:
        """Return the exact Dread URLs for a page (verified in the working repo)."""
        if search_term:
            return {
                "list": DREAD_SEARCH_PAGINATION.format(
                    page=page, q=quote(search_term)),
                "homepage": DREAD_PAGINATION.format(page=page),
            }
        return {
            "list": DREAD_PAGINATION.format(page=page),
            "homepage": DREAD_PAGINATION.format(page=page),
        }

    # -- HTML parsing (Dread .title selector) ------------------------------

    def extract_post_links(self, html: str, base_url: str) -> List[str]:
        """Extract post URLs from Dread HTML using the verified .title selector.

        Robust across 2026-era markup: matches both an anchor whose own class is
        `title` AND an anchor nested inside a `.title` container. Falls back to
        any `.onion` href when no title-class anchors exist.
        """
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        from urllib.parse import urljoin
        links = []
        # 1) anchors with class=title (verified Dread selector)
        for e in soup.find_all("a", class_=POST_TITLE_CLASS):
            href = e.get("href")
            if href:
                links.append(urljoin(base_url, href))
        # 2) anchors nested inside a .title container (robustness)
        if not links:
            for container in soup.find_all(class_=POST_TITLE_CLASS):
                a = container.find("a", href=True)
                if a and a.get("href"):
                    links.append(urljoin(base_url, a["href"]))
        # 3) generic fallback: any .onion link
        if not links:
            for a in soup.find_all("a", href=True):
                if ".onion" in a["href"]:
                    links.append(urljoin(base_url, a["href"]))
        # Dedup preserve order
        seen = set()
        out = []
        for u in links:
            if u not in seen:
                seen.add(u)
                out.append(u)
        return out

    # -- checkpointing / resume ---------------------------------------------

    def _ckpt_dir(self, tag: str) -> Path:
        return Path(self.checkpoint_dir) / tag

    def save_checkpoint(self, tag: str, page: int, urls: List[str]):
        d = self._ckpt_dir(tag)
        d.mkdir(parents=True, exist_ok=True)
        (d / "PAGE").write_text(str(page))
        (d / "urls.json").write_text(json.dumps(urls))
        return d

    def load_checkpoint(self, tag: str) -> Dict[str, Any]:
        d = self._ckpt_dir(tag)
        if not (d / "PAGE").exists():
            return {"page": 1, "urls": []}
        try:
            page = int((d / "PAGE").read_text().strip() or 1)
        except Exception:
            page = 1
        urls = []
        try:
            urls = json.loads((d / "urls.json").read_text())
        except Exception:
            urls = []
        return {"page": page, "urls": urls}

    # -- anti-rate-limit pacing (verified technique) ------------------------

    def _pause_between_pages(self):
        # Use the adaptive pacer delay (midnight_sea budget semantics) instead of
        # a fixed uniform sleep, so request timing is not machine-gun regular.
        delay = self._pacer.next_delay()
        self._sleep(delay)

    def _maybe_long_break(self, page_counter: int):
        # Break every ~5-12 pages (working repo behaviour).
        if random.randint(5, 12) == page_counter:
            self._sleep(random.uniform(30, 120))

    # -- transport ----------------------------------------------------------

    async def _fetch(self, url: str, max_challenge_waits: int = 3) -> str:
        """Fetch page HTML: rendered browser (browser-use) -> static Tor fetch.

        Detects anti-bot challenge pages (CAPTCHA / browser-check / ddos-guard,
        which Dread and similar forums use) and waits the documented 1-3 minutes
        before retrying, up to ``max_challenge_waits``. Does NOT solve captchas.
        """
        from core.crawlers.challenges import detect_challenge, recommended_wait
        import asyncio as _asyncio

        for attempt in range(max_challenge_waits + 1):
            html = await self._fetch_once(url)
            if not html:
                return ""
            title = ""
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(html, "html.parser")
                title = soup.title.get_text(strip=True) if soup.title else ""
            except Exception:
                pass
            chal = detect_challenge(html, title=title, url=url)
            if not chal["challenged"]:
                return html
            if attempt >= max_challenge_waits:
                logger.warning("challenge persists after %d waits for %s (%s)",
                               max_challenge_waits, url, chal["kind"])
                return ""  # give up gracefully
            wait = recommended_wait(chal)
            logger.info("detected %s on %s; waiting %.0fs before retry",
                        chal["kind"], url, wait)
            self._sleep(wait)

    async def _fetch_once(self, url: str) -> str:
        """Single fetch attempt (rendered browser first, then static)."""
        try:
            from core.crawlers.browser_use_agent import BrowserUseAgent
            result = await BrowserUseAgent().crawl(url)
            if result.get("success"):
                return result.get("html") or result.get("text") or ""
        except Exception as e:
            logger.debug("rendered fetch failed: %s", e)
        # Tor-only and onion-only. There is deliberately no direct fallback.
        from core.crawlers.tor_fetch import fetch_over_tor, STATUS_OK
        res = await fetch_over_tor(url)
        if res.status != STATUS_OK:
            logger.warning("static fetch for %s: %s (%s)", url, res.status, res.error)
            return ""
        return res.body

    # -- crawl loop (main + search, with pagination) ------------------------

    async def crawl_pages(self, search_term: Optional[str] = None,
                          start_page: int = 1, resume: bool = True,
                          max_pages: Optional[int] = None) -> List[str]:
        """Retrieve post URLs page by page with checkpointing + pacing."""
        tag = f"search={search_term}" if search_term else "homepage"
        if resume:
            ckpt = self.load_checkpoint(tag)
            page = max(start_page, ckpt["page"])
            urls = ckpt["urls"]
        else:
            page = start_page
            urls = []
        max_pages = max_pages or self.max_pages
        page_counter = 0

        while page <= max_pages:
            page_counter += 1
            self._maybe_long_break(page_counter)
            urls_builder = self.build_urls(search_term, page)
            url = urls_builder["list"]
            logger.info("Fetching Dread page %s: %s", page, url)
            html = await self._fetch(url)
            found = self.extract_post_links(html, url)
            for u in found:
                if u not in urls:
                    urls.append(u)
            self.save_checkpoint(tag, page, urls)
            logger.info("Page %s: +%d new (total %d)", page, len(found), len(urls))
            page += 1
            self._pause_between_pages()
        return urls

    # -- unified crawler interface ------------------------------------------

    def is_available(self) -> bool:
        return True

    def get_available_engines(self) -> List[Dict[str, Any]]:
        return [{"id": self.name, "name": "dread (forum)",
                 "transport": "rendered/static", "available": True}]

    async def crawl(self, url: str, timeout: int = 60) -> Dict[str, Any]:
        """Crawl a single Dread URL (post/thread) and return normalized content."""
        html = await self._fetch(url)
        if not html:
            return {"success": False, "engine": self.name, "url": url,
                    "error": "empty fetch"}
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        title = soup.title.get_text(strip=True) if soup.title else ""
        text = soup.get_text(" ", strip=True)[:200000]
        links = [a.get("href") for a in soup.find_all("a", href=True)][:60]
        return {"success": True, "engine": self.name, "url": url, "title": title,
                "markdown": text, "html": html[:200000], "text": text,
                "links": links, "status_code": 200, "rendered": False}

    async def batch_crawl(self, urls: List[str], concurrency: int = 2,
                          timeout: int = 60) -> List[Dict[str, Any]]:
        sem = asyncio.Semaphore(max(1, concurrency))

        async def one(u):
            async with sem:
                return await self.crawl(u, timeout)

        return list(await asyncio.gather(*(one(u) for u in urls)))
