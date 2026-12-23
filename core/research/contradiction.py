"""
Contradiction detection (Blueprint §45, §62).

When sources disagree, the system must not silently pick the more plausible
claim. It groups conflicting claims into contradiction groups and surfaces the
disagreement explicitly in the answer.

This implements a lightweight, deterministic contradiction detector: it clusters
sentences/claims by topic (shared entities + keywords) and flags groups where
members express mutually exclusive signals (positive vs negative polarity,
numeric disagreements, "is X" vs "is not X").
"""

import re
from typing import Dict, List

_NEGATORS = {"not", "no", "never", "doesn't", "doesnt", "isn't", "isnt",
             "cannot", "can't", "cant", "without", "unlike", "denies", "fails"}
_POSITIVE = {"yes", "is", "does", "can", "supports", "accepts", "allows", "available"}
_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]{3,}", (text or "").lower())


def _sentences(text: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", text or "") if len(s.strip()) > 10]


def _topic_key(sentence: str) -> str:
    """Build a coarse topic key from the sentence's content words."""
    words = [w for w in _tokenize(sentence)
             if w not in _NEGATORS and w not in _POSITIVE and len(w) > 3]
    return " ".join(sorted(set(words[:6])))


def _polarity(sentence: str) -> int:
    """+1 positive/affirmative, -1 negated, 0 neutral."""
    words = set(_tokenize(sentence))
    if words & _NEGATORS:
        return -1
    return 1 if words & _POSITIVE else 0


def _numeric_claims(sentence: str) -> List[str]:
    return _NUM.findall(sentence)


class ContradictionEngine:
    """Cluster sentences by topic and flag mutually exclusive claims."""

    def detect(self, passages: List[Dict]) -> List[Dict]:
        """
        passages: [{url, content}]. Returns contradiction groups:
        [{topic, claims:[{text,url,polarity,numbers}], conflicting:bool}]

        Uses pairwise token-overlap: two sentences that share a meaningful
        topic (significant content-word overlap) but express opposite polarity
        (or disagree on numbers) are grouped as a contradiction.
        """
        sentences = []
        for p in passages:
            for s in _sentences(p.get("content") or ""):
                sentences.append({"text": s, "url": p.get("url", "")})

        groups: List[Dict] = []
        used = set()
        for i, a in enumerate(sentences):
            if i in used:
                continue
            a_tokens = set(_tokenize(a["text"]))
            if len(a_tokens) < 2:
                continue
            a_pol = _polarity(a["text"])
            cluster = [a]
            used.add(i)
            for j, b in enumerate(sentences):
                if j in used or i == j:
                    continue
                b_tokens = set(_tokenize(b["text"]))
                overlap = len(a_tokens & b_tokens)
                # require significant shared content
                if overlap >= 2 and overlap / max(1, len(a_tokens)) >= 0.4:
                    cluster.append(b)
                    used.add(j)
            if len(cluster) >= 2:
                enriched = [{"text": it["text"], "url": it["url"],
                             "polarity": _polarity(it["text"]),
                             "numbers": _numeric_claims(it["text"])} for it in cluster]
                groups.append({
                    "topic": _topic_key(a["text"])[:80],
                    "claims": enriched,
                    "conflicting": self._is_conflicting(enriched),
                })
        return groups

    def _is_conflicting(self, claims: List[Dict]) -> bool:
        """Heuristic: conflicting if polarity signs disagree, or same topic has
        different numeric values, or explicit negation among affirmations."""
        polarities = {c["polarity"] for c in claims}
        if 1 in polarities and -1 in polarities:
            return True
        # numeric disagreement
        numbers = [tuple(c["numbers"]) for c in claims if c["numbers"]]
        if len(numbers) >= 2 and len(set(numbers)) > 1:
            return True
        return False


def find_contradictions(passages: List[Dict]) -> List[Dict]:
    return ContradictionEngine().detect(passages)
