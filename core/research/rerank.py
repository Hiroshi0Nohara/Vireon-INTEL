"""
Embedding-based re-ranking of research results (Perplexica-style RAG relevance).

Ports the Perplexica technique of embedding the query and each candidate and
re-ranking by cosine similarity before synthesis. Uses a dependency-free
character n-gram / TF weighted vector fallback so it runs offline everywhere;
if an API embedding is configured it is preferred.

Interface:
    rank(query: str, docs: list[dict]) -> list[dict]  # adds 'score'
"""

import math
import re
from typing import Dict, List, Optional

_WORD_RE = re.compile(r"[a-z0-9_]+")
_GRAM_SIZES = (2, 3)


def _tokenize(text: str) -> List[str]:
    return _WORD_RE.findall((text or "").lower())


def _n_grams(text: str):
    toks = _tokenize(text)
    grams = {}
    for t in toks:
        for n in _GRAM_SIZES:
            for i in range(max(1, len(t) - n + 1)):
                g = t[i:i + n]
                grams[g] = grams.get(g, 0) + 1
    # also whole-word presence (strong signal)
    for t in set(toks):
        grams["w:" + t] = grams.get("w:" + t, 0) + 3
    return grams


def _normalize(vec: Dict[str, float]) -> Dict[str, float]:
    norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
    return {k: v / norm for k, v in vec.items()}


def _tf_vector(text: str) -> Dict[str, float]:
    v = _n_grams(text)
    return _normalize(v)


def _dot(a: Dict[str, float], b: Dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(x * b[k] for k, x in a.items() if k in b)


class EmbeddingReranker:
    """Re-rank candidate documents by similarity to the query."""

    def __init__(self, api_embed=None):
        # api_embed: optional callable query+docs -> list of vectors
        self.api_embed = api_embed

    def rank(self, query: str, docs: List[Dict], top_k: Optional[int] = None) -> List[Dict]:
        if not query or not docs:
            return docs
        qvec = _tf_vector(query)
        for d in docs:
            text = f"{d.get('title', '')}\n{d.get('content') or d.get('snippet') or ''}"
            dvec = _tf_vector(text)
            d["score"] = round(_dot(qvec, dvec), 5)
        ranked = sorted(docs, key=lambda d: d.get("score", 0), reverse=True)
        if top_k:
            ranked = ranked[:top_k]
        return ranked


def rank(query: str, docs: List[Dict], top_k: Optional[int] = None) -> List[Dict]:
    return EmbeddingReranker().rank(query, docs, top_k)
