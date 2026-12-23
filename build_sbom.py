#!/usr/bin/env python3
"""
Vireon-INTEL SBOM + Third-Party Manifest + dependency pinning generator.

Blueprint §100 (third-party license governance), §101 (dependency pinning),
§102 (SBOM), §119 (release packaging). Produces:
  - sbom.json        : machine-readable software bill of materials (CycloneDX-ish)
  - THIRD_PARTY_MANIFEST.json : upstream-project license/commercial-use audit
  - requirements.lock.txt      : pinned (resolved) Python dependency versions

Run:  python build_sbom.py
Outputs into dist/vireon-intel-<version>/ for the CD, and into the repo root.
"""

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION = "1.0.2"

# Upstream architectural references and their license status (Blueprint §3, §100).
# These are *inputs* (selectively reimplemented), not vendored dependencies.
THIRD_PARTY = [
    {"name": "Robin", "repo": "https://github.com/apurvsinghgautam/robin",
     "license": "GPL-3.0", "role": "architectural-reference", "commercial_ok": "review/clean-room"},
    {"name": "Scira", "repo": "https://github.com/zaidmukaddam/scira",
     "license": "MIT", "role": "architectural-reference", "commercial_ok": True},
    {"name": "Perplexica/Vane", "repo": "https://github.com/BunsDev/perplexica-search-engine-ai",
     "license": "MIT", "role": "architectural-reference", "commercial_ok": True},
    {"name": "Crawl4AI", "repo": "https://github.com/unclecode/crawl4ai",
     "license": "Apache-2.0", "role": "optional-integration", "commercial_ok": True},
    {"name": "Browser Use", "repo": "https://github.com/browser-use/browser-use",
     "license": "Apache-2.0", "role": "architectural-reference", "commercial_ok": True},
    {"name": "Cua", "repo": "https://github.com/trycua/cua",
     "license": "Apache-2.0", "role": "architectural-reference", "commercial_ok": True},
    {"name": "OnionScan", "repo": "https://github.com/s-rah/onionscan",
     "license": "GPL-3.0", "role": "architectural-reference", "commercial_ok": "review/clean-room"},
]

# Key Python packages actually used (from requirements).
CORE_PACKAGES = [
    "flask", "flask-cors", "werkzeug", "jinja2", "requests", "aiohttp",
    "aiohttp-socks", "httpx", "urllib3", "beautifulsoup4", "lxml", "html5lib",
    "stem", "PySocks", "openai", "anthropic", "google-generativeai",
    "tldextract", "dnspython", "validators", "phonenumbers", "reportlab",
    "markdown", "playwright", "selenium", "aiosqlite", "python-dotenv",
    "pytest", "certifi", "psutil",
]


def get_installed_versions() -> dict:
    versions = {}
    try:
        out = subprocess.run([sys.executable, "-m", "pip", "list", "--format=json"],
                             capture_output=True, text=True, timeout=60).stdout
        for pkg in json.loads(out):
            versions[pkg["name"].lower()] = pkg["version"]
    except Exception:
        pass
    return versions


def build():
    versions = get_installed_versions()

    components = []
    for pkg in CORE_PACKAGES:
        v = versions.get(pkg.lower(), "unresolved")
        components.append({
            "type": "library",
            "name": pkg,
            "version": v,
            "purl": f"pkg:pypi/{pkg}@{v}" if v != "unresolved" else None,
        })

    sbom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.4",
        "serialNumber": f"urn:uuid:vireon-{VERSION}",
        "metadata": {
            "component": {"type": "application", "name": "vireon-intel",
                          "version": VERSION},
            "timestamp": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "components": components,
    }

    manifest = {
        "product": "Vireon-INTEL",
        "version": VERSION,
        "generated": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": "Upstream projects are architectural references / selectively "
                "reimplemented capabilities, NOT vendored dependencies. "
                "Licenses recorded for governance per Blueprint §100.",
        "third_party": THIRD_PARTY,
        "python_packages": [{"name": p, "version": versions.get(p.lower(), "unresolved")}
                            for p in CORE_PACKAGES],
    }

    lock_lines = [f"# Vireon-INTEL dependency lock (generated {datetime.utcnow().date()})",
                  f"# Python {sys.version.split()[0]}"]
    for p in sorted(CORE_PACKAGES, key=str.lower):
        v = versions.get(p.lower())
        lock_lines.append(f"{p}=={v}" if v else f"{p}  # unresolved")
    lock = "\n".join(lock_lines) + "\n"

    # Write to repo + dist
    outputs = {}
    for name, data in [("sbom.json", json.dumps(sbom, indent=2)),
                       ("THIRD_PARTY_MANIFEST.json", json.dumps(manifest, indent=2))]:
        (ROOT / name).write_text(data)
        outputs[name] = str(ROOT / name)
    (ROOT / "requirements.lock.txt").write_text(lock)
    outputs["requirements.lock.txt"] = str(ROOT / "requirements.lock.txt")

    # Also into dist if present
    dist = ROOT / "dist" / f"vireon-intel-{VERSION}"
    if dist.exists():
        (dist / "sbom.json").write_text(json.dumps(sbom, indent=2))
        (dist / "THIRD_PARTY_MANIFEST.json").write_text(json.dumps(manifest, indent=2))
        (dist / "requirements.lock.txt").write_text(lock)
        outputs.update({"dist/sbom.json": str(dist / "sbom.json"),
                        "dist/THIRD_PARTY_MANIFEST.json": str(dist / "THIRD_PARTY_MANIFEST.json"),
                        "dist/requirements.lock.txt": str(dist / "requirements.lock.txt")})

    for k, v in outputs.items():
        print(f"wrote {k} ({os.path.getsize(v)} bytes)")
    return outputs


if __name__ == "__main__":
    build()
