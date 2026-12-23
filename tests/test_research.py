"""Tests for the deep-research engine (Perplexity-style synthesis)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _make_client():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def _seed_content(c):
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://mixer1.onion", "title": "BitMixer",
         "body": "Bitcoin mixer that accepts monero. No logs kept. Min 0.01 BTC. Tumble algorithm.",
         "category": "mixer"},
        {"url": "http://market1.onion", "title": "DarkMarket v2",
         "body": "Marketplace with escrow. Vendors sell credentials and dumps. 2FA required.",
         "category": "marketplace"},
    ]})


def test_rerank_orders_by_relevance():
    from core.research.rerank import rank
    docs = [
        {"url": "http://a.onion", "title": "bitcoin mixer", "content": "a bitcoin mixing service"},
        {"url": "http://b.onion", "title": "drug marketplace", "content": "buy drugs online"},
    ]
    r = rank("bitcoin mixer", docs)
    assert r[0]["url"] == "http://a.onion"
    assert r[0]["score"] >= r[1]["score"]


def test_classifier_detects_dark_web():
    from core.research.classifier import QueryClassifier
    c = QueryClassifier().classify("which bitcoin mixer is most anonymous?")
    assert c["dark_web_search"] is True
    c2 = QueryClassifier().classify("what is the capital of france?")
    assert c2["dark_web_search"] is False


def test_research_pipeline():
    from core.research.engine import DeepResearch
    c = _make_client()
    _seed_content(c)
    dr = DeepResearch(ai_client=None, db_path="data/vireon_intel.db")
    r = dr.research("bitcoin mixer anonymous", mode="balanced")
    assert r["classification"]["dark_web_search"] is True
    assert r["candidate_count"] > 0
    assert isinstance(r["answer"], str)
    assert r["sources"]


def test_research_endpoint():
    c = _make_client()
    _seed_content(c)
    r = c.post("/api/research", json={"query": "bitcoin mixer anonymous"})
    j = r.get_json()
    assert r.status_code == 200
    assert j["candidate_count"] > 0
    assert isinstance(j["answer"], str)


def test_research_stream_sse():
    c = _make_client()
    _seed_content(c)
    r = c.post("/api/research/stream", json={"query": "bitcoin mixer"})
    assert r.status_code == 200
    assert r.mimetype == "text/event-stream"
    assert b"data:" in r.data


def test_browser_use_engine_registered():
    c = _make_client()
    engines = c.get("/api/research/engines").get_json()["engines"]
    names = [e["name"] for e in engines]
    assert any("browser_use" in n for n in names)
    assert any("crawl4ai" in n for n in names)


def test_local_index_or_recall_fallback():
    """A multi-term query must still surface a *partially* matching document.

    FTS5 implicit-AND over quoted terms silently drops documents that match
    only some of the terms. The OR fallback keeps those documents as candidates
    (index/discovery recall fix) instead of returning nothing.
    """
    import tempfile
    from core.search.local_index import LocalIndex
    with tempfile.TemporaryDirectory() as td:
        ix = LocalIndex(os.path.join(td, "recall.db"))
        ix.index_document("http://kingpin1.onion/vendor", "Vendor listing",
                          "contact kingpin at this address", "vendor")
        ix.index_document("http://mixer1.onion", "Mixer", "tumble bitcoin mixer", "mixer")
        # no single document contains ALL of kingpin+mixer+vendor
        res = ix.search("kingpin mixer vendor")
        urls = [r["url"] for r in res]
        # OR fallback surfaced the partial matches rather than nothing
        assert "http://kingpin1.onion/vendor" in urls
        assert "http://mixer1.onion" in urls


def test_writer_no_key_uses_fallback_without_error():
    """With no API key configured, the writer must emit the deterministic,
    fully-cited fallback without attempting a doomed request (and without the
    misleading 'Event loop is closed' warning)."""
    from core.research.writer import AnswerWriter
    from core.ai_client import AIClient
    w = AnswerWriter(AIClient())  # no key in config
    ans, src = w.write("test question", [
        {"url": "http://a.onion", "title": "A", "content": "content"},
    ])
    assert "## Sources" in ans
    assert "http://a.onion" in ans


def test_ai_session_recreated_across_event_loops():
    """The AI client must not reuse an aiohttp session whose event loop has
    closed between asyncio.run() calls (would raise 'Event loop is closed' on
    every LLM call after the first)."""
    import asyncio
    from core.ai_client import AIClient
    c = AIClient()

    async def first():
        return await c.get_session()

    s1 = asyncio.run(first())

    async def second():
        s2 = await c.get_session()
        return s2, s2.closed

    s2, closed = asyncio.run(second())
    assert s2 is not s1, "session must be rebuilt on a fresh loop"
    assert not closed


def test_research_surfaces_partial_match_doc():
    """Research discovery should return a candidate even when only some query
    terms co-occur in the indexed content (recall, not just precision)."""
    c = _make_client()
    # "kingpin" only appears in the vendor doc's body; "vendor" only in its URL.
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://kingpin2xk4n4q.onion/vendor", "title": "Vendor listing",
         "body": "contact kingpin for product details", "category": "vendor"}]})
    j = c.post("/api/research", json={
        "query": "kingpin mixer vendor", "mode": "balanced", "include_live": False
    }).get_json()
    assert j["candidate_count"] > 0
