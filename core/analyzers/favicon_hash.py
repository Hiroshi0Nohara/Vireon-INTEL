"""
Favicon fingerprinting (Shodan-style, cross-verified against pryingdeep's
`pkg/pryingtools/favicon`).

Computes the MurmurHash3-32 of the base64-encoded favicon content. This is the
same hash Shodan exposes via `http.favicon.hash`, so matching against Shodan
(or a local corpus) lets you find other sites using the same favicon — a strong
linkage signal for correlating onion services across addresses.

MurmurHash3 (x86 32-bit) is implemented here in pure Python (no external dep)
and mirrors pryingdeep's Go implementation:
    IconHash = Mmh3Hash32( StandBase64(content) )
where StandBase64 inserts a newline every 76 chars + trailing newline.
"""

import base64
from typing import Optional


def _mmh3_32(data: bytes, seed: int = 0) -> int:
    """MurmurHash3 x86 32-bit (public-domain algorithm)."""
    c1 = 0xCC9E2D51
    c2 = 0x1B873593
    length = len(data)
    h1 = seed
    rounded_end = length & 0xFFFFFFFC

    for i in range(0, rounded_end, 4):
        k1 = (data[i] & 0xFF) | ((data[i + 1] & 0xFF) << 8) | \
             ((data[i + 2] & 0xFF) << 16) | ((data[i + 3] & 0xFF) << 24)
        k1 = (k1 * c1) & 0xFFFFFFFF
        k1 = ((k1 << 15) | (k1 >> 17)) & 0xFFFFFFFF
        k1 = (k1 * c2) & 0xFFFFFFFF

        h1 ^= k1
        h1 = ((h1 << 13) | (h1 >> 19)) & 0xFFFFFFFF
        h1 = (h1 * 5 + 0xE6546B64) & 0xFFFFFFFF

    k1 = 0
    tail = data[rounded_end:]
    for i in range(len(tail) - 1, -1, -1):
        k1 = ((k1 << 8) | (tail[i] & 0xFF)) & 0xFFFFFFFF
    k1 = (k1 * c1) & 0xFFFFFFFF
    k1 = ((k1 << 15) | (k1 >> 17)) & 0xFFFFFFFF
    k1 = (k1 * c2) & 0xFFFFFFFF
    h1 ^= k1

    h1 ^= length
    # fmix
    h1 ^= (h1 >> 16) & 0xFFFFFFFF
    h1 = (h1 * 0x85EBCA6B) & 0xFFFFFFFF
    h1 ^= (h1 >> 13) & 0xFFFFFFFF
    h1 = (h1 * 0xC2B2AE35) & 0xFFFFFFFF
    h1 ^= (h1 >> 16) & 0xFFFFFFFF

    # signed 32-bit int (Go's int32 cast)
    if h1 >= 0x80000000:
        return h1 - 0x100000000
    return h1


def _stand_base64(content: bytes) -> bytes:
    """pryingdeep StandBase64: base64 with a newline every 76 chars + trailing NL."""
    b64 = base64.b64encode(content).decode("ascii")
    lines = [b64[i:i + 76] for i in range(0, len(b64), 76)]
    return ("\n".join(lines) + "\n").encode("utf-8")


def icon_hash(content: bytes) -> str:
    """Return the Shodan-style favicon hash (signed int as string)."""
    return str(_mmh3_32(_stand_base64(content)))


def icon_hash_hex(content: bytes) -> str:
    """Return the hash as unsigned hex (useful for stable storage)."""
    signed = _mmh3_32(_stand_base64(content))
    return format(signed & 0xFFFFFFFF, "08x")


def is_same_icon(a: bytes, b: bytes) -> bool:
    return icon_hash_hex(a) == icon_hash_hex(b)
