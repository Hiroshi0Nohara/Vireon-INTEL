"""Former direct-connection paths: Tor only. Offline, with fake sessions.

These methods catch broad exceptions, so a direct session that merely raised
could go unnoticed. Every attempt is recorded and asserted to be empty.
"""

import asyncio
import os
import sys

import aiohttp
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.analyzers.email_extractor import EmailExtractor  # noqa: E402
from core.crawlers import tor_fetch as tf  # noqa: E402
from core.crawlers.browser_use_agent import BrowserUseAgent  # noqa: E402
from core.crawlers.dread_scraper import DreadScraper  # noqa: E402
from core.crawlers.enhanced_crawler import EnhancedCrawler  # noqa: E402
from core.search.ahmia_search import AhmiaSearch  # noqa: E402

ONION = "http://abcdefgh.onion/page"
CLEARNET = "https://example.com/page"


@pytest.fixture(autouse=True)
def direct(monkeypatch):
    attempts = []

    def forbidden(*a, **k):
        attempts.append((a, k))
        raise AssertionError("direct aiohttp session")
    monkeypatch.setattr(aiohttp, "ClientSession", forbidden)
    yield attempts
    assert attempts == []


class _Content:
    def __init__(self, body):
        self.body = body

    async def iter_chunked(self, n):
        for i in range(0, len(self.body), n):
            yield self.body[i:i + n]


class _Resp:
    def __init__(self, status=200, body=b"", ctype="text/html", location=None):
        self.status, self.charset = status, "utf-8"
        self.headers = {"Content-Type": ctype}
        if location:
            self.headers["Location"] = location
        self.content = _Content(body)
        self._body = body

    async def text(self):
        return self._body.decode()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class _Session:
    def __init__(self, routes, requested):
        self.routes, self.requested = routes, requested

    def get(self, url, allow_redirects=False):
        assert allow_redirects is False
        self.requested.append(url)
        return self.routes[url]

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


@pytest.fixture
def tor(monkeypatch):
    """Stand in for the Tor session. Returns (routes, requested URLs)."""
    routes, requested = {}, []
    monkeypatch.setattr(tf, "default_session_factory", lambda: _Session(routes, requested))
    return routes, requested


class _Manager:
    def __init__(self, connected=True, body=b""):
        self.connected, self.body, self.requested = connected, body, []

    def is_connected(self):
        return self.connected

    async def get_with_tor(self, url, **kw):
        self.requested.append(url)
        return _Resp(body=self.body)


# -- bytes mode ---------------------------------------------------------------

def test_bytes_fetch_returns_bytes(tor):
    routes, _ = tor
    routes[ONION] = _Resp(body=b"\x00\xff\x89", ctype="image/png")
    res = asyncio.run(tf.fetch_bytes_over_tor(ONION))
    assert res.ok and res.content == b"\x00\xff\x89" and res.body == ""


@pytest.mark.parametrize("resp,status", [
    (_Resp(302, location=CLEARNET), tf.STATUS_REFUSED),
    (_Resp(403), tf.STATUS_BLOCKED),
    (_Resp(ctype="text/html"), tf.STATUS_NOT_HTML),
])
def test_bytes_fetch_status_classes(tor, resp, status):
    routes, requested = tor
    routes[ONION] = resp
    res = asyncio.run(tf.fetch_bytes_over_tor(ONION))
    assert res.status == status and res.content == b"" and requested == [ONION]


def test_bytes_fetch_is_capped(tor):
    routes, _ = tor
    routes[ONION] = _Resp(body=b"a" * 100_000, ctype="image/png")
    res = asyncio.run(tf.fetch_bytes_over_tor(ONION, max_body_bytes=20_000))
    assert len(res.content) == 20_000


# -- dread --------------------------------------------------------------------

@pytest.fixture
def no_browser(monkeypatch):
    async def fail(self, url, timeout=60):
        return {"success": False}
    monkeypatch.setattr(BrowserUseAgent, "crawl", fail)


def test_dread_fallback_uses_tor(tor, no_browser):
    routes, requested = tor
    routes[ONION] = _Resp(body=b"<html>post</html>")
    assert asyncio.run(DreadScraper()._fetch_once(ONION)) == "<html>post</html>"
    assert requested == [ONION]


def test_dread_fallback_refuses_clearnet(tor, no_browser, caplog):
    assert asyncio.run(DreadScraper()._fetch_once(CLEARNET)) == ""
    assert tor[1] == [] and "refused" in caplog.text


def test_dread_fallback_blocked_is_empty(tor, no_browser):
    tor[0][ONION] = _Resp(503, body=b"wait")
    assert asyncio.run(DreadScraper()._fetch_once(ONION)) == ""


# -- favicon ------------------------------------------------------------------

def _favicon(html, base):
    crawler = EnhancedCrawler.__new__(EnhancedCrawler)  # skip DB setup
    return asyncio.run(crawler.favicon_hash(html, base))


def test_favicon_uses_tor(tor):
    routes, requested = tor
    url = "http://abcdefgh.onion/favicon.ico"
    routes[url] = _Resp(body=b"icon-bytes", ctype="image/x-icon")
    out = _favicon("<html></html>", ONION)
    assert out["found"] is True and out["bytes"] == 10 and requested == [url]


def test_favicon_refuses_clearnet(tor):
    out = _favicon("<html></html>", CLEARNET)
    assert out["found"] is False and out["status"] == "refused" and tor[1] == []


def test_favicon_refuses_redirect_to_clearnet(tor):
    url = "http://abcdefgh.onion/favicon.ico"
    tor[0][url] = _Resp(302, location="https://example.com/i.ico")
    assert _favicon("", ONION)["status"] == "refused" and tor[1] == [url]


def test_favicon_404_is_not_hashed(tor):
    tor[0]["http://abcdefgh.onion/favicon.ico"] = _Resp(404, b"no", ctype="image/png")
    assert _favicon("", ONION) == {"found": False, "status": 404,
                                   "url": "http://abcdefgh.onion/favicon.ico"}


def test_favicon_at_cap_is_not_hashed(tor):
    tor[0]["http://abcdefgh.onion/favicon.ico"] = _Resp(
        body=b"a" * (tf.MAX_BODY_BYTES + 1), ctype="image/png")
    assert _favicon("", ONION)["status"] == "too_large"


# -- ahmia --------------------------------------------------------------------

@pytest.mark.parametrize("manager", [None, _Manager(connected=False)])
def test_ahmia_without_tor_makes_no_request(manager):
    ahmia = AhmiaSearch(manager)
    for call, empty in ((ahmia.search("q"), []), (ahmia.search_page("q"), []),
                        (ahmia.get_site_info(ONION), None)):
        ahmia.last_error = None
        assert asyncio.run(call) == empty
        assert "no connected Tor manager" in ahmia.last_error
    assert ahmia.search_cache == {}
    assert manager is None or manager.requested == []


def test_ahmia_with_tor_uses_only_the_manager():
    manager = _Manager(body=b'<li class="result"><h4><a href="http://abc.onion/">T</a></h4></li>')
    ahmia = AhmiaSearch(manager)
    assert asyncio.run(ahmia.search("q"))[0]["url"] == "http://abc.onion/"
    asyncio.run(ahmia.search_page("q"))
    asyncio.run(ahmia.get_site_info(ONION))
    assert len(manager.requested) == 3 and ahmia.last_error is None


# -- email --------------------------------------------------------------------

@pytest.mark.parametrize("manager", [None, _Manager(connected=False)])
def test_email_without_tor_makes_no_request(tor, manager):
    extractor = EmailExtractor(manager)
    assert asyncio.run(extractor.extract(ONION)) == []
    assert "no connected Tor manager" in extractor.last_error and tor[1] == []


def test_email_with_tor_uses_fetcher(tor):
    tor[0][ONION] = _Resp(body=b"<p>admin@example.org</p>")
    extractor = EmailExtractor(_Manager())
    assert asyncio.run(extractor.extract(ONION)) == ["admin@example.org"]
    assert tor[1] == [ONION] and extractor.last_error is None


def test_email_refuses_clearnet(tor):
    manager = _Manager()
    extractor = EmailExtractor(manager)
    assert asyncio.run(extractor.extract(CLEARNET)) == []
    assert extractor.last_error.startswith("refused")
    assert tor[1] == [] and manager.requested == []
