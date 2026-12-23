"""Tests for deep-research history persistence + searchability."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _make_client():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_research_persists_history():
    c = _make_client()
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://m.onion", "title": "Mixer", "body": "bitcoin mixer no logs",
         "category": "mixer"}]})
    r = c.post("/api/research", json={"query": "bitcoin mixer anonymous", "persist": True})
    j = r.get_json()
    assert r.status_code == 200
    hist = c.get("/api/research/history").get_json()["history"]
    assert any(h["query"] == "bitcoin mixer anonymous" for h in hist)


def test_research_history_detail():
    c = _make_client()
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://m.onion", "title": "Mixer", "body": "bitcoin mixer",
         "category": "mixer"}]})
    c.post("/api/research", json={"query": "bitcoin mixer", "persist": True})
    hist = c.get("/api/research/history").get_json()["history"]
    if hist:
        d = c.get(f"/api/research/history/{hist[0]['id']}").get_json()
        assert "sources" in d and "answer" in d


def test_research_becomes_searchable():
    from core.research.engine import DeepResearch
    from core.search.local_index import LocalIndex
    c = _make_client()
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://m.onion", "title": "Mixer", "body": "bitcoin mixer anonymous service",
         "category": "mixer"}]})
    dr = DeepResearch(ai_client=None, db_path="data/vireon_intel.db")
    r = dr.research("bitcoin mixer", persist=True)
    assert r["candidate_count"] > 0
    # The synthesized answer should now be findable via the FTS index.
    hits = LocalIndex("data/vireon_intel.db").search("bitcoin")
    assert any("research://" in h["url"] for h in hits)


def test_research_delete():
    c = _make_client()
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://m.onion", "title": "Mixer", "body": "bitcoin mixer",
         "category": "mixer"}]})
    c.post("/api/research", json={"query": "bitcoin mixer delete me", "persist": True})
    hist = c.get("/api/research/history").get_json()["history"]
    target = [h for h in hist if h["query"] == "bitcoin mixer delete me"]
    if target:
        rid = target[0]["id"]
        d = c.delete(f"/api/research/history/{rid}")
        assert d.status_code == 200
