"""Pass 3b specification tests: FastAPI main.py surface via TestClient,
unlock burst harvest, boot lease recovery, CLI parity, zero-CDN UI."""

import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.tor.v3_address import onion_address  # noqa: E402

VALID = onion_address(b"\x2a" * 32)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _wait_for(predicate, timeout_s=15.0, step=0.1):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return predicate()


def _make_app(tmp_path, **kw):
    import main as main_mod
    from config_manager import ConfigManager, SeedManager
    from db import GoldDB
    from resource_governor import ResourceGovernor
    from tor_manager import TorManager

    db = kw.pop("db", None) or GoldDB(str(tmp_path / "vireon.db"))
    app = main_mod.create_app(
        db=db,
        config_manager=kw.pop("config_manager", None)
        or ConfigManager(str(tmp_path / "config.json")),
        seed_manager=kw.pop("seed_manager", None)
        or SeedManager(str(tmp_path / "seeds.json")),
        tor_manager=kw.pop("tor_manager", None) or TorManager(tor_exe="/nonexistent/tor"),
        governor=kw.pop("governor", None)
        or ResourceGovernor(mode="background", data_dir=str(tmp_path)),
        **kw)
    return app, db


def _seeded(tmp_path):
    app, db = _make_app(tmp_path)
    db.add_document(f"http://{VALID}/thread",
                    "escrow vendor thread guaranteed escrow dispute resolution "
                    "fees five percent contact vendor")
    db.add_document(f"http://{VALID}/board",
                    "marketplace board escrow listings vendor reviews")
    return app, db


# --- boot / recovery -------------------------------------------------------------
def test_boot_recovers_stale_leases(tmp_path):
    from db import GoldDB
    db = GoldDB(str(tmp_path / "vireon.db"))
    with db.connect() as conn:
        conn.execute("INSERT INTO frontier (url, host, state, lease_expires_at,"
                     " created_at, updated_at) VALUES (?, ?, 'FETCHING', 10.0, 1.0, 1.0)",
                     (f"http://{VALID}/stale", VALID))
        conn.commit()
    app, db = _make_app(tmp_path, db=db)
    with db.connect() as conn:
        state = conn.execute("SELECT state FROM frontier WHERE url LIKE '%stale%'").fetchone()[0]
    assert state == "QUEUED"


# --- static UI ---------------------------------------------------------------------
def test_root_serves_zero_cdn_ui():
    html = open(os.path.join(REPO, "ui", "index.html"), encoding="utf-8").read()
    for banned in ('src="http', "src='http", 'href="http', "href='http",
                   "url(http", "@import", "googleapis", "gstatic", "jsdelivr",
                   "unpkg", "cloudflare.com/ajax"):
        assert banned not in html.lower(), banned
    for element_id in ("query-input", "scope-select", "depth-select", "run-btn",
                       "trace-log", "drawer", "challenge-pill", "graph-canvas",
                       "main-nav", "drawer-url", "snapshot-view", "diff-view"):
        assert f'id="{element_id}"' in html, element_id
    for view in ("research", "graph", "timeline", "watchlists", "providers", "diagnostics"):
        assert f'data-view="{view}"' in html, view


def test_root_endpoint_and_diagnostics(tmp_path):
    from fastapi.testclient import TestClient
    app, db = _seeded(tmp_path)
    client = TestClient(app)
    r = client.get("/")
    assert r.status_code == 200 and "Vireon" in r.text
    diag = client.get("/api/diagnostics").json()
    for key in ("tor", "governor", "db", "frontier", "jobs"):
        assert key in diag, key
    assert diag["db"]["documents"] >= 2


# --- two-speed research ---------------------------------------------------------------
def test_research_job_phase1_sse_and_evidence(tmp_path):
    from fastapi.testclient import TestClient
    app, db = _seeded(tmp_path)
    client = TestClient(app)
    created = client.post("/api/research", json={
        "query": "escrow vendor", "scope": "Local-Only", "depth": "Quick"}).json()
    rid = created["research_id"]
    assert rid
    done = _wait_for(lambda: client.get(f"/api/research/{rid}").json()["status"] == "completed")
    assert done, "research job did not complete"
    job = client.get(f"/api/research/{rid}").json()
    assert job["candidate_count"] >= 1
    assert "[E:" in job["answer"]
    for ev in ("phase1.ready", "query.expanded", "source.discovered",
               "citation.validated", "research.completed"):
        assert ev in job["events"], ev
    # SSE stream drains the full recorded event sequence
    with client.stream("GET", f"/api/research/{rid}/stream") as resp:
        body = "".join(resp.iter_text())
    assert "event: phase1.ready" in body
    assert "event: research.completed" in body
    # evidence drawer payload: full URL, quote, snapshot, diff history
    pid = job["sources"][0]["passage_id"]
    ev = client.get(f"/api/evidence/{pid}").json()
    assert ev["url"].endswith(".onion/thread")
    assert "escrow" in ev["quote"].lower()
    assert ev["snapshot_markdown"]
    assert ev["independent_source_count"] >= 1
    assert "infra" in ev
    # graph + timeline + investigations
    graph = client.get(f"/api/graph/{rid}").json()
    assert graph["nodes"] and any(n["type"] == "document" for n in graph["nodes"])
    graph_all = client.get("/api/graph/all").json()
    assert graph_all["nodes"]
    timeline = client.get(f"/api/timeline/{rid}").json()
    assert timeline["events"]
    invs = client.get("/api/investigations").json()
    assert any(i["research_id"] == rid for i in invs["investigations"])


# --- providers / seeds / watchlists ------------------------------------------------------
def test_providers_crud_and_test(tmp_path):
    from fastapi.testclient import TestClient
    app, db = _make_app(tmp_path)
    client = TestClient(app)
    r = client.post("/api/providers", json={
        "name": "localfake", "base_url": "http://127.0.0.1:9/v1",
        "api_key": "secret-key-1234", "model": "m1", "role": "synthesizer",
        "priority": 5, "context_window": 8192, "output_reserve": 512})
    assert r.status_code == 200
    listed = client.get("/api/providers").json()["providers"]
    assert [p["name"] for p in listed] == ["localfake"]
    assert listed[0]["api_key"] == "***1234"  # masked in API payloads
    upd = client.put("/api/providers/localfake", json={"priority": 9}).json()
    assert upd["provider"]["priority"] == 9
    test = client.post("/api/providers/localfake/test").json()
    assert test["ok"] is False  # nothing listens on 127.0.0.1:9 — honest failure
    assert client.delete("/api/providers/localfake").json() == {"deleted": "localfake"}
    assert client.get("/api/providers").json()["providers"] == []
    assert client.delete("/api/providers/localfake").status_code == 404


def test_seeds_watchlists_alerts(tmp_path):
    from fastapi.testclient import TestClient
    app, db = _make_app(tmp_path)
    client = TestClient(app)
    url = f"http://{VALID}/seeded"
    r1 = client.post("/api/seeds", json={"seeds": [{"url": url, "tier": "user"}]}).json()
    assert r1["added"] == 1
    r2 = client.post("/api/seeds", json={"seeds": [{"url": url, "tier": "user"}]}).json()
    assert r2["added"] == 0 and r2["total"] == 1  # merge, never overwrite
    seeds = client.get("/api/seeds").json()
    assert seeds["count"] == 1 and seeds["seeds"][0]["url"] == url
    wl = client.post("/api/watchlists", json={"topic": "escrow", "query": "escrow"}).json()
    assert wl["id"] >= 1
    assert any(w["id"] == wl["id"] for w in client.get("/api/watchlists").json()["watchlists"])
    assert client.get("/api/alerts").json()["alerts"] == []
    assert client.delete(f"/api/watchlists/{wl['id']}").json() == {"deleted": wl["id"]}
    assert client.get("/api/watchlists").json()["watchlists"] == []


# --- challenges unlock + burst ----------------------------------------------------------------
class _FakeBrowser:
    def solve_challenge_hitl(self, url, is_challenge, timeout_s=None):
        assert is_challenge("<html>Just a moment... Cloudflare</html>")
        return {"solved": True,
                "cookies": [{"name": "cf_clearance", "value": "tok123", "domain": VALID}],
                "html": "<html>welcome</html>", "waited_s": 0.2, "url": url}


def test_challenge_unlock_burst_harvest(tmp_path):
    from acquisition import FetchResult
    from fastapi.testclient import TestClient

    async def fake_transport(url, proxy_url=None, cookies_json=None):
        if not cookies_json:
            body = b"<html><body>Just a moment... Cloudflare check</body></html>"
        else:
            body = b"<html><body><p>Unlocked thread content escrow vendor details</p></body></html>"
        return FetchResult(ok=True, status=200, url=url, final_url=url,
                           content_type="text/html", body=body)

    app, db = _make_app(tmp_path, browser_engine=_FakeBrowser(),
                        transport=fake_transport)
    client = TestClient(app)
    target = f"http://{VALID}/locked"
    with db.connect() as conn:
        conn.execute("INSERT INTO frontier (url, host, state, created_at, updated_at)"
                     " VALUES (?, ?, 'CHALLENGE', 1.0, 1.0)", (target, VALID))
        conn.commit()
    challenges = client.get("/api/challenges").json()["challenges"]
    assert challenges and challenges[0]["kind"] == "CHALLENGE_REQUIRED"
    assert challenges[0]["unlocked"] is False
    r = client.post(f"/api/challenges/{VALID}/unlock", json={"url": target}).json()
    assert r["started"] is True

    def _done():
        with db.connect() as conn:
            cookies = conn.execute("SELECT cookies_json FROM domain_sessions WHERE host=?",
                                   (VALID,)).fetchone()
            docs = conn.execute("SELECT COUNT(*) FROM documents WHERE url=?",
                                (target,)).fetchone()[0]
        return bool(cookies and cookies[0] and "cf_clearance" in cookies[0]) and docs >= 1

    assert _wait_for(_done, timeout_s=20.0)
    assert _wait_for(
        lambda: VALID in client.get("/api/challenges").json()["unlock_log"],
        timeout_s=5.0)
    log = client.get("/api/challenges").json()["unlock_log"][VALID]
    assert log["solved"] is True and log["cookies"] == 1


# --- backup/restore/export endpoints --------------------------------------------------------------
def test_export_and_backup_endpoints(tmp_path):
    from fastapi.testclient import TestClient
    app, db = _seeded(tmp_path)
    client = TestClient(app)
    created = client.post("/api/research", json={
        "query": "escrow vendor", "scope": "Local-Only", "depth": "Quick"}).json()
    rid = created["research_id"]
    assert _wait_for(lambda: client.get(f"/api/research/{rid}").json()["status"] == "completed")
    # bundle export (note: exporter writes under repo data/exports; assert shape only)
    r = client.post(f"/api/export/{rid}", json={"format": "bundle"}).json()
    assert r["manifest"]["format"] == "vireon-investigation/1"
    assert os.path.isdir(r["bundle_dir"])
    backup_path = str(tmp_path / "api-backup.zip")
    b = client.post("/api/backup", json={"path": backup_path}).json()
    assert os.path.isfile(b["path"]) and b["sha256"]
    db.add_document(f"http://{VALID}/post-backup", "post backup document")
    restored = client.post("/api/restore", json={"path": backup_path}).json()
    assert restored["restored"] is True
    with db.connect() as conn:
        n = conn.execute("SELECT COUNT(*) FROM documents WHERE url LIKE '%post-backup%'").fetchone()[0]
    assert n == 0


# --- CLI parity -----------------------------------------------------------------------------------------
def test_cli_research_end_to_end(tmp_path):
    """Legacy CLI contract: --cli --research --query prints ANSWER + SOURCES."""
    r = subprocess.run(
        [sys.executable, "main.py", "--cli", "--research", "--query", "bitcoin mixer",
         "--max-context", "500"],
        cwd=REPO, capture_output=True, text=True, timeout=300)
    assert "usage:" not in r.stderr
    assert "ANSWER" in r.stdout
    assert "SOURCES" in r.stdout
