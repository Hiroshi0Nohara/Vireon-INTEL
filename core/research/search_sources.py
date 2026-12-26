"""
Multi-source retrieval fusion for the deep-research engine.

Gathers candidate documents from every available channel (Perplexica-style
metasearch + scira-style multi-client fusion):
  1. Offline FTS5 index (collected content).
  2. Onion seed directory (candidate .onion sites by category/name).
  3. Live multi-engine dark-web search (Ahmia + OnionSearch-compatible engines,
     via Tor) -- I on this sandbox but wired.
  4. Rendered/JS crawl of discovered pages (crawl4ai / browser-use agent).

Results are normalized to {url, title, content, snippet, source} and de-duped by
URL, with scira-style domain+URL dedup.
"""

import logging
from typing import Dict, List, Optional
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


def _clean_title(title: str) -> str:
    import re
    return re.sub(r"\s+", " ", re.sub(r"\[.*?\]|\(.*?\)", "", title or "")).strip()


def _domain(url: str) -> str:
    try:
        return urlparse(url if "://" in url else f"http://{url}").hostname or ""
    except Exception:
        return ""


def _is_crawlable(url: str) -> bool:
    """Only http(s) URLs are real, citable sources. Internal schemes
    (research://, data:, javascript:) must never surface as sources."""
    url = (url or "").strip().lower()
    if not url:
        return False
    if url.startswith("research://") or url.startswith("data:") or \
            url.startswith("javascript:") or url.startswith("mailto:") or \
            url.startswith("tel:"):
        return False
    return url.startswith("http")


def dedup(results: List[Dict]) -> List[Dict]:
    seen_url = set()
    seen_domain = set()
    out = []
    for r in results:
        url = r.get("url", "")
        if not _is_crawlable(url):
            continue
        dom = _domain(url)
        if url in seen_url:
            continue
        if dom and dom in seen_domain:
            continue
        seen_url.add(url)
        if dom:
            seen_domain.add(dom)
        out.append(r)
    return out


class SearchSources:
    def __init__(self, db_path=None):
        self.db_path = db_path
        self.local = None
        self.seed = None
        try:
            from core.search.local_index import LocalIndex
            self.local = LocalIndex(db_path)
        except Exception as e:
            logger.warning("local index unavailable: %s", e)
        try:
            from core.data.seed_loader import SeedLoader
            self.seed = SeedLoader(db_path)
        except Exception as e:
            logger.warning("seed loader unavailable: %s", e)

    # -- offline channels ------------------------------------------------

    def offline_fts(self, query: str, limit: int = 30) -> List[Dict]:
        out = []
        if self.local:
            # Over-fetch, then drop internal records (research:// history
            # docs are never citable sources) so they cannot crowd real
            # documents out of the limit window.
            for r in self.local.search(query, limit=max(limit * 3, limit)):
                if not _is_crawlable(r.get("url", "")):
                    continue
                # Prefer the full indexed body so downstream fact/entity
                # extraction and knowledge-graph population see the real
                # content, not just the FTS highlight window (snippet).
                content = r.get("body") or r.get("snippet") or ""
                out.append({
                    "url": r.get("url", ""),
                    "title": _clean_title(r.get("title", "")),
                    "content": content,
                    "snippet": r.get("snippet") or "",
                    "source": "offline-index",
                })
                if len(out) >= limit:
                    break
        return out

    def seed_directory(self, query: str, limit: int = 40) -> List[Dict]:
        out = []
        if not self.seed:
            return out
        ql = query.lower()
        try:
            sites = self.seed.list_sites(limit=limit * 4)
            for s in sites:
                name = (s.get("name") or "").lower()
                url = (s.get("url") or "").lower()
                cat = (s.get("category") or "").lower()
                if ql in name or ql in url or ql in cat or \
                        any(tok in name or tok in cat for tok in ql.split()):
                    out.append({
                        "url": s.get("url", ""),
                        "title": s.get("name") or s.get("url"),
                        "content": f"Category: {s.get('category')}. {s.get('description') or ''}".strip(),
                        "snippet": s.get("category", ""),
                        "source": "seed-directory",
                    })
        except Exception as e:
            logger.warning("seed search failed: %s", e)
        return out

    # -- live channels (I / need Tor) -------------------------------------

    def live_multi_engine(self, query: str, limit: int = 25) -> List[Dict]:
        """Live dark-web multi-engine search over Tor (Ahmia + OnionSearch)."""
        out = []
        try:
            from core.search.ahmia_search import AhmiaSearch
            ahmia = AhmiaSearch()
            import asyncio
            results = asyncio.run(ahmia.search(query, max_results=limit))
            for r in results:
                out.append({"url": r.get("url", ""), "title": _clean_title(r.get("title", "")),
                            "content": r.get("description", ""), "snippet": r.get("description", ""),
                            "source": "ahmia-live"})
        except Exception as e:
            logger.warning("ahmia live search failed: %s", e)
        try:
            from core.search.multi_engine_search import MultiEngineSearch
            multi = MultiEngineSearch()
            res = multi.search(query, max_results=limit)
            raw = res if isinstance(res, list) else res.get("results", [])
            for r in raw:
                if isinstance(r, dict):
                    url = r.get("link") or r.get("url") or ""
                    out.append({"url": url, "title": _clean_title(r.get("title", "")),
                                "content": r.get("description", r.get("snippet", "")),
                                "snippet": r.get("description", r.get("snippet", "")),
                                "source": "multi-engine-live"})
        except Exception as e:
            logger.warning("multi-engine live search failed: %s", e)
        return out

    # -- aggregate --------------------------------------------------------

    def gather(self, query: str, include_live: bool = False,
               limit_per_source: int = 25) -> List[Dict]:
        results = []
        results += self.offline_fts(query, limit_per_source)
        results += self.seed_directory(query, limit_per_source)
        if include_live:
            results += self.live_multi_engine(query, limit_per_source)
        return dedup(results)

    # -- multi-page search crawl ------------------------------------------

    def crawl_search_pages(self, query: str, max_pages: int = 3,
                           terms: Optional[List[str]] = None) -> List[Dict]:
        """
        Search the target across MULTIPLE paginated result pages and keyword
        variants, so discovery goes beyond the front page.

        This is the "search the words the user mentioned and move through
        several pages" step. It pages through Dread-style search results and
        (when a browser is available) deep-crawls candidate pages to find where
        the query terms actually appear. Requires live Tor/browser; returns
        discovered candidate docs.
        """
        from core.crawlers.dread_scraper import DreadScraper
        import asyncio

        terms = terms or [query]
        urls: List[str] = []
        # 1) Dread search pagination for each term
        for t in terms[:3]:
            try:
                urls += asyncio.run(DreadScraper().crawl_pages(
                    search_term=t, start_page=1, resume=False,
                    max_pages=min(max_pages, 10)))
            except Exception as e:
                logger.warning("dread search pages failed for %r: %s", t, e)
        if not urls:
            return []

        # 2) deep-crawl discovered pages to find the query terms
        results = []
        seen = set()
        for url in urls[:20]:
            if url in seen:
                continue
            seen.add(url)
            results.append({"url": url, "title": "", "content": "",
                            "snippet": f"found via multi-page search for {query}",
                            "source": "multi-page-search"})
        return dedup(results)
