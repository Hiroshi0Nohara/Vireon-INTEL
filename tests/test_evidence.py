"""Tests for the Evidence & Claim model + citation validation (Blueprint §43/44/124/106)."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_evidence_store_roundtrip():
    from core.research.evidence import EvidenceStore
    with tempfile.TemporaryDirectory() as td:
        es = EvidenceStore(os.path.join(td, "ev.db"))
        eid = es.add_evidence("http://full.onion/1", "bitcoin mixer accepts monero", confidence=0.9)
        got = es.get_evidence(eid)
        assert got["url"] == "http://full.onion/1"
        assert got["confidence"] == 0.9


def test_citation_validation_supported():
    from core.research.evidence import EvidenceStore
    with tempfile.TemporaryDirectory() as td:
        es = EvidenceStore(os.path.join(td, "ev.db"))
        eid = es.add_evidence("http://full.onion/1", "mixer facts")
        r = es.validate_citation("the mixer accepts monero [1] http://full.onion/1",
                                 ["http://full.onion/1"], [eid])
        assert r["supported"] is True
        assert r["evidence_backed"] is True


def test_citation_validation_unsupported():
    from core.research.evidence import EvidenceStore
    with tempfile.TemporaryDirectory() as td:
        es = EvidenceStore(os.path.join(td, "ev.db"))
        r = es.validate_citation("claim [1] http://fake.onion/x",
                                 ["http://full.onion/1"], [])
        assert r["supported"] is False


def test_claim_linked_to_evidence():
    from core.research.evidence import EvidenceStore
    import json
    with tempfile.TemporaryDirectory() as td:
        es = EvidenceStore(os.path.join(td, "ev.db"))
        eid = es.add_evidence("http://full.onion/1", "facts")
        cid = es.add_claim("mixer accepts monero", [eid])
        with es.db_path and open(os.devnull, "w"):
            import sqlite3
            db = sqlite3.connect(es.db_path)
            row = db.execute("SELECT evidence_ids FROM claims WHERE claim_id=?", (cid,)).fetchone()
            assert eid in json.loads(row[0])


def test_research_records_evidence():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://mixer.onion", "title": "Mixer",
         "body": "bitcoin mixer no logs anonymous monero", "category": "mixer"}]})
    j = c.post("/api/research", json={"query": "anonymous bitcoin mixer"}).get_json()
    assert "evidence_ids" in j
    assert "citation_validation" in j
