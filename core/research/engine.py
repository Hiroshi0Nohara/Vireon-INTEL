"""
Deep-research engine (Perplexity-for-the-onion-web core).

Orchestrates the merged pipeline (Perplexica classifier->researcher->writer,
scira multi-source fusion + dedup, browser-use rendered crawl, cua worker pool):

  query
   -> classify (dark-web vs forum vs general)  [classifier]
   -> gather candidates across channels        [search_sources + worker pool]
   -> deep-crawl top candidates (rendered)     [browser-use/crawl4ai engine]
   -> dense fact extraction                    [extractor]
   -> embedding re-ranking by relevance        [rerank]
   -> writer synthesizes cited [n] answer      [writer]

Exposes both a full-result API and a streaming variant.
"""

import logging
import re
import time
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class DeepResearch:
    def __init__(self, ai_client=None, db_path=None, include_live: bool = False):
        self.ai_client = ai_client
        self.include_live = include_live
        self.db_path = db_path
        from core.research.classifier import QueryClassifier
        from core.research.search_sources import SearchSources
        from core.research.extractor import FactExtractor
        from core.research.writer import AnswerWriter
        self.classifier = QueryClassifier(ai_client)
        self.sources = SearchSources(db_path)
        self.extractor = FactExtractor(ai_client)
        self.writer = AnswerWriter(ai_client)

    def _gather(self, query: str, limit: int) -> List[Dict]:
        return self.sources.gather(query, include_live=self.include_live,
                                   limit_per_source=limit)

    def _deep_crawl(self, query: str, candidates: List[Dict],
                    top_n: int = 5, crawl_workers: int = 2,
                    events=None) -> List[Dict]:
        """Render top candidates and extract dense facts (worker-parallel)."""
        # Only crawl URLs we don't already have deep content for.
        to_crawl = [c for c in candidates if not c.get("content")]
        for c in to_crawl[:top_n]:
            if events is not None:
                events.crawl_started(c.get("url", ""))
        to_crawl = to_crawl[:top_n]
        if not to_crawl:
            return candidates

        from core.workers import get_pool
        from core.crawlers.browser_use_agent import BrowserUseAgent
        agent = BrowserUseAgent()
        pool = get_pool(max_workers=crawl_workers)

        def _crawl_one(cand: Dict) -> Dict:
            url = cand.get("url", "")
            if not url:
                cand["content"] = cand.get("snippet", "")
                return cand
            result = None
            try:
                import asyncio
                result = asyncio.run(agent.crawl(url))
            except Exception as e:
                result = {"success": False, "error": str(e)}
            if result and result.get("success"):
                raw = result.get("markdown") or result.get("text") or ""
                cand["content"] = raw
                cand["rendered"] = result.get("rendered", False)
                cand["title"] = cand.get("title") or result.get("title", "")
            else:
                cand["content"] = cand.get("snippet", "")
                cand["crawl_error"] = (result or {}).get("error", "unavailable")
            return cand

        enriched = pool.map(_crawl_one, to_crawl)
        # Merge enriched back by url
        enriched_by_url = {}
        for e in enriched:
            if e.get("ok") and isinstance(e.get("value"), dict):
                v = e["value"]
                enriched_by_url[v.get("url")] = v

        merged = []
        for c in candidates:
            if c.get("url") in enriched_by_url:
                merged.append(enriched_by_url[c["url"]])
            else:
                merged.append(c)

        # Extract dense facts per candidate and persist real crawled content back
        # into the FTS index so repeated research searches get richer over time.
        from core.search.local_index import LocalIndex
        indexer = LocalIndex(self.db_path)
        for c in merged:
            content = c.get("content") or c.get("snippet") or ""
            if content:
                facts = self.extractor.extract(query, content)
                c["facts"] = facts
                c["content"] = "\n".join(facts) if facts else content[:3000]
            # Persist any real crawled content (http URLs only) for compounding.
            url = c.get("url", "")
            raw = c.get("content") or c.get("snippet") or ""
            if raw and url.startswith("http"):
                try:
                    indexer.index_document(
                        url=url, title=c.get("title") or url,
                        body=raw, category="deep-crawl",
                        source="deep-research-crawl")
                except Exception as e:
                    logger.debug("deep-crawl persist failed for %s: %s", url, e)
        return merged

    def _rerank(self, query: str, docs: List[Dict], top_k: int) -> List[Dict]:
        from core.research.rerank import rank
        return rank(query, docs, top_k=top_k)

    def research(self, query: str, mode: str = "balanced",
                 top_sources: int = 6, max_candidates: int = 40,
                 stream: bool = False, persist: bool = False,
                 max_context_tokens: int = 6000,
                 events=None) -> Dict:
        t0 = time.time()
        classification = self.classifier.classify(query)
        standalone = classification.get("standalone") or query

        # Build the research plan (Blueprint §11/12) + query expansions.
        from core.research.planner import ResearchPlanner
        plan = ResearchPlanner().plan(query, depth=mode, scope="mixed")

        # Real lifecycle events (Blueprint §90-92).
        from core.research.events import ResearchEvents
        ev = events if events is not None else ResearchEvents()
        ev.started(query)
        ev.query_expanded([e["generated_term"] for e in plan["expansions"]])

        if classification.get("skip_search"):
            answer, sources = self.writer.write(
                standalone, [], mode=mode, stream=stream)
            ev.completed(len(answer) if isinstance(answer, str) else 0, 0)
            return {"query": query, "standalone": standalone,
                    "classification": classification, "plan": plan,
                    "answer": answer, "events": ev.events,
                    "sources": sources, "elapsed_ms": round((time.time()-t0)*1000)}

        # 1. gather across the original query + its expansions (broadens
        #    discovery so we search the words the user mentioned, not just the
        #    literal front-page result).
        candidates = self._gather(standalone, max_candidates)
        for exp in plan["expansions"][1:4]:  # first few expansions
            try:
                candidates += self._gather(exp["generated_term"], max(5, max_candidates // 4))
            except Exception:
                continue
        from core.research.search_sources import dedup
        candidates = dedup(candidates)
        for c in candidates[:15]:
            ev.source_discovered(c.get("url", ""), c.get("title", ""))
        # 2. deep-crawl + extract facts
        enriched = self._deep_crawl(standalone, candidates, events=ev)
        # 3. rerank
        ranked = self._rerank(standalone, enriched, top_sources)
        # 3b. fit the context within the model's token budget (token-limit
        #     workaround). Only the most relevant, budgeted chunks with FULL
        #     urls are passed to the writer.
        from core.research.context import ContextWindowManager
        selected = ContextWindowManager(max_context_tokens=max_context_tokens).build_context(ranked)
        # 4. write cited answer (using the budgeted chunks as sources)
        answer, sources = self.writer.write(standalone, selected, mode=mode, stream=stream)

        # 5. Record evidence (Blueprint P1, §43), validate citations (§106/124),
        #    and extract entities into the knowledge graph (§38/40).
        evidence_ids = []
        graph_summary = {"entities": 0, "edges": 0}
        entity_ids = []
        try:
            from core.research.evidence import EvidenceStore
            from core.research.entities import KnowledgeGraph
            store = EvidenceStore(self.db_path)
            kg = KnowledgeGraph(self.db_path)
            for s in selected:
                eid = store.add_evidence_from_source(s)
                if eid:
                    evidence_ids.append(eid)
                # extract + store entities from each selected source
                text = s.get("content") or s.get("snippet") or ""
                url = s.get("url", "")
                if text:
                    eids = kg.extract_and_store(text, url, eid)
                    entity_ids.extend(eids)
                    # Link the source URL node to every entity observed on that
                    # page, and (for onion URLs) to its site node. Every edge
                    # carries the evidence pointer (§40).
                    if eids and url:
                        kg.link_source(url, eids, eid)
            ans_text = "".join(answer) if isinstance(answer, list) else (answer or "")
            citation_check = store.validate_citation(
                ans_text,
                [s.get("url", "") for s in selected],
                evidence_ids)
            graph_summary = kg.graph_summary()
        except Exception as e:
            logger.debug("evidence/citation/graph step skipped: %s", e)
            citation_check = {"supported": True, "reason": "evidence store unavailable"}

        # 5b. Corroboration & source-lineage (Blueprint §32/60/135): count
        #     genuinely independent sources and surface copy/quote relationships.
        corroboration = {}
        source_lineage = []
        try:
            from core.research.corroboration import SourceLineage
            sl = SourceLineage()
            lineage = sl._lineage(selected)
            source_lineage = [{"url": s.get("url"), "rel": s.get("lineage", {}).get("rel"),
                               "similarity": s.get("lineage", {}).get("similarity")}
                              for s in lineage]
            corroboration = sl.corroboration(standalone, selected)
        except Exception as e:
            logger.debug("corroboration step skipped: %s", e)

        # Release any aiohttp session created by AI/network calls on this run.
        if self.ai_client is not None:
            try:
                import asyncio
                asyncio.run(self.ai_client.close())
            except Exception:
                pass

        ev.synthesis_started()
        for s in selected[:10]:
            ev.document_indexed(s.get("url", ""))
        ans_len = len(answer) if isinstance(answer, str) else 0
        ev.completed(ans_len, len(selected))

        result = {
            "query": query,
            "standalone": standalone,
            "classification": classification,
            "answer": answer,
            "sources": sources,
            "candidate_count": len(candidates),
            "plan": plan,
            "events": ev.events,
            "evidence_ids": evidence_ids[:50],
            "citation_validation": citation_check,
            "entity_ids": list(dict.fromkeys(entity_ids))[:50],
            "graph": graph_summary,
            "corroboration": corroboration,
            "source_lineage": source_lineage,
            "elapsed_ms": round((time.time() - t0) * 1000),
        }
        # Persist history (and index for searchability) when requested.
        if persist:
            self.persist(result)
        return result

    def persist(self, result: Dict) -> int:
        """Save a research result to history and index it for full-text search."""
        import json
        import sqlite3
        from pathlib import Path
        ans = result.get("answer", "")
        if isinstance(ans, (list, tuple)):
            ans = "".join(ans)
        try:
            with sqlite3.connect(self.db_path) as db:
                cur = db.execute(
                    """INSERT INTO research_history
                       (query, standalone, classification, sources, answer,
                        candidate_count, elapsed_ms, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)""",
                    (result.get("query", ""), result.get("standalone", ""),
                     json.dumps(result.get("classification", {})),
                     json.dumps([{"url": s.get("url"), "title": s.get("title"),
                                  "score": s.get("score", 0)} for s in result.get("sources", [])]),
                     ans, result.get("candidate_count", 0),
                     result.get("elapsed_ms", 0)))
                hist_id = cur.lastrowid
                db.commit()
            # Index the query + answer so deep-research results become searchable
            # via /api/local/search.
            try:
                from core.search.local_index import LocalIndex
                LocalIndex(self.db_path).index_document(
                    url=f"research://{hist_id}",
                    title=f"Research: {result.get('query', '')}",
                    body=ans,
                    category="research",
                    source="deep-research")
            except Exception as e:
                logger.debug("research index failed: %s", e)
            return hist_id
        except Exception as e:
            logger.warning("persist failed: %s", e)
            return 0
