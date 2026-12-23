"""Tests for the Research Planner + Query Expansion (Blueprint §11/12)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_plan_expansions_linked_to_source():
    from core.research.planner import ResearchPlanner
    p = ResearchPlanner()
    plan = p.plan("find anonymous bitcoin mixers")
    exps = plan["expansions"]
    # base expansion present with confidence 1.0
    assert exps[0]["generated_term"] == "find anonymous bitcoin mixers"
    assert exps[0]["confidence"] == 1.0
    # all expansions carry source_query + reason
    for e in exps:
        assert e["source_query"] == "find anonymous bitcoin mixers"
        assert e["reason"]


def test_plan_detects_forum_and_temporal():
    from core.research.planner import ResearchPlanner
    p = ResearchPlanner()
    forum = p.plan("what do people say about X forum")
    assert forum["is_forum"] is True
    temporal = p.plan("recent bitcoin mixer news")
    assert temporal["is_temporal"] is True


def test_plan_subquestions():
    from core.research.planner import ResearchPlanner
    plan = ResearchPlanner().plan("find the best mixer and what people think")
    assert len(plan["subquestions"]) >= 2


def test_research_includes_plan():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/api/local/ingest", json={"documents": [
        {"url": "http://mixer.onion", "title": "Mixer",
         "body": "bitcoin mixer no logs anonymous monero", "category": "mixer"}]})
    j = c.post("/api/research", json={"query": "anonymous bitcoin mixer"}).get_json()
    assert "plan" in j
    assert j["plan"]["objective"] == "anonymous bitcoin mixer"
    assert j["plan"]["expansions"][0]["confidence"] == 1.0
