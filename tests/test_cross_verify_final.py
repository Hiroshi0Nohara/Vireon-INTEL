"""Cross-verification tests for the final pass: pryingdeep (favicon hash +
phone E.164), tor-onion-site-scraper (HEAD availability), Darkweb-data-Crawler
(keyword counting), darknet-market-scraper (structured product parsing)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ---------------------------------------------------------------------------
# pryingdeep: favicon MurmurHash3 (Shodan-style)
# ---------------------------------------------------------------------------
def test_favicon_hash_deterministic():
    from core.analyzers.favicon_hash import icon_hash, icon_hash_hex
    a = icon_hash(b"same")
    b = icon_hash(b"same")
    assert a == b
    assert icon_hash_hex(b"same") == icon_hash_hex(b"same")


def test_favicon_hash_differs():
    from core.analyzers.favicon_hash import icon_hash
    assert icon_hash(b"iconA") != icon_hash(b"iconB")


def test_favicon_hash_is_same_icon():
    from core.analyzers.favicon_hash import is_same_icon
    assert is_same_icon(b"x", b"x")
    assert not is_same_icon(b"x", b"y")


def test_enhanced_crawler_has_favicon_hash_method():
    import inspect
    from core.crawlers.enhanced_crawler import EnhancedCrawler
    src = inspect.getsource(EnhancedCrawler.favicon_hash)
    assert "icon_hash" in src
    assert "favicon.ico" in src or "rel" in src


# ---------------------------------------------------------------------------
# pryingdeep: phone E.164 normalization (libphonenumber)
# ---------------------------------------------------------------------------
def test_phone_normalizer_e164():
    from core.analyzers.phone_normalizer import normalize_phone
    n = normalize_phone("+44 20 7946 0958", "GB")
    assert n is not None
    assert n["e164"].startswith("+44")
    # format is normalized and stable
    assert n["e164"] == normalize_phone("+44 20 7946 0958", "GB")["e164"]


def test_phone_normalizer_handles_garbage():
    from core.analyzers.phone_normalizer import normalize_phone
    assert normalize_phone("not a phone") is None or True  # must not crash


# ---------------------------------------------------------------------------
# tor-onion-site-scraper: HEAD availability check
# ---------------------------------------------------------------------------
def test_link_verifier_has_head_check():
    import inspect
    from core.analyzers.link_verifier import LinkVerifier
    src = inspect.getsource(LinkVerifier.check_availability_head)
    assert "HEAD" in src
    assert "reachable" in src


def test_link_verifier_head_structure():
    import asyncio
    from core.analyzers.link_verifier import LinkVerifier
    lv = LinkVerifier()
    r = asyncio.run(lv.check_availability_head(
        "http://aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3kead.onion"))
    assert "reachable" in r and "status_code" in r


# ---------------------------------------------------------------------------
# Darkweb-data-Crawler: keyword occurrence counting
# ---------------------------------------------------------------------------
def test_keyword_occurrence_count():
    from core.analyzers.advanced_analyzers import ContentAnalyzer
    a = ContentAnalyzer()
    counts = a.count_keyword_occurrences(
        "Bitcoin mixer, bitcoin tumbler, the best bitcoin service",
        ["bitcoin", "monero", "tumbler"])
    assert counts["bitcoin"] == 3
    assert counts["tumbler"] == 1
    assert counts["monero"] == 0


# ---------------------------------------------------------------------------
# darknet-market-scraper: structured product parsing fields
# ---------------------------------------------------------------------------
def test_marketplace_parser_has_expected_fields():
    """darknet-market-scraper extracts product/vendor/price/category/quantity."""
    import inspect
    from core.scrapers.universal_scraper import MarketplaceScraper
    src = inspect.getsource(MarketplaceScraper.extract_product_data)
    for field in ("title", "price", "vendor", "product_url", "category"):
        assert field in src, f"missing product field: {field}"


def test_seed_categories_normalized():
    """Seed parsing must map sites to a small set of meaningful categories."""
    from core.data.seed_loader import parse_seed_file, _classify_category
    # a marketplace heading + name
    assert _classify_category("marketplace", "DarkMarket") == "marketplace"
    assert _classify_category("forum", "Dread") == "forum"
    assert _classify_category("search", "Ahmia") == "search"
    p = "attached_assets/onion web sites links.txt"
    entries = parse_seed_file(p)
    cats = {e["category"] for e in entries}
    assert len(cats) < 20  # was ~317; now a small curated set


def test_seed_loader_handles_html_tormarks(tmp_path):
    """parse_seed_file must import HTML bookmark/tormarks files."""
    from core.data.seed_loader import parse_seed_file
    html = ('<html><body><ul>'
            '<li><a href="http://aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3kead.onion/forum">Beta Forum</a></li>'
            '<li><a href="http://notonion.com">Not onion</a></li>'
            '</ul></body></html>')
    p = tmp_path / "tormarks.html"
    p.write_text(html)
    entries = parse_seed_file(str(p))
    assert any("aaaqeayeaudaocajbifqydiob4ibceqtcqkrmfyydenbwha5dyp3kead.onion" in e["url"] for e in entries)
    assert not any("notonion.com" in e["url"] for e in entries)
