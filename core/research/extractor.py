"""
Dense fact extractor (Perplexica scrapeURL technique).

Given a scraped page + the queries used to find it, extract concise, factual,
bullet-point "facts" that directly help answer the queries — high noise-to-signal
ratio, no filler. Uses the configured LLM when available; falls back to clean
text truncation / sentence extraction so the pipeline works offline.
"""

import logging
import re
import json
from typing import Dict, List

logger = logging.getLogger(__name__)

_EXTRACTOR_PROMPT = """\
Assistant is an AI information extractor. Shared below is scraped content from a
page and the queries used to retrieve it. Extract relevant, factual, concise
bullet points that help answer the queries.

Rules:
1. Relevance: extract facts that answer the queries; ignore navigation/UI noise.
2. High density: drop marketing fluff; use terse telegraphic facts.
3. Numbers: NEVER summarize numbers; preserve exact values.
4. Merge duplicates; avoid filler sentences.
5. Output ONLY a JSON object: {"extracted_facts": "list of bullet facts"}

Query: {query}
Content:
{content}
"""


class FactExtractor:
    def __init__(self, ai_client=None):
        self.ai_client = ai_client

    def extract(self, query: str, content: str, max_chars: int = 6000) -> List[str]:
        if not content:
            return []
        content = content[:max_chars]
        if self.ai_client is not None:
            try:
                return self._extract_llm(query, content)
            except Exception as e:
                logger.debug("LLM extract failed: %s", e)
        return self._extract_heuristic(content)

    def _extract_llm(self, query: str, content: str) -> List[str]:
        import asyncio
        cfg = self.ai_client.get_active_config()
        response = asyncio.run(self.ai_client.make_api_request(
            config=cfg, model=cfg["model_name"],
            messages=[{"role": "user", "content": _EXTRACTOR_PROMPT.format(
                query=query, content=content)}]))
        try:
            text = response.strip().strip("`").strip("json").strip()
            data = json.loads(text)
            facts = data.get("extracted_facts", "")
            if isinstance(facts, str):
                return [f.strip("-• \n") for f in facts.splitlines() if f.strip("-• \n ")]
        except Exception:
            pass
        return self._extract_heuristic(content)

    def _extract_heuristic(self, content: str) -> List[str]:
        # Sentence-level extraction, dropping obvious UI/noise lines.
        noise = re.compile(r"(click|subscribe|sign up|log in|menu|home|search|more|read more|cookie)",
                           re.IGNORECASE)
        sentences = re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", content))
        out = []
        for s in sentences:
            s = s.strip()
            if len(s) < 20 or len(s) > 500:
                continue
            if noise.search(s) and len(s) < 60:
                continue
            out.append(s)
            if len(out) >= 12:
                break
        return out
