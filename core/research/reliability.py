"""
Source reliability + evidence strength model (Blueprint §59, §125, §126).

Reliability is contextual: a forum source is excellent evidence of what a
participant publicly claimed, but poor evidence that the claim is objectively
true. We score sources across dimensions (authority, originality, freshness,
specificity, independence) and derive an evidence-strength label that the UI
shows (Observed / Reported / Corroborated / Contradicted / Unverified /
Unavailable) so the product never overclaims (Blueprint §126).
"""

import re
from typing import Dict, List

# source-type authority priors (heuristic, configurable)
_TYPE_AUTHORITY = {
    "marketplace": 0.5, "forum": 0.4, "seed-directory": 0.5,
    "offline-index": 0.6, "ahmia-live": 0.6, "multi-engine-live": 0.5,
    "deep-research-crawl": 0.7, "field-test": 0.6,
    "imported": 0.5, "filesystem": 0.5, "manual": 0.5, "general": 0.4,
}
_HAS_URL = re.compile(r"https?://")


def _specifcity_score(text: str) -> float:
    """Higher when the passage is specific (numbers, named entities, hashes)."""
    if not text:
        return 0.0
    signals = 0
    if re.search(r"\d", text):
        signals += 1
    if re.search(r"\b[a-z2-7]{16,56}\.onion\b", text, re.I):
        signals += 1
    if re.search(r"\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b", text):
        signals += 1
    if re.search(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", text):
        signals += 1
    return min(1.0, 0.3 + signals * 0.2)


class ReliabilityModel:
    def score_source(self, source: Dict) -> Dict:
        """Score a source across reliability dimensions. Returns a dict."""
        stype = source.get("source", "general")
        authority = _TYPE_AUTHORITY.get(stype, 0.5)
        text = source.get("content") or source.get("snippet") or ""
        specificity = _specifcity_score(text)
        has_url = 1.0 if _HAS_URL.search(source.get("url", "")) else 0.0
        freshness = 0.5  # depends on retrieved_at; heuristic default
        independence = 0.5  # single-source default; corroboration raises it
        composite = round(0.35 * authority + 0.25 * specificity +
                          0.15 * has_url + 0.15 * freshness + 0.10 * independence, 3)
        return {
            "authority": authority,
            "originality": specificity,
            "freshness": freshness,
            "evidence_specificity": specificity,
            "independence": independence,
            "composite": composite,
        }

    def evidence_strength(self, sources: List[Dict],
                          contradictions: List[Dict] = None,
                          independent_count: int = 0) -> str:
        """Return an analyst-friendly evidence label (Blueprint §126)."""
        if not sources:
            return "Unavailable"
        if contradictions:
            return "Contradicted"
        avg = sum(self.score_source(s)["composite"] for s in sources) / len(sources)
        if independent_count >= 2 and avg >= 0.5:
            return "Corroborated"
        if independent_count == 1 and avg >= 0.6:
            return "Observed"
        if avg >= 0.5:
            return "Reported"
        return "Unverified"

    def score_sources(self, sources: List[Dict]) -> List[Dict]:
        """Attach a reliability score to each source."""
        out = []
        for s in sources:
            score = self.score_source(s)
            out.append({**s, "reliability": score})
        return out
