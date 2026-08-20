"""
Tor v3 hidden-service address derivation and descriptor parsing (native,
in-process; no external onionscan binary).

Base32 is accelerated by the native vireon_native library when present,
with a pure-Python fallback so the module is self-contained.
"""

import hashlib
import re
from typing import Dict, Any, List, Optional

_ONION_VERSION = b"\x03"
_PUBKEY_LEN = 32
_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"


def _native_base32_encode(data: bytes) -> Optional[str]:
    try:
        from core.native import native_b32_encode
        return native_b32_encode(data)
    except Exception:
        return None


def _native_base32_decode(text: str) -> Optional[bytes]:
    try:
        from core.native import native_b32_decode
        return native_b32_decode(text)
    except Exception:
        return None


def base32_encode(data: bytes) -> str:
    n = _native_base32_encode(data)
    if n is not None:
        return n
    value = bits = 0
    out = []
    for byte in data:
        value = (value << 8) | byte
        bits += 8
        while bits >= 5:
            out.append(_ALPHABET[(value >> (bits - 5)) & 0x1F])
            bits -= 5
    if bits > 0:
        out.append(_ALPHABET[(value << (5 - bits)) & 0x1F])
    return "".join(out)


def base32_decode(text: str) -> bytes:
    n = _native_base32_decode(text)
    if n is not None:
        return n
    text = text.strip().upper().rstrip("=")
    value = bits = 0
    out = bytearray()
    for ch in text:
        idx = _ALPHABET.index(ch)
        value = (value << 5) | idx
        bits += 5
        if bits >= 8:
            out.append((value >> (bits - 8)) & 0xFF)
            bits -= 8
    return bytes(out)


def onion_address(identity_pubkey: bytes) -> str:
    if not identity_pubkey or len(identity_pubkey) != _PUBKEY_LEN:
        raise ValueError(f"identity pubkey must be {_PUBKEY_LEN} bytes")
    checksum = hashlib.sha3_256(
        b".onion checksum" + identity_pubkey + _ONION_VERSION).digest()[:2]
    return base32_encode(identity_pubkey + checksum + _ONION_VERSION).lower() + ".onion"


def address_parts(address: str) -> Dict[str, Any]:
    host = (address or "").strip().lower()
    if host.endswith(".onion"):
        host = host[:-6]
    if len(host) != 56:
        raise ValueError("v3 onion addresses are exactly 56 base32 chars")
    raw = base32_decode(host)
    if len(raw) != _PUBKEY_LEN + 3:
        raise ValueError("decoded payload length mismatch")
    return {"address": host + ".onion", "pubkey": raw[:_PUBKEY_LEN],
            "checksum": raw[_PUBKEY_LEN:_PUBKEY_LEN + 2], "version": raw[_PUBKEY_LEN + 2]}


def address_checksum_ok(address: str) -> bool:
    try:
        parts = address_parts(address)
    except Exception:
        return False
    if parts["version"] != _ONION_VERSION[0]:
        return False
    expected = hashlib.sha3_256(
        b".onion checksum" + parts["pubkey"] + _ONION_VERSION).digest()[:2]
    return expected == parts["checksum"]


def pubkey_from_address(address: str) -> bytes:
    return address_parts(address)["pubkey"]


_HEADERS = ("hs-descriptor", "descriptor-lifetime", "descriptor-signing-key-cert",
            "revision-counter", "superencrypted", "signature")
_HEADER_RE = re.compile(r"^(?P<key>[a-z-]+)\s*(?P<val>.*)$")
_BEGIN_CERT_RE = re.compile(r"^-----BEGIN")
_END_CERT_RE = re.compile(r"^-----END")


def parse_descriptor(text: str) -> Dict[str, Any]:
    result = {"version": None, "lifetime": None, "revision_counter": None,
              "descriptor_signing_key": None, "superencrypted": None, "signature": None,
              "unknown_fields": [], "intro_points": [], "valid": False}
    if not text:
        return result
    lines = text.splitlines()
    i, n = 0, len(lines)

    def is_header(line):
        m = _HEADER_RE.match(line)
        return bool(m and m.group("key") in _HEADERS)

    while i < n:
        line = lines[i]
        if _BEGIN_CERT_RE.match(line):
            block = [line]
            i += 1
            while i < n and not _END_CERT_RE.match(lines[i]):
                block.append(lines[i])
                i += 1
            if i < n:
                block.append(lines[i])
                i += 1
            result["descriptor_signing_key"] = "\n".join(block)
            continue
        m = _HEADER_RE.match(line)
        if not m:
            i += 1
            continue
        key, val = m.group("key"), m.group("val").strip()
        if key == "hs-descriptor":
            try:
                result["version"] = int(val)
            except ValueError:
                pass
            i += 1
        elif key == "descriptor-lifetime":
            try:
                result["lifetime"] = int(val)
            except ValueError:
                pass
            i += 1
        elif key == "revision-counter":
            try:
                result["revision_counter"] = int(val)
            except ValueError:
                pass
            i += 1
        elif key in ("superencrypted", "signature"):
            blob = ([val] if val else [])
            i += 1
            while i < n and lines[i].strip() and not is_header(lines[i]) \
                    and not _BEGIN_CERT_RE.match(lines[i]):
                blob.append(lines[i].strip())
                i += 1
            result[key] = "\n".join(b for b in blob if b)
        elif key == "descriptor-signing-key-cert":
            if val and result["descriptor_signing_key"] is None:
                result["descriptor_signing_key"] = val
            i += 1
        else:
            result["unknown_fields"].append((key, val))
            i += 1
    result["intro_points"] = [{"type": m.lastgroup, "value": m.group(0)}
                              for m in re.finditer(r"intro-auth-required\s+(\S+)|introduction-point\s+(\S+)|onion-key\s+(\S+)|auth-key\s+(\S+)", text)]
    result["valid"] = result["version"] == 3
    return result
