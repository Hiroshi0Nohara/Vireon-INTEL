"""
Hidden-service telemetry probe (deep hidden-service intelligence, wired into
the core). Validates v3 addresses natively, fetches + parses descriptors, and
live-probes over Tor. Degrades gracefully with structured results.
"""

import asyncio
import logging
import re
import time
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

try:
    import aiohttp
    _HAS_AIOHTTP = True
except Exception:
    _HAS_AIOHTTP = False

from core.tor.v3_address import address_checksum_ok, address_parts, onion_address, parse_descriptor


class HiddenServiceProbe:
    def __init__(self, proxy_host=None, proxy_port=None, control_port=None, timeout=30.0):
        self.proxy_host = proxy_host or "127.0.0.1"
        self.proxy_port = proxy_port or 9050
        self.control_port = control_port or 9051
        self.timeout = timeout
        self._session = None

    def validate_address(self, address):
        addr = (address or "").strip().lower()
        try:
            ok = address_checksum_ok(addr)
            parts = address_parts(addr)
            return {"valid": ok, "address": addr, "version": parts["version"],
                    "pubkey_hex": parts["pubkey"].hex(), "checksum_hex": parts["checksum"].hex()}
        except Exception as exc:
            return {"valid": False, "address": addr, "error": str(exc)}

    def derive_address(self, identity_pubkey):
        return onion_address(identity_pubkey)

    async def _get_session(self):
        if self._session is None:
            if not _HAS_AIOHTTP:
                return None
            connector = None
            try:
                from aiohttp_socks import ProxyConnector
                connector = ProxyConnector.from_url(f"socks5://{self.proxy_host}:{self.proxy_port}")
            except Exception:
                connector = None
            self._session = aiohttp.ClientSession(connector=connector,
                                                  timeout=aiohttp.ClientTimeout(total=self.timeout))
        return self._session

    async def fetch_descriptor(self, address):
        result = self.validate_address(address)
        if not result["valid"]:
            result.update({"descriptor": None, "available": False, "reason": "invalid v3 address"})
            return result
        session = await self._get_session()
        if session is None:
            return {**result, "descriptor": None, "available": False, "reason": "aiohttp unavailable"}
        host = address.rstrip("/").lower()
        url = f"http://{host}/tor/hs/3/{host[:-6]}"
        try:
            async with session.get(url, timeout=self.timeout) as resp:
                if resp.status != 200:
                    return {**result, "descriptor": None, "available": False,
                            "reason": f"HTTP {resp.status} from HSDir"}
                raw = await resp.text()
                return {**result, "available": True, "descriptor_raw_length": len(raw),
                        "descriptor": parse_descriptor(raw)}
        except Exception as exc:
            return {**result, "descriptor": None, "available": False, "reason": f"fetch failed: {exc}"}

    async def live_http_probe(self, url):
        session = await self._get_session()
        if session is None:
            return {"available": False, "reason": "aiohttp unavailable"}
        start = time.time()
        try:
            async with session.get(url, timeout=self.timeout, allow_redirects=True) as resp:
                text = ""
                try:
                    text = await resp.text()
                except Exception:
                    pass
                m = re.search(r"<title[^>]*>(.*?)</title>", text[:200000], re.I | re.S)
                return {"available": True, "url": url, "status_code": resp.status,
                        "latency_ms": round((time.time()-start)*1000, 1),
                        "content_length": len(text),
                        "title": (m.group(1).strip()[:200] if m else ""),
                        "final_url": str(resp.url)}
        except Exception as exc:
            return {"available": False, "reason": f"probe failed: {exc}"}

    async def probe(self, address):
        addr = (address or "").strip().lower()
        if not addr:
            return {"available": False, "reason": "empty address"}
        https_url = addr if addr.startswith("http") else f"http://{addr}"
        out = self.validate_address(https_url)
        out["address"] = addr
        try:
            desc = await self.fetch_descriptor(addr)
            out["descriptor_available"] = desc.get("available", False)
            out["descriptor_reason"] = desc.get("reason", "")
            if desc.get("descriptor"):
                out["descriptor"] = desc["descriptor"]
        except Exception as exc:
            out["descriptor_available"] = False
            out["descriptor_reason"] = str(exc)
        try:
            out["page"] = await self.live_http_probe(https_url)
        except Exception as exc:
            out["page"] = {"available": False, "reason": str(exc)}
        out["available"] = out.get("descriptor_available", False) or out.get("page", {}).get("available", False)
        return out

    async def close(self):
        if self._session:
            try:
                await self._session.close()
            except Exception:
                pass
            self._session = None
