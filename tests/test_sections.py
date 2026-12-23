"""Tests for SECTION 1 (stateful orchestration), 2 (form traversal),
3 (in-flight vector quantization)."""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# --- SECTION 1: Stateful Query Orchestration ------------------------------
def test_orchestrator_decouples_connection():
    from core.research.orchestrator import StatefulQueryOrchestrator

    def factory(q, opts):
        def run():
            time.sleep(0.1)  # simulate work/wait
            return {"answer": "done", "sources": []}
        return run

    orch = StatefulQueryOrchestrator(factory)
    job = orch.submit("query")
    # heartbeat across the job (simulates a long wait without dropping)
    ok = False
    for _ in range(5):
        hb = orch.heartbeat(job.research_id)
        ok = hb["ok"] and hb["state"] in ("RUNNING", "WAITING", "COMPLETED")
        time.sleep(0.05)
    final = orch.get(job.research_id)
    assert final.state in ("COMPLETED", "FAILED")  # never dropped
    assert orch.heartbeat(job.research_id)["ok"] is True


def test_orchestrator_states_are_valid():
    from core.research.orchestrator import ResearchJob
    j = ResearchJob("q")
    j.transition("RUNNING")
    assert j.state == "RUNNING"
    j.enter_wait()
    assert j.state == "WAITING"
    assert j.waits == 1


# --- SECTION 2: Headless AST Form Traversal --------------------------------
def test_form_traversal_parses_public_search_form():
    from core.research.form_traversal import FormTraversal
    html = ('<form action="/search" method="get">'
            '<input type="text" name="q"></form>'
            '<a href="/threads?p=2">next</a><a href="/about">about</a>')
    f = FormTraversal()
    sf = f.find_search_form(html, "http://site.onion")
    assert sf["action"] == "http://site.onion/search"
    assert "q" in sf["fields"]
    sub = f.build_submission(sf, "bitcoin")
    assert "q=bitcoin" in sub["url"]


def test_form_traversal_pagination_siblings():
    from core.research.form_traversal import FormTraversal
    html = ('<a href="/threads?p=2">next</a>'
            '<a href="/about">about</a>'
            '<a href="/page/3">3</a>')
    pages = FormTraversal().pagination_siblings(html, "http://site.onion")
    assert any("/threads?p=2" in p for p in pages)
    assert not any("/about" in p for p in pages)


# --- SECTION 3: In-Flight Vector Quantization ------------------------------
def test_vector_select_never_exceeds_target():
    from core.research.vector_select import VectorSelector
    vs = VectorSelector()
    corpus = " ".join(["bitcoin mixer monero anonymous no logs vendor fee tor"] * 6000)
    chunks = [corpus[i:i + 4000] for i in range(0, len(corpus), 4000)]
    passages = [{"url": f"http://p{i}.onion", "content": c}
                for i, c in enumerate(chunks)]
    r = vs.select("bitcoin mixer monero", passages, target_limit=8000, threshold=0.0)
    assert r["total_tokens"] <= r["target"]  # guaranteed never-exceed (§47)
    assert r["reserve"] == 150
    assert r["target"] == 7850


def test_verify_token_target_math():
    from core.research.vector_select import verify_token_target
    v = verify_token_target(50000, 8000)
    assert v["guaranteed"] is True
    assert v["target"] == 7850
    assert v["reserve"] == 150
