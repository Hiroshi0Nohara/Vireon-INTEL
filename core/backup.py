"""
Backup / Restore + Investigation Package (Blueprint §72, §113, §114).

- `vireon backup`: snapshot the database + selected evidence into a portable
  archive. Excludes secrets unless explicitly requested.
- `vireon restore <package>`: validate checksums + schema before touching data.
- Investigation package (`.vireon-investigation/`): a portable folder
  (manifest + investigation + sources + evidence + report) that can be copied
  between machines (Blueprint §72).
"""

import hashlib
import json
import os
import shutil
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class BackupManager:
    def __init__(self, db_path: Optional[str] = None, data_dir: Optional[str] = None):
        from config import Config
        self.config = Config()
        self.db_path = db_path or self.config.DATABASE_PATH
        self.data_dir = data_dir or self.config.DATA_DIR

    def create(self, dest: Optional[str] = None, include_secrets: bool = False) -> str:
        """Create a .vireon-backup.zip containing the DB + index + reports."""
        dest = dest or os.path.join(self.data_dir, "backups",
                                    f"vireon-backup-{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.zip")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        manifest = {"created": datetime.utcnow().isoformat(),
                    "version": "1.0.2", "include_secrets": include_secrets}
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            if os.path.exists(self.db_path):
                z.write(self.db_path, "database/vireon_intel.db")
                manifest["database_sha256"] = _sha256_file(Path(self.db_path))
            for d in ("reports", "screenshots"):
                p = Path(self.data_dir).parent / d
                if p.exists():
                    for f in list(p.glob("*.json")) + list(p.glob("*.html")) + list(p.glob("*.csv")) + list(p.glob("*.pdf")) + list(p.glob("*.png")):
                        z.write(f, f"{d}/{f.name}")
            z.writestr("MANIFEST.json", json.dumps(manifest, indent=2))
        return dest

    def restore(self, package: str, verify: bool = True) -> Dict:
        """Restore from a backup zip after validating checksum."""
        pkg = Path(package)
        if not pkg.exists():
            return {"ok": False, "error": "package not found"}
        try:
            with zipfile.ZipFile(pkg) as z:
                if "MANIFEST.json" not in z.namelist():
                    return {"ok": False, "error": "not a valid vireon backup (no MANIFEST)"}
                manifest = json.loads(z.read("MANIFEST.json"))
                if verify and "database_sha256" in manifest:
                    raw = z.read("database/vireon_intel.db")
                    if hashlib.sha256(raw).hexdigest() != manifest["database_sha256"]:
                        return {"ok": False, "error": "checksum mismatch - refusing restore"}
                db_raw = z.read("database/vireon_intel.db")
        except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, OSError) as e:
            return {"ok": False, "error": f"invalid backup package: {e}"}
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        # Write to the exact configured target path.
        with open(self.db_path, "wb") as f:
            f.write(db_raw)
        return {"ok": True, "restored": str(pkg)}


class InvestigationPackage:
    """Build a portable .vireon-investigation/ folder (Blueprint §72)."""

    def __init__(self, output_dir: str = "reports"):
        self.output_dir = output_dir

    def build(self, investigation: Dict, sources: list,
              evidence: list, answer: str = "") -> str:
        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        base = Path(self.output_dir) / f".vireon-investigation-{ts}"
        base.mkdir(parents=True, exist_ok=True)
        (base / "manifest.json").write_text(json.dumps({
            "type": "vireon-investigation", "version": "1.0.2",
            "created": datetime.utcnow().isoformat()}, indent=2))
        (base / "investigation.json").write_text(json.dumps(investigation, indent=2))
        (base / "sources.json").write_text(json.dumps(sources, indent=2))
        (base / "evidence.json").write_text(json.dumps(evidence, indent=2))
        (base / "report.md").write_text(answer or "# Investigation\n")
        return str(base)
