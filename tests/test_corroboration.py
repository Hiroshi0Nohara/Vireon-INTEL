"""Tests for corroboration + source-lineage (Blueprint §32/60/135)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.research.corroboration import SourceLineage  # noqa: E402


def test_independent_sources_collapse_copies():
    sl = SourceLineage()
    A = "the mixer accepts monero and has no logs and is fast service for users"
    B = "the mixer accepts monero and has no logs and is fast service for users"  # copy
    D = "according to my independent testing this mixer accepts monero as payment"
    indep = sl.independent_sources([
        {"url": "http://a.onion", "content": A},
        {"url": "http://b.onion", "content": B},
        {"url": "http://d.onion", "content": D},
    ])
    # A and D are independent; B (copy of A) is collapsed
    urls = {s["url"] for s in indep}
    assert "http://b.onion" not in urls
    assert len(indep) == 2


def test_corroboration_two_independent():
    sl = SourceLineage()
    A = "the mixer accepts monero and has no logs and is fast service for users"
    B = "the mixer accepts monero and has no logs and is fast service for users"
    D = "according to my independent testing this mixer accepts monero as payment"
    D2 = "from a different vendor report this service takes monero payments"
    r = sl.corroboration("the mixer accepts monero", [
        {"url": "http://a.onion", "content": A},
        {"url": "http://b.onion", "content": B},
        {"url": "http://d.onion", "content": D},
        {"url": "http://e.onion", "content": D2},
    ])
    # independent representatives: A (copy-cluster rep) + D + D2 = 3
    assert r["independent_sources"] == 3
    assert r["copies_collapsed"] >= 1
    assert r["supporting_independent"] >= 2
    assert r["corroborated"] is True


def test_dependency_graph():
    sl = SourceLineage()
    A = "the mixer accepts monero and has no logs and is fast service"
    B = "the mixer accepts monero and has no logs and is fast service"
    edges = sl.dependency_graph([
        {"url": "http://a.onion", "content": A},
        {"url": "http://b.onion", "content": B},
    ])
    assert any(e["rel"] == "copies_of" for e in edges)
    assert any("http://a.onion" == e["from"] or "http://a.onion" == e["to"] for e in edges)


def test_research_includes_corroboration():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://mixer1.onion", "title": "M1",
         "body": "the mixer accepts monero and has no logs it is fast service", "category": "mixer"},
        {"url": "http://mixer2.onion", "title": "M2",
         "body": "the mixer accepts monero and has no logs it is fast service", "category": "mixer"},
    ]})
    j = c.post("/api/research", json={"query": "the mixer accepts monero"}).get_json()
    assert "corroboration" in j
    assert "source_lineage" in j
    assert "independent_sources" in j["corroboration"]
