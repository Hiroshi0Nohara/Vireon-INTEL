"""Tests for entity extraction + knowledge graph (Blueprint §38/39/40/93)."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_extract_entities_types():
    from core.research.entities import extract_entities
    text = ("Contact @darkvendor or boss@example.com. "
            "BTC 1BvBMSEYstWetqTFn5Au4m4GFg7xJaNVN2. "
            "Monero 4AFFq5kSiGBoZ4NMDwYtN18obc8AemS33DBLWs3H7otXft3XjrpDtQGv7SqSsaBYBb98uNbr2VBBEt7f2wzn3CRhdGgVhY.")
    ents = extract_entities(text)
    types = {e["type"] for e in ents}
    assert "Alias" in types
    assert "Email" in types
    assert "BitcoinAddress" in types
    assert "MoneroAddress" in types


def test_normalize_entity_deterministic():
    from core.research.entities import normalize_entity
    e1 = {"type": "Email", "value": "boss@example.com", "normalized": "boss@example.com"}
    e2 = {"type": "Email", "value": "BOSS@example.com", "normalized": "boss@example.com"}
    assert normalize_entity(e1) == normalize_entity(e2)


def test_knowledge_graph_store_and_summary():
    from core.research.entities import KnowledgeGraph
    with tempfile.TemporaryDirectory() as td:
        g = KnowledgeGraph(os.path.join(td, "kg.db"))
        ids = g.extract_and_store("Contact @vendor and boss@example.com",
                                  "http://mixer.onion")
        assert len(ids) >= 2
        assert g.graph_summary()["entities"] >= 2
        assert g.graph_summary()["edges"] == 0


def test_graph_edges():
    from core.research.entities import KnowledgeGraph
    with tempfile.TemporaryDirectory() as td:
        g = KnowledgeGraph(os.path.join(td, "kg.db"))
        eid = g.add_edge("onionA", "http://x.onion", "hosted_on")
        assert eid
        assert len(g.neighbors("onionA")) == 1
        assert g.graph_summary()["edges"] == 1


def test_research_includes_entities_and_graph():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://mixer.onion", "title": "Mixer",
         "body": "bitcoin mixer accepts monero no logs", "category": "mixer"}]})
    j = c.post("/api/research", json={"query": "anonymous bitcoin mixer"}).get_json()
    assert "entity_ids" in j
    assert "graph" in j


def test_link_source_writes_evidence_backed_edges():
    """A source URL must be linked to every entity observed on it, and to its
    onion site node, with an evidence pointer on every edge (Blueprint §40)."""
    from core.research.entities import KnowledgeGraph
    with tempfile.TemporaryDirectory() as td:
        g = KnowledgeGraph(os.path.join(td, "kg.db"))
        url = "http://mixer2xk4n4q2v6b5kvfq6f6.onion/vendor"
        eids = g.extract_and_store(
            "deal with @kingpin at kingpin@example.com btc 1BvBMSEYstWetqTFn5Au4m4GFg7xJaNVN2",
            url, "evid-1")
        # sanity: several entities extracted
        assert len(eids) >= 3
        edge_ids = g.link_source(url, eids, "evid-1")
        assert len(edge_ids) >= 3  # appears_in per entity + hosted_on
        # every edge carries the evidence pointer
        for e in g.all_edges():
            assert e["evidence_id"] == "evid-1"
            assert e["confidence"] == "OBSERVED"
        # onion site node was upserted and hosts the url
        assert g.graph_summary()["onion_sites"] >= 1
        site = g.get_entity(g.by_type("OnionSite", 1)[0]["entity_id"])
        assert site["value"] == "mixer2xk4n4q2v6b5kvfq6f6.onion"
        assert any(e["rel"] == "hosted_on" for e in g.all_edges())


def test_graph_api_endpoints():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()

    summary = c.get("/api/graph").get_json()
    assert "nodes" in summary and "edges" in summary and "summary" in summary
    assert set(summary["summary"]) >= {"entities", "edges", "onion_sites"}

    # type filter must work
    t = c.get("/api/graph?type=OnionSite").get_json()
    assert "nodes" in t and t["type"] == "OnionSite"

    # unknown entity id -> 404
    assert c.get("/api/graph?entity_id=doesnotexist").status_code == 404
