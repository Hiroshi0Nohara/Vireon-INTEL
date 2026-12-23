"""
Query classifier (Perplexica-style).

Determines whether a query needs dark-web search, forum/discussion search, or
can be answered from general knowledge, and produces a self-contained
standalone follow-up. Uses the configured LLM when available; falls back to a
deterministic heuristic so the pipeline always works offline.
"""

import json
import logging
from typing import Dict

logger = logging.getLogger(__name__)

# heuristic signals for dark-web / forum intent
_DARK_SIGNALS = ["onion", "dark web", "darkweb", "marketplace", "dread", "forum",
                 "carding", "vendor", "market", "credentials", "dump", "leak",
                 "hacking", "cybercrime", "hidden service", "hidden wiki", "mixer"]
_FORUM_SIGNALS = ["forum", "thread", "discussion", "community", "dread", "reddit",
                  "what do people", "opinions", "reviews", "say about"]


class QueryClassifier:
    def __init__(self, ai_client=None):
        self.ai_client = ai_client

    def classify(self, query: str) -> Dict:
        q = (query or "").strip()
        if not q:
            return {"skip_search": True, "dark_web_search": False,
                    "forum_search": False, "standalone": "", "mode": "skip"}

        if self.ai_client is not None:
            try:
                return self._classify_llm(q)
            except Exception as e:
                logger.debug("LLM classify failed: %s", e)

        return self._classify_heuristic(q)

    def _classify_heuristic(self, q: str) -> Dict:
        ql = q.lower()
        dark = any(s in ql for s in _DARK_SIGNALS)
        forum = any(s in ql for s in _FORUM_SIGNALS)
        # A query that mentions onion/marketplace/forum is dark-web intent.
        return {
            "skip_search": False,
            "dark_web_search": dark or forum,
            "forum_search": forum,
            "standalone": q,
            "mode": "dark" if (dark or forum) else "web",
        }

    def _classify_llm(self, q: str) -> Dict:
        prompt = (
            "You are a query classifier for a dark-web OSINT research engine. "
            "Classify the query and return JSON only:\n"
            '{"skip_search": bool, "dark_web_search": bool, "forum_search": bool, '
            '"standalone": "self-contained reformulation of the query"}\n'
            "dark_web_search=true if the query targets .onion sites, dark-web "
            "marketplaces/forums, leaked/breached data, or underground services. "
            f"Query: {q}"
        )
        import asyncio
        cfg = self.ai_client.get_active_config()
        response = asyncio.run(self.ai_client.make_api_request(
            config=cfg, model=cfg["model_name"],
            messages=[{"role": "user", "content": prompt}]))
        try:
            data = json.loads(response.strip().strip("`").strip("json"))
            data.setdefault("mode", "dark" if data.get("dark_web_search") else "web")
            return data
        except Exception:
            return self._classify_heuristic(q)
