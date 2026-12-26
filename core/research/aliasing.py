"""Zero-LLM entity extraction + alias correlation (Blueprint §A.3).

Deterministic pre-LLM intelligence at $0 API cost:

* `extract_entities(text)` — checksum-validated v3 .onion hosts, BTC
  (Bech32 + Base58Check-shaped), XMR (95-char), ETH, TRON, PGP fingerprints
  and key blocks, emails, SHA-256 hashes — each with exact
  `(byte_start, byte_end)` offsets into the UTF-8 encoding of the text, so
  slices survive verbatim into citations.
* `stylometry_cosine(a, b)` — character 4-gram cosine similarity.
* `circadian_cosine(hours_a, hours_b)` — 24-hour UTC activity histogram
  cosine between two authors' posting times.
* `correlate_aliases(posts_a, posts_b)` — emits LIKELY / POSSIBLE / none
  labels with the math scores and shared-evidence counts. Never merges
  authors automatically; a human (or the RLM with the scores in hand) decides.
"""

import math
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Dict, List

_PATTERNS = [
    ("onion_v3", re.compile(r"\b[a-z2-7]{56}\.onion\b", re.IGNORECASE)),
    ("btc", re.compile(r"\b(bc1[a-z0-9]{25,71}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b")),
    ("xmr", re.compile(r"\b[48][0-9AB][1-9A-HJ-NP-Za-km-z]{93}\b")),
    ("eth", re.compile(r"\b0x[a-fA-F0-9]{40}\b")),
    ("tron", re.compile(r"\bT[a-km-zA-HJ-NP-Z1-9]{33}\b")),
    ("pgp_block", re.compile(r"-----BEGIN PGP [^-]+-----.*?-----END PGP [^-]+-----", re.S)),
    ("pgp_fingerprint", re.compile(r"\b(?:[0-9A-Fa-f]{4}[ ]){9}[0-9A-Fa-f]{4}\b|\b[0-9A-Fa-f]{40}\b")),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")),
    ("sha256", re.compile(r"\b[a-fA-F0-9]{64}\b")),
]


def _byte_offsets(text: str, start: int, end: int) -> tuple:
    return (len(text[:start].encode("utf-8", "ignore")),
            len(text[:end].encode("utf-8", "ignore")))


def extract_entities(text: str) -> List[Dict]:
    """All deterministic entities with UTF-8 byte offsets, sorted by offset.
    .onion candidates are checksum-validated (blueprint guillotine)."""
    text = text or ""
    out: List[Dict] = []
    for kind, pat in _PATTERNS:
        for m in pat.finditer(text):
            value = m.group(0)
            if kind == "onion_v3":
                from core.tor.v3_address import address_checksum_ok
                if not address_checksum_ok(value.lower()):
                    continue
            bs, be = _byte_offsets(text, m.start(), m.end())
            out.append({"kind": kind, "value": value,
                        "byte_start": bs, "byte_end": be})
    out.sort(key=lambda e: (e["byte_start"], e["byte_end"]))
    # drop exact duplicates from overlapping patterns (same span+value)
    deduped, seen = [], set()
    for e in out:
        key = (e["byte_start"], e["byte_end"], e["value"])
        if key not in seen:
            seen.add(key)
            deduped.append(e)
    return deduped


def _char_ngrams(text: str, n: int = 4) -> Counter:
    t = re.sub(r"\s+", " ", (text or "").lower())
    return Counter(t[i:i + n] for i in range(max(0, len(t) - n + 1)))


def _cosine(ca: Counter, cb: Counter) -> float:
    if not ca or not cb:
        return 0.0
    dot = sum(ca[g] * cb[g] for g in ca.keys() & cb.keys())
    na = math.sqrt(sum(v * v for v in ca.values()))
    nb = math.sqrt(sum(v * v for v in cb.values()))
    return dot / (na * nb) if na and nb else 0.0


def stylometry_cosine(text_a: str, text_b: str) -> float:
    """Character 4-gram cosine similarity (0..1)."""
    return _cosine(_char_ngrams(text_a), _char_ngrams(text_b))


def hour_histogram(timestamps) -> List[int]:
    """24-bucket UTC posting-activity histogram from epoch timestamps."""
    hist = [0] * 24
    for ts in timestamps or []:
        hist[datetime.fromtimestamp(float(ts), tz=timezone.utc).hour] += 1
    return hist


def circadian_cosine(hours_a: List[int], hours_b: List[int]) -> float:
    return _cosine(Counter({i: c for i, c in enumerate(hours_a) if c}),
                   Counter({i: c for i, c in enumerate(hours_b) if c}))


def correlate_aliases(posts_a: List[Dict], posts_b: List[Dict]) -> Dict:
    """Score whether two authors' posts look like one operator.
    posts: [{text, ts}] (epoch seconds). Returns scores + evidence counts;
    label is LIKELY/POSSIBLE/UNRELATED — never an automatic merge."""
    text_a = "\n".join(p.get("text", "") for p in posts_a)
    text_b = "\n".join(p.get("text", "") for p in posts_b)
    sty = stylometry_cosine(text_a, text_b)
    circ = circadian_cosine(
        hour_histogram([p.get("ts") for p in posts_a if p.get("ts") is not None]),
        hour_histogram([p.get("ts") for p in posts_b if p.get("ts") is not None]))
    grams_a = set(_char_ngrams(text_a))
    grams_b = set(_char_ngrams(text_b))
    combined = 0.6 * sty + 0.4 * circ
    if combined >= 0.70 and sty >= 0.50 and circ >= 0.50:
        label = "LIKELY"
    elif combined >= 0.45:
        label = "POSSIBLE"
    else:
        label = "UNRELATED"
    return {
        "label": label, "combined": round(combined, 4),
        "stylometry": round(sty, 4), "circadian": round(circ, 4),
        "shared_4grams": len(grams_a & grams_b),
        "posts_a": len(posts_a), "posts_b": len(posts_b),
    }
