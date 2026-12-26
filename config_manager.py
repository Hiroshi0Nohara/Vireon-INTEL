"""Plain-JSON configuration + provider registry + seed directory (Pass 1).

Contract (blueprint law 3 — zero security bloat by design):
  * ALL configuration lives in plain local `data/config.json`.
    No encryption, no OS keyrings, no passwords, no login walls.
  * Saves are ATOMIC: write to a temp file in the same directory, fsync,
    then `os.replace` — a crash mid-write can never corrupt the live config.
  * `data/seeds.json` is NEVER overwritten or truncated by loads; user
    additions merge into the existing file (dedupe by URL).
"""

import logging

log = logging.getLogger(__name__)

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent
DATA_DIR = REPO_ROOT / "data"
CONFIG_PATH = DATA_DIR / "config.json"
SEEDS_PATH = DATA_DIR / "seeds.json"
MODELS_DIR = REPO_ROOT / "models"
BLINK_8M_DIR = MODELS_DIR / "blink-8M"
GOLD_DB_PATH = DATA_DIR / "vireon.db"
TOR_EXE_CANDIDATES = [REPO_ROOT / "bin" / "tor" / "tor.exe", REPO_ROOT / "bin" / "tor.exe"]
GEOIP_PATH = REPO_ROOT / "bin" / "data" / "geoip"
GEOIP6_PATH = REPO_ROOT / "bin" / "data" / "geoip6"

ROLES = ("planner", "synthesizer", "fallback")


def _atomic_write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp",
                                    dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            log.debug("suppressed exception (law-4c)", exc_info=True)
        raise


@dataclass
class Provider:
    """One OpenAI-compatible provider entry (role-ordered failover)."""
    name: str
    base_url: str = "https://openrouter.ai/api/v1"
    api_key: str = ""
    model: str = "deepseek/deepseek-r1-0528:free"
    context_window: int = 32768
    output_reserve: int = 4096
    temperature: float = 0.2
    timeout_sec: float = 60.0
    role: str = "synthesizer"          # planner | synthesizer | fallback
    priority: int = 100                # lower wins within a role
    enabled: bool = True

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict) -> "Provider":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in (data or {}).items() if k in known})


class ConfigManager:
    """Loads/saves plain data/config.json atomically; provider registry."""

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = Path(config_path) if config_path else CONFIG_PATH
        self.providers: List[Provider] = []
        self.settings: Dict = {}
        self.load()

    # -- persistence ---------------------------------------------------------
    def load(self) -> Dict:
        if self.config_path.exists():
            try:
                data = json.loads(self.config_path.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        else:
            data = {}
        self.settings = {k: v for k, v in data.items() if k != "providers"}
        self.providers = [Provider.from_dict(p) for p in data.get("providers", [])]
        return data

    def save(self) -> None:
        payload = {
            "providers": [p.to_dict() for p in self.providers],
            **self.settings,
        }
        _atomic_write_json(self.config_path, payload)

    # -- provider registry ------------------------------------------------------
    def add_provider(self, provider: Provider) -> Provider:
        self.providers = [p for p in self.providers if p.name != provider.name]
        if provider.role not in ROLES:
            provider.role = "synthesizer"
        self.providers.append(provider)
        self.save()
        return provider

    def get_provider(self, name: str) -> Optional[Provider]:
        for p in self.providers:
            if p.name == name:
                return p
        return None

    def remove_provider(self, name: str) -> bool:
        before = len(self.providers)
        self.providers = [p for p in self.providers if p.name != name]
        if len(self.providers) != before:
            self.save()
            return True
        return False

    def ordered_providers(self, role: Optional[str] = None) -> List[Provider]:
        """Enabled providers, role-filtered, priority-ordered (failover order)."""
        pool = [p for p in self.providers if p.enabled]
        if role:
            pool = [p for p in pool if p.role == role]
        return sorted(pool, key=lambda p: (p.priority, p.name))

    def provider_for_role(self, role: str) -> Optional[Provider]:
        ordered = self.ordered_providers(role)
        if ordered:
            return ordered[0]
        return self.ordered_providers("fallback")[0] if self.ordered_providers("fallback") else None


class SeedManager:
    """Seed directory over data/seeds.json — read-never-clobbers contract.

    File shape: {"seeds": [{"url", "tier", "priority", "name"?}, ...],
                 "count": int, "generated_from": str}
    `load_seeds` is strictly read-only. `add_seeds` merges new entries into
    the existing file atomically (dedupe by URL) and never truncates.
    """

    def __init__(self, seeds_path: Optional[str] = None):
        self.seeds_path = Path(seeds_path) if seeds_path else SEEDS_PATH

    def load_seeds(self, tier: Optional[str] = None) -> List[Dict]:
        if not self.seeds_path.exists():
            return []
        try:
            data = json.loads(self.seeds_path.read_text(encoding="utf-8"))
        except Exception:
            return []
        seeds = data.get("seeds", []) if isinstance(data, dict) else data
        out = [s for s in seeds if isinstance(s, dict) and s.get("url")]
        if tier:
            out = [s for s in out if s.get("tier") == tier]
        return sorted(out, key=lambda s: (s.get("priority", 100), s.get("url", "")))

    def add_seeds(self, new_seeds: List[Dict]) -> Dict:
        """Merge user seeds into seeds.json without clobbering existing ones."""
        if self.seeds_path.exists():
            try:
                data = json.loads(self.seeds_path.read_text(encoding="utf-8"))
                existing = data.get("seeds", []) if isinstance(data, dict) else data
                meta = {k: v for k, v in (data.items() if isinstance(data, dict) else [])
                        if k != "seeds"}
            except Exception:
                existing, meta = [], {}
        else:
            existing, meta = [], {}
        by_url = {s.get("url"): s for s in existing if isinstance(s, dict)}
        added = 0
        for s in new_seeds or []:
            url = (s or {}).get("url")
            if not url or url in by_url:
                continue
            entry = dict(s)
            entry.setdefault("tier", "user")
            entry.setdefault("priority", 50)
            by_url[url] = entry
            added += 1
        merged = sorted(by_url.values(),
                        key=lambda s: (s.get("priority", 100), s.get("url", "")))
        payload = {**meta, "seeds": merged, "count": len(merged)}
        _atomic_write_json(self.seeds_path, payload)
        return {"added": added, "total": len(merged)}


def generate_seeds_file(source_txt: Optional[str] = None,
                        seeds_path: Optional[str] = None) -> Dict:
    """One-time build of data/seeds.json from a plain-text onion list.
    Validates v3 checksums; NEVER called implicitly at runtime."""
    from entities_dedup import is_valid_v3_onion, onion_host
    src = Path(source_txt) if source_txt else (
        REPO_ROOT / "attached_assets" / "onion web sites links.txt")
    target = Path(seeds_path) if seeds_path else SEEDS_PATH
    seen = {}
    if src.exists():
        for line in src.read_text(encoding="utf-8", errors="ignore").splitlines():
            for token in line.replace(",", " ").split():
                token = token.strip().strip("<>\"'")
                if ".onion" not in token:
                    continue
                host = onion_host(token)
                if is_valid_v3_onion(host) and host not in seen:
                    seen[host] = {"url": f"http://{host}/", "tier": "seed",
                                  "priority": 100 + len(seen)}
    seeds = sorted(seen.values(), key=lambda s: s["priority"])
    _atomic_write_json(target, {
        "seeds": seeds, "count": len(seeds),
        "generated_from": str(src),
        "note": "Generated 2026-12-26 from attached_assets seed list; "
                "checksum-valid v3 only. User additions merge, never overwrite.",
    })
    return {"count": len(seeds), "path": str(target)}
