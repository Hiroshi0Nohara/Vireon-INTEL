"""Bundled Tor supervision (Gold Master Pass 1).

Launches the bundled `bin/tor/tor.exe` (fallback `bin/tor.exe`, then a
system `tor` on PATH for non-Windows dev hosts) with:
  * a dynamically chosen free local SocksPort,
  * `SocksPort 127.0.0.1:<port> IsolateSOCKSAuth`,
  * `GeoIPFile`/`GeoIPv6File` when `bin/data/geoip{,6}` are present,
* asynchronous stdout bootstrap parsing ("Bootstrapped X%") that never
  blocks callers, and a structured `get_health()` (TorHealth) dict.

Per-domain circuit pinning is deterministic:
`socks5h://vireon_<sha256(host)[:12]>_<epoch>:x@127.0.0.1:<port>` —
`rotate_circuit(host)` bumps the epoch for a fresh circuit. An external
Tor SOCKS5 endpoint can be toggled in instead (`external_socks=host:port`),
in which case nothing is launched.
"""

import logging

log = logging.getLogger(__name__)

import asyncio
import hashlib
import re
import shutil
import socket
import tempfile
import time
from pathlib import Path
from typing import Dict, Optional

REPO_ROOT = Path(__file__).resolve().parent
TOR_EXE_CANDIDATES = [REPO_ROOT / "bin" / "tor" / "tor.exe",
                      REPO_ROOT / "bin" / "tor.exe",
                      # Arti (Rust Tor; 2.7.0 by Oct 2026) exposes the same
                      # SOCKS interface and is a drop-in alternative binary.
                      # C Tor stays preferred while Arti's client onion
                      # service support finishes maturing (congestion
                      # control still experimental upstream).
                      REPO_ROOT / "bin" / "tor" / "arti.exe",
                      REPO_ROOT / "bin" / "arti.exe"]
GEOIP_PATH = REPO_ROOT / "bin" / "data" / "geoip"
GEOIP6_PATH = REPO_ROOT / "bin" / "data" / "geoip6"

_BOOTSTRAP_RE = re.compile(r"Bootstrapped\s+(\d+)%")


class TorUnavailableError(RuntimeError):
    """Raised when the bundled tor binary cannot be started."""


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def circuit_username(host: str, epoch: int = 0) -> str:
    digest = hashlib.sha256((host or "").lower().encode()).hexdigest()[:12]
    return f"vireon_{digest}_{int(epoch)}"


def circuit_proxy_url(host: str, epoch: int = 0, port: int = 9050) -> str:
    h = (host or "").lower()
    if "://" in h:
        h = h.split("://", 1)[1].split("/")[0].split(":")[0]
    return f"socks5h://{circuit_username(h, epoch)}:x@127.0.0.1:{int(port)}"


def resolve_tor_exe(explicit: Optional[str] = None) -> Optional[str]:
    if explicit:
        return explicit if Path(explicit).exists() else None
    for cand in TOR_EXE_CANDIDATES:
        if cand.exists():
            return str(cand)
    return shutil.which("tor")


def build_torrc(port: int, data_dir: str,
                geoip: Optional[str] = None, geoip6: Optional[str] = None) -> str:
    lines = [
        f"SocksPort 127.0.0.1:{int(port)} IsolateSOCKSAuth",
        "SocksTimeout 30",
        "ConnLimit 60",
        f"DataDirectory {data_dir}",
        "Log notice stdout",
    ]
    if geoip and Path(geoip).exists():
        lines.append(f"GeoIPFile {geoip}")
    if geoip6 and Path(geoip6).exists():
        lines.append(f"GeoIPv6File {geoip6}")
    return "\n".join(lines) + "\n"


class TorManager:
    """Supervises one bundled Tor process; external-mode toggle supported."""

    def __init__(self, tor_exe: Optional[str] = None, socks_port: int = 0,
                 external_socks: Optional[str] = None,
                 geoip: Optional[str] = None, geoip6: Optional[str] = None):
        self.tor_exe = resolve_tor_exe(tor_exe)
        self.external_socks = external_socks  # e.g. "127.0.0.1:9050"
        self.socks_port = int(socks_port) or pick_free_port()
        if external_socks:
            try:
                self.socks_port = int(external_socks.rsplit(":", 1)[1])
            except Exception:
                log.debug("suppressed exception (law-4c)", exc_info=True)
        self.geoip = geoip or (str(GEOIP_PATH) if GEOIP_PATH.exists() else None)
        self.geoip6 = geoip6 or (str(GEOIP6_PATH) if GEOIP6_PATH.exists() else None)
        self.process: Optional[asyncio.subprocess.Process] = None
        self.bootstrap_pct = 0
        self.last_success: Optional[float] = None
        self.latency_ms: Optional[float] = None
        self._epochs: Dict[str, int] = {}
        self._watcher: Optional[asyncio.Task] = None
        self._tmpdir: Optional[str] = None
        self._started_at: Optional[float] = None

    # -- lifecycle ------------------------------------------------------------
    async def start(self, timeout: float = 60.0) -> bool:
        if self.external_socks:
            ok = await self._probe_socks()
            self.process_state = "external"
            return ok
        if not self.tor_exe:
            raise TorUnavailableError(
                "no Tor executable: expected bin/tor/tor.exe, bin/tor.exe, "
                "or `tor` on PATH")
        self._tmpdir = tempfile.mkdtemp(prefix="vireon-tor-")
        torrc = Path(self._tmpdir) / "torrc"
        torrc.write_text(build_torrc(self.socks_port, self._tmpdir,
                                     self.geoip, self.geoip6), encoding="utf-8")
        self.process = await asyncio.create_subprocess_exec(
            self.tor_exe, "-f", str(torrc),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        self._started_at = time.time()
        self._watcher = asyncio.create_task(self._watch_bootstrap())
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.bootstrap_pct >= 100 and await self._probe_socks():
                self.last_success = time.time()
                return True
            if self.process.returncode is not None:
                raise TorUnavailableError(
                    f"tor exited early with code {self.process.returncode}")
            await asyncio.sleep(0.25)
        return self.bootstrap_pct >= 100

    async def _watch_bootstrap(self) -> None:
        assert self.process and self.process.stdout
        try:
            async for raw in self.process.stdout:
                line = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else str(raw)
                m = _BOOTSTRAP_RE.search(line)
                if m:
                    self.bootstrap_pct = int(m.group(1))
                    if self.bootstrap_pct >= 100:
                        self.last_success = time.time()
        except (asyncio.CancelledError, Exception):
            log.debug("suppressed exception (law-4c)", exc_info=True)

    async def _probe_socks(self) -> bool:
        start = time.time()
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection("127.0.0.1", self.socks_port), timeout=3)
            writer.close()
            await writer.wait_closed()
            self.latency_ms = round((time.time() - start) * 1000, 1)
            self.last_success = time.time()
            return True
        except Exception:
            return False

    async def stop(self) -> None:
        if self._watcher:
            self._watcher.cancel()
            self._watcher = None
        if self.process and self.process.returncode is None:
            try:
                self.process.terminate()
                await asyncio.wait_for(self.process.wait(), timeout=5)
            except Exception:
                try:
                    self.process.kill()
                except Exception:
                    log.debug("suppressed exception (law-4c)", exc_info=True)
        self.process = None

    # -- circuit pinning ---------------------------------------------------------
    def proxy_for(self, host: str) -> str:
        return circuit_proxy_url(host, self._epochs.get((host or "").lower(), 0),
                                 self.socks_port)

    def rotate_circuit(self, host: str) -> int:
        """Bump a host's circuit epoch (fresh Tor circuit on next request)."""
        key = (host or "").lower()
        self._epochs[key] = self._epochs.get(key, 0) + 1
        return self._epochs[key]

    def circuit_epoch(self, host: str) -> int:
        return self._epochs.get((host or "").lower(), 0)

    # -- health ------------------------------------------------------------------
    def get_health(self) -> Dict:
        if self.external_socks:
            state = "external"
        elif self.process is None:
            state = "absent" if not self.tor_exe else "stopped"
        elif self.process.returncode is not None:
            state = "exited"
        elif self.bootstrap_pct >= 100:
            state = "running"
        else:
            state = "bootstrapping"
        return {
            "process_state": state,
            "bootstrap_pct": self.bootstrap_pct,
            "socks_available": bool(self.last_success),
            "socks_port": self.socks_port,
            "external": bool(self.external_socks),
            "last_success": self.last_success,
            "active_circuits": len(self._epochs),
            "latency_ms": self.latency_ms,
            "tor_exe": self.tor_exe,
            "started_at": self._started_at,
        }

    # sync convenience for non-async callers (CLI/tests)
    def health(self) -> Dict:
        return self.get_health()
