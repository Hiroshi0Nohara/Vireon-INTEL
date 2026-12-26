"""Pass 3a specification tests: resource_governor, exporter,
requirements.txt (exact pins vs import surface), build_nuitka.ps1."""

import ast
import hashlib
import json
import os
import re
import sqlite3
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.tor.v3_address import onion_address  # noqa: E402

VALID = onion_address(b"\x2a" * 32)
REPO = Path(__file__).resolve().parent.parent


def _gold_db(tmp_path):
    from db import GoldDB
    return GoldDB(str(tmp_path / "vireon.db"))


# --- resource_governor ---------------------------------------------------------
def _sampler_seq(seq):
    it = iter(seq)
    return lambda: next(it, seq[-1])


def test_governor_modes_caps_and_actions():
    from resource_governor import ResourceGovernor
    GB = 1024 ** 3
    base = {"rss_bytes": 1 * GB, "cpu_pct": 10.0, "mem_pct": 40.0,
            "on_battery": False, "battery_pct": 90}
    # proceed in active mode
    g = ResourceGovernor(mode="active", sampler=_sampler_seq([base] * 8))
    st = g.assess()
    assert st.action == "proceed" and st.caps == {"rss_gb": 4.5, "cpu_pct": 65.0}
    assert g.workers_hint(4) == 4
    # RSS over active cap -> pause
    over = dict(base, rss_bytes=int(5.0 * GB))
    g2 = ResourceGovernor(mode="active", sampler=_sampler_seq([over] * 8))
    assert g2.assess().action == "pause"
    assert g2.workers_hint(4) == 0
    # sustained CPU over background cap -> throttle
    hot = dict(base, rss_bytes=int(1.0 * GB), cpu_pct=80.0)
    g3 = ResourceGovernor(mode="background", cpu_window=3,
                          sampler=_sampler_seq([hot] * 10))
    g3.assess(); g3.assess()
    st3 = g3.assess()
    assert st3.action == "throttle" and st3.caps["rss_gb"] == 2.5
    assert g3.workers_hint(4) == 2
    # background battery throttle when unplugged and low
    batt = dict(base, on_battery=True, battery_pct=15)
    g4 = ResourceGovernor(mode="background", sampler=_sampler_seq([batt] * 8))
    st4 = g4.assess()
    assert st4.action == "throttle" and any("battery" in r for r in st4.reasons)
    # same battery state in active mode -> proceed (no battery rule)
    g5 = ResourceGovernor(mode="active", sampler=_sampler_seq([batt] * 8))
    assert g5.assess().action == "proceed"


def test_governor_telemetry_and_retention_never_deletes(tmp_path):
    from resource_governor import ResourceGovernor
    data = tmp_path / "data"
    (data / "snapshots").mkdir(parents=True)
    (data / "cache").mkdir()
    (data / "vireon.db").write_bytes(b"x" * 1000)
    (data / "vireon.db-wal").write_bytes(b"y" * 100)
    (data / "snapshots" / "a.md").write_bytes(b"z" * 500)
    (data / "cache" / "c.bin").write_bytes(b"c" * 250)
    (data / "misc.txt").write_bytes(b"m" * 50)
    g = ResourceGovernor(data_dir=str(data), sampler=lambda: {
        "rss_bytes": 1, "cpu_pct": 1.0, "mem_pct": 1.0,
        "on_battery": False, "battery_pct": None})
    tel = g.telemetry()
    assert tel["db_bytes"] == 1100
    assert tel["snapshots_bytes"] == 500
    assert tel["cache_bytes"] == 250
    assert tel["other_bytes"] == 50
    assert tel["data_total_bytes"] == 1900
    assert tel["free_space_gb"] is not None and tel["free_space_gb"] > 0
    warnings = g.retention_warnings(free_warn_gb=1e12, db_warn_gb=-1)
    assert warnings and all("nothing auto-deleted" in w for w in warnings)
    # WARNING-ONLY policy: every file still exists afterwards.
    assert (data / "vireon.db").exists() and (data / "snapshots" / "a.md").exists()


# --- exporter ---------------------------------------------------------------------
def _seed_db(tmp_path):
    db = _gold_db(tmp_path)
    db.add_document(f"http://{VALID}/thread",
                    f"escrow vendor thread contact {VALID} payments accepted")
    db.add_document(f"http://{VALID}/thread",
                    f"escrow vendor thread UPDATED contact {VALID} fees changed")
    return db


def test_export_bundle_complete_manifest_and_zero_cdn(tmp_path):
    from exporter import Exporter
    db = _seed_db(tmp_path)
    out = Exporter(db).export_bundle(tmp_path / "out")
    bundle = Path(out["bundle_dir"])
    for name in ("manifest.json", "investigation.json", "sources.json",
                 "evidence.json", "entities.json", "graph.json", "timeline.json",
                 "report.md", "report.html"):
        assert (bundle / name).is_file(), name
    assert (bundle / "snapshots").is_dir()
    assert list((bundle / "snapshots").glob("*.md")), "snapshot texts expected"
    manifest = json.loads((bundle / "manifest.json").read_text())
    assert manifest["format"] == "vireon-investigation/1"
    for rel, meta in manifest["files"].items():
        blob = (bundle / rel).read_bytes()
        assert hashlib.sha256(blob).hexdigest() == meta["sha256"], rel
        assert len(blob) == meta["bytes"]
    html = (bundle / "report.html").read_text()
    assert f"http://{VALID}/thread" in html  # full URL, zero truncation
    for banned in ("<script src", "<link", "cdn.", "googleapis", "unpkg", "jsdelivr"):
        assert banned not in html.lower(), banned
    graph = json.loads((bundle / "graph.json").read_text())
    assert graph["nodes"] and graph["edges"]


def test_export_formats_and_csv(tmp_path):
    from exporter import Exporter
    db = _seed_db(tmp_path)
    ex = Exporter(db)
    md = ex.export_markdown(tmp_path / "r.md")
    assert f"http://{VALID}/thread" in Path(md["path"]).read_text()
    js = ex.export_json(tmp_path / "r.json")
    payload = json.loads(Path(js["path"]).read_text())
    assert payload["sources"] and payload["evidence"] and payload["timeline"]
    csv_out = ex.export_csv("sources", tmp_path / "s.csv")
    text = Path(csv_out["path"]).read_text()
    assert f"http://{VALID}/thread" in text and "url,title,version,sha256" in text
    try:
        ex.export_csv("bogus", tmp_path / "x.csv")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


def test_backup_restore_roundtrip_and_tamper_rejection(tmp_path):
    from exporter import Exporter
    db = _seed_db(tmp_path)
    ex = Exporter(db)
    backup = tmp_path / "backup.zip"
    info = ex.create_backup(backup)
    assert Path(info["path"]).is_file() and info["db_sha256"]
    with zipfile.ZipFile(backup) as zf:
        assert set(zf.namelist()) == {"manifest.json", "vireon.db"}
    # mutate live DB after backup
    db.add_document(f"http://{VALID}/after-backup", "added after backup xyz")
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] >= 3
    restored = ex.restore_backup(backup)
    assert restored["restored"] is True and restored["pre_restore_snapshot"]
    assert Path(restored["pre_restore_snapshot"]).is_file()
    with db.connect() as conn:
        urls = [r[0] for r in conn.execute("SELECT url FROM documents")]
    assert not any("after-backup" in u for u in urls)
    # tampered backup: corrupt the db payload -> SHA mismatch -> live DB untouched
    with zipfile.ZipFile(backup) as zf:
        manifest = zf.read("manifest.json")
        payload = bytearray(zf.read("vireon.db"))
    payload[10] ^= 0xFF
    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("manifest.json", manifest)
        zf.writestr("vireon.db", bytes(payload))
    before = sqlite3.connect(str(tmp_path / "vireon.db")).execute(
        "SELECT COUNT(*) FROM documents").fetchone()[0]
    try:
        ex.restore_backup(bad_zip)
        raise AssertionError("expected ValueError on checksum mismatch")
    except ValueError:
        pass
    after = sqlite3.connect(str(tmp_path / "vireon.db")).execute(
        "SELECT COUNT(*) FROM documents").fetchone()[0]
    assert before == after


# --- requirements.txt ---------------------------------------------------------------
_ALIASES = {"bs4": "beautifulsoup4", "PIL": "pillow", "dotenv": "python-dotenv",
            "magic": "python-magic", "socks": "pysocks", "sqlite_vec": "sqlite-vec",
            "yaml": "pyyaml", "sklearn": "scikit-learn", "yara": "yara-python",
            "webview": "pywebview"}
_EXEMPT = {"compression"}  # Python 3.14 stdlib, lazily imported w/ fallback in db.py


def test_requirements_exact_pins_cover_first_party_imports():
    reqs = (REPO / "requirements.txt").read_text()
    pins = {}
    for line in reqs.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        assert "==" in line, f"non-exact pin line: {line}"
        name, ver = line.split("==", 1)
        pins[name.strip().lower().replace("_", "-")] = ver.strip()
    assert "camoufox" not in pins and "camoucat" not in pins
    for required in ("scrapling", "patchright", "model2vec", "sqlite-vec",
                     "fastapi", "uvicorn", "pypdf", "mmh3", "psutil",
                     "pywebview", "curl-cffi", "certifi", "browserforge",
                     "apify-fingerprint-datapoints"):
        assert required in pins, f"missing pin: {required}"

    local = {p.stem for p in REPO.glob("*.py")}
    for pkg in ("api", "core", "utils"):
        if (REPO / pkg).is_dir():
            local.add(pkg)
    third = set()
    files = list(REPO.glob("*.py"))
    for pkg in ("api", "core", "utils"):
        if (REPO / pkg).is_dir():
            files += list((REPO / pkg).rglob("*.py"))
    for p in files:
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                third.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                third.add(node.module.split(".")[0])
    uncovered = []
    for mod in sorted(third):
        if mod in sys.stdlib_module_names or mod in local or mod in _EXEMPT:
            continue
        dist = _ALIASES.get(mod, mod).lower().replace("_", "-")
        if dist not in pins:
            uncovered.append(f"{mod} (dist {dist})")
    assert uncovered == [], f"imports without exact pin: {uncovered}"


# --- build_nuitka.ps1 ------------------------------------------------------------------
def test_nuitka_script_contract():
    script = (REPO / "build_nuitka.ps1").read_text()
    for needle in (".venv\\Scripts\\python.exe", "bin\\tor\\tor.exe",
                   "data\\seeds.json", "models\\blink-8M",
                   "verify_gold_master.py", "$LASTEXITCODE -ne 0",
                   "--mode=standalone", "--mode=onefile",
                   "--include-data-files=data/seeds.json=data/seeds.json",
                   "--include-data-dir=ui=ui", "--include-data-dir=models=models",
                   "--include-data-dir=bin=bin",
                   "--include-package-data=sqlite_vec",
                   "--include-package-data=scrapling",
                   "--include-package-data=curl_cffi",
                   "--include-package-data=certifi",
                   "--include-package-data=browserforge",
                   "--include-package-data=apify_fingerprint_datapoints",
                   "--assume-yes-for-downloads", "--output-dir=dist",
                   "--output-filename=Vireon-INTEL.exe", "main.py",
                   "[switch]$OneFile"):
        assert needle in script, needle
    # Operator state must never be bundled: no data-file includes for them.
    for line in script.splitlines():
        if "--include-data-files=" in line and "seeds.json" not in line:
            assert "config.json" not in line and "vireon.db" not in line, line
