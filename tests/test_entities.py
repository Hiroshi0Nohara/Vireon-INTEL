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
