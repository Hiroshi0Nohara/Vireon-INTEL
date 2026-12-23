"""
Research event stream (Blueprint §90, §91, §92, §61).

Emits REAL lifecycle events as a research job progresses (never fake counters):
  research.started, query.expanded, source.discovered, crawl.started,
  crawl.waiting, crawl.completed, document.indexed, evidence.found,
  entity.discovered, synthesis.started, research.completed

A callback/emitter is injected into the engine so the SSE endpoint and the UI
receive genuine progress driven by actual work.
"""

import json
import time
from typing import Callable, Dict, List, Optional


class ResearchEvents:
    """Collects and emits research lifecycle events."""

    def __init__(self, emitter: Optional[Callable[[Dict], None]] = None):
        self.emitter = emitter
        self.events: List[Dict] = []

    def emit(self, etype: str, data: Dict = None):
        ev = {"type": etype, "data": data or {},
              "ts": round(time.time() * 1000)}
        self.events.append(ev)
        if self.emitter:
            try:
                self.emitter(ev)
            except Exception:
                pass
        return ev

    # typed helpers
    def started(self, query): return self.emit("research.started", {"query": query})
    def query_expanded(self, expansions): return self.emit("query.expanded", {"expansions": expansions})
    def source_discovered(self, url, title=""): return self.emit("source.discovered", {"url": url, "title": title})
    def crawl_started(self, url): return self.emit("crawl.started", {"url": url})
    def crawl_waiting(self, url, reason=""): return self.emit("crawl.waiting", {"url": url, "reason": reason})
    def crawl_completed(self, url): return self.emit("crawl.completed", {"url": url})
    def document_indexed(self, url): return self.emit("document.indexed", {"url": url})
    def evidence_found(self, url, n): return self.emit("evidence.found", {"url": url, "count": n})
    def synthesis_started(self): return self.emit("synthesis.started", {})
    def completed(self, answer_len, source_count): return self.emit(
        "research.completed", {"answer_len": answer_len, "source_count": source_count})

    def to_json_lines(self) -> str:
        return "".join("data: " + json.dumps(e) + "\n\n" for e in self.events)
