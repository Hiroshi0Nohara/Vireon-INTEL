"""
Corroboration & Source Lineage (Blueprint §32, §60, §135).

Three pages repeating the same original text are NOT three independent
confirmations. This module:
  - detects copy/quote lineage between sources (A copies B, C quotes B),
  - counts genuinely INDEPENDENT sources (after collapsing copies/quotes),
  - computes a corroboration score for a claim across independent sources,
  - exposes a source dependency graph (§135) so an analyst can see whether
    source A cites/copies source B.

Design principle (§32): the evidence engine counts independent information,
not page count alone.
"""

import re
import logging
from typing import Dict, List

logger = logging.getLogger(__name__)

# A passage is considered a "copy" of another if they share >= this Jaccard
# overlap of content words (a quote will be lower, a full copy near 1.0).
COPY_JACCARD = 0.75
QUOTE_JACCARD = 0.35


def _tokens(text: str) -> set:
    return set(re.findall(r"[a-z0-9]{3,}", (text or "").lower()))


def jaccard(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta and not tb:
        return 1.0
    inter = len(ta & tb)
    union = len(ta | tb)
    return inter / union if union else 0.0


class SourceLineage:
    """Detect copy/quote relationships between sources and count independence."""

    def _lineage(self, sources: List[Dict]) -> List[Dict]:
        """For each source, classify its lineage to others: independent,
        copies_of, or quotes. Returns enriched sources with a `lineage` field.

        A source is a *copy* only if its content is essentially contained in
        another (very high overlap AND not substantially longer). It is a
        *quote* only if it is a short fragment of another source. Otherwise it
        is treated as independent — even if it shares some vocabulary.
        """
        out = []
        n = len(sources)
        for i, a in enumerate(sources):
            a_text = a.get("content") or a.get("snippet") or a.get("url", "")
            a_len = len(a_text.split())
            best = None
            best_score = 0.0
            best_rel = None
            for j, b in enumerate(sources):
                if i == j:
                    continue
                b_text = b.get("content") or b.get("snippet") or b.get("url", "")
                score = jaccard(a_text, b_text)
                b_len = len(b_text.split())
                # is a contained in b (copy) or a short fragment (quote)?
                contained = score >= COPY_JACCARD and a_len <= b_len * 1.2
                quote = score >= QUOTE_JACCARD and a_len <= b_len * 0.35
                if contained and score > best_score:
                    best_score = score
                    best = b.get("url")
                    best_rel = "copies_of"
                elif quote and score > best_score:
                    best_score = score
                    best = b.get("url")
                    best_rel = "quotes"
            rel = best_rel or "independent"
            out.append({**a, "lineage": {"rel": rel, "of": best,
                                         "similarity": round(best_score, 3)}})
        return out

    def independent_sources(self, sources: List[Dict]) -> List[Dict]:
        """Return the independent-source representatives.

        When sources form a copy-cluster, one representative is kept (so the
        count reflects independent information, not page count — §32). Truly
        independent sources are always kept. Quotes of a representative are
        collapsed into it.
        """
        enriched = self._lineage(sources)
        reps: List[Dict] = []
        # URLs already represented (via copies) so we don't double-add.
        covered: set = set()
        for s in enriched:
            rel = s["lineage"]["rel"]
            of = s["lineage"].get("of")
            if rel == "independent":
                reps.append(s)
            elif rel in ("copies_of", "quotes") and of in covered:
                continue  # its representative is already counted
            else:
                # This is (or is taken as) the representative of a copy-cluster.
                reps.append(s)
            covered.add(s["url"])
        return reps

    def corroboration(self, claim_text: str, sources: List[Dict]) -> Dict:
        """
        Compute how strongly the claim is corroborated across INDEPENDENT
        sources. Returns {claim, independent_sources, corroborated,
        strength, copies_collapsed, quotes_collapsed}.
        """
        enriched = self._lineage(sources)
        copies = [s for s in enriched if s["lineage"]["rel"] == "copies_of"]
        quotes = [s for s in enriched if s["lineage"]["rel"] == "quotes"]
        # independent representatives (copy-clusters collapse to one; quotes
        # collapse into their representative)
        indep = self.independent_sources(sources)

        # corroboration: how many independent sources actually support the claim
        claim_tok = set(re.findall(r"[a-z0-9]{3,}", claim_text.lower()))
        supporting = 0
        for s in indep:
            stext = s.get("content") or s.get("snippet") or ""
            overlap = len(claim_tok & set(re.findall(r"[a-z0-9]{3,}", stext.lower())))
            if claim_tok and overlap / len(claim_tok) >= 0.5:
                supporting += 1

        n_indep = max(1, len(indep))
        strength = round(supporting / n_indep, 2)
        return {
            "claim": claim_text,
            "independent_sources": len(indep),
            "total_sources": len(sources),
            "copies_collapsed": len(copies),
            "quotes_collapsed": len(quotes),
            "supporting_independent": supporting,
            "corroborated": strength >= 0.5 and len(indep) >= 2,
            "strength": strength,
        }

    def dependency_graph(self, sources: List[Dict]) -> List[Dict]:
        """Build a source dependency graph (Blueprint §135): edges where a
        source copies or quotes another."""
        enriched = self._lineage(sources)
        edges = []
        for s in enriched:
            if s["lineage"]["rel"] != "independent" and s["lineage"].get("of"):
                edges.append({
                    "from": s.get("url"),
                    "to": s["lineage"]["of"],
                    "rel": s["lineage"]["rel"],
                    "similarity": s["lineage"]["similarity"],
                })
        return edges
