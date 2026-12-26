#!/usr/bin/env python3
"""
Vireon-INTEL post-install verification.

Run after install to confirm every subsystem is functional on the target:
    python verify_install.py

Exits 0 if all core checks pass, 1 otherwise. Network/Tor-dependent checks are
reported as INFO (I) and do not fail the install, since they require live Tor.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

PASS = 0
FAIL = 0
INFO = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    tag = "PASS" if ok else "FAIL"
    if ok:
        PASS += 1
    else:
        FAIL += 1
    print(f"  [{tag}] {name}" + (f"  -- {detail}" if detail else ""))


def info(name, detail=""):
    global INFO
    INFO += 1
    print(f"  [INFO] {name}" + (f"  -- {detail}" if detail else ""))


def main():
    print("Vireon-INTEL install verification\n")

    # 1. Source files present
    required = ["app.py", "config.py", "main.py", "requirements.txt"]  # config.json is optional (config.py defaults)
    for f in required:
        check(f"file: {f}", (ROOT / f).exists())

    # 2. Python imports / app factory
    try:
        from app import create_app
        check("import app.create_app", True)
    except Exception as e:
        check("import app.create_app", False, str(e)[:120])

    # 3. App boots and endpoints respond
    try:
        from app import create_app
        app = create_app()
        app.config["TESTING"] = True
        c = app.test_client()
        ok_status = c.get("/api/status").status_code == 200
        check("GET /api/status", ok_status)
        dirj = c.get("/api/directory").get_json()
        check("onion seed directory non-empty", dirj.get("total", 0) > 0,
              f"total={dirj.get('total')}")
    except Exception as e:
        check("app boot + endpoints", False, str(e)[:120])

    # 4. Database schema
    try:
        import sqlite3
        from config import Config
        db = sqlite3.connect(Config().DATABASE_PATH)
        tables = {r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        need = {"investigations", "crawl_results", "onion_sites", "documents",
                "monitor_keywords", "alerts", "license_info", "analysis_results"}
        check("database schema (required tables)", need.issubset(tables),
              f"found {len(tables)} tables")
        db.close()
    except Exception as e:
        check("database schema", False, str(e)[:120])

    # 5. Native library (optional but expected)
    try:
        from core import native
        check("native library loaded", native.available(), native.libpath())
    except Exception as e:
        check("native library loaded", False, str(e)[:120])

    # 6. v3 address derivation + descriptor
    try:
        from core.tor.v3_address import onion_address, address_checksum_ok, parse_descriptor
        addr = onion_address(bytes(range(32)))
        check("v3 address derivation + checksum", address_checksum_ok(addr))
    except Exception as e:
        check("v3 address derivation", False, str(e)[:120])

    # 7. IOC extraction
    try:
        from core.analyzers.ioc_extractor import IOCExtractor
        r = IOCExtractor().extract("a@b.com bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh")
        check("IOC extraction", bool(r["emails"]) and bool(r["bitcoin"]))
    except Exception as e:
        check("IOC extraction", False, str(e)[:120])

    # 8. Licensing
    try:
        from core.licensing import LicenseManager
        m = LicenseManager()
        key = m.generate_key("VERIFY", edition="professional", seats=1)
        check("license generate + validate", m.validate_key(key)["success"])
    except Exception as e:
        check("license", False, str(e)[:120])

    # 9. Monitoring
    try:
        from core.monitor import MonitoringEngine
        eng = MonitoringEngine()
        check("monitoring engine instantiable", True)
    except Exception as e:
        check("monitoring engine", False, str(e)[:120])

    # 10. Native / external (INFO - needs live Tor)
    try:
        from core.tor.hs_probe import HiddenServiceProbe
        p = HiddenServiceProbe()
        check("hidden-service probe module", True)
    except Exception as e:
        check("hidden-service probe module", False, str(e)[:120])
    info("live Tor crawling", "requires a running Tor daemon + outbound Tor (not tested offline)")

    print(f"\nResult: {PASS} passed, {FAIL} failed, {INFO} info")
    if FAIL:
        print("Some required checks FAILED. See messages above.")
        return 1
    print("All required checks passed. Vireon-INTEL is ready to deploy.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
