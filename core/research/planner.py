"""
Research Planner + Query Expansion (Blueprint §11, §12).

The planner converts a natural-language request into a typed research object
and produces query expansions linked to the original query. This turns the
engine from a single-shot search into an iterative research loop (Blueprint
§141: question -> hypothesis -> retrieve -> observe -> discover -> retrieve...).

Expansions stay linked to their source query with a reason + confidence so the
downstream discovery/crawl can use them without losing provenance.
"""

import logging
import re
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# Common term variants / expansion heuristics.
_ALIASES = {
    "mixer": ["tumbler", "bitcoin mixer", "btc mixer"],
    "bitcoin": ["btc", "crypto"],
    "carding": ["credit cards", "cvv", "card fraud"],
    "credentials": ["logins", "accounts", "combo lists"],
    "drugs": ["marketplace", "vendor", "substances"],
    "hacking": ["exploits", "malware", "pentesting", "infosec"],
    "forum": ["discussion", "community", "board"],
    "market": ["marketplace", "shop", "store", "bazaar"],
    "leak": ["dump", "breach", "exposed data"],
    "fraud": ["scam", "scamming"],
    "weapons": ["arms", "guns"],
    "malware": ["ransomware", "trojan", "stealer"],
}


class ResearchPlanner:
    """Typed research object builder + query expansion."""

    def classify_entities(self, query: str) -> List[str]:
        """Heuristic entity/term extraction from the query."""
        tokens = re.findall(r"[a-z0-9][a-z0-9 \-]{2,}", query.lower())
        # naive: keep multi-word noun-ish phrases
        words = [t for t in tokens if len(t) > 2]
        return words[:8]

    def expand(self, query: str, max_variants: int = 8) -> List[Dict]:
        """Generate query expansions linked to the source query."""
        ql = query.lower()
        expansions = []
        seen = {ql}
        for word in re.split(r"[^a-z0-9]+", ql):
            if word in _ALIASES:
                for alias in _ALIASES[word]:
                    variant = ql.replace(word, alias)
                    if variant not in seen:
                        seen.add(variant)
                        expansions.append({
                            "source_query": query,
                            "generated_term": variant,
                            "reason": f"alias of '{word}'",
                            "confidence": 0.7,
                        })
        # Add the base query itself.
        expansions.insert(0, {
            "source_query": query, "generated_term": query,
            "reason": "base", "confidence": 1.0})
        # Trim.
        expansions = expansions[:max_variants + 1]
        return expansions

    def plan(self, query: str, depth: str = "deep",
             scope: str = "mixed") -> Dict:
        """Build a typed research object (Blueprint §11)."""
        entities = self.classify_entities(query)
        expansions = self.expand(query)
        # Basic intent heuristics.
        is_temporal = any(w in query.lower() for w in
                          ["recent", "current", "new", "latest", "202", "today", "now"])
        is_forum = any(w in query.lower() for w in
                       ["forum", "thread", "what do people", "discussion", "say about"])
        preferred_depth = "forensic" if "investigate" in query.lower() else depth
        return {
            "objective": query,
            "entities": entities,
            "temporal_constraints": ["recent" if is_temporal else "any"],
            "source_constraints": [],
            "geography": [],
            "language_constraints": [],
            "required_evidence": ["independent-source" if not is_forum else "forum-claim"],
            "preferred_depth": preferred_depth,
            "answer_requirements": ["cited", "full-urls"],
            "is_temporal": is_temporal,
            "is_forum": is_forum,
            "scope": scope,
            "expansions": expansions,
            "subquestions": self._subquestions(query),
        }

    def _subquestions(self, query: str) -> List[str]:
        """Split a complex question into subquestions (Blueprint §11)."""
        q = query.strip().rstrip("?")
        parts = re.split(r"\s+(and|also|plus)\s+", q, flags=re.IGNORECASE)
        subs = []
        for p in parts:
            p = p.strip()
            if len(p) > 8 and p.lower() not in ("and", "also", "plus"):
                subs.append(p)
        if not subs:
            subs = [q]
        return subs
