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
