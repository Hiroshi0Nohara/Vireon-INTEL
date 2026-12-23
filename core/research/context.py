"""
Context-window manager for the research engine.

Solves the token-input-limit problem: after deep-crawling many pages the raw
content can easily exceed the LLM's context window. This module:

1. Estimates token counts (tiktoken-compatible heuristic; no heavy dep).
2. Chunks long scraped text into overlapping windows.
3. Selects the most relevant chunks up to a caller-specified token budget, so
   the writer's <context> always fits regardless of how much was scraped.

Sources keep their FULL url (never truncated) even when their text content is
cut, so citations always resolve to complete links.
"""

import logging
import re
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# Approx 4 chars/token for mixed text; English prose ~4-4.5, URLs/onion dense.
_CHARS_PER_TOKEN = 4.0

# Sentence-ish split points for chunking (Perplexica-style overlap chunking).
_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+|- ")


def estimate_tokens(text: str) -> int:
    """Estimate token count. Returns >=1 for non-empty text."""
    if not text:
        return 0
    return max(1, int(len(text) / _CHARS_PER_TOKEN))


def _split_oversized(text: str, max_tokens: int) -> List[str]:
    """Hard-split a single oversized segment into sub-slices at word boundaries.

    Each word is ~1 token for prose, so chunking to `max_tokens` words yields
    slices of ~max_tokens tokens (the chars/token heuristic is applied again by
    the caller's token estimate; using max_tokens words is a safe upper bound).
    """
    words = text.split()
    if not words:
        return [""]
    words_per_chunk = max(1, int(max_tokens * 0.8))
    return [" ".join(words[i:i + words_per_chunk])
            for i in range(0, len(words), words_per_chunk)]


def chunk_text(text: str, max_tokens: int = 512, overlap_tokens: int = 64) -> List[str]:
    """Split text into overlapping token-budgeted chunks."""
    if not text:
        return []
    segments = [s for s in _SPLIT_RE.split(text) if s and s.strip()]
    if not segments:
        segments = [text]

    # Expand any segment that alone exceeds the budget.
    expanded: List[str] = []
    for s in segments:
        if estimate_tokens(s) > max_tokens:
            expanded.extend(_split_oversized(s, max_tokens))
        else:
            expanded.append(s)
    segments = expanded

    seg_tokens = [estimate_tokens(s) for s in segments]
    chunks: List[str] = []
    start = 0
    n = len(segments)

    while start < n:
        end = start
        total = 0
        while end < n and total + seg_tokens[end] <= max_tokens:
            total += seg_tokens[end]
            end += 1
        if end == start:  # a single sub-slice still exceeds budget; keep it anyway
            end = start + 1

        chunk = " ".join(segments[start:end])

        # carry overlap tokens from the previous chunk tail
        if chunks and start > 0:
            carry = []
            carry_tokens = 0
            j = start - 1
            while j >= 0 and carry_tokens + seg_tokens[j] <= overlap_tokens:
                carry.append(segments[j])
                carry_tokens += seg_tokens[j]
                j -= 1
            if carry:
                chunk = " ".join(reversed(carry)) + " " + chunk

        chunks.append(chunk.strip())
        start = end

    return chunks


class ContextWindowManager:
    """Builds a token-budgeted <context> from a ranked list of sources."""

    def __init__(self, max_context_tokens: int = 6000,
                 chunk_tokens: int = 512, overlap_tokens: int = 64):
        self.max_context_tokens = max_context_tokens
        self.chunk_tokens = chunk_tokens
        self.overlap_tokens = overlap_tokens

    def _chunk_source(self, source: Dict) -> List[Dict]:
        """Return a list of chunk-dicts for a source, each with full url."""
        text = source.get("content") or source.get("snippet") or ""
        base = {
            "url": source.get("url", ""),
            "title": source.get("title") or source.get("url", ""),
            "score": source.get("score", 0),
            "source": source.get("source", ""),
        }
        if estimate_tokens(text) <= self.chunk_tokens:
            return [{**base, "content": text}]
        return [{**base, "content": c} for c in chunk_text(
            text, self.chunk_tokens, self.overlap_tokens)]

    def build_context(self, sources: List[Dict]) -> List[Dict]:
        """
        Select the most relevant source-chunks that fit within the token budget.

        Returns a flat list of {url, title, content, score, source} chunks (in
        relevance order) whose total tokens <= max_context_tokens. Full URLs are
        always preserved on every chunk.
        """
        # Expand into per-source chunks.
        chunks: List[Dict] = []
        for s in sources:
            chunks.extend(self._chunk_source(s))

        # Sort by relevance score (highest first), stable.
        chunks.sort(key=lambda c: c.get("score", 0), reverse=True)

        selected: List[Dict] = []
        total = 0
        for c in chunks:
            t = estimate_tokens(c.get("content", ""))
            if total + t > self.max_context_tokens:
                continue
            selected.append(c)
            total += t

        logger.debug("context budget: %d/%d tokens across %d chunks",
                     total, self.max_context_tokens, len(selected))
        return selected

    def render_context(self, selected_chunks: List[Dict]) -> str:
        """Render selected chunks into the numbered <context> block."""
        blocks = []
        for i, c in enumerate(selected_chunks, start=1):
            blocks.append(f"[{i}] Title: {c.get('title')}\n"
                          f"URL: {c.get('url')}\n{c.get('content')}")
        return "\n\n".join(blocks)


_default = ContextWindowManager()


def get_context_manager(max_context_tokens: Optional[int] = None) -> ContextWindowManager:
    if max_context_tokens is None:
        return _default
    return ContextWindowManager(max_context_tokens=max_context_tokens)
