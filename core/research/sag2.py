"""SAG2 embedding-free 2-hop hypergraph retrieval + RRF hybrid fusion
(Gold Master blueprint §A.3, Dec-2026 revision).

Zero LLM calls at index time, zero GPU, zero new dependencies: a bipartite
activation graph between normalized terms (plus deterministic entity tokens:
.onion hosts, wallet-shaped strings, emails) and documents. Query expansion
propagates activation term -> document -> term -> document with IDF damping
(beam=100, hops=2, top_k=12 by default), surfacing passages that share
bridge vocabulary with seed hits but contain no seed term at all — the cases
pure BM25/FTS AND-search silently drops.

`search_hybrid` fuses three ranked lists with Reciprocal Rank Fusion
(k=60): FTS5 unicode61 (bm25), FTS5 trigram (exact substring), and SAG2
activation. Full URLs are preserved untruncated on every result.
"""

import math
import re
import sqlite3
from collections import defaultdict
from typing import Dict, List, Optional, Set

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_.\-]{2,}")
_ENTITY_RE = re.compile(
    r"\b[a-z2-7]{56}\.onion\b"
    r"|\b(bc1[a-z0-9]{20,}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b"
    r"|\b[\w.+-]+@[\w-]+\.[\w.]+\b", re.IGNORECASE)
STOP = frozenset("the and for with from this that are was were been have has had not but".split())


def tokenize(text: str) -> List[str]:
    out = []
    for m in _TOKEN_RE.finditer((text or "").lower()):
        tok = m.group(0).strip(".-")
        if len(tok) >= 3 and tok not in STOP:
            out.append(tok)
    return out


def entity_tokens(text: str) -> List[str]:
    return [m.group(0).lower() for m in _ENTITY_RE.finditer(text or "")]


class Sag2Index:
    """Inverted term/entity -> document index with 2-hop activation."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.docs: Dict[int, Dict] = {}
        self.term_docs: Dict[str, Set[int]] = defaultdict(set)
        self.doc_terms: Dict[int, Set[str]] = {}
        self._idf: Dict[str, float] = {}
        self._load()

    def _load(self) -> None:
        try:
            with sqlite3.connect(self.db_path) as db:
                db.row_factory = sqlite3.Row
                rows = db.execute(
                    "SELECT id, url, title, body FROM documents").fetchall()
        except sqlite3.Error:
            rows = []
        for r in rows:
            doc_id = r["id"]
            terms = set(tokenize(f"{r['title'] or ''} {r['body'] or ''}"))
            terms.update(entity_tokens(r["body"] or ""))
            terms.update(entity_tokens(r["url"] or ""))
            self.docs[doc_id] = {"id": doc_id, "url": r["url"],
                                 "title": r["title"] or ""}
            self.doc_terms[doc_id] = terms
            for t in terms:
                self.term_docs[t].add(doc_id)
        n = max(1, len(self.docs))
        self._idf = {t: math.log(1.0 + n / (1 + len(ids)))
                     for t, ids in self.term_docs.items()}

    def idf(self, term: str) -> float:
        return self._idf.get(term, math.log(1.0 + max(1, len(self.docs))))

    def expand(self, seed_terms: List[str], hops: int = 2, beam: int = 100,
               top_k: int = 12) -> List[Dict]:
        """IDF-damped multi-hop activation. Returns docs ranked by score,
        each annotated with the bridge terms that reached it (`via`)."""
        seeds = [t.lower() for t in seed_terms if t]
        if not seeds or not self.docs:
            return []
        scores: Dict[int, float] = defaultdict(float)
        via: Dict[int, Set[str]] = defaultdict(set)
        # hop 1: seed terms -> documents
        term_activation: Dict[str, float] = {}
        for t in seeds:
            w = self.idf(t)
            term_activation[t] = term_activation.get(t, 0.0) + w
            for d in self.term_docs.get(t, ()):  # exact + entity tokens
                scores[d] += w
                via[d].add(t)
        decay = 0.6
        for hop in range(2, hops + 1):
            # documents -> terms (beam-pruned by activation)
            next_terms: Dict[str, float] = defaultdict(float)
            for d, s in scores.items():
                for t in self.doc_terms.get(d, ()):
                    if t not in term_activation:
                        next_terms[t] += s * self.idf(t)
            top_terms = sorted(next_terms.items(), key=lambda kv: (-kv[1], kv[0]))[:beam]
            new_term_activation: Dict[str, float] = {}
            for t, act in top_terms:
                new_term_activation[t] = act
            # terms -> documents
            for t, act in new_term_activation.items():
                add = act * (decay ** (hop - 1))
                for d in self.term_docs.get(t, ()):
                    scores[d] += add
                    if len(via[d]) < 40:
                        via[d].add(t)
            term_activation.update(new_term_activation)
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:top_k]
        return [{**self.docs[d], "score": round(s, 6),
                 "via": sorted(via[d])} for d, s in ranked if d in self.docs]

    # -- FTS legs ------------------------------------------------------------
    def _fts_ids(self, query: str, table: str, limit: int) -> List[int]:
        phrase = '"' + query.replace('"', '""') + '"'
        try:
            with sqlite3.connect(self.db_path) as db:
                rows = db.execute(
                    f"SELECT rowid FROM {table} WHERE {table} MATCH ?"
                    " ORDER BY rank LIMIT ?", (phrase, limit)).fetchall()
            return [r[0] for r in rows]
        except sqlite3.Error:
            return []

    def trigram_search(self, query: str, limit: int = 50) -> List[int]:
        """Exact-substring leg: finds 56-char fragments unicode61 splits away."""
        if len(query or "") < 3:
            return []
        return self._fts_ids(query, "docs_trigram", limit)

    def fts_search(self, query: str, limit: int = 50) -> List[int]:
        return self._fts_ids(query, "docs_fts", limit)

    # -- hybrid fusion ---------------------------------------------------------
    def search_hybrid(self, query: str, limit: int = 12, rrf_k: int = 60,
                      hops: int = 2) -> List[Dict]:
        """RRF(k=60) over unicode61 FTS + trigram FTS + SAG2 activation."""
        query = (query or "").strip()
        if not query:
            return []
        legs: Dict[str, List[int]] = {}
        fts = self.fts_search(query)
        if fts:
            legs["fts"] = fts
        tri = self.trigram_search(query)
        if tri:
            legs["trigram"] = tri
        sag = self.expand(tokenize(query) + entity_tokens(query),
                          hops=hops, top_k=max(limit * 4, 48))
        if sag:
            legs["sag2"] = [d["id"] for d in sag]
        sag_via = {d["id"]: d["via"] for d in sag}
        fused: Dict[int, float] = defaultdict(float)
        sources: Dict[int, Set[str]] = defaultdict(set)
        for name, ids in legs.items():
            for rank, doc_id in enumerate(ids):
                fused[doc_id] += 1.0 / (rrf_k + rank + 1)
                sources[doc_id].add(name)
        ranked = sorted(fused.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
        out = []
        for doc_id, score in ranked:
            base = self.docs.get(doc_id)
            if base is None:  # doc indexed after Sag2Index was built; fetch live
                try:
                    with sqlite3.connect(self.db_path) as db:
                        row = db.execute(
                            "SELECT id, url, title FROM documents WHERE id=?",
                            (doc_id,)).fetchone()
                    base = ({"id": row[0], "url": row[1], "title": row[2] or ""}
                            if row else None)
                except sqlite3.Error:
                    base = None
            if base is None:
                continue
            out.append({**base, "score": round(score, 6),
                        "sources": sorted(sources[doc_id]),
                        "via": sag_via.get(doc_id, [])})
        return out
