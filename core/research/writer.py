"""
Answer writer (Perplexica writer technique).

Synthesizes a well-structured answer with inline [n] citations mapped to a
numbered list of sources, from the retrieved + extracted context. Produces a
streaming token iterator when streaming is enabled.
"""

import logging
import re
from typing import Dict, List, Iterator, Optional

logger = logging.getLogger(__name__)

_WRITER_PROMPT = """\
You are Vireon, an AI research engine for dark-web OSINT. Produce a detailed,
well-structured answer to the user's question using ONLY the numbered sources
in <context>. Requirements:

- Structure: use clear headings (## ...) and paragraphs or bullet points.
- Citations: cite EVERY fact with inline [n] matching the numbered source.
  Example: "The service is a bitcoin mixer that accepts Monero[1][2]."
- Depth: cover the question comprehensively; if nothing relevant was found,
  say: "Hmm, I could not find relevant information. Would you like me to search again?"
- Tone: neutral, journalistic, professional. Use Markdown.
- Sources: below the answer, list "## Sources" as a numbered list.

<context>
{context}
</context>

Current date (UTC): {date}

User question: {question}
"""


class AnswerWriter:
    def __init__(self, ai_client=None):
        self.ai_client = ai_client

    def _build_context(self, sources: List[Dict]) -> str:
        """Render selected sources into the numbered <context> block.

        Each source is assumed to be a pre-budgeted chunk (from the
        ContextWindowManager) with a FULL url, so no content is arbitrarily cut
        and citations always resolve to complete links.
        """
        blocks = []
        for i, s in enumerate(sources, start=1):
            title = s.get("title") or s.get("url")
            content = s.get("content") or s.get("snippet") or ""
            blocks.append(f"[{i}] Title: {title}\nURL: {s.get('url')}\n{content}")
        return "\n\n".join(blocks)

    @staticmethod
    def format_answer(answer: str, sources: List[Dict]) -> str:
        """Guarantee the final answer ends with a complete, deduplicated
        '## Sources' block containing every source's FULL url (never truncated,
        never placeholder). Idempotent: if the LLM already emitted a Sources
        block, we still append ours to guarantee completeness."""
        if not sources:
            return answer
        block = "\n\n## Sources\n"
        seen = set()
        for i, s in enumerate(sources, start=1):
            url = (s.get("url") or "").strip()
            if not url or url in seen:
                continue
            seen.add(url)
            title = (s.get("title") or "").strip() or url
            block += f"{i}. {title} — {url}\n"
        block = block.rstrip("\n")
        # Avoid duplicating if the answer already contains an identical Sources block.
        if block in answer:
            return answer
        return answer.rstrip() + block

    def write(self, question: str, sources: List[Dict], mode: str = "balanced",
              stream: bool = False) -> object:
        """Return (answer, sources). If stream=True, returns (iterator, sources)."""
        from datetime import datetime, timezone
        context = self._build_context(sources)
        prompt = _WRITER_PROMPT.format(
            context=context, date=datetime.now(timezone.utc).isoformat(),
            question=question)
        if mode == "quality":
            prompt += ("\n\nMODE: quality. Generate a very deep, comprehensive "
                       "research-report-style answer (2000+ words if the context allows).")

        if self.ai_client is None:
            fallback = self.format_answer(self._fallback_answer(question, sources), sources)
            return (iter([fallback]) if stream else fallback, sources)

        try:
            cfg = self.ai_client.get_active_config()
            # No API key configured: skip straight to the deterministic fallback
            # writer instead of attempting a request that would only fail (and
            # log a misleading error). The fallback still emits full citations.
            if not (cfg or {}).get("api_key"):
                fallback = self.format_answer(self._fallback_answer(question, sources), sources)
                return (iter([fallback]) if stream else fallback, sources)
            if stream:
                return self._stream(prompt, cfg), sources
            import asyncio
            answer = asyncio.run(self.ai_client.make_api_request(
                config=cfg, model=cfg["model_name"],
                messages=[{"role": "user", "content": prompt}]))
            return self.format_answer(answer, sources), sources
        except Exception as e:
            logger.warning("writer LLM failed, using fallback: %s", e)
            fallback = self.format_answer(self._fallback_answer(question, sources), sources)
            return (iter([fallback]) if stream else fallback, sources)

    def _stream(self, prompt: str, cfg: Dict) -> Iterator[str]:
        # Chunked pseudo-stream: our AI client returns whole responses; yield the
        # answer in sentence chunks so the UI can progressively render.
        import asyncio
        try:
            answer = asyncio.run(self.ai_client.make_api_request(
                config=cfg, model=cfg["model_name"],
                messages=[{"role": "user", "content": prompt}]))
        except Exception as e:
            answer = f"[synthesis error: {e}]"
        for chunk in re.split(r"(?<=[.!?])\s+", answer):
            if chunk:
                yield chunk + " "

    def _fallback_answer(self, question: str, sources: List[Dict]) -> str:
        lines = [f"# Findings: {question}", ""]
        if not sources:
            lines.append("Hmm, I could not find relevant information. "
                         "Would you like me to search again?")
        else:
            for i, s in enumerate(sources, start=1):
                title = s.get("title") or s.get("url")
                lines.append(f"[{i}] {title} — {s.get('url')}")
        lines.append("")
        lines.append("## Sources")
        for i, s in enumerate(sources, start=1):
            lines.append(f"{i}. {s.get('title')} — {s.get('url')}")
        return "\n".join(lines)
