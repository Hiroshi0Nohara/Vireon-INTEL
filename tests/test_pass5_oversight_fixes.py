"""Pass 5 oversight-fix tests (2026-12-26 audit follow-ups).

Covers the gaps found by docs/BLUEPRINT_AUDIT_2026-12-26.md: post-tree
records, rel=next pagination, hidden-input preservation, OCR + multi-
format parsers, Scrapling Tier-1 transport, dead-host guillotine,
bounded queue + frontier emitter, SAG2 beam/IDF + sparse embedder +
RLM tools, epistemic classification, status contradictions, named
retention profiles, browser network capture, MCP surface, and
Specific-Site scope handling.
"""

import asyncio
import inspect
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from core.tor.v3_address import onion_address  # noqa: E402

VALID = onion_address(b"\x2a" * 32)
OTHER = onion_address(b"\x07" * 32)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _wait_for(predicate, timeout_s=20.0, step=0.1):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return predicate()


# ---------------------------------------------------------------------------
# forum_parser: post records / rel=next / hidden inputs
# ---------------------------------------------------------------------------

_POST_HTML = f"""<html><head><title>Thread</title></head><body>
<div class="post" data-post-id="p42" data-thread-id="t7">
  <span class="author">alice</span> <time datetime="2026-01-01T10:00:00Z">Jan 1</time>
  <blockquote>quoted parent text here</blockquote>
  <p>Hello <b>escrow</b> world, this is a long enough post body for parsing.</p>
</div>
<a rel="next" href="/board?page=2">Next page</a>
<form action="/search" method="GET">
  <input type="hidden" name="csrf_token" value="tok123">
  <input type="text" name="q">
</form>
</body></html>"""


def test_post_record_fields_and_markdown():
    import forum_parser
    page = forum_parser.parse_page(_POST_HTML, f"http://{VALID}/thread/7")
    assert page.replies, "expected at least one post record"
    post = page.replies[0]
    assert post["post_id"] == "p42"
    assert post["thread_id"] == "t7"
    assert post["author"] == "alice"
    assert "2026-01-01" in post["timestamp"]
    assert "quoted parent" in post["quote_parent"]
    assert "**escrow**" in post["body_md"]
    assert "Hello" in post["text"]


def test_rel_next_pagination():
    import forum_parser
    page = forum_parser.parse_page(_POST_HTML, f"http://{VALID}/thread/7")
    assert page.next_page_url.endswith("/board?page=2")
    assert page.rel_next_links == [page.next_page_url]
    assert page.pagination_links[0] == page.next_page_url


def test_hidden_inputs_preserved_with_values():
    import forum_parser
    page = forum_parser.parse_page(_POST_HTML, f"http://{VALID}/thread/7")
    assert page.forms, "expected parsed form"
    form = page.forms[0]
    assert form["hidden_inputs"] == {"csrf_token": "tok123"}
    hidden = [i for i in form["inputs"] if i["type"] == "hidden"]
    assert hidden and hidden[0]["value"] == "tok123"


# ---------------------------------------------------------------------------
# forum_parser: document kinds + OCR
# ---------------------------------------------------------------------------

def test_detect_document_kinds():
    import forum_parser
    assert forum_parser.detect_document_kind("http://x/a.json") == "json"
    assert forum_parser.detect_document_kind("http://x/a.csv") == "csv"
    assert forum_parser.detect_document_kind("http://x/a.png") == "image"
    assert forum_parser.detect_document_kind("http://x/", "text/html", b"<html>") == "html"
    assert forum_parser.detect_document_kind("http://x/", "application/json", b"{}") == "json"
    assert forum_parser.detect_document_kind("http://x/a.xml", "", b"<?xml version='1.0'?>") == "xml"
    assert forum_parser.detect_document_kind("http://x/a.txt") == "txt"
    assert forum_parser.detect_document_kind("http://x/dl", "", b"%PDF-1.4 fake") == "pdf"


def test_parse_document_json_csv_xml():
    import forum_parser
    j = forum_parser.parse_document(b'{"price": 5, "vendor": {"name": "x"}}',
                                    "http://x/a.json")
    assert j["kind"] == "json" and "price: 5" in j["text"] and "vendor.name: x" in j["text"]
    c = forum_parser.parse_document(b"a,b\n1,2\n", "http://x/a.csv")
    assert c["kind"] == "csv" and "a | b" in c["text"] and "1 | 2" in c["text"]
    x = forum_parser.parse_document(
        b"<rss><channel><title>Headline</title></channel></rss>", "http://x/feed.xml")
    assert x["kind"] == "xml" and "channel/title: Headline" in x["text"]


def test_ocr_reads_rendered_text():
    pytest.importorskip("rapidocr_onnxruntime")
    pytest.importorskip("PIL")
    import io
    from PIL import Image, ImageDraw, ImageFont
    import forum_parser
    img = Image.new("RGB", (640, 160), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=64)
    except Exception:
        font = ImageFont.load_default()
    draw.text((20, 40), "VIREON MARKET", fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    res = forum_parser.parse_image_ocr(buf.getvalue())
    assert res["engine"] == "rapidocr"
    assert "VIREON" in res["text"].upper()
    assert res["confidence"] > 0.5
    # dispatcher path
    doc = forum_parser.parse_document(buf.getvalue(), "http://x/banner.png")
    assert doc["kind"] == "image" and "VIREON" in doc["text"].upper()


# ---------------------------------------------------------------------------
# acquisition: guillotine / emitter / priority / doc dispatch / Tier-1
# ---------------------------------------------------------------------------

def _tmp_db(tmp_path):
    from db import GoldDB
    return GoldDB(str(tmp_path / "acq.db"))


def test_dead_host_guillotine_parks_without_fetching(tmp_path):
    from acquisition import AcquisitionEngine, FetchResult
    db = _tmp_db(tmp_path)
    calls = []

    async def fail_transport(url, proxy_url=None, cookies_json=None, timeout_s=30.0):
        calls.append(url)
        return FetchResult(ok=False, status=0, url=url, error="connect refused")

    eng = AcquisitionEngine(db, transport=fail_transport)
    url = f"http://{VALID}/x"
    eng.enqueue(url)
    assert asyncio.run(eng.process_one(url)) == "FAILED"
    with db.connect() as conn:
        row = conn.execute(
            "SELECT failures, dead_until FROM host_health WHERE host=?",
            (VALID,)).fetchone()
    assert row and row[0] >= 1 and row[1] and row[1] > time.time()
    calls.clear()
    # Second attempt: guillotine parks immediately, no network touch.
    assert asyncio.run(eng.process_one(url)) == "PARKED"
    assert calls == []
    assert eng.stats["dead_host_skipped"] == 1


def test_frontier_emitter_and_priority_formula(tmp_path):
    from acquisition import AcquisitionEngine, FetchResult
    db = _tmp_db(tmp_path)
    events = []

    async def ok_transport(url, proxy_url=None, cookies_json=None, timeout_s=30.0):
        body = b"<html><head><title>t</title></head><body><p>hello escrow world</p></body></html>"
        return FetchResult(ok=True, status=200, url=url, final_url=url,
                           content_type="text/html", body=body)

    eng = AcquisitionEngine(db, transport=ok_transport, on_event=events.append,
                            queue_maxsize=7)
    assert eng.queue_maxsize == 7
    assert AcquisitionEngine.compute_priority(depth=0) == 100.0
    assert AcquisitionEngine.compute_priority(depth=2, host_failures=3, parked=True) == 67.0
    url = f"http://{VALID}/page"
    eng.enqueue(url)
    assert asyncio.run(eng.process_one(url)) == "DONE"
    states = [e.get("state") for e in events if e.get("type") == "frontier.state"]
    assert "FETCHING" in states and "DONE" in states
    with db.connect() as conn:
        n = conn.execute("SELECT COUNT(*) FROM host_health WHERE host=? AND failures=0",
                         (VALID,)).fetchone()[0]
    assert n == 1  # success recorded, guillotine reset


def test_non_html_document_dispatch_stores_flattened_text(tmp_path):
    from acquisition import AcquisitionEngine, FetchResult
    db = _tmp_db(tmp_path)

    async def json_transport(url, proxy_url=None, cookies_json=None, timeout_s=30.0):
        return FetchResult(ok=True, status=200, url=url, final_url=url,
                           content_type="application/json",
                           body=b'{"price": 5, "vendor": "escrow"}')

    eng = AcquisitionEngine(db, transport=json_transport)
    url = f"http://{VALID}/api.json"
    eng.enqueue(url)
    assert asyncio.run(eng.process_one(url)) == "DONE"
    assert eng.stats["document"] == 1
    with db.connect() as conn:
        row = conn.execute("SELECT text FROM documents d JOIN passages p ON p.doc_id=d.id"
                           " WHERE d.url=?", (url,)).fetchone()
    assert row and "price: 5" in row[0]


def test_scrapling_transport_tier1_against_local_server():
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from acquisition import scrapling_transport

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b"<html><body><p>tier1 marker</p></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        res = asyncio.run(scrapling_transport(f"http://127.0.0.1:{srv.server_port}/"))
        assert res.ok and res.status == 200
        assert b"tier1 marker" in res.body
        assert not res.error
    finally:
        srv.shutdown()


# ---------------------------------------------------------------------------
# retrieval: beam 100 / IDF / sparse / tool surface
# ---------------------------------------------------------------------------

def test_beam_default_is_blueprint_100():
    from retrieval_sag2 import HybridRetriever
    sig = inspect.signature(HybridRetriever._entity_hop)
    assert sig.parameters["beam"].default == 100


def test_sparse_static_embedder_and_tool_surface(tmp_path):
    from db import GoldDB
    from retrieval_sag2 import HybridRetriever, HashingEmbedder, sparse_embedder
    db = GoldDB(str(tmp_path / "ret.db"))
    d1 = db.add_document(f"http://{VALID}/a",
                         f"escrow vendor contact {VALID} guaranteed escrow alpha")
    d2 = db.add_document(f"http://{VALID}/b",
                         f"second listing also escrow vendor {VALID} beta")
    retr = HybridRetriever(db, embedder=HashingEmbedder())
    with db.connect() as conn:
        pid1 = conn.execute("SELECT id FROM passages WHERE doc_id=? LIMIT 1",
                            (d1["doc_id"],)).fetchone()[0]
    expanded = retr.sag2_expand([pid1])
    assert expanded, "SAG2 expansion returned nothing"
    assert all("passage_id" in p and "text" in p for p in expanded)
    fetched = retr.fetch_passages([pid1])
    assert fetched and fetched[0]["passage_id"] == pid1
    hist = retr.service_history(VALID)
    assert hist and hist[0]["versions"] >= 1
    sp = sparse_embedder().encode_sparse_one("escrow vendor guaranteed")
    assert sp and len(sp) < 384  # genuinely sparse


# ---------------------------------------------------------------------------
# RLM: epistemic + status contradictions + tool wiring
# ---------------------------------------------------------------------------

def test_classify_epistemic_and_status_contradiction():
    from rlm_synthesizer import classify_epistemic, detect_contradictions
    assert classify_epistemic({"url": f"http://{VALID}/", "doc_id": 3}) == "Observed"
    assert classify_epistemic({"text": "unsourced claim"}) == "Reported"
    assert classify_epistemic({"url": "http://x/", "doc_id": 1},
                              contradicted=True) == "Contradicted"
    passages = [
        {"passage_id": 1, "url": f"http://{VALID}/m",
         "text": "This marketplace is operational and accepting deposits now."},
        {"passage_id": 2, "url": f"http://{VALID}/m2",
         "text": "Warning: this marketplace is an exit scam, withdraw immediately."},
    ]
    out = detect_contradictions(passages)
    assert any(c["kind"] == "conflicting_service_status" for c in out), out


def test_rlm_thin_evidence_expands_and_tags_epistemic():
    from rlm_synthesizer import RLMSynthesizer

    class FakeRetriever:
        def __init__(self):
            self.expanded = False

        def retrieve(self, query, top_k=12):
            return [{"passage_id": 1, "text": "escrow fees are five percent",
                     "url": f"http://{VALID}/a", "doc_id": 11}]

        def sag2_expand(self, seed_ids, hops=2, beam=100):
            self.expanded = True
            return [{"passage_id": 2, "text": "vendor guarantees escrow refunds",
                     "url": f"http://{VALID}/b", "doc_id": 12}]

    def fake_llm(messages):
        system = messages[0]["content"]
        if "decompose" in system:
            return "escrow fees\nescrow refunds"
        return "Fees are five percent [E:1]; refunds guaranteed [E:2]."

    fake = FakeRetriever()
    synth = RLMSynthesizer(fake_llm, retriever=fake, max_calls=5)
    result = synth.synthesize("what are the escrow fees?")
    assert fake.expanded, "thin-evidence sag2_expand tool was not invoked"
    assert result["calls_used"] <= 5
    assert result["epistemic_statuses"][1] == "Observed"
    assert result["epistemic_statuses"][2] == "Observed"
    cited = {c.get("evidence_id") or c.get("passage_id") for c in result["citations"]}
    assert 1 in cited and 2 in cited


# ---------------------------------------------------------------------------
# governor: named retention profiles
# ---------------------------------------------------------------------------

def test_named_retention_profiles_switch_thresholds(tmp_path):
    from resource_governor import ResourceGovernor, RETENTION_PROFILES
    for name in ("Conservative", "Balanced", "Research-Heavy", "Archive-First"):
        assert name in RETENTION_PROFILES
    gov = ResourceGovernor(data_dir=str(tmp_path),
                           sampler=lambda: {"rss_bytes": 10 ** 8, "cpu_pct": 1.0})
    assert gov.retention_profile == "Balanced"
    assert gov.set_retention_profile("Nope") == "Balanced"  # invalid ignored
    gov.telemetry = lambda: {"db_bytes": 0, "snapshots_bytes": 0, "cache_bytes": 0,
                             "exports_bytes": 0, "other_bytes": 0,
                             "data_total_bytes": 0, "free_space_gb": 3.0,
                             "total_files": 0, "data_dir": str(tmp_path)}
    # Balanced: free 3GB < 5GB warn threshold.
    assert any("free space" in w for w in gov.retention_warnings())
    # Research-Heavy: free 3GB >= 2GB threshold → no free-space warning.
    assert gov.set_retention_profile("Research-Heavy") == "Research-Heavy"
    assert not any("free space" in w for w in gov.retention_warnings())
    assert gov.health()["retention_profile"]["name"] == "Research-Heavy"


# ---------------------------------------------------------------------------
# browser: network capture via engine recorder
# ---------------------------------------------------------------------------

def test_browser_network_capture_with_fake_session():
    from browser_engine import BrowserConfig, BrowserEngine

    class FakePage:
        def __init__(self):
            self.handlers = {}

        def on(self, event, handler):
            self.handlers[event] = handler

        def goto(self, url):
            pass

        def content(self):
            return "<html>ok</html>"

        def title(self):
            return "t"

    class FakeSession:
        def __init__(self):
            self._page = FakePage()

        def new_page(self):
            return self._page

        def cookies(self):
            return []

        def close(self):
            pass

    engine = BrowserEngine(config=BrowserConfig(record_requests=True, disable_webrtc=True),
                           session_factory=FakeSession)
    engine.navigate(f"http://{VALID}/")
    handler = engine._page.handlers.get("response")
    assert handler is not None, "engine did not attach a response recorder"

    class FakeRequest:
        resource_type = "document"

    class FakeResponse:
        url = f"http://{VALID}/"
        status = 200
        request = FakeRequest()

    handler(FakeResponse())
    log = engine.network_log
    assert log and log[0]["status"] == 200 and log[0]["resource_type"] == "document"
    health = engine.health()
    assert health["network_entries"] >= 1 and health["record_requests"] is True
    assert health["disable_webrtc"] is True


# ---------------------------------------------------------------------------
# MCP surface
# ---------------------------------------------------------------------------

def test_mcp_surface_tools(tmp_path):
    from db import GoldDB
    from mcp_surface import TOOL_DEFINITIONS, McpSurface
    names = {t["name"] for t in TOOL_DEFINITIONS}
    assert names == {"search_hybrid", "sag2_expand", "fetch_passages",
                     "get_service_history", "frontier_status"}
    db = GoldDB(str(tmp_path / "mcp.db"))
    db.add_document(f"http://{VALID}/listing",
                    "escrow vendor guaranteed escrow dispute fees five percent")
    surface = McpSurface(db)
    hits = surface.search_hybrid("escrow vendor")
    assert hits, "search_hybrid returned nothing on seeded corpus"
    status = surface.frontier_status()
    assert "states" in status and "dead_hosts" in status
    ok = surface.call_tool("frontier_status", {})
    assert ok["tool"] == "frontier_status"
    bad = surface.call_tool("no_such_tool", {})
    assert "error" in bad and "search_hybrid" in bad["known_tools"]


# ---------------------------------------------------------------------------
# main: Specific-Site scope honored by the backend
# ---------------------------------------------------------------------------

def test_specific_site_scope_crawls_only_target(tmp_path):
    import main as main_mod
    from config_manager import ConfigManager, SeedManager
    from acquisition import FetchResult
    from db import GoldDB
    from resource_governor import ResourceGovernor
    from tor_manager import TorManager

    seen = []

    async def fake_transport(url, proxy_url=None, cookies_json=None, timeout_s=30.0):
        seen.append(url)
        body = (b"<html><head><title>t</title></head><body>"
                b"<p>specific site escrow vendor content here</p></body></html>")
        return FetchResult(ok=True, status=200, url=url, final_url=url,
                           content_type="text/html", body=body)

    db = GoldDB(str(tmp_path / "spec.db"))
    db.add_document(f"http://{OTHER}/decoy",
                    f"escrow vendor board mentioning http://{OTHER}/ elsewhere")
    app = main_mod.create_app(
        db=db,
        config_manager=ConfigManager(str(tmp_path / "config.json")),
        seed_manager=SeedManager(str(tmp_path / "seeds.json")),
        tor_manager=TorManager(tor_exe="/nonexistent/tor"),
        governor=ResourceGovernor(mode="background", data_dir=str(tmp_path)),
        transport=fake_transport)
    from fastapi.testclient import TestClient
    client = TestClient(app)
    created = client.post("/api/research", json={
        "query": "escrow vendor",
        "scope": "Specific Site",
        "site_url": VALID,
        "depth": "Quick",
    }).json()
    rid = created["research_id"]
    assert _wait_for(lambda: client.get(f"/api/research/{rid}").json()["status"] == "completed"), \
        client.get(f"/api/research/{rid}").json()
    joined = " ".join(seen)
    assert VALID in joined, f"specific target never fetched; saw: {seen}"
    assert OTHER not in joined, f"decoy onion fetched despite Specific Site scope: {seen}"
