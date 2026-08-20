"""Tests for source reliability + evidence strength (Blueprint §59/125/126)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.research.reliability import ReliabilityModel  # noqa: E402


def test_specific_source_scores_higher():
    m = ReliabilityModel()
    specific = m.score_source({"source": "marketplace", "url": "http://a.onion",
                               "content": "Vendor accepts Monero. Fee is 1 percent. 3btcXXX"})
    vague = m.score_source({"source": "forum", "url": "http://b.onion",
                            "content": "people say it is fine"})
    assert specific["composite"] > vague["composite"]


def test_evidence_strength_labels():
    m = ReliabilityModel()
    srcs = [{"source": "marketplace", "url": "http://a.onion",
             "content": "accepts monero 1 percent"}]
    assert m.evidence_strength(srcs, independent_count=1) in ("Observed", "Reported")
    assert m.evidence_strength(srcs, independent_count=2) == "Corroborated"
    assert m.evidence_strength(srcs, contradictions=[{"topic": "x"}]) == "Contradicted"
    assert m.evidence_strength([]) == "Unavailable"


def test_score_sources_attaches_reliability():
    m = ReliabilityModel()
    scored = m.score_sources([{"source": "marketplace", "url": "http://a.onion",
                               "content": "monero 1 percent"}])
    assert "reliability" in scored[0]
    assert "composite" in scored[0]["reliability"]
