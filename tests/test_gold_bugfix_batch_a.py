"""Regression tests for the Dec-2026 gold bugfix batch A:
broken CLI report path, coroutine console entry point, verify_install
false-failure, Config 'sqlite:' directory, torch dead code, CDN links,
and empty-JSON-body 500s."""

import inspect
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT = Path(__file__).resolve().parent.parent


def test_console_entrypoint_is_synchronous_cli():
    src_main = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "def cli():" in src_main and "asyncio.run(main())" in src_main
    assert "main:main" not in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "main:main" not in (ROOT / "setup.py").read_text(encoding="utf-8")
    assert "main:cli" in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_main_cli_callable_is_not_coroutine(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # main import opens vireon_intel.log in cwd
    import main as main_mod
    assert callable(main_mod.cli)
    assert not inspect.iscoroutinefunction(main_mod.cli)


def test_config_creates_no_sqlite_colon_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from config import Config
    Config()
    assert not (tmp_path / "sqlite:").exists()
    assert (tmp_path / "data").is_dir()


def test_cli_report_flow_uses_real_reportgenerator_api(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from config import Config
    db_path = str(tmp_path / "gold.db")
    monkeypatch.setattr(Config, "DATABASE_PATH", db_path)
    from utils.database import get_db, init_db_sync
    init_db_sync(db_path)
    db = get_db()
    cur = db.execute(
        "INSERT INTO investigations (query, refined_query, status,"
        " results_count, summary, created_at)"
        " VALUES (?, ?, 'completed', ?, ?, CURRENT_TIMESTAMP)",
        ("test query", "test query refined", 1, "summary text"))
    inv_id = cur.lastrowid
    db.execute(
        "INSERT INTO crawl_results (investigation_id, url, title,"
        " description, metadata, created_at)"
        " VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
        (inv_id, "http://x.onion/a", "T", "D", "{}"))
    db.commit(); db.close()
    from utils.report_generator import ReportGenerator
    path = ReportGenerator().generate_investigation_report(inv_id)
    assert Path(path).exists()
    main_src = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "generate_investigation_report(investigation_id)" in main_src
    assert ".generate_report(" not in main_src


def test_torch_dead_code_removed_and_ui_zero_cdn():
    src = (ROOT / "core/search/torch_search.py").read_text(encoding="utf-8")
    stats_segment = src.split("def get_search_stats", 1)[1][:600]
    assert "results[:max_results]" not in stats_segment  # unreachable F821 block gone
    for rel in ("templates/dashboard.html", "static/index.html"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        assert "fonts.googleapis.com" not in text, rel
        assert "cdn." not in text.lower(), rel


def test_verify_install_no_longer_requires_optional_config_json():
    line = [l for l in (ROOT / "verify_install.py").read_text(encoding="utf-8").splitlines()
            if l.strip().startswith("required =")][0]
    assert "config.json" not in line.split("#")[0]  # comment may mention it


def test_empty_json_body_is_400_not_500():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    resp = client.post("/api/investigate")  # no JSON body at all
    assert resp.status_code == 400
