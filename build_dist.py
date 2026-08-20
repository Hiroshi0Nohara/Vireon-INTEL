#!/usr/bin/env python3
"""
Vireon-INTEL distribution builder.

Assembles a self-contained, turnkey `dist/vireon-intel-<version>/` folder — the
deployable CD copy — plus a `-cd.zip` archive and a `SHA256SUMS` integrity
manifest. It contains the app source, templates, static assets, native library,
C# solution, schemas, OpenAPI spec, installers, systemd/gunicorn configs, docs,
LICENSE, and a freshly seed-provisioned SQLite database, so first boot needs no
setup and no edits.

Usage:  python build_dist.py
"""

import hashlib
import os
import shutil
import sys
import zipfile
from pathlib import Path

VERSION = "1.0.2"
ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
OUT = DIST / f"vireon-intel-{VERSION}"
ZIP = DIST / f"vireon-intel-{VERSION}-cd.zip"
MANIFEST = OUT / "MANIFEST.json"
SHAFILE = DIST / "SHA256SUMS"

INCLUDE_DIRS = ["core", "utils", "api", "static", "templates", "attached_assets",
                "deploy", "schemas", "native"]
INCLUDE_FILES = [
    "app.py", "main.py", "config.py", "config.json", "models.py",
    "requirements.txt", "requirements_windows.txt", "requirements_windows_8.txt",
    "requirements_crawl4ai.txt", "pyproject.toml", "setup.py",
    "install_windows.bat", "install_windows_8.bat", "install_windows_8_minimal.bat",
    "run_windows.bat", "install_linux.sh", "run_linux.sh", "build_win.bat",
    "VireonIntel.sln", "VireonIntel.Models.csproj", "VireonIntel.Services.csproj",
    "VireonIntel.Desktop.csproj", "LICENSE", "README.md", "ARCHITECTURE.md",
    "DEPLOYMENT.md", "CHANGELOG.md", "SECURITY.md", "verify_install.py",
    "live_field_test.py",
    ".gitignore", "push_to_github.sh",
]

EXCLUDE_DIR_NAMES = {"__pycache__", ".git", "node_modules", ".venv", "venv",
                     "new_onion_sites_html", "dist"}


def wipe(p):
    if p.exists():
        shutil.rmtree(p)


def copy_tree(src: Path, dst: Path):
    for child in src.rglob("*"):
        if child.is_dir():
            continue
        if EXCLUDE_DIR_NAMES & set(child.parts):
            continue
        if child.name == ".gitkeep":
            continue
        rel = child.relative_to(src)
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(child, target)


def provision_db():
    sys.path.insert(0, str(ROOT))
    db_path = OUT / "data" / "vireon_intel.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    from utils.database import init_db_sync
    init_db_sync(str(db_path))
    from core.data.seed_loader import SeedLoader
    res = SeedLoader(str(db_path)).load_bundled_seedlist()
    print(f"DB provisioned: {res}")
    return db_path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest():
    files = []
    for p in sorted(OUT.rglob("*")):
        if p.is_file():
            files.append({"path": str(p.relative_to(OUT)).replace("\\", "/"),
                          "size": p.stat().st_size,
                          "sha256": sha256(p)})
    MANIFEST.write_text(__import__("json").dumps(
        {"product": "Vireon-INTEL", "version": VERSION,
         "build": "final-cd", "files": files}, indent=2), encoding="utf-8")


def main():
    wipe(DIST)
    OUT.mkdir(parents=True, exist_ok=True)

    for d in INCLUDE_DIRS:
        src = ROOT / d
        if src.exists():
            copy_tree(src, OUT / d)
            print(f"copied {d}/")
    for f in INCLUDE_FILES:
        src = ROOT / f
        if src.exists():
            shutil.copy2(src, OUT / f)
            print(f"copied {f}")

    for d in ("data", "logs", "reports", "screenshots", "temp"):
        (OUT / d).mkdir(exist_ok=True)

    provision_db()
    build_manifest()

    (OUT / "QUICKSTART.txt").write_text(
        "Vireon-INTEL v%s\n\nLINUX:\n  chmod +x install_linux.sh run_linux.sh\n"
        "  ./install_linux.sh\n  ./run_linux.sh        # -> http://localhost:5000\n\n"
        "WINDOWS:\n  install_windows.bat\n  run_windows.bat     # -> http://localhost:5000\n\n"
        "Pre-provisioned with 340+ onion seeds and full schema. Tor is optional.\n"
        "Desktop client: build_win.bat (requires .NET 8 SDK).\n"
        "Verify install: python verify_install.py\n" % VERSION)

    # Zip (excluding SHA256SUMS which lives outside the folder)
    n = 0
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for p in OUT.rglob("*"):
            if p.is_file() and p.name != "SHA256SUMS":
                z.write(p, os.path.join(OUT.name, str(p.relative_to(OUT))))
                n += 1
    # Integrity manifest for the archive contents
    with open(SHAFILE, "w") as f:
        for p in sorted(OUT.rglob("*")):
            if p.is_file():
                rel = f"{OUT.name}/{p.relative_to(OUT)}".replace("\\", "/")
                f.write(f"{sha256(p)}  {rel}\n")
        f.write(f"{sha256(ZIP)}  {ZIP.name}\n")

    total = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    print(f"\nBuilt {OUT}")
    print(f"Zip: {ZIP} ({os.path.getsize(ZIP)/1024/1024:.2f} MB, {n} files)")
    print(f"Uncompressed: {total/1024/1024:.2f} MB")
    print(f"Manifest: {MANIFEST}")


if __name__ == "__main__":
    main()
