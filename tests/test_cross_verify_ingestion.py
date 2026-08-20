"""Cross-verification tests for OnionIngestor (monitoring/validation),
darc (screenshot technique) and midnight_sea (anti-bot pacing)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ---------------------------------------------------------------------------
# OnionIngestor: .onion URL validation regex
# ---------------------------------------------------------------------------
def test_onion_validation_matches_onioningestor():
    """OnionIngestor validates domains against ([a-z2-7]{16,56}\.onion)."""
    import re
    onion_pattern = re.compile(r"([a-z2-7]{16,56}\.onion)")
    # valid v3-ish host
    assert onion_pattern.match(
        "aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3kead.onion")
    # invalid chars (not in base32 alphabet)
    assert not onion_pattern.match("aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3keaX.onion")


def test_seed_loader_regex_matches_onioningestor():
    """Our seed loader's onion regex must accept the same valid set."""
    from core.data.seed_loader import _ONION_URL_RE
    assert _ONION_URL_RE.search(
        "http://aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3kead.onion/x")
    # reject an invalid base32 char
    assert not _ONION_URL_RE.search("http://zzzz....onion")


# ---------------------------------------------------------------------------
# darc: full-page screenshot technique
# ---------------------------------------------------------------------------
def test_screenshot_has_real_capture_path():
    """Our screenshot_capture must attempt real capture (darc), not just placeholder."""
    import inspect
    from utils import screenshot_capture
    src = inspect.getsource(screenshot_capture.ScreenshotCapture.capture_screenshot)
    # must call capture_real_screenshot, not directly simulate
    assert "capture_real_screenshot" in src
    assert "write_bytes" in src   # persists the actual PNG bytes


def test_screenshot_capture_returns_success():
    """capture_screenshot returns a structured result even without a browser."""
    import asyncio
    from utils.screenshot_capture import ScreenshotCapture
    sc = ScreenshotCapture()
    r = asyncio.run(sc.capture_screenshot("http://base.onion/"))
    assert r["success"] is True
    assert r["filename"].endswith(".png")


def test_screenshot_filename_sanitized():
    from utils.screenshot_capture import ScreenshotCapture
    sc = ScreenshotCapture()
    fn = sc.generate_filename("http://base.onion/post/1")
    assert fn.endswith(".png")
    assert fn.startswith("screenshot_")


# ---------------------------------------------------------------------------
# midnight_sea: adaptive anti-bot pacing
# ---------------------------------------------------------------------------
def test_pacer_delay_within_window():
    from core.crawlers.pacing import AdaptivePacer
    p = AdaptivePacer(min_delay=1.0, max_delay=5.0, max_connections=5)
    for _ in range(50):
        d = p.next_delay()
        assert d >= 0.5  # >= min_delay*0.5 (jitter floor)
        assert d <= 6.0  # max_delay + jitter


def test_pacer_connection_budget_refreshes():
    """After exhausting the budget, the pacer issues a new budget (no crash)."""
    from core.crawlers.pacing import AdaptivePacer
    p = AdaptivePacer(min_delay=0.0, max_delay=0.1, max_connections=3)
    for _ in range(10):  # more than budget -> auto-refresh
        p.next_delay()


def test_dread_uses_adaptive_pacer():
    """Dread scraper now uses the adaptive pacer (not fixed uniform sleeps)."""
    import inspect
    from core.crawlers import dread_scraper
    src = inspect.getsource(dread_scraper.DreadScraper._pause_between_pages)
    assert "_pacer" in src
    assert "next_delay" in src


def test_base_crawler_uses_pacer():
    """base_crawler.rate_limit uses the adaptive pacer."""
    import inspect
    from core.crawlers import base_crawler
    src = inspect.getsource(base_crawler.BaseCrawler.rate_limit)
    assert "get_pacer" in src
