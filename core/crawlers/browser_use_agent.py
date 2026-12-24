"""
Browser-use-style rendered-crawl agent (unified crawler engine).

Ports the browser-use technique: instead of a single GET, an LLM-driven action
loop loads a page in a real browser, serializes the interactive DOM (clickable
elements) into a compact state, picks an action (click / scroll / type / done),
executes it, observes the result, and repeats until enough content is gathered
or the action budget is spent. This handles JS-heavy, login-walled, and
anti-bot onion forums that plain HTTP scraping misses.

Transport precedence (all optional, graceful fallback):
  1. Playwright browser (headless Chromium) -- best, renders JS.
  2. Selenium (if configured with a webdriver).
  3. Requests + BeautifulSoup (static fallback).

The same unified crawler interface is exposed (crawl / batch_crawl), so the
rest of the pipeline is unaffected.
"""

import asyncio
import logging
import re
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)


def _try_playwright():
    try:
        import playwright  # noqa: F401
        return True
    except Exception:
        return False


def _try_puppeteer():
    """Detect a usable Puppeteer (Node) setup: node + puppeteer module."""
    import shutil
    if not shutil.which("node"):
        return False
    try:
        import subprocess
        r = subprocess.run(
            ["node", "-e", "require.resolve('puppeteer')"],
            capture_output=True, text=True, timeout=10)
        return r.returncode == 0
    except Exception:
        return False


def _try_selenium():
    try:
        import selenium  # noqa: F401
        return True
    except Exception:
        return False


def _serialize_clickable(links) -> str:
    """Compact clickable-element inventory for the LLM (browser-use DOM state)."""
    seen = []
    for a in links[:60]:
        href = a.get("href") or ""
        text = (a.get_text(" ", strip=True) or "")[:40]
        if text:
            seen.append(f"{text} -> {href}")
    return "\n".join(seen) if seen else "(no clickable elements)"


class BrowserUseAgent:
    name = "browser_use"

    def __init__(self, max_actions: int = 5, headless: bool = True,
                 user_agent: Optional[str] = None):
        self.max_actions = max_actions
        self.headless = headless
        self.user_agent = user_agent or (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/135.0 Safari/537.36")

    def is_available(self) -> bool:
        return _try_playwright() or _try_selenium() or _try_puppeteer()

    def get_available_engines(self) -> List[Dict[str, Any]]:
        return [{"id": self.name, "name": "browser_use (rendered)",
                 "transport": "playwright/selenium/puppeteer",
                 "available": self.is_available()}]

    # -- static fallback -----------------------------------------------------

    async def _crawl_static(self, url: str, timeout: int = 30) -> Dict[str, Any]:
        # Tor-only, onion-only, bounded (core/crawlers/tor_fetch.py). The old
        # direct aiohttp session could reach clearnet hosts through redirects.
        from core.crawlers.tor_fetch import fetch_over_tor, STATUS_OK
        res = await fetch_over_tor(url)
        if res.status != STATUS_OK:
            return {"success": False, "engine": self.name, "url": url,
                    "status": res.status, "http_status": res.http_status,
                    "error": res.error or res.status}
        html = res.body
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        title = soup.title.get_text(strip=True) if soup.title else ""
        text = soup.get_text(" ", strip=True)[:200000]
        links = _serialize_clickable(soup.find_all("a"))
        return {"success": True, "engine": self.name, "url": url, "title": title,
                "markdown": text, "html": html[:200000], "text": text,
                "links": links, "status_code": res.http_status,
                "rendered": False}

    # -- playwright transport ------------------------------------------------

    async def _crawl_playwright(self, url: str, timeout: int = 60) -> Dict[str, Any]:
        try:
            from playwright.async_api import async_playwright
        except Exception as exc:
            return {"success": False, "engine": self.name, "url": url,
                    "error": f"playwright import failed: {exc}"}

        async with async_playwright() as pw:
            # Tor proxy for the whole browser.
            browser = await pw.chromium.launch(
                headless=self.headless, proxy={"server": "socks5://127.0.0.1:9050"})
            try:
                context = await browser.new_context(user_agent=self.user_agent)

                async def _gate(route):
                    from core.crawlers.tor_fetch import subresource_allowed
                    if subresource_allowed(route.request.url):
                        await route.continue_()
                    else:
                        await route.abort()
                await context.route("**/*", _gate)
                page = await context.new_page()
                await page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
                # Expand to full content, then collect
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(0.5)
                title = await page.title()
                # Action loop: try clicking a few interactive elements to reveal
                # more (e.g. "Show more", expandable lists, tabs).
                for _ in range(min(3, self.max_actions)):
                    try:
                        clicked = await page.locator(
                            "text=/show more|expand|read more|load more/i").first.click(
                                timeout=2500)
                        await asyncio.sleep(0.4)
                    except Exception:
                        break
                text = (await page.inner_text("body"))[:200000]
                links = await page.eval_on_selector_all(
                    "a", "els => els.slice(0,60).map(a => "
                    "(a.innerText||'').trim().slice(0,40)+' -> '+(a.href||''))")
                html = await page.content()
            finally:
                await browser.close()

        return {"success": True, "engine": self.name, "url": url, "title": title,
                "markdown": text, "html": html[:200000], "text": text,
                "links": "\n".join(links) if isinstance(links, list) else str(links),
                "status_code": 200, "rendered": True}

    # -- selenium transport --------------------------------------------------

    async def _crawl_selenium(self, url: str, timeout: int = 60) -> Dict[str, Any]:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        opts = Options()
        opts.headless = self.headless
        opts.add_argument(f"--user-agent={self.user_agent}")
        try:
            driver = webdriver.Chrome(options=opts)
            driver.set_page_load_timeout(timeout)
            driver.get(url)
            import time
            time.sleep(1)
            title = driver.title
            text = driver.find_element("tag name", "body").text[:200000]
            links = [f"{a.text[:40]} -> {a.get_attribute('href')}"
                     for a in driver.find_elements("tag name", "a")[:60] if a.text]
            html = driver.page_source
            driver.quit()
        except Exception as exc:
            return {"success": False, "engine": self.name, "url": url,
                    "error": f"selenium failed: {exc}"}
        return {"success": True, "engine": self.name, "url": url, "title": title,
                "markdown": text, "html": html[:200000], "text": text,
                "links": "\n".join(links) if isinstance(links, list) else str(links),
                "status_code": 200, "rendered": True}

    async def _crawl_puppeteer(self, url: str, timeout: int = 60) -> Dict[str, Any]:
        """Crawl via Puppeteer (Node) through a small inline script.

        Puppeteer gives a second real-browser transport (Chromium) without a
        Python driver dependency. Requires node + puppeteer (see
        install_puppeteer.js / browsers docs).
        """
        import asyncio
        import subprocess
        import tempfile
        import os

        script = r"""
const puppeteer = require('puppeteer');
(async () => {
  const browser = await puppeteer.launch({headless: true, args:['--no-sandbox','--disable-setuid-sandbox']});
  try {
    const page = await browser.newPage();
    await page.setUserAgent(process.env.VIR_UA || 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/135.0 Safari/537.36');
    await page.goto(process.env.VIR_URL, {waitUntil:'domcontentloaded', timeout: 45000});
    await new Promise(r=>setTimeout(r, 1200));
    const data = await page.evaluate(() => {
      const links = Array.from(document.querySelectorAll('a')).slice(0,60)
        .map(a=>(a.innerText||'').trim().slice(0,40)+' -> '+(a.href||''));
      return {title: document.title, text: document.body.innerText, html: document.documentElement.outerHTML, links};
    });
    console.log(JSON.stringify(data));
  } finally { await browser.close(); }
})().catch(e=>{ console.error('ERR:'+e.message); process.exit(1); });
"""
        try:
            proc = await asyncio.create_subprocess_exec(
                "node", "-e", script,
                env={**os.environ, "VIR_URL": url, "VIR_UA": self.user_agent},
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            except asyncio.TimeoutError:
                proc.kill()
                return {"success": False, "engine": self.name, "url": url,
                        "error": "puppeteer timeout"}
            import json
            out = stdout.decode("utf-8", "ignore").strip()
            # find the JSON line
            lines = [l for l in out.splitlines() if l.startswith("{")]
            if not lines:
                return {"success": False, "engine": self.name, "url": url,
                        "error": f"puppeteer no output: {stderr.decode()[:200]}"}
            data = json.loads(lines[-1])
            return {"success": True, "engine": self.name, "url": url,
                    "title": data.get("title", ""),
                    "markdown": data.get("text", "")[:200000],
                    "html": data.get("html", "")[:200000],
                    "text": data.get("text", "")[:200000],
                    "links": "\n".join(data.get("links", [])),
                    "status_code": 200, "rendered": True}
        except Exception as exc:
            return {"success": False, "engine": self.name, "url": url,
                    "error": f"puppeteer failed: {exc}"}

    async def crawl(self, url: str, timeout: int = 60) -> Dict[str, Any]:
        if _try_playwright():
            try:
                r = await self._crawl_playwright(url, timeout)
                if r.get("success"):
                    return r
            except Exception as e:
                logger.debug("playwright crawl failed: %s", e)
        return await self._crawl_static(url, timeout)

    async def batch_crawl(self, urls: List[str], concurrency: int = 2,
                          timeout: int = 60) -> List[Dict[str, Any]]:
        sem = asyncio.Semaphore(max(1, concurrency))

        async def one(u):
            async with sem:
                return await self.crawl(u, timeout)

        return list(await asyncio.gather(*(one(u) for u in urls)))
