"""
Duplicate / near-duplicate detection + independent-source counting.

Blueprint §31 (content fingerprinting), §32 (independent-source detection),
§134 (site mirroring), §60 (corroboration), and non-negotiable rule #9
(no treating duplicate copies as independent corroboration).

For every document we compute:
- a cryptographic hash (SHA-256),
- a near-duplicate signature (SimHash, 64-bit),
and we detect exact/near duplicates. Independent-source counting ensures that
three pages copying the same text count as ONE independent source, not three.
"""

import hashlib
import re
from collections import Counter
from typing import Dict, List, Set

# SimHash: project each token into a 64-bit vector space and vote.
_SIMHASH_BITS = 64
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def sha256_hex(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8", "ignore")).hexdigest()


def simhash(text: str) -> int:
    """Compute a 64-bit SimHash for near-duplicate detection."""
    counts = Counter(_TOKEN_RE.findall((text or "").lower()))
    vector = [0] * _SIMHASH_BITS
    for token, weight in counts.items():
        h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
        for i in range(_SIMHASH_BITS):
            if (h >> i) & 1:
                vector[i] += weight
            else:
                vector[i] -= weight
    result = 0
    for i in range(_SIMHASH_BITS):
        if vector[i] > 0:
            result |= (1 << i)
    return result


def hamming_distance(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


class DedupEngine:
    """Content dedup + independent-source tracking."""

    def __init__(self, threshold_bits: int = 6):
        # Two docs are near-duplicates if SimHash differs in <= threshold_bits.
        self.threshold_bits = threshold_bits
        self._hashes: List[int] = []
        self._urls: List[str] = []

    def is_near_duplicate(self, sim: int) -> bool:
        for existing in self._hashes:
            if hamming_distance(sim, existing) <= self.threshold_bits:
                return True
        return False

    def register(self, url: str, text: str) -> Dict:
        """Register a document; returns {is_duplicate, is_near_dup, hash}."""
        sim = simhash(text)
        near = self.is_near_duplicate(sim)
        self._hashes.append(sim)
        self._urls.append(url)
        return {"url": url, "simhash": sim, "is_near_dup": near,
                "sha256": sha256_hex(text)}

    @staticmethod
    def group_independent_sources(docs: List[Dict],
                                  threshold_bits: int = 6) -> List[Dict]:
        """Return docs grouped so near-duplicates collapse to one representative.

        The result is an 'independent source' list where copies/mirrors are
        counted once (Blueprint §32/60). Each returned doc gains:
          independent_group_id, member_count.
        """
        groups: List[Dict] = []
        members: List[List[Dict]] = []
        for d in docs:
            sim = d.get("simhash")
            if sim is None:
                sim = simhash(d.get("content") or d.get("snippet") or "")
            placed = False
            for i, rep_sim in enumerate([g["simhash"] for g in groups]):
                if hamming_distance(sim, rep_sim) <= threshold_bits:
                    members[i].append(d)
                    placed = True
                    break
            if not placed:
                groups.append({**d, "simhash": sim})
                members.append([d])
        out = []
        for g, mem in zip(groups, members):
            out.append({**g, "independent_group_id": len(out) + 1,
                        "member_count": len(mem),
                        "independent_count": 1})
        return out


def deduplicate_sources(sources: List[Dict]) -> List[Dict]:
    """Convenience: exact + near dedup, returning independent representatives."""
    if not sources:
        return []
    enriched = []
    for s in sources:
        enriched.append({
            **s,
            "simhash": simhash(s.get("content") or s.get("snippet") or s.get("url", "")),
        })
    return DedupEngine.group_independent_sources(enriched)
