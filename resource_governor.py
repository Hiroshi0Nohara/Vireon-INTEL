"""Resource governor + disk telemetry (Gold Master Pass 3a).

Enforces the blueprint hardware invariants for the Ryzen 7 PRO 5850U /
16 GB reference machine via `psutil`:
  * Active Balanced Mode:        RSS <= 4.5 GB, sustained CPU <= 65%
  * Background Always-Warm Mode: RSS <= 2.5 GB, sustained CPU <= 30%,
                                 battery throttle when unplugged

`assess()` returns a proceed/throttle/pause decision the acquisition
loop can honour (`workers_hint`). Disk telemetry breaks `data/` down by
role (db / snapshots / cache / exports / other + free space), and the
retention policy is WARNING-ONLY: it reports pressure and candidate
sizes but NEVER silently deletes evidence.

The sampler is injectable (`sampler()` -> dict) for deterministic tests;
production uses psutil. Missing psutil degrades to a no-op sampler
(bounds reported as unknown, action always "proceed" with a reason).
"""

import logging

log = logging.getLogger(__name__)

import os
import time
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional


@dataclass
class ModeCaps:
    rss_gb: float
    cpu_pct: float


MODES: Dict[str, ModeCaps] = {
    "active": ModeCaps(rss_gb=4.5, cpu_pct=65.0),
    "background": ModeCaps(rss_gb=2.5, cpu_pct=30.0),
}

# Named retention profiles (blueprint retention policies). WARNING-ONLY:
# profiles tune warning thresholds + operator guidance; the governor
# NEVER deletes, truncates, or vacuums evidence under any profile.
RETENTION_PROFILES: Dict[str, Dict] = {
    "Conservative":   {"free_warn_gb": 10.0, "db_warn_gb": 1.0,
                       "guidance": "export aggressively; keep >= 10GB free"},
    "Balanced":       {"free_warn_gb": 5.0,  "db_warn_gb": 2.0,
                       "guidance": "export cold investigations as the DB grows"},
    "Research-Heavy": {"free_warn_gb": 2.0,  "db_warn_gb": 5.0,
                       "guidance": "keep everything local; warn only near-full disk"},
    "Archive-First":  {"free_warn_gb": 1.0,  "db_warn_gb": 10.0,
                       "guidance": "archive bundles first; DB growth is expected"},
}
DEFAULT_RETENTION_PROFILE = "Balanced"

GB = 1024.0 ** 3


@dataclass
class ResourceState:
    mode: str
    action: str                      # proceed | throttle | pause
    rss_gb: Optional[float]
    cpu_pct: Optional[float]         # instantaneous system CPU
    cpu_sustained_pct: Optional[float]
    mem_pct: Optional[float]
    on_battery: bool
    battery_pct: Optional[int]
    disk_free_gb: Optional[float]
    caps: Dict
    reasons: List[str]


def _psutil_sampler() -> Dict:
    import psutil
    proc = psutil.Process()
    batt = psutil.sensors_battery()
    return {
        "rss_bytes": proc.memory_info().rss,
        "cpu_pct": psutil.cpu_percent(interval=None),
        "mem_pct": psutil.virtual_memory().percent,
        "on_battery": bool(batt and not batt.power_plugged),
        "battery_pct": int(batt.percent) if batt else None,
    }


class ResourceGovernor:
    def __init__(self, mode: str = "active", data_dir: str = "data",
                 sampler: Optional[Callable[[], Dict]] = None,
                 cpu_window: int = 6,
                 retention_profile: str = DEFAULT_RETENTION_PROFILE):
        self.mode = mode if mode in MODES else "active"
        self.retention_profile = (retention_profile
                                  if retention_profile in RETENTION_PROFILES
                                  else DEFAULT_RETENTION_PROFILE)
        self.data_dir = Path(data_dir)
        self._sampler = sampler or _psutil_sampler
        self._cpu_samples: deque = deque(maxlen=max(1, int(cpu_window)))
        # Prime psutil's non-blocking cpu_percent (first call returns 0.0).
        try:
            self._sampler()
        except Exception:
            log.debug("suppressed exception (law-4c)", exc_info=True)
        self._last_state: Optional[ResourceState] = None

    def set_mode(self, mode: str) -> str:
        if mode in MODES:
            self.mode = mode
        return self.mode

    @property
    def caps(self) -> ModeCaps:
        return MODES[self.mode]

    # -- sampling / assessment --------------------------------------------------
    def _disk_free_gb(self) -> Optional[float]:
        try:
            target = self.data_dir if self.data_dir.exists() else Path(".")
            return os.statvfs(str(target)).f_bavail * os.statvfs(str(target)).f_frsize / GB \
                if hasattr(os, "statvfs") else \
                _shutil_free_gb(target)
        except Exception:
            return None

    def assess(self) -> ResourceState:
        caps = self.caps
        reasons: List[str] = []
        sample: Dict = {}
        try:
            sample = self._sampler() or {}
        except Exception as exc:
            reasons.append(f"sampler unavailable: {type(exc).__name__}")
        cpu = sample.get("cpu_pct")
        if cpu is not None:
            self._cpu_samples.append(float(cpu))
        sustained = (sum(self._cpu_samples) / len(self._cpu_samples)
                     if self._cpu_samples else None)
        rss_gb = (sample["rss_bytes"] / GB) if sample.get("rss_bytes") else None
        mem_pct = sample.get("mem_pct")
        on_battery = bool(sample.get("on_battery"))
        battery_pct = sample.get("battery_pct")
        free_gb = self._disk_free_gb()

        action = "proceed"
        if rss_gb is not None and rss_gb > caps.rss_gb:
            action = "pause"
            reasons.append(f"rss {rss_gb:.2f}GB over {self.mode} cap {caps.rss_gb}GB")
        if mem_pct is not None and float(mem_pct) >= 92.0:
            action = "pause"
            reasons.append(f"system memory {mem_pct}% >= 92%")
        if action == "proceed" and sustained is not None and sustained > caps.cpu_pct:
            action = "throttle"
            reasons.append(f"sustained cpu {sustained:.1f}% over {self.mode} cap {caps.cpu_pct}%")
        if self.mode == "background" and on_battery and battery_pct is not None \
                and battery_pct < 30 and action == "proceed":
            action = "throttle"
            reasons.append(f"background battery throttle: {battery_pct}% unplugged")
        if free_gb is not None and free_gb < 1.0 and action == "proceed":
            action = "throttle"
            reasons.append(f"disk free critically low: {free_gb:.2f}GB")

        state = ResourceState(
            mode=self.mode, action=action, rss_gb=rss_gb,
            cpu_pct=float(cpu) if cpu is not None else None,
            cpu_sustained_pct=sustained,
            mem_pct=float(mem_pct) if mem_pct is not None else None,
            on_battery=on_battery, battery_pct=battery_pct,
            disk_free_gb=free_gb,
            caps={"rss_gb": caps.rss_gb, "cpu_pct": caps.cpu_pct},
            reasons=reasons)
        self._last_state = state
        return state

    def workers_hint(self, base_workers: int) -> int:
        """Worker count the acquisition loop should use right now."""
        state = self._last_state or self.assess()
        if state.action == "pause":
            return 0
        if state.action == "throttle":
            return max(1, int(base_workers) // 2)
        return int(base_workers)

    # -- disk telemetry ------------------------------------------------------------
    def telemetry(self) -> Dict:
        buckets = {"db_bytes": 0, "snapshots_bytes": 0, "cache_bytes": 0,
                   "exports_bytes": 0, "other_bytes": 0}
        total_files = 0
        root = self.data_dir
        if root.exists():
            for path in root.rglob("*"):
                if not path.is_file():
                    continue
                try:
                    size = path.stat().st_size
                except OSError:
                    continue
                total_files += 1
                parts = path.relative_to(root).parts
                name = path.name
                if name.startswith("vireon.db"):
                    buckets["db_bytes"] += size
                elif parts and parts[0] == "snapshots":
                    buckets["snapshots_bytes"] += size
                elif parts and parts[0] == "cache":
                    buckets["cache_bytes"] += size
                elif parts and parts[0] in ("exports", "backups"):
                    buckets["exports_bytes"] += size
                else:
                    buckets["other_bytes"] += size
        return {
            "data_dir": str(root),
            "total_files": total_files,
            "db_bytes": buckets["db_bytes"],
            "snapshots_bytes": buckets["snapshots_bytes"],
            "cache_bytes": buckets["cache_bytes"],
            "exports_bytes": buckets["exports_bytes"],
            "other_bytes": buckets["other_bytes"],
            "data_total_bytes": sum(buckets.values()),
            "free_space_gb": self._disk_free_gb(),
        }

    def set_retention_profile(self, name: str) -> str:
        if name in RETENTION_PROFILES:
            self.retention_profile = name
        return self.retention_profile

    def retention_profile_info(self) -> Dict:
        info = dict(RETENTION_PROFILES[self.retention_profile])
        info["name"] = self.retention_profile
        return info

    def retention_warnings(self, free_warn_gb: Optional[float] = None,
                           db_warn_gb: Optional[float] = None) -> List[str]:
        """WARNING-ONLY retention policy.

        Reports disk pressure under the active named profile
        (Conservative / Balanced / Research-Heavy / Archive-First);
        explicit thresholds override the profile. Deletion is a human
        decision. This method (and the whole governor) never deletes,
        truncates, or vacuums evidence silently — callers surface
        warnings to the operator.
        """
        profile = RETENTION_PROFILES[self.retention_profile]
        if free_warn_gb is None:
            free_warn_gb = profile["free_warn_gb"]
        if db_warn_gb is None:
            db_warn_gb = profile["db_warn_gb"]
        warnings: List[str] = []
        tel = self.telemetry()
        free_gb = tel["free_space_gb"]
        if free_gb is not None and free_gb < free_warn_gb:
            warnings.append(
                f"disk free space low: {free_gb:.2f}GB < {free_warn_gb}GB "
                f"(data total {tel['data_total_bytes'] / GB:.2f}GB) — "
                "review retention manually; nothing auto-deleted")
        db_gb = tel["db_bytes"] / GB
        if db_gb > db_warn_gb:
            warnings.append(
                f"database large: {db_gb:.2f}GB > {db_warn_gb}GB — "
                "consider exporting cold investigations; nothing auto-deleted")
        return warnings

    def health(self) -> Dict:
        state = self.assess()
        return {
            "state": asdict(state),
            "telemetry": self.telemetry(),
            "retention_warnings": self.retention_warnings(),
            "retention_profile": self.retention_profile_info(),
            "checked_at": time.time(),
        }


def _shutil_free_gb(target: Path) -> float:
    import shutil
    return shutil.disk_usage(str(target)).free / GB
