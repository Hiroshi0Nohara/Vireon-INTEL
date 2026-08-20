"""Tests for backup/restore + investigation package (Blueprint §72/113/114)."""

import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_backup_and_restore_roundtrip():
    from core.backup import BackupManager
    with tempfile.TemporaryDirectory() as td:
        db = os.path.join(td, "db.sqlite")
        conn = sqlite3.connect(db)
        conn.execute("create table t (x)")
        conn.execute("insert into t values (42)")
        conn.commit()
        conn.close()
        bm = BackupManager(db_path=db, data_dir=td)
        pkg = bm.create(os.path.join(td, "backup.zip"))
        assert os.path.exists(pkg)
        restored_db = os.path.join(td, "restored.sqlite")
        bm2 = BackupManager(db_path=restored_db, data_dir=td)
        assert bm2.restore(pkg)["ok"] is True
        conn = sqlite3.connect(restored_db)
        assert conn.execute("select * from t").fetchall() == [(42,)]
        conn.close()


def test_restore_rejects_bad_package():
    from core.backup import BackupManager
    with tempfile.TemporaryDirectory() as td:
        bm = BackupManager(db_path=os.path.join(td, "x.sqlite"), data_dir=td)
        bad = os.path.join(td, "bad.zip")
        with open(bad, "wb") as f:
            f.write(b"not a zip")
        r = bm.restore(bad)
        assert r["ok"] is False


def test_investigation_package_built():
    from core.backup import InvestigationPackage
    with tempfile.TemporaryDirectory() as td:
        ip = InvestigationPackage(output_dir=td)
        path = ip.build({"id": 1, "query": "q"}, [{"url": "http://x.onion"}],
                        [{"evidence_id": "e1"}], "# answer")
        assert os.path.exists(path)
        assert os.path.exists(os.path.join(path, "manifest.json"))
        assert os.path.exists(os.path.join(path, "report.md"))
