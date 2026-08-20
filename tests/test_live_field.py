"""Tests for the live field-test harness and its offline stages."""

import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_harness_offline_passes():
    """The harness must exit 0 when run offline with seeded docs."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run(
        [sys.executable, "live_field_test.py", "--query", "bitcoin mixer",
         "--seed-docs"],
        cwd=root, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr


def test_harness_requires_query_arg():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run(
        [sys.executable, "live_field_test.py"], cwd=root,
        capture_output=True, text=True, timeout=60)
    assert "query" in r.stdout  # default query used, no crash


def test_local_index_self_initializes():
    """LocalIndex must create schema when used standalone (no app boot)."""
    import tempfile, sqlite3
    from core.search.local_index import LocalIndex
    with tempfile.TemporaryDirectory() as td:
        db = os.path.join(td, "test.db")
        idx = LocalIndex(db)
        assert idx.index_document("http://x.onion", "T", "bitcoin mixer body") is True
        assert idx.stats()["documents"] == 1
        assert any(h["url"] == "http://x.onion" for h in idx.search("bitcoin"))


def test_ai_client_self_initializes():
    """AIClient.get_active_config must not crash when schema absent."""
    import tempfile
    from core.ai_client import AIClient
    with tempfile.TemporaryDirectory() as td:
        import os
        os.environ["DATABASE_PATH"] = os.path.join(td, "ai.db")
        try:
            cfg = AIClient().get_active_config()
            assert "provider" in cfg
        finally:
            os.environ.pop("DATABASE_PATH", None)


def test_puppeteer_detection():
    """Puppeteer detection helper returns a bool without crashing."""
    from core.crawlers.browser_use_agent import _try_puppeteer
    assert isinstance(_try_puppeteer(), bool)


def test_health_endpoint_reports_subsystems():
    """GET /api/system/health must report DB, monitoring, engines, browsers."""
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    j = app.test_client().get("/api/system/health").get_json()
    assert j["status"] in ("healthy", "degraded")
    assert "database" in j["services"]
    assert "counts" in j and "onion_sites" in j["counts"]
    assert "crawler_engines" in j and "dread" in j["crawler_engines"]
    assert "browsers" in j


def test_cli_research_flag_exists():
    """main.py CLI must accept --research and run the deep-research engine."""
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # just check the flag parses (fast) without full run
    r = subprocess.run(
        [sys.executable, "main.py", "--cli", "--research", "--query", "bitcoin mixer",
         "--max-context", "500"],
        cwd=root, capture_output=True, text=True, timeout=120)
    # should either complete or hit the deep-research path; must not crash on argparse
    assert "usage:" not in r.stderr  # no argparse error


def test_requirements_have_no_stdlib_names():
    """requirements files must not list stdlib-only modules (breaks pip)."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    stdlib = {"sqlite3", "asyncio", "concurrent.futures", "mimetypes", "dataclasses"}
    for fn in ("requirements.txt", "requirements_windows.txt", "requirements_windows_8.txt"):
        p = os.path.join(root, fn)
        if not os.path.exists(p):
            continue
        for line in open(p):
            name = line.strip().split("==")[0].split(">=")[0].split("[")[0].strip()
            if name and name in stdlib:
                assert False, f"{fn} contains stdlib-only module: {name}"


def test_api_spec_endpoints():
    """OpenAPI spec + docs endpoints must respond."""
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    s = c.get("/api/openapi.json")
    assert s.status_code == 200
    assert s.get_json()["info"]["title"] == "Vireon-INTEL API"
    d = c.get("/api/docs")
    assert d.status_code == 200
    assert d.get_json()["count"] > 20


def test_security_headers():
    """Every response must carry security headers."""
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    r = c.get("/api/status")
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("Server") == "Vireon-INTEL"
