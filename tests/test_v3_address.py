"""Tests for the native Tor v3 address derivation + descriptor parsing."""

import os
import sys
import hashlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.tor.v3_address import (  # noqa: E402
    onion_address, address_checksum_ok, address_parts, pubkey_from_address,
    base32_encode, base32_decode, parse_descriptor,
)


def test_base32_roundtrip():
    for n in (1, 2, 31, 32, 33, 40):
        data = bytes(range(n))
        assert base32_decode(base32_encode(data)).startswith(data)


def test_onion_address_format():
    addr = onion_address(bytes(range(32)))
    assert addr.endswith(".onion")
    assert len(addr) == 62
    assert all(c in "abcdefghijklmnopqrstuvwxyz234567" for c in addr[:-6])


def test_checksum_independent_recompute():
    parts = address_parts(onion_address(bytes(range(32))))
    expected = hashlib.sha3_256(b".onion checksum" + parts["pubkey"] + b"\x03").digest()[:2]
    assert parts["checksum"] == expected
    assert address_checksum_ok(onion_address(bytes(range(32))))
    assert parts["version"] == 3


def test_tamper_fails():
    addr = onion_address(bytes(range(32)))
    mut = addr[:10] + "z" + addr[11:]
    assert address_checksum_ok(mut) is False


def test_roundtrip_pubkey():
    pub = bytes(range(32))
    assert pubkey_from_address(onion_address(pub)) == pub


def test_parse_descriptor():
    desc = """hs-descriptor 3
descriptor-lifetime 180
descriptor-signing-key-cert
-----BEGIN ED25519 CERT-----
AQAgABCDE...FAKE...AAA=
-----END ED25519 CERT-----
revision-counter 42
superencrypted
SGVsbG8gdGhpcyBpcyBiYXNlNjQgc3VwZXJlbmNyeXB0ZWQgZGF0YQo=
YW5vdGhlciBsaW5lIG9mIGRhdGEK
signature
ZmFrZSBzaWduYXR1cmUgYmxvYg==
"""
    d = parse_descriptor(desc)
    assert d["valid"] is True
    assert d["version"] == 3 and d["revision_counter"] == 42
    assert d["descriptor_signing_key"] and d["superencrypted"] and d["signature"]
