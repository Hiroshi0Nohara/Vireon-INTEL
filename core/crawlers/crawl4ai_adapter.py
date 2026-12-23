"""
crawl4ai integration adapter (unified crawler engine).

Optional in-process or Docker-node crawl4ai rendering. Exposes the same
crawler interface as other engines so the pipeline is unaffected; reports a
structured unavailable result when crawl4ai is not installed and no server is
configured.
"""

import asyncio
import logging
import os
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

SERVER_URL = os.getenv("CRAWL4AI_SERVER_URL", "").strip() or None


class Crawl4AIAdapter:
    name = "crawl4ai"

    def __init__(self, server_url: Optional[str] = None):
        self.server_url = server_url or SERVER_URL
        self._crawl4ai = None

    def _try_import(self):
        if self._crawl4ai is None:
            try:
                import crawl4ai  # noqa: F401
                self._crawl4ai = crawl4ai
            except Exception:
                self._crawl4ai = False
        return self._crawl4ai

    def is_available(self):
        return True if self.server_url else bool(self._try_import())

    def get_available_engines(self):
        return [{"id": self.name, "name": "crawl4ai",
                 "transport": "server" if self.server_url else "in-process",
                 "available": self.is_available()}]

    async def _crawl_inprocess(self, url, timeout=60):
        if not self._try_import():
            return {"success": False, "engine": self.name, "url": url,
                    "error": "crawl4ai package not installed"}
        try:
            from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
        except Exception as exc:
            return {"success": False, "engine": self.name, "url": url,
                    "error": f"crawl4ai import failed: {exc}"}
        try:
            browser = BrowserConfig(headless=True, verbose=False)
        except Exception:
            browser = None
        try:
            async with AsyncWebCrawler(config=browser) as crawler:
                try:
                    result = await crawler.arun(url=url, config=CrawlerRunConfig(cache_mode="bypass"))
                except TypeError:
                    result = await crawler.arun(url=url)
        except Exception as exc:
            return {"success": False, "engine": self.name, "url": url,
                    "error": f"crawl4ai run failed: {exc}"}
        markdown = getattr(result, "markdown", None) or ""
        return {"success": bool(getattr(result, "success", False)), "engine": self.name,
                "url": url, "title": getattr(result, "title", None) or "",
                "markdown": markdown, "html": (getattr(result, "html", None) or "")[:200000],
                "text": markdown, "links": getattr(result, "links", None) or [],
                "status_code": getattr(result, "status_code", None)}

    async def _crawl_server(self, url, timeout=60):
        import httpx
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(f"{self.server_url.rstrip('/')}/crawl",
                                         json={"urls": [url], "priority": 10})
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return {"success": False, "engine": self.name, "url": url,
                    "error": f"crawl4ai server error: {exc}"}
        result = None
        if isinstance(data, list):
            for item in data:
                if url in str(item.get("url", "")):
                    result = item
                    break
            result = result or (data[0] if data else None)
        elif isinstance(data, dict):
            result = data.get("results") or data
        if not result:
            return {"success": False, "engine": self.name, "url": url,
                    "error": "crawl4ai server returned no result"}
        md = result.get("markdown") or (result.get("result", {}).get("markdown", "") if isinstance(result, dict) else "")
        return {"success": bool(result.get("success", True)), "engine": self.name, "url": url,
                "title": result.get("title", ""), "markdown": md, "html": (result.get("html", "") or "")[:200000],
                "text": md, "links": result.get("links", []),
                "status_code": result.get("status_code", None)}

    async def crawl(self, url, timeout=60):
        return await self._crawl_server(url, timeout) if self.server_url \
            else await self._crawl_inprocess(url, timeout)

    async def batch_crawl(self, urls, concurrency=4, timeout=60):
        sem = asyncio.Semaphore(max(1, concurrency))

        async def one(u):
            async with sem:
                return await self.crawl(u, timeout)

        return list(await asyncio.gather(*(one(u) for u in urls)))
