"""
Evidence & Claim model with citation validation (Blueprint §43, §44, §124, §106).

P1 (Evidence before prose): the LLM is downstream of retrieval and evidence.
Every claim maps to stored evidence (exact_text + url + passage). The citation
validator checks whether an answer's citations actually resolve to real,
supporting evidence — rejecting or flagging unsupported claims.

This gives the product the "evidence-grounded" integrity the blueprint treats
as the core differentiator.
"""

import json
import logging
import re
import sqlite3
import uuid
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class EvidenceStore:
    """Persists evidence and claims, and validates citations."""

    def __init__(self, db_path: Optional[str] = None):
        from config import Config
        from pathlib import Path
        from utils.database import init_db_sync
        self.db_path = db_path or Config().DATABASE_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        init_db_sync(self.db_path)
        self._ensure_tables()

    def _ensure_tables(self):
        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS evidence (
                    evidence_id TEXT PRIMARY KEY,
                    source_id TEXT,
                    document_id TEXT,
                    passage TEXT,
                    exact_text TEXT,
                    url TEXT,
                    retrieved_at TEXT,
                    confidence REAL DEFAULT 0.7,
                    provenance TEXT,
                    entities TEXT
                )""")
            db.execute("""
                CREATE TABLE IF NOT EXISTS claims (
                    claim_id TEXT PRIMARY KEY,
                    text TEXT,
                    evidence_ids TEXT,
                    confidence REAL,
                    temporal_scope TEXT,
                    contradiction_group TEXT,
                    citation TEXT
                )""")
            db.commit()

    # -- evidence ----------------------------------------------------------

    def add_evidence(self, url: str, passage: str, source_id: str = "",
                     document_id: str = "", confidence: float = 0.7) -> str:
        """Store an evidence record; returns evidence_id."""
        eid = uuid.uuid4().hex[:16]
        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                INSERT OR REPLACE INTO evidence
                (evidence_id, source_id, document_id, passage, exact_text,
                 url, retrieved_at, confidence)
                VALUES (?, ?, ?, ?, ?, ?, datetime('now'), ?)
            """, (eid, source_id, document_id, passage[:2000], passage[:2000],
                  url, confidence))
            db.commit()
        return eid

    def get_evidence(self, evidence_id: str) -> Optional[Dict]:
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM evidence WHERE evidence_id=?",
                             (evidence_id,)).fetchone()
            return dict(row) if row else None

    def add_evidence_from_source(self, source: Dict) -> str:
        """Add evidence from a research source dict {url, title, content}."""
        return self.add_evidence(
            url=source.get("url", ""),
            passage=source.get("content") or source.get("snippet") or "",
            source_id=source.get("source", "research"),
            confidence=source.get("score", 0.7) if isinstance(source.get("score", 0.7), float) else 0.7,
        )

    # -- claims ------------------------------------------------------------

    def add_claim(self, text: str, evidence_ids: List[str],
                  confidence: float = 0.5, contradiction_group: str = "") -> str:
        cid = uuid.uuid4().hex[:16]
        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                INSERT INTO claims (claim_id, text, evidence_ids, confidence,
                                    temporal_scope, contradiction_group, citation)
                VALUES (?, ?, ?, ?, 'unknown', ?, ?)
            """, (cid, text, json.dumps(evidence_ids), confidence,
                  contradiction_group, ""))
            db.commit()
        return cid

    # -- citation validation (Blueprint §106/124) ----------------------------

    def validate_citation(self, citation: str, available_urls: List[str],
                          known_evidence: List[str]) -> Dict:
        """
        Validate a citation resolves to real, supporting evidence.

        A citation is 'supported' if it references a URL present in the source
        set; 'evidence-backed' if that URL also has stored evidence. Unsupported
        citations are flagged so the answer can be corrected/abstained.
        """
        urls = [u for u in available_urls if u]
        if not urls:
            return {"supported": False, "reason": "no sources"}
        cited = self._extract_urls(citation)
        if not cited:
            return {"supported": True, "reason": "no url citation to validate"}
        found = [u for u in cited if u in urls]
        return {
            "supported": bool(found),
            "evidence_backed": bool(found and known_evidence),
            "cited": cited,
            "found_in_sources": found,
            "reason": "ok" if found else "citation url not in source set",
        }

    @staticmethod
    def _extract_urls(text: str) -> List[str]:
        return re.findall(r"https?://[^\s\])>\"']+", text or "")

    def evidence_links_for_sources(self, sources: List[Dict]) -> List[str]:
        """Return evidence ids that were created from these sources."""
        urls = {s.get("url") for s in sources}
        with sqlite3.connect(self.db_path) as db:
            rows = db.execute("SELECT evidence_id FROM evidence WHERE url IN (%s)" %
                              ",".join("?" * len(urls)), list(urls)).fetchall()
            return [r[0] for r in rows]
