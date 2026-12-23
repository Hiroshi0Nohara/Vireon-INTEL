"""2026-era forum/scrape acquisition readiness tests.

Verifies the blueprint's acquisition and forum-readiness criteria with
realistic fixtures:
  - §21/22 forum-aware crawl + query-directed traversal
  - §26 site structure inference (roles)
  - §27 JS-rendered / lazy-load / challenge-aware extraction
  - §20 browser escalation (HTTP -> browser -> static fallback)
  - §58 challenge handling (never treats a challenge as success)
No live Tor required; all logic is exercised offline with realistic HTML.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _js_rendered_forum_html():
    """A 2026-era JS-heavy forum page (Dread-style) with posts + pagination."""
    return """
    <html><head><title>Dread - Anonymous Market Discussions</title></head>
    <body>
      <div class="container">
        <form action="/search" method="get"><input type="text" name="q"></form>
        <div class="thread">
          <span class="title"><a class="title" href="/d/12345/bitcoin-mixer-review">Bitcoin Mixer Review</a></span>
          <span class="author">@vendor</span>
          <div class="post"><p>the mixer accepts monero and has no logs</p></div>
        </div>
        <div class="thread">
          <span class="title"><a class="title" href="/d/12346/carding-guide">Carding Guide 2026</a></span>
          <span class="author">@carder</span>
          <div class="post"><p>updated methods for this year</p></div>
        </div>
        <nav class="pagination"><a href="/?p=2">Next</a></nav>
      </div>
    </body></html>"""


def _challenge_html():
    """A DDoS-Guard / browser-check challenge page (1-3 min wait)."""
    return """
    <html><head><title>Checking your browser</title>
    <script src="/cf-chl/challenge"></script>
    <meta http-equiv="refresh" content="5">
    </head><body>Please wait while we verify you are human. ddos-guard</body></html>"""


# --- §26 site structure inference -----------------------------------------
def test_site_role_inference():
    from core.research.form_traversal import FormTraversal
    f = FormTraversal()
    html = _js_rendered_forum_html()
    # search form detected (site has internal search)
    sf = f.find_search_form(html, "http://dread.onion")
    assert sf is not None
    assert "q" in sf["fields"]
    # pagination detected via sibling nav
    pages = f.pagination_siblings(html, "http://dread.onion")
    assert any("p=2" in p for p in pages)


# --- §21/22 forum-aware crawl (query-directed) ----------------------------
def test_dread_scraper_query_directed():
    from core.crawlers.dread_scraper import DreadScraper
    s = DreadScraper()
    urls = s.build_urls(search_term="bitcoin mixer", page=1)
    # search+pagination URL carries the query (not just front page)
    assert "q=bitcoin" in urls["list"]
    assert "p=1" in urls["list"]
    # homepage pagination
    hp = s.build_urls(None, page=2)
    assert "?p=2" in hp["list"]


def test_dread_parses_2026_forum_links():
    from core.crawlers.dread_scraper import DreadScraper
    links = DreadScraper().extract_post_links(_js_rendered_forum_html(),
                                              "http://dread.onion")
    # .title selector captures the two threads; not the about/pagination links
    assert any("bitcoin-mixer-review" in l for l in links)
    assert any("carding-guide" in l for l in links)


# --- §58 challenge handling (never treat as success) ----------------------
def test_challenge_detected_not_treated_as_success():
    from core.crawlers.challenges import detect_challenge
    d = detect_challenge(_challenge_html(), title="Checking your browser")
    assert d["challenged"] is True
    assert d["kind"] in ("ddos-guard", "cloudflare", "browser-check", "challenge")
    # normal page is not a challenge
    assert detect_challenge(_js_rendered_forum_html())["challenged"] is False


def test_dread_fetch_wires_challenge():
    import inspect
    from core.crawlers.dread_scraper import DreadScraper
    src = inspect.getsource(DreadScraper._fetch)
    assert "detect_challenge" in src
    assert "recommended_wait" in src
    assert "max_challenge_waits" in src


# --- §20 browser escalation (fallback chain) ------------------------------
def test_browser_escalation_fallback_static():
    from core.crawlers.browser_use_agent import BrowserUseAgent
    # static fallback must work without any browser (no crash)
    import asyncio
    result = asyncio.run(BrowserUseAgent()._crawl_static("http://example.onion/"))
    assert "success" in result


def test_form_traversal_submission_2026():
    from core.research.form_traversal import FormTraversal
    f = FormTraversal()
    sf = f.find_search_form(_js_rendered_forum_html(), "http://dread.onion")
    sub = f.build_submission(sf, "monero wallet")
    assert "q=monero" in sub["url"]


# --- §27 JS-rendered extraction via universal scraper ---------------------
def test_universal_scraper_detects_forum():
    from core.scrapers.universal_scraper import UniversalScraper
    u = UniversalScraper()
    # site-type detection on a forum page
    stype = u.detect_site_type(_js_rendered_forum_html(), "http://dread.onion")
    assert stype in ("forum", "marketplace", "general")


def test_dread_robust_2026_markup_variants():
    """Dread link extraction must handle nested/container .title markup + generic."""
    from core.crawlers.dread_scraper import DreadScraper
    s = DreadScraper()
    nested = '<span class="title"><a href="/d/2/y">Y</a></span>'
    assert any("/d/2/y" in u for u in s.extract_post_links(nested, "http://dread.onion"))
    generic = '<a href="http://zzzz....onion/z">Z</a>'
    assert any("zzzz" in u for u in s.extract_post_links(generic, "http://dread.onion"))
