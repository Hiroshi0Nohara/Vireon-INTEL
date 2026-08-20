"""Cross-verification tests for TorBoT (exposure probe), onioff (bare-onion +
title), and darkdump (keywords/sentiment already covered)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ---------------------------------------------------------------------------
# TorBoT: exposure probing (.git / .svn / .htaccess / robots.txt)
# ---------------------------------------------------------------------------
def test_torbot_has_exposure_probe():
    """TorBoT checks for exposed dev/config endpoints; our crawler must too."""
    import inspect
    from core.crawlers.torbot_crawler import TorBotCrawler
    src = inspect.getsource(TorBotCrawler.probe_exposures)
    assert ".git/config" in src
    assert ".svn" in src
    assert "robots.txt" in src
    assert ".htaccess" in src


def test_torbot_exposure_probe_structure():
    """probe_exposures returns a structured {exposed, content} dict."""
    import asyncio
    from core.crawlers.torbot_crawler import TorBotCrawler
    c = TorBotCrawler()
    # No network in sandbox -> should return empty exposed, not crash.
    r = asyncio.run(c.probe_exposures("http://aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3kead.onion"))
    assert "exposed" in r and "content" in r and "checked_at" in r


# ---------------------------------------------------------------------------
# onioff: bare .onion normalization + title capture in link verification
# ---------------------------------------------------------------------------
def test_onioff_bare_onion_normalized():
    """onioff accepts bare .onion hosts; our seed loader must too."""
    from core.data.seed_loader import _extract_onions_in_line
    bare = list(_extract_onions_in_line(
        "- aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3kead.onion"))
    assert bare == ["http://aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3kead.onion"]


def test_onioff_bare_onion_not_in_http():
    """A bare host already inside an http URL must not be double-normalized."""
    from core.data.seed_loader import _extract_onions_in_line
    out = list(_extract_onions_in_line(
        "visit http://aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3kead.onion now"))
    # the http URL form is matched once; the bare form is suppressed
    assert len(out) == 1
    assert out[0].startswith("http://")


def test_link_verifier_has_title():
    """onioff reports the page title during inspection; our verifier must too."""
    import inspect
    from core.analyzers.link_verifier import LinkVerifier
    src = inspect.getsource(LinkVerifier.verify_detailed)
    assert "title" in src
    assert "<title" in src


# ---------------------------------------------------------------------------
# darkdump: keyword frequency + sentiment are covered by our analyzer
# ---------------------------------------------------------------------------
def test_analyzer_covers_darkdump_features():
    """Our ContentAnalyzer already does keyword frequency + sentiment (darkdump)."""
    import inspect
    from core.analyzers.advanced_analyzers import ContentAnalyzer
    src = inspect.getsource(ContentAnalyzer.analyze_text_content)
    assert "sentiment" in src
    assert "keyword" in src
    assert "polarity" in src


def test_analyzer_sentiment_fallback_works():
    """analyze_text_content returns sentiment + keywords even offline."""
    from core.analyzers.advanced_analyzers import ContentAnalyzer
    a = ContentAnalyzer()
    r = a.analyze_text_content("This is a great anonymous bitcoin mixing service with fast service.")
    assert "sentiment" in r
    assert "keywords" in r


# ---------------------------------------------------------------------------
# darknet_forum: exponential-backoff retry decorator
# ---------------------------------------------------------------------------
def test_retry_decorator_retries_then_succeeds():
    from core.retry import retry_with_exponential_backoff

    calls = {"n": 0}

    @retry_with_exponential_backoff(max_retries=3, base_delay=0.01, jitter=0)
    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ValueError("transient")
        return "ok"

    assert flaky() == "ok"
    assert calls["n"] == 3


def test_retry_decorator_gives_up():
    from core.retry import retry_with_exponential_backoff

    @retry_with_exponential_backoff(max_retries=2, base_delay=0.01, jitter=0)
    def always_fails():
        raise ValueError("permanent")

    import pytest
    with pytest.raises(ValueError):
        always_fails()


def test_retry_async_works():
    import asyncio
    from core.retry import retry_async

    calls = {"n": 0}

    @retry_async(max_retries=3, base_delay=0.01, jitter=0)
    async def flaky():
        calls["n"] += 1
        if calls["n"] < 2:
            raise RuntimeError("transient")
        return "done"

    assert asyncio.run(flaky()) == "done"


# ---------------------------------------------------------------------------
# onion-crawler: Tor SOCKS requests pattern (covered by tor_manager)
# ---------------------------------------------------------------------------
def test_tor_manager_proxy_pattern_matches_onion_crawler():
    """onion-crawler uses socks5h://localhost:9050; our tor_manager must too."""
    import inspect
    from core.tor_manager import TorManager
    src = inspect.getsource(TorManager)
    assert "socks5h" in src or "socks5" in src
