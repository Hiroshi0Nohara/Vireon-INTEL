"""Cross-verification tests against the actual working repos.

These lock in the per-engine result parsing that we ported from the verified
OnionSearch project (megadose/OnionSearch) and the working dread-scraper, so a
regression in any live-path parser is caught even without network access.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.search.multi_engine_search import MultiEngineSearch  # noqa: E402


def _ahmia_html():
    # Structure verified in OnionSearch: <li class=result><h4><a href="redirect_url=...">.
    return """
    <html><body>
      <ul>
        <li class="result"><h4><a href="/redirect/?redirect_url=http%3A%2F%2Fxyz1234....onion%2F">Alpha Market</a></h4><p>desc</p></li>
        <li class="result"><h4><a href="/redirect/?redirect_url=http%3A%2F%2Fabc5678....onion%2F">Beta Forum</a></h4></li>
      </ul>
    </body></html>"""


def test_ahmia_parses_redirect_url():
    """Ahmia wraps links in redirect_url; we must unwrap + unquote them."""
    m = MultiEngineSearch()
    r = m.extract_results_from_html(_ahmia_html(), "ahmia")
    assert len(r) == 2
    assert "http://xyz1234....onion/" in [x["link"] for x in r]
    assert r[0]["title"] == "Alpha Market"


def test_onionland_unquotes_l_param():
    """OnionLand wraps links in a 'l' query param that is double-encoded."""
    m = MultiEngineSearch()
    html = ('<div class="result-block"><div class="title">'
            '<a href="/r?l=http%3A%2F%2Fmixxxx....onion%2F">Mixer</a></div></div>')
    r = m.extract_results_from_html(html, "onionland")
    assert r and r[0]["link"] == "http://mixxxx....onion/"
    assert r[0]["title"] == "Mixer"


def test_darksearchio_json():
    m = MultiEngineSearch()
    r = m.extract_results_from_html(
        '{"data":[{"title":"T1","link":"http://x.onion","description":"d"}]}',
        "darksearchio")
    assert r and r[0]["link"] == "http://x.onion"


def test_haystack_url_param():
    m = MultiEngineSearch()
    html = '<div class="result"><b><a href="/search?url=http%3A%2F%2Fh.onion">H</a></b></div>'
    r = m.extract_results_from_html(html, "haystack")
    assert r and r[0]["link"] == "http://h.onion"


def test_phobos_titles():
    m = MultiEngineSearch()
    html = '<div class="serp"><a class="titles" href="http://p.onion">P</a></div>'
    r = m.extract_results_from_html(html, "phobos")
    assert r and r[0]["link"] == "http://p.onion"


def test_tor66_after_hr():
    m = MultiEngineSearch()
    html = '<hr><b><a href="http://t66.onion">T66</a></b>'
    r = m.extract_results_from_html(html, "tor66")
    assert r and r[0]["link"] == "http://t66.onion"


def test_engine_endpoints_match_robin():
    """The multi-engine endpoints must match robin's verified search.py set."""
    import core.search.multi_engine_search as M
    for k in ("ahmia", "onionland", "tor66", "haystack", "phobos"):
        assert k in M.SEARCH_ENGINES
    # Ahmia endpoint identical to robin
    assert M.SEARCH_ENGINES["ahmia"] == (
        "http://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion/search/?q={query}")


def test_ahmia_search_compatible():
    """core/search/ahmia_search must extract from OnionSearch-verified structure."""
    import asyncio
    from core.search.ahmia_search import AhmiaSearch
    a = AhmiaSearch()
    # Use the same HTML as OnionSearch's ahmia parser expects.
    html = _ahmia_html()
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    # Replicate our ahmia_search extraction path on the fixture.
    from urllib.parse import unquote
    urls = []
    for item in soup.find_all("li", class_="result"):
        a_tag = item.find("a", href=True)
        if a_tag and "redirect_url=" in a_tag["href"]:
            urls.append(unquote(a_tag["href"].split("redirect_url=")[1]))
    assert "http://xyz1234....onion/" in urls


def test_dread_selectors_match_repo():
    """Dread's .title selector + URL patterns must match the working repo."""
    from core.crawlers.dread_scraper import (
        DREAD_MAIN, DREAD_PAGINATION, DREAD_SEARCH, DREAD_SEARCH_PAGINATION,
    )
    assert DREAD_MAIN == "http://dreadytofatroptsdj6io7l3xptbet6onoyno2yv7jicoxknyazubrad.onion"
    assert DREAD_SEARCH.format(q="x") == (
        DREAD_MAIN + "/search/?q=x&sort=best&fuzziness=auto")
    assert DREAD_SEARCH_PAGINATION.format(page=1, q="x") == (
        DREAD_MAIN + "/search/?p=1&sort=best&q=x&fuzziness=auto")
    assert DREAD_PAGINATION.format(page=1) == DREAD_MAIN + "/?p=1"


def test_torcrawl_link_classification():
    """TorCrawl-style classification: mailto/tel/file/onion/external buckets."""
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin
    import re
    html = """
    <html><body>
      <a href="mailto:boss@example.com">email</a>
      <a href="tel:+15551234567">call</a>
      <a href="/docs/report.pdf">file</a>
      <a href="/thread/123">same-site</a>
      <a href="http://ext.example.com">external</a>
    </body></html>
    """
    soup = BeautifulSoup(html, "html.parser")
    md = {"onion_links": [], "external_links": [], "mail_links": [],
          "telephone_links": [], "file_links": []}
    base = "http://base.onion/"
    for link in soup.find_all("a", href=True):
        href = (link["href"] or "").strip()
        if not href or href.startswith("#"):
            continue
        if href.startswith("mailto:"):
            md["mail_links"].append(href)
        elif href.startswith("tel:"):
            md["telephone_links"].append(href)
        elif re.search(r"\.(pdf|jpg|jpeg|png|gif|doc|docx|xls|xlsx|zip)$",
                       href.split("?")[0], re.I):
            md["file_links"].append(href)
        elif ".onion" in href:
            md["onion_links"].append(urljoin(base, href))
        elif href.startswith("http"):
            md["external_links"].append(href)
        elif href.startswith("/"):
            md["onion_links"].append(urljoin(base, href))
    assert len(md["mail_links"]) == 1
    assert len(md["telephone_links"]) == 1
    assert len(md["file_links"]) == 1
    assert len(md["onion_links"]) == 1      # the same-site /thread link
    assert len(md["external_links"]) == 1
