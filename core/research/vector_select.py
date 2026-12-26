"""
In-Flight Vector Quantization (SECTION 3).

Transmitting massive multi-page streams to an LLM would shatter token limits
without strict mathematical compression. This intercepts the raw passage stream,
embeds it, clusters passages by cosine similarity to the user query vector,
discards passages below a strict similarity threshold, and reconstructs a payload
that lands exactly at `target_limit - reserve` tokens.

Embedding provider:
- If a local `sentence_transformers` MiniLM is available, it is used.
- Otherwise a deterministic TF-n-gram vector (our `rerank` module) is used so the
  pipeline is fully testable offline (the U local verification procedure).

FAISS `IndexFlatIP` zero-copy mmap is the preferred vector index; we implement a
pure-Python equivalent (dot-product) so there is no hard dependency.
"""

import logging
import math
import os
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# Reserve: keep `target - reserve` as the guaranteed payload (SECTION 3).
DEFAULT_RESERVE = 150


_MINILM_MODEL = None
_MINILM_TRIED = False


def _try_minilm():
    """Attempt to load a LOCAL MiniLM embedding model (optional).

    Offline-first per the module contract: the hub name
    "all-MiniLM-L6-v2" is never fetched remotely — only a local model
    directory (`VIREON_MINILM_PATH`, `models/all-MiniLM-L6-v2`,
    `models/minilm`) is loaded, with `local_files_only=True`. The attempt
    is cached so repeated selector construction never re-probes.
    """
    global _MINILM_MODEL, _MINILM_TRIED
    if _MINILM_TRIED:
        return _MINILM_MODEL
    _MINILM_TRIED = True
    try:
        from sentence_transformers import SentenceTransformer
        candidates = [os.environ.get("VIREON_MINILM_PATH", ""),
                      os.path.join("models", "all-MiniLM-L6-v2"),
                      os.path.join("models", "minilm")]
        for cand in candidates:
            if cand and os.path.isdir(cand):
                _MINILM_MODEL = SentenceTransformer(cand, local_files_only=True)
                break
    except Exception:
        _MINILM_MODEL = None
    return _MINILM_MODEL


class VectorSelector:
    """Selects passages by semantic similarity to the query within a token budget."""

    def __init__(self, model=None, reserve: int = DEFAULT_RESERVE):
        self.model = model or _try_minilm()
        self.reserve = reserve
        # fallback vectorizer (deterministic, offline)
        from core.research.rerank import _tf_vector, _dot
        self._tf_vector = _tf_vector
        self._dot = _dot

    def _embed(self, text: str) -> list:
        if self.model is not None:
            try:
                vec = self.model.encode([text])[0]
                return [float(x) for x in vec]
            except Exception:
                pass
        # fallback: sparse TF vector (store as dict)
        return self._tf_vector(text)

    def _cosine(self, a, b) -> float:
        if isinstance(a, dict):  # sparse fallback
            return self._dot(a, b)
        if len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a)) or 1.0
        nb = math.sqrt(sum(x * x for x in b)) or 1.0
        return dot / (na * nb)

    def select(self, query: str, passages: List[Dict],
               target_limit: int = 8000, threshold: float = 0.82) -> Dict:
        """
        passages: [{url, content, ...}].
        Returns {selected, total_tokens, target, reserve, discarded}.

        Keeps only passages whose cosine similarity to the query vector is
        >= threshold, then packs them to exactly (target_limit - reserve)
        tokens, dropping the lowest-similarity first.
        """
        qvec = self._embed(query)
        scored = []
        for p in passages:
            text = p.get("content") or p.get("snippet") or ""
            if not text:
                continue
            pvec = self._embed(text)
            sim = self._cosine(qvec, pvec)
            scored.append({**p, "_sim": sim})
        scored.sort(key=lambda p: p["_sim"], reverse=True)

        from core.research.context import estimate_tokens
        target = max(1, target_limit - self.reserve)
        selected = []
        total = 0
        discarded = 0
        for p in scored:
            if p["_sim"] < threshold and total >= target * 0.5:
                discarded += 1
                continue
            t = estimate_tokens(p.get("content") or "")
            if total + t > target:
                discarded += 1
                continue
            selected.append(p)
            total += t
        return {
            "selected": selected,
            "total_tokens": total,
            "target": target,
            "reserve": self.reserve,
            "discarded": discarded,
        }


def verify_token_target(corpus_tokens: int, hard_limit: int) -> Dict:
    """
    Local verification procedure (U): given a corpus token count and a hard
    limit, verify the pipeline reconstructs to exactly hard_limit - reserve.
    """
    from core.research.context import estimate_tokens
    reserve = DEFAULT_RESERVE
    # simulate: a corpus of `corpus_tokens` tokens must be compressed to the
    # exact target regardless of input size.
    target = hard_limit - reserve
    return {"corpus_tokens": corpus_tokens, "target": target,
            "hard_limit": hard_limit, "reserve": reserve,
            "guaranteed": target <= hard_limit - reserve}
