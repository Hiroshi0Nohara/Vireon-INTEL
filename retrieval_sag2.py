"""Hybrid retrieval: BM25 + trigram FTS + sqlite-vec + SAG2 (Pass 2).

Channels (RRF-fused, k=60):
  1. bm25    — passages_fts (unicode61)
  2. trigram — passages_trigram (substring-tolerant)
  3. vec     — sqlite-vec `vec0` 1-bit quantized vectors (GoldDB),
               embeddings from Model2Vec when a local model exists,
               else the deterministic HashingEmbedder fallback
  4. sag2    — 2-hop entity-graph expansion: seed passages → entities
               (entities_dedup extraction) → passages sharing entities
               → their entities → more passages. Embedding-free.

Weights: bm25 1.0, trigram 1.0, vec 1.2, sag2 0.8.
"""

import logging

log = logging.getLogger(__name__)

import hashlib
import math
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence

_TOK = re.compile(r"[a-z0-9][a-z0-9_\-]{1,63}")


# --------------------------------------------------------------------------
# Embedders
# --------------------------------------------------------------------------

class HashingEmbedder:
    """Deterministic signed feature-hashing embedder (zero-model fallback).

    Features: word unigrams/bigrams + char 3–5-grams. Not semantic, but a
    real, reproducible vector channel when no Model2Vec model is present —
    the vec path (quantization, Hamming distance, RRF) is identical.
    """

    def __init__(self, dim: int = 384):
        self.dim = int(dim)

    def _features(self, text: str) -> List[str]:
        low = (text or "").lower()
        words = _TOK.findall(low)
        feats = list(words)
        feats += [f"{a} {b}" for a, b in zip(words, words[1:])]
        for w in words:
            padded = f"#{w}#"
            feats += [padded[i:i + n] for n in (3, 4, 5)
                      for i in range(len(padded) - n + 1)]
        return feats

    def encode(self, texts: Sequence[str]) -> List[List[float]]:
        return [self.encode_one(t) for t in texts]

    def encode_one(self, text: str) -> List[float]:
        vec = [0.0] * self.dim
        for feat in self._features(text):
            h = hashlib.md5(feat.encode()).digest()
            idx = int.from_bytes(h[:4], "little") % self.dim
            vec[idx] += 1.0 if h[4] & 1 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


class SparseStaticEmbedder(HashingEmbedder):
    """Sparse static embedder (blueprint SparseStaticModel shimmer lane).

    Same deterministic feature hashing as HashingEmbedder, but exposes
    sparse {index: weight} encodings so a sparse channel can be fused
    beside the dense vec channel without any model download. When a
    real Model2Vec static model is present, prefer Model2VecEmbedder;
    this is the zero-download sparse fallback with an identical API.
    """

    def encode_sparse(self, texts: Sequence[str]) -> List[Dict[int, float]]:
        out: List[Dict[int, float]] = []
        for text in texts:
            vec = self.encode_one(text)
            out.append({i: v for i, v in enumerate(vec) if v != 0.0})
        return out

    def encode_sparse_one(self, text: str) -> Dict[int, float]:
        return self.encode_sparse([text])[0]


def sparse_embedder(dim: int = 384) -> SparseStaticEmbedder:
    return SparseStaticEmbedder(dim=dim)


class Model2VecEmbedder:
    """StaticModel (potion/blink 8M) embedder, lazy-loaded from disk."""

    def __init__(self, model_path: str = "models/blink-8M"):
        self.model_path = str(model_path)
        self._model = None
        self.dim: Optional[int] = None

    def _load(self):
        if self._model is None:
            if not Path(self.model_path).exists():
                raise FileNotFoundError(
                    f"Model2Vec model not found at {self.model_path}; download "
                    "minishlab/potion-base-8M there or use HashingEmbedder")
            from model2vec import StaticModel
            self._model = StaticModel.from_pretrained(self.model_path)
            self.dim = int(getattr(self._model, "embedding_dim",
                                   len(self._model.encode(["x"])[0])))
        return self._model

    def encode(self, texts: Sequence[str]) -> List[List[float]]:
        model = self._load()
        arr = model.encode(list(texts))
        return [[float(x) for x in row] for row in arr]

    def encode_one(self, text: str) -> List[float]:
        return self.encode([text])[0]


RETRIEVAL_MODEL_PREFERENCE = ("models/potion-retrieval-32M",
                              "models/blink-8M")


def default_embedder(prefer_model_path: Optional[str] = None):
    """Model2Vec when a local model exists, else HashingEmbedder.

    Preference order (Dec-2026 revision): potion-retrieval-32M
    (retrieval-finetuned, 512-dim) first, then the lighter blink-8M
    (256-dim); an explicit `prefer_model_path` overrides both.
    """
    candidates = ([prefer_model_path] if prefer_model_path
                  else list(RETRIEVAL_MODEL_PREFERENCE))
    for path in candidates:
        if path and Path(path).exists():
            try:
                emb = Model2VecEmbedder(path)
                emb._load()
                return emb
            except Exception:
                log.debug("model load failed, trying next candidate", exc_info=True)
    return HashingEmbedder()


# --------------------------------------------------------------------------
# RRF fusion
# --------------------------------------------------------------------------

def rrf_fuse(rankings: List[List[int]], weights: Optional[List[float]] = None,
             k: int = 60) -> List[Dict]:
    """Reciprocal-rank fusion over passage-id rankings → [{passage_id, score}]."""
    weights = weights or [1.0] * len(rankings)
    scores: Dict[int, float] = {}
    for ranking, w in zip(rankings, weights):
        for rank, pid in enumerate(ranking):
            scores[pid] = scores.get(pid, 0.0) + w / (k + rank + 1)
    return [{"passage_id": pid, "score": s}
            for pid, s in sorted(scores.items(), key=lambda kv: -kv[1])]


# --------------------------------------------------------------------------
# Retriever
# --------------------------------------------------------------------------

def _fts_query(text: str) -> str:
    toks = [t for t in _TOK.findall((text or "").lower())]
    return " OR ".join(toks[:24]) if toks else '""'


def _trigram_query(text: str) -> str:
    toks = [t for t in _TOK.findall((text or "").lower()) if len(t) >= 3]
    return " OR ".join(f'"{t}"' for t in toks[:16]) if toks else '""'


class HybridRetriever:
    def __init__(self, db, embedder=None):
        self.db = db
        self.embedder = embedder or HashingEmbedder()
        self._vec_ready = False

    # -- indexing ---------------------------------------------------------------
    def ensure_vectors(self) -> bool:
        """Build the vec table for this embedder's dim and embed missing passages."""
        try:
            self.db.ensure_vec_table(int(self.embedder.dim))
        except Exception:
            return False
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT p.id, p.text FROM passages p LEFT JOIN passage_vec_fallback v"
                " ON v.passage_id=p.id WHERE v.passage_id IS NULL LIMIT 5000").fetchall()
            vec_rows = set()
            try:
                vec_rows = {r[0] for r in conn.execute("SELECT rowid FROM passage_vecs").fetchall()}
            except Exception:
                log.debug("suppressed exception (law-4c)", exc_info=True)
        todo = [(pid, txt) for pid, txt in rows if pid not in vec_rows]
        if todo:
            vectors = self.embedder.encode([t for _, t in todo])
            for (pid, _), vec in zip(todo, vectors):
                self.db.store_vector(int(pid), vec)
        self._vec_ready = True
        return True

    # -- channels ------------------------------------------------------------------
    def _bm25(self, query: str, limit: int = 50) -> List[int]:
        q = _fts_query(query)
        if q == '""':
            return []
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT rowid FROM passages_fts WHERE passages_fts MATCH ?"
                " ORDER BY bm25(passages_fts) LIMIT ?", (q, limit)).fetchall()
        return [r[0] for r in rows]

    def _trigram(self, query: str, limit: int = 50) -> List[int]:
        q = _trigram_query(query)
        if q == '""':
            return []
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT rowid FROM passages_trigram WHERE passages_trigram MATCH ?"
                " ORDER BY bm25(passages_trigram) LIMIT ?", (q, limit)).fetchall()
        return [r[0] for r in rows]

    def _vec(self, query: str, limit: int = 50) -> List[int]:
        if not self._vec_ready:
            self.ensure_vectors()
        if not self._vec_ready:
            return []
        qv = self.embedder.encode_one(query)
        hits = self.db.vector_search(qv, limit=limit)
        return [int(h["passage_id"]) for h in hits]

    def _entity_hop(self, seed_ids: List[int], hops: int = 2,
                    beam: int = 100, idf_damping: bool = True) -> List[int]:
        """SAG2: expand seed passages through shared entities (2 hops).

        Entities are ordered by IDF (rarer first) when `idf_damping` is
        on — document frequency comes from the entities table — so the
        beam (blueprint default 100) is spent on discriminative entities
        rather than ubiquitous ones present on every page.
        """
        from entities_dedup import extract_entities
        seen = list(dict.fromkeys(seed_ids))
        frontier = list(seen)
        with self.db.connect() as conn:
            texts = {}
            for pid in frontier:
                row = conn.execute("SELECT text FROM passages WHERE id=?", (pid,)).fetchone()
                if row:
                    texts[pid] = row[0]
            total_passages = conn.execute(
                "SELECT COUNT(*) FROM passages").fetchone()[0] or 1
        for _hop in range(hops):
            entities = set()
            for txt in texts.values():
                for e in extract_entities(txt):
                    entities.add(e["value"])
            entities = list(entities)
            if idf_damping and entities:
                marks = ",".join("?" * len(entities))
                with self.db.connect() as conn:
                    dfs = {v: c for v, c in conn.execute(
                        f"SELECT value, COUNT(DISTINCT passage_id) FROM entities"
                        f" WHERE value IN ({marks}) GROUP BY value",
                        entities).fetchall()}
                def _idf(ent: str) -> float:
                    return math.log((total_passages + 1.0)
                                    / (float(dfs.get(ent, 0)) + 1.0)) + 1.0
                entities.sort(key=lambda e: (-_idf(e), e))
            new_ids: List[int] = []
            for ent in entities[:beam]:
                q = _trigram_query(ent) if len(ent) >= 3 else _fts_query(ent)
                if q == '""':
                    continue
                with self.db.connect() as conn:
                    try:
                        rows = conn.execute(
                            "SELECT rowid FROM passages_trigram"
                            " WHERE passages_trigram MATCH ? LIMIT 20", (q,)).fetchall()
                    except Exception:
                        continue
                for (pid,) in rows:
                    if pid not in seen and pid not in new_ids:
                        new_ids.append(pid)
            if not new_ids:
                break
            seen.extend(new_ids)
            texts = {}
            with self.db.connect() as conn:
                for pid in new_ids[:beam]:
                    row = conn.execute("SELECT text FROM passages WHERE id=?", (pid,)).fetchone()
                    if row:
                        texts[pid] = row[0]
        return seen[len(seed_ids):]

    # -- public RLM-tool surface -----------------------------------------------------
    def sag2_expand(self, seed_ids: List[int], hops: int = 2,
                    beam: int = 100) -> List[Dict]:
        """Tool `sag2_expand`: 2-hop entity expansion → passage records."""
        ids = self._entity_hop([int(i) for i in seed_ids], hops=hops, beam=beam)
        return self.fetch_passages(ids)

    def fetch_passages(self, passage_ids: List[int], limit: int = 48) -> List[Dict]:
        """Tool `fetch_passages`: passage records by id."""
        out: List[Dict] = []
        with self.db.connect() as conn:
            for pid in list(passage_ids)[:int(limit)]:
                row = conn.execute(
                    "SELECT p.id, p.doc_id, p.text, d.url FROM passages p"
                    " JOIN documents d ON d.id=p.doc_id WHERE p.id=?",
                    (int(pid),)).fetchone()
                if row:
                    out.append({"passage_id": row[0], "doc_id": row[1],
                                "text": row[2], "url": row[3]})
        return out

    def service_history(self, target: str, limit: int = 50) -> List[Dict]:
        """Tool `get_service_history`: document/version history for an
        onion host or URL fragment (newest first, with version counts)."""
        needle = (target or "").strip()
        if not needle:
            return []
        hosts = re.findall(r"[a-z2-7]{56}\.onion", needle, re.I)
        like = f"%{hosts[0] if hosts else needle}%"
        out: List[Dict] = []
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT id, url, fetched_at, sha256 FROM documents"
                " WHERE url LIKE ? ORDER BY fetched_at DESC LIMIT ?",
                (like, int(limit))).fetchall()
            for doc_id, url, fetched_at, sha in rows:
                versions = conn.execute(
                    "SELECT COUNT(*) FROM documents WHERE url=?",
                    (url,)).fetchone()[0]
                out.append({"doc_id": doc_id, "url": url,
                            "fetched_at": fetched_at, "sha256": sha,
                            "versions": int(versions)})
        return out

    # -- combined -------------------------------------------------------------------
    def retrieve(self, query: str, top_k: int = 12) -> List[Dict]:
        bm25 = self._bm25(query)
        trigram = self._trigram(query)
        vec = self._vec(query)
        seeds = list(dict.fromkeys(bm25[:8] + trigram[:8] + vec[:8]))
        sag2_extra = self._entity_hop(seeds) if seeds else []
        fused = rrf_fuse([bm25, trigram, vec, sag2_extra],
                         weights=[1.0, 1.0, 1.2, 0.8])
        channels = {}
        for name, ranking in (("bm25", bm25), ("trigram", trigram),
                              ("vec", vec), ("sag2", sag2_extra)):
            for pid in ranking:
                channels.setdefault(pid, []).append(name)
        out = []
        with self.db.connect() as conn:
            for item in fused[:top_k]:
                pid = item["passage_id"]
                row = conn.execute(
                    "SELECT p.id, p.doc_id, p.text, d.url FROM passages p"
                    " JOIN documents d ON d.id=p.doc_id WHERE p.id=?", (pid,)).fetchone()
                if row:
                    out.append({"passage_id": row[0], "doc_id": row[1],
                                "text": row[2], "url": row[3],
                                "score": round(item["score"], 6),
                                "channels": channels.get(pid, [])})
        return out
