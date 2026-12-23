"""Tests for the Dread scraper, corrected against the verified dread-scraper repo."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.crawlers.dread_scraper import (  # noqa: E402
    DreadScraper, DREAD_MAIN, DREAD_SEARCH, DREAD_SEARCH_PAGINATION, DREAD_PAGINATION,
)


def test_url_patterns_match_working_repo():
    """The URL builders must equal the verified patterns from aledcuevas/dread-scraper."""
    assert DREAD_MAIN == "http://dreadytofatroptsdj6io7l3xptbet6onoyno2yv7jicoxknyazubrad.onion"
    assert DREAD_PAGINATION.format(page=1) == DREAD_MAIN + "/?p=1"
    assert DREAD_SEARCH.format(q="scam") == DREAD_MAIN + "/search/?q=scam&sort=best&fuzziness=auto"
    assert DREAD_SEARCH_PAGINATION.format(page=3, q="scam") == (
        DREAD_MAIN + "/search/?p=3&sort=best&q=scam&fuzziness=auto")
    urls = DreadScraper.build_urls("scam", 2)
    assert "?p=2&sort=best&q=scam&fuzziness=auto" in urls["list"]


def test_extract_post_links_uses_title_class():
    """Dread post links live in elements of class 'title' (verified selector)."""
    html = """
    <html><body>
      <div class="post">
        <a class="title" href="http://dread/post/1">Post one</a>
      </div>
      <div class="post">
        <a class="title" href="/post/2">Post two (relative)</a>
      </div>
      <div class="other"><a href="http://dread/about">About</a></div>
    </body></html>
    """
    links = DreadScraper().extract_post_links(html, DREAD_MAIN)
    assert "http://dread/post/1" in links
    assert DREAD_MAIN + "/post/2" in links      # relative resolved against base
    assert "http://dread/about" not in links     # not a .title element


def test_checkpoint_save_resume(tmp_path):
    s = DreadScraper(checkpoint_dir=str(tmp_path))
    s.save_checkpoint("search=scam", 5, ["http://dread/post/1", "http://dread/post/2"])
    ckpt = s.load_checkpoint("search=scam")
    assert ckpt["page"] == 5
    assert len(ckpt["urls"]) == 2


def test_checkpoint_defaults(tmp_path):
    s = DreadScraper(checkpoint_dir=str(tmp_path))
    ckpt = s.load_checkpoint("search=nonexistent")
    assert ckpt["page"] == 1 and ckpt["urls"] == []


def test_engine_registered():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    engines = c.get("/api/research/engines").get_json()["engines"]
    names = [e["name"] for e in engines]
    assert any("dread" in n for n in names)
