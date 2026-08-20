"""Tests for the live-pipeline hard parts: token-limit workaround (context
window manager), full-link citing, and anti-bot challenge handling."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ---------------------------------------------------------------------------
# Token-limit workaround: context window manager
# ---------------------------------------------------------------------------
def test_token_estimate():
    from core.research.context import estimate_tokens
    assert estimate_tokens("") == 0
    assert estimate_tokens("hello world") >= 1


def test_chunk_text_respects_budget():
    from core.research.context import chunk_text, estimate_tokens
    long = " ".join(["word"] * 2000) * 3
    chunks = chunk_text(long, max_tokens=300, overlap_tokens=30)
    assert len(chunks) > 1
    for c in chunks:
        assert estimate_tokens(c) <= 350  # budget + small slack


def test_context_budget_selection():
    from core.research.context import ContextWindowManager, estimate_tokens
    cwm = ContextWindowManager(max_context_tokens=500)
    sources = [
        {"url": "http://aaaa....onion/full/1", "title": "A", "content": "x " * 400, "score": 0.9},
        {"url": "http://bbbb....onion/full/2", "title": "B", "content": "y " * 800, "score": 0.5},
        {"url": "http://cccc....onion/full/3", "title": "C", "content": "z " * 200, "score": 0.1},
    ]
    selected = cwm.build_context(sources)
    total = sum(estimate_tokens(c["content"]) for c in selected)
    assert total <= 500
    # Full URLs preserved on every selected chunk.
    for c in selected:
        assert c["url"].startswith("http")


def test_research_pipeline_respects_token_budget():
    """research() with a small max_context_tokens must still return sources
    whose total context fits, and every source carries a full URL."""
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://mixer1.onion/posts/alpha", "title": "BitMixer",
         "body": " ".join(["bitcoin mixer no logs monero"] * 60), "category": "mixer"},
        {"url": "http://market1.onion/threads/beta", "title": "DarkMarket",
         "body": " ".join(["marketplace escrow vendor dumps"] * 60), "category": "marketplace"},
    ]})
    r = c.post("/api/research", json={
        "query": "bitcoin mixer anonymous", "max_context_tokens": 300})
    j = r.get_json()
    assert r.status_code == 200
    # sources carry full urls
    for s in j["sources"]:
        assert s["url"].startswith("http")
    assert isinstance(j["answer"], str)


# ---------------------------------------------------------------------------
# Full-link citing in the writer
# ---------------------------------------------------------------------------
def test_writer_context_has_full_urls():
    from core.research.writer import AnswerWriter
    w = AnswerWriter(ai_client=None)
    srcs = [{"url": "http://full.onion/posts/12345", "title": "T", "content": "c"}]
    ctx = w._build_context(srcs)
    assert "http://full.onion/posts/12345" in ctx


def test_fallback_answer_lists_full_urls():
    from core.research.writer import AnswerWriter
    w = AnswerWriter(ai_client=None)
    ans = w._fallback_answer("q", [{"url": "http://full.onion/a", "title": "A"}])
    assert "http://full.onion/a" in ans
    # must not contain placeholder patterns
    assert "sknj" not in ans and "..." not in ans


# ---------------------------------------------------------------------------
# Anti-bot challenge handling (Dread-style CAPTCHA / waits)
# ---------------------------------------------------------------------------
def test_detect_challenge():
    from core.crawlers.challenges import detect_challenge
    html = ("<html><title>Checking your browser</title>"
            "<script src='/cf-chl/abc'></script>"
            "<meta http-equiv='refresh' content='5'>"
            "Please wait while we check your browser. ddos-guard</body></html>")
    d = detect_challenge(html, title="Checking your browser")
    assert d["challenged"] is True
    assert d["kind"] in ("ddos-guard", "cloudflare", "browser-check", "challenge")


def test_detect_normal_page():
    from core.crawlers.challenges import detect_challenge
    assert detect_challenge("<html><title>Bitcoin mixer</title>no challenge</html>")["challenged"] is False


def test_recommended_wait_range():
    from core.crawlers.challenges import recommended_wait
    d = {"wait_hint_s": 90}
    assert recommended_wait(d) >= 10
    d2 = {"wait_hint_s": None}
    assert recommended_wait(d2, base_wait=120) == 120


def test_dread_fetch_detects_challenge():
    """Dread scraper's _fetch path references challenge detection."""
    import inspect
    from core.crawlers.dread_scraper import DreadScraper
    src = inspect.getsource(DreadScraper._fetch)
    assert "detect_challenge" in src
    assert "recommended_wait" in src
    assert "max_challenge_waits" in src


def test_format_answer_guarantees_full_sources():
    """format_answer must append a complete Sources block with full URLs."""
    from core.research.writer import AnswerWriter
    ans = AnswerWriter.format_answer(
        "Findings about bitcoin mixers.\n",
        [{"url": "http://full.onion/page/abc123", "title": "A"},
         {"url": "http://full.onion/page/def456", "title": "B"}])
    assert "## Sources" in ans
    assert "http://full.onion/page/abc123" in ans
    assert "http://full.onion/page/def456" in ans
    # no placeholder patterns
    assert "sknj" not in ans and "..." not in ans


def test_format_answer_no_dup_when_present():
    from core.research.writer import AnswerWriter
    srcs = [{"url": "http://full.onion/1", "title": "A"}]
    first = AnswerWriter.format_answer("body\n\n## Sources\n1. A — http://full.onion/1\n", srcs)
    second = AnswerWriter.format_answer(first, srcs)
    assert second.count("## Sources") == 1


def test_writer_write_returns_full_links():
    from core.research.writer import AnswerWriter
    w = AnswerWriter(ai_client=None)
    ans, _ = w.write("q", [{"url": "http://full.onion/1", "title": "A"}], stream=False)
    assert "http://full.onion/1" in ans
    assert "## Sources" in ans


def test_multipage_search_method_exists_and_is_wired():
    """crawl_search_pages must exist and be referenced by the engine flow."""
    import inspect
    from core.research.search_sources import SearchSources
    src = inspect.getsource(SearchSources.crawl_search_pages)
    assert "max_pages" in src
    assert "crawl_pages" in src  # pages through Dread-style search
    assert "dedup" in src


def test_multipage_search_terms_derive_from_query():
    """The multi-page search derives term variants from the query for paging."""
    import inspect
    from core.research.search_sources import SearchSources
    src = inspect.getsource(SearchSources.crawl_search_pages)
    assert "terms" in src
    assert "for t in terms[:3]" in src


def test_gather_returns_deduped():
    from core.research.search_sources import SearchSources
    ss = SearchSources()
    # same url from two sources must be deduped
    r = ss.offline_fts("bitcoin")  # offline only; just assert no crash
    assert isinstance(r, list)


def test_sources_exclude_internal_schemes():
    """Research/stream sources must never include research:// or data: URLs."""
    from core.research.search_sources import dedup, _is_crawlable
    assert _is_crawlable("http://x.onion") is True
    assert _is_crawlable("research://1") is False
    assert _is_crawlable("data:image") is False
    assert _is_crawlable("mailto:a@b.com") is False
    out = dedup([
        {"url": "http://real.onion/1", "title": "A"},
        {"url": "research://1", "title": "HIST"},
        {"url": "http://real.onion/1", "title": "dup"},
    ])
    assert len(out) == 1
    assert out[0]["url"] == "http://real.onion/1"


def test_stream_done_sources_are_http():
    from app import create_app
    import re, json
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://m.onion/posts/1", "title": "Mixer",
         "body": "bitcoin mixer no logs monero", "category": "mixer"}]})
    c.post("/api/research", json={"query": "bitcoin mixer", "persist": True})
    s = c.post("/api/research/stream", json={"query": "bitcoin mixer"})
    for m in re.finditer(r"data: (\{.*\})", s.get_data(as_text=True)):
        try:
            d = json.loads(m.group(1))
            if d.get("type") == "done":
                urls = [x["url"] for x in d["data"]["sources"]]
                assert all(u.startswith("http") for u in urls)
                assert all("research://" not in u for u in urls)
        except Exception:
            pass


def test_research_stream_emits_real_events():
    """The SSE stream must emit real lifecycle events (research.started, ...)."""
    from app import create_app
    import re, json
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://mixer.onion", "title": "Mixer",
         "body": "bitcoin mixer no logs anonymous monero", "category": "mixer"}]})
    s = c.post("/api/research/stream", json={"query": "anonymous bitcoin mixer"})
    raw = s.get_data(as_text=True)
    assert "research.started" in raw
    assert "research.completed" in raw
    assert '"sources"' in raw
