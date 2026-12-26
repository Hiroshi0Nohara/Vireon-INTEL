"""Deterministic entities + deduplication primitives (Gold Master Pass 1).

Pure-Python Tor v3 checksum validation, byte-offset entity extraction,
infra fingerprinting (SHA-256 / SimHash / favicon MurmurHash3 / header-order
/ DOM-skeleton), mirror clustering, zero-LLM alias correlation (char-4gram
TF-IDF cosine + 24h UTC circadian cosine), and snapshot diffs with
changed-entity detection. No network, no LLM, no third-party requirement:
mmh3 is used when installed, with a pure-Python MurmurHash3 fallback.
"""

import logging

log = logging.getLogger(__name__)

import base64
import hashlib
import math
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Sequence

# ---------------------------------------------------------------------------
# Tor v3 checksum validation (invariant: 56 base32 chars -> 35 bytes:
# pubkey[32] || SHA3-256(b".onion checksum" + pubkey + b"\x03")[:2] || b"\x03")
# ---------------------------------------------------------------------------
_ONION_RE = re.compile(r"^([a-z2-7]{56})(\.onion)?$", re.IGNORECASE)


def _b32_decode(text: str) -> bytes:
    return base64.b32decode(text.upper() + "=" * (-len(text) % 8))


def is_valid_v3_onion(host: str) -> bool:
    """True iff `host` is a checksum-valid Tor v3 onion address.

    Accepts a bare 56-char address, an address with `.onion` suffix, or a
    URL (host extracted). V2-length and bit-flipped addresses are rejected.
    """
    if not host:
        return False
    h = host.strip().lower()
    if "://" in h:
        h = h.split("://", 1)[1].split("/")[0].split(":")[0]
    else:
        h = h.split("/")[0].split(":")[0]
    m = _ONION_RE.match(h)
    if not m:
        return False
    try:
        raw = _b32_decode(m.group(1))
    except Exception:
        return False
    if len(raw) != 35 or raw[34] != 0x03:
        return False
    pubkey, checksum = raw[:32], raw[32:34]
    expected = hashlib.sha3_256(b".onion checksum" + pubkey + b"\x03").digest()[:2]
    return expected == checksum


def onion_host(url_or_host: str) -> str:
    h = (url_or_host or "").strip().lower()
    if "://" in h:
        h = h.split("://", 1)[1].split("/")[0].split(":")[0]
    return h.split(".onion")[0] + ".onion" if ".onion" in h else h


# ---------------------------------------------------------------------------
# Entity extraction with exact UTF-8 byte offsets
# ---------------------------------------------------------------------------
_PATTERNS = [
    ("onion_v3", re.compile(r"\b[a-z2-7]{56}\.onion\b", re.IGNORECASE)),
    ("btc", re.compile(r"\b(bc1[a-z0-9]{25,71}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b", re.I)),
    ("xmr", re.compile(r"\b[48][0-9AB][1-9A-HJ-NP-Za-km-z]{93}\b")),
    ("eth", re.compile(r"\b0x[a-fA-F0-9]{40}\b")),
    ("tron", re.compile(r"\bT[a-km-zA-HJ-NP-Z1-9]{33}\b")),
    ("pgp_block", re.compile(r"-----BEGIN PGP [^-]+-----.*?-----END PGP [^-]+-----", re.S)),
    ("pgp_fingerprint", re.compile(r"\b(?:[0-9A-Fa-f]{4}[ ]){9}[0-9A-Fa-f]{4}\b|\b[0-9A-Fa-f]{40}\b")),
    ("jabber", re.compile(r"\b[\w.+-]+@(?:[\w-]+\.)*(?:jabber|xmpp)\.[\w.]+\b", re.I)),
    ("tox_id", re.compile(r"\b[0-9A-Fa-f]{76}\b")),
    ("session_id", re.compile(r"\b[0-9a-f]{66}\b")),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")),
    ("sha256", re.compile(r"\b[a-fA-F0-9]{64}\b")),
]


def extract_entities(text: str) -> List[Dict]:
    """Deterministic entities with (byte_start, byte_end) UTF-8 offsets.
    Onion candidates are checksum-validated; results sorted by offset."""
    text = text or ""
    out: List[Dict] = []
    for kind, pat in _PATTERNS:
        for m in pat.finditer(text):
            value = m.group(0)
            if kind == "onion_v3" and not is_valid_v3_onion(value):
                continue
            out.append({
                "kind": kind, "value": value,
                "byte_start": len(text[:m.start()].encode("utf-8", "ignore")),
                "byte_end": len(text[:m.end()].encode("utf-8", "ignore")),
            })
    out.sort(key=lambda e: (e["byte_start"], e["byte_end"]))
    seen, deduped = set(), []
    for e in out:
        key = (e["byte_start"], e["byte_end"], e["value"])
        if key not in seen:
            seen.add(key)
            deduped.append(e)
    return deduped


# ---------------------------------------------------------------------------
# Fingerprinting: SHA-256, SimHash64, favicon MurmurHash3, header/DOM hashes
# ---------------------------------------------------------------------------
def sha256_hex(data) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8", "ignore")
    return hashlib.sha256(data or b"").hexdigest()


def simhash64(text: str) -> int:
    """64-bit SimHash over whitespace tokens (FNV-free weighted variant)."""
    counts = Counter(re.findall(r"[a-z0-9]+", (text or "").lower()))
    bits = [0] * 64
    for tok, weight in counts.items():
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
        for i in range(64):
            bits[i] += weight if (h >> i) & 1 else -weight
    out = 0
    for i in range(64):
        if bits[i] > 0:
            out |= (1 << i)
    return out


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def mmh3_32(data: bytes, seed: int = 0) -> int:
    """MurmurHash3 x86_32: library when present, pure-Python fallback else."""
    try:
        import mmh3
        return int(mmh3.hash(data, seed, signed=False))
    except Exception:
        log.debug("suppressed exception (law-4c)", exc_info=True)
    from core.analyzers.favicon_hash import _mmh3_32 as _pure_mm3  # repo fallback
    return int(_pure_mm3(data, seed))


def favicon_mmh3(content: bytes) -> str:
    return str(mmh3_32(content or b""))


def header_order_hash(headers) -> str:
    """Hash of the ordered HTTP header-name sequence (infra fingerprint).
    Accepts a dict, list of (name, value) pairs, or raw header text."""
    if isinstance(headers, dict):
        names = list(headers.keys())
    elif isinstance(headers, (list, tuple)):
        names = []
        for h in headers:
            if isinstance(h, (list, tuple)) and h:
                names.append(str(h[0]))
            else:
                names.append(str(h).split(":", 1)[0])
    elif isinstance(headers, str):
        names = [ln.split(":", 1)[0] for ln in headers.splitlines() if ":" in ln]
    else:
        names = []
    seq = ",".join(n.strip().lower() for n in names if n.strip())
    return hashlib.sha256(seq.encode()).hexdigest()[:16]


_TAG_RE = re.compile(r"<\s*(/?)\s*([a-zA-Z][a-zA-Z0-9]*)[^>]*>")


def dom_skeleton_hash(html: str, max_tags: int = 400) -> str:
    """Hash of the DOM tag skeleton (open-tag sequence, depth-normalized):
    identical layouts on different domains collapse to the same skeleton."""
    seq = []
    for closing, tag in _TAG_RE.findall(html or ""):
        seq.append(("-" if closing else "") + tag.lower())
        if len(seq) >= max_tags:
            break
    return hashlib.sha256(",".join(seq).encode()).hexdigest()[:16]


def cluster_mirrors(docs: Sequence[Dict], threshold: int = 3) -> List[Dict]:
    """Cluster mirrors: identical sha256, SimHash Hamming <= threshold, or
    matching (favicon_mmh3 + dom_skeleton_hash). Returns cluster summaries
    with representative, members, and independent-source accounting."""
    clusters: List[Dict] = []
    for d in docs:
        text = d.get("text") or d.get("content") or d.get("body") or ""
        sha = d.get("sha256") or sha256_hex(text)
        sim = d.get("simhash64")
        if sim is None:
            sim = simhash64(text)
        fav = d.get("favicon_mmh3")
        skel = d.get("dom_skeleton_hash") or (dom_skeleton_hash(d.get("html", "")) if d.get("html") else None)
        placed = None
        for c in clusters:
            same_sha = sha == c["_sha"]
            near = hamming(int(sim), c["_sim"]) <= threshold
            same_infra = bool(fav and skel and fav == c["_fav"] and skel == c["_skel"])
            if same_sha or near or same_infra:
                placed = c
                break
        if placed is None:
            placed = {"_sha": sha, "_sim": int(sim), "_fav": fav, "_skel": skel,
                      "representative_url": d.get("url", ""), "members": []}
            clusters.append(placed)
        placed["members"].append(d.get("url", ""))
    out = []
    for i, c in enumerate(clusters):
        out.append({
            "cluster_id": i + 1,
            "representative_url": c["representative_url"],
            "members": c["members"],
            "member_count": len(c["members"]),
            "independent_source_count": 1,
        })
    return out


def independent_source_count(docs: Sequence[Dict], threshold: int = 3) -> int:
    return len(cluster_mirrors(docs, threshold=threshold))


# ---------------------------------------------------------------------------
# Zero-LLM alias correlation: TF-IDF char-4gram cosine + circadian cosine
# ---------------------------------------------------------------------------
def _char_ngrams(text: str, n: int = 4) -> Counter:
    t = re.sub(r"\s+", " ", (text or "").lower())
    return Counter(t[i:i + n] for i in range(max(0, len(t) - n + 1)))


def _tfidf_vectors(docs_a: List[str], docs_b: List[str]):
    """TF-IDF vectors over the union corpus (pairwise IDF)."""
    corpus = docs_a + docs_b
    df = Counter()
    per_doc = []
    for doc in corpus:
        grams = _char_ngrams(doc)
        per_doc.append(grams)
        for g in grams:
            df[g] += 1
    n = max(1, len(corpus))

    def vec(grams: Counter) -> Dict[str, float]:
        return {g: (1 + math.log(c)) * math.log(1 + n / (1 + df[g]))
                for g, c in grams.items()}

    return [vec(g) for g in per_doc], df


def _dict_cosine(a: Dict[str, float], b: Dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(a[g] * b[g] for g in a.keys() & b.keys())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def tfidf_cosine(text_a: str, text_b: str) -> float:
    """Char-4gram TF-IDF cosine similarity between two texts."""
    vecs, _ = _tfidf_vectors([text_a], [text_b])
    return _dict_cosine(vecs[0], vecs[1])


def hour_histogram(timestamps: Iterable[float]) -> List[int]:
    hist = [0] * 24
    for ts in timestamps or []:
        if ts is None:
            continue
        hist[datetime.fromtimestamp(float(ts), tz=timezone.utc).hour] += 1
    return hist


def circadian_cosine(hours_a: Sequence[int], hours_b: Sequence[int]) -> float:
    a = {i: c for i, c in enumerate(hours_a) if c}
    b = {i: c for i, c in enumerate(hours_b) if c}
    return _dict_cosine({k: float(v) for k, v in a.items()},
                        {k: float(v) for k, v in b.items()})


def correlate_aliases(posts_a: List[Dict], posts_b: List[Dict]) -> Dict:
    """Score alias likelihood with math + shared-evidence counts.
    Emits LIKELY / POSSIBLE / UNRELATED — never an automatic merge.
    posts: [{text, ts(epoch)}]."""
    texts_a = [p.get("text", "") for p in posts_a]
    texts_b = [p.get("text", "") for p in posts_b]
    vecs, _df = _tfidf_vectors(texts_a, texts_b)
    va = vecs[:len(texts_a)]
    vb = vecs[len(texts_a):]
    # mean author vectors
    def _mean(vs):
        out: Dict[str, float] = {}
        for v in vs:
            for k, x in v.items():
                out[k] = out.get(k, 0.0) + x / max(1, len(vs))
        return out
    sty = _dict_cosine(_mean(va), _mean(vb)) if va and vb else 0.0
    circ = circadian_cosine(
        hour_histogram([p.get("ts") for p in posts_a]),
        hour_histogram([p.get("ts") for p in posts_b]))
    grams_a = set()
    for t in texts_a:
        grams_a.update(_char_ngrams(t))
    grams_b = set()
    for t in texts_b:
        grams_b.update(_char_ngrams(t))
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


# ---------------------------------------------------------------------------
# Snapshot semantic/line diff with changed entities
# ---------------------------------------------------------------------------
def snapshot_diff(old_text: str, new_text: str, max_lines: int = 50) -> Dict:
    """Line diff + changed-entity sets between two snapshots of a page."""
    import difflib
    old_lines = (old_text or "").splitlines()
    new_lines = (new_text or "").splitlines()
    sm = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
    added, removed = [], []
    added_count = removed_count = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "insert"):
            added_count += j2 - j1
            added.extend(new_lines[j1:j2])
        if tag in ("replace", "delete"):
            removed_count += i2 - i1
            removed.extend(old_lines[i1:i2])
    old_entities = {e["value"] for e in extract_entities(old_text or "")}
    new_entities = {e["value"] for e in extract_entities(new_text or "")}
    return {
        "added": added[:max_lines], "removed": removed[:max_lines],
        "added_count": added_count, "removed_count": removed_count,
        "changed_entities": {
            "added": sorted(new_entities - old_entities),
            "removed": sorted(old_entities - new_entities),
            "unchanged_count": len(old_entities & new_entities),
        },
    }
