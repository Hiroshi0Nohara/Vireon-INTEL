"""Tor-only fetch policy (Robin scrape.py invariants). Offline: fake sessions."""

import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.crawlers import tor_fetch as tf  # noqa: E402

ONION = "http://vendorx2xk4n4q2v6b5kvfq6f6.onion/listing"
ONION2 = "http://forumyy2xk4n4q2v6b5kvfq6f6.onion/thread"


class _Content:
    def __init__(self, chunks):
        self._chunks = chunks

    async def iter_chunked(self, n):
        for c in self._chunks:
            yield c


class _Resp:
    def __init__(self, status=200, headers=None, body=b"<html>hi</html>", charset="utf-8"):
        self.status = status
        self.headers = headers or {"Content-Type": "text/html; charset=utf-8"}
        self.content = _Content([body] if isinstance(body, bytes) else body)
        self.charset = charset

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class _Session:
    """Scripted session. `routes` maps url -> response; records every request."""

    def __init__(self, routes):
        self.routes = routes
        self.requested = []

    def get(self, url, allow_redirects=False):
        assert allow_redirects is False, "redirects must be followed by the fetcher"
        self.requested.append(url)
        return self.routes[url]

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def _run(url, routes, **kw):
    sess = _Session(routes)
    res = asyncio.run(tf.fetch_over_tor(url, session_factory=lambda: sess, **kw))
    return res, sess


def test_non_onion_is_refused_without_any_request():
    res, sess = _run("https://example.com/", {})
    assert res.status == tf.STATUS_REFUSED and sess.requested == []


def test_redirect_to_clearnet_is_refused_before_contacting_it():
    routes = {ONION: _Resp(302, {"Location": "https://example.com/x"})}
    res, sess = _run(ONION, routes)
    assert res.status == tf.STATUS_REFUSED
    assert sess.requested == [ONION]  # the clearnet host was never requested
    assert "example.com" not in " ".join(sess.requested)


def test_onion_to_onion_redirect_is_followed_by_hand():
    routes = {ONION: _Resp(301, {"Location": ONION2}), ONION2: _Resp(200)}
    res, sess = _run(ONION, routes)
    assert res.ok and res.final_url == ONION2
    assert res.hops == [ONION, ONION2]


def test_redirect_loop_stops_at_the_cap():
    loop_url = ONION
    routes = {loop_url: _Resp(302, {"Location": loop_url})}
    res, sess = _run(loop_url, routes)
    assert res.status == tf.STATUS_REFUSED and "redirects" in res.error
    assert len(sess.requested) == tf.MAX_REDIRECTS + 1


def test_blocked_status_is_not_returned_as_content():
    res, _ = _run(ONION, {ONION: _Resp(403, body=b"Access denied")})
    assert res.status == tf.STATUS_BLOCKED and res.body == ""


def test_body_is_capped_on_an_endless_stream():
    endless = [b"a" * 8192] * 10000
    res, _ = _run(ONION, {ONION: _Resp(200, body=endless)}, max_body_bytes=50_000)
    assert res.ok and len(res.body.encode()) <= 50_000


def test_non_html_content_is_not_read():
    res, _ = _run(ONION, {ONION: _Resp(200, {"Content-Type": "application/zip"}, body=b"PK..")})
    assert res.status == tf.STATUS_NOT_HTML and res.body == ""


def test_default_session_is_tor_only_and_ignores_env_proxies():
    async def check():
        session = tf.default_session_factory()
        try:
            from aiohttp_socks import ProxyConnector
            assert isinstance(session.connector, ProxyConnector)
            assert session.trust_env is False
        finally:
            await session.close()
    asyncio.run(check())


def test_fails_closed_when_tor_is_unreachable():
    # Nothing listens on port 1. The fetch must fail as an error, not succeed direct.
    res = asyncio.run(tf.fetch_over_tor(
        ONION, session_factory=lambda: tf.default_session_factory("socks5://127.0.0.1:1", 5)))
    assert res.status == tf.STATUS_ERROR and res.body == ""


def test_subresource_policy_matches_onion_rule():
    assert tf.subresource_allowed(ONION)
    assert not tf.subresource_allowed("https://cdn.example.com/lib.js")
    assert not tf.subresource_allowed("http://onion.example.com/x")  # suffix trick


def test_browser_static_path_uses_tor_fetcher(monkeypatch):
    from core.crawlers import browser_use_agent as bua
    from core.crawlers.tor_fetch import FetchResult, STATUS_OK, STATUS_BLOCKED

    async def fake_ok(url, **kw):
        return FetchResult(url=url, status=STATUS_OK, http_status=200, final_url=url,
                           body="<html><title>Vendor</title><body>Listing text</body></html>")
    monkeypatch.setattr(tf, "fetch_over_tor", fake_ok)
    agent = bua.BrowserUseAgent()
    out = asyncio.run(agent._crawl_static(ONION))
    assert out["success"] is True and out["title"] == "Vendor"

    async def fake_blocked(url, **kw):
        return FetchResult(url=url, status=STATUS_BLOCKED, http_status=403,
                           error="target refused the request (403)")
    monkeypatch.setattr(tf, "fetch_over_tor", fake_blocked)
    out = asyncio.run(agent._crawl_static(ONION))
    assert out["success"] is False and out["status"] == STATUS_BLOCKED
    assert "text" not in out or not out.get("text")


def test_selenium_and_puppeteer_are_never_used(monkeypatch):
    from core.crawlers import browser_use_agent as bua

    def boom(*a, **k):
        raise AssertionError("a transport without Tor wiring was attempted")
    monkeypatch.setattr(bua, "_try_playwright", lambda: False)
    monkeypatch.setattr(bua, "_try_selenium", lambda: True)
    monkeypatch.setattr(bua, "_try_puppeteer", lambda: True)
    agent = bua.BrowserUseAgent()
    monkeypatch.setattr(agent, "_crawl_selenium", boom)
    monkeypatch.setattr(agent, "_crawl_puppeteer", boom)

    async def static_only(url, timeout=30):
        return {"success": True, "engine": "static", "url": url}
    monkeypatch.setattr(agent, "_crawl_static", static_only)
    assert asyncio.run(agent.crawl(ONION))["engine"] == "static"


def test_tor_requests_sessions_ignore_environment_proxies(monkeypatch):
    import requests
    monkeypatch.setenv("HTTPS_PROXY", "http://203.0.113.9:3128")
    monkeypatch.setenv("HTTP_PROXY", "http://203.0.113.9:3128")
    from core.search import multi_engine_search as mes
    from core.crawlers import enhanced_crawler as ec
    from core.scrapers import universal_scraper as us
    for cls in (mes.MultiEngineSearch, ec.EnhancedCrawler, us.UniversalScraper):
        try:
            inst = cls()
        except TypeError:
            continue  # constructor needs args; the session check below still covers the file
        sess = getattr(inst, "session", None)
        if not isinstance(sess, requests.Session):
            continue
        assert sess.trust_env is False, cls.__name__
        merged = sess.merge_environment_settings(
            "http://example.onion/", {}, None, None, None)["proxies"]
        assert merged.get("https", "").startswith("socks5h://127.0.0.1:9050"), cls.__name__


def test_policy_allows_http_and_https_onion_urls():
    assert tf.url_policy_problem(ONION) is None
    assert tf.url_policy_problem("HTTPS://ABC.ONION:8080/a?b=c@d#e") is None


@pytest.mark.parametrize("url", ["ftp://abc.onion/", "file:///etc/passwd",
                                 "ws://abc.onion/", "abc.onion/x", "", None])
def test_policy_rejects_other_schemes(url):
    assert "http and https" in tf.url_policy_problem(url)


def test_policy_rejects_userinfo_in_host():
    assert "userinfo" in tf.url_policy_problem("http://user:pw@abc.onion/")
    assert "userinfo" in tf.url_policy_problem("http://abc.onion@example.com/")


def test_policy_rejects_backslash_in_host():
    assert "backslash" in tf.url_policy_problem("http://example.com\\.abc.onion/")


@pytest.mark.parametrize("url", ["http://abc .onion/", "http://abc.onion\t/",
                                 "http://exa\nmple.onion/", "http://abc\x00.onion/"])
def test_policy_rejects_whitespace_in_host(url):
    assert "whitespace" in tf.url_policy_problem(url)


@pytest.mark.parametrize("url", ["https://example.com/", "http://onion.example.com/",
                                 "http://abc.onion.io/", "http://example.com/abc.onion",
                                 "http:///abc.onion"])
def test_policy_requires_onion_host(url):
    assert tf.url_policy_problem(url) is not None
