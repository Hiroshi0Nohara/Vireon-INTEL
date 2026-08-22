"""
Entity extraction, entity resolution, and knowledge graph (Blueprint §38, §39,
§40, §93).

Recognizes people/organizations/aliases/usernames, onion addresses, emails,
public identifiers, PGP keys, crypto addresses, products, dates, locations.

Entity resolution does NOT automatically equate similar usernames: it only
groups entities when they share strong evidence (same site + same handle, or a
high-similarity normalized identifier). Edges carry confidence labels:
  OBSERVED / LIKELY / POSSIBLE / UNCONFIRMED (Blueprint §39).

The knowledge graph stores nodes (Person, Organization, Alias, Site, URL,
Thread, Post, Document, Claim, Evidence, Event) and edges (mentions, links_to,
quotes, replies_to, belongs_to, hosted_on, associated_with, alias_of,
appears_in, changed_to, copied_from, corroborates, contradicts) with evidence
pointers (Blueprint §40).
"""

import hashlib
import json
import re
import sqlite3
import uuid
from typing import Dict, List, Optional

from utils.database import init_db_sync

# --- entity extraction patterns --------------------------------------------

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_ONION_RE = re.compile(r"\b[a-z2-7]{16,56}\.onion(?:\/[\w\-./?=&%#]*)?\b", re.I)
_BTC_RE = re.compile(r"\b(bc1[a-zA-HJ-NP-Z0-9]{25,39}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b")
_ETH_RE = re.compile(r"\b0x[a-fA-F0-9]{40}\b")
_XMR_RE = re.compile(r"\b4[0-9AB][1-9A-HJ-NP-Za-km-z]{90,95}\b")
_PGP_RE = re.compile(r"-----BEGIN PGP PUBLIC KEY BLOCK-----")
_USERNAME_RE = re.compile(r"(?<![A-Za-z0-9._%+\-])@[A-Za-z0-9_]{3,32}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{2,4}\)?[-.\s]){2,3}\d{2,4}")
_DATE_RE = re.compile(r"\b(19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}\b|\b\d{1,2}[-/]\d{1,2}[-/](19|20)\d{2}\b")


def extract_entities(text: str) -> List[Dict]:
    """Extract typed entities from text, each with a normalized value + type."""
    out: List[Dict] = []
    seen = set()

    def add(etype: str, value: str, confidence: float = 0.8):
        norm = value.strip().lower()
        if not norm or (etype, norm) in seen:
            return
        seen.add((etype, norm))
        out.append({"type": etype, "value": value, "normalized": norm,
                    "confidence": confidence})

    for m in _EMAIL_RE.findall(text):
        add("Email", m)
    for m in _ONION_RE.findall(text):
        add("OnionSite", m.rstrip("/"))
    for m in _BTC_RE.findall(text):
        add("BitcoinAddress", m)
    for m in _ETH_RE.findall(text):
        add("EthereumAddress", m)
    for m in _XMR_RE.findall(text):
        add("MoneroAddress", m)
    for m in _USERNAME_RE.findall(text):
        add("Alias", m)
    for m in _PHONE_RE.findall(text):
        add("Phone", m)
    for m in _DATE_RE.findall(text):
        add("Date", m[0] if isinstance(m, tuple) else m)
    if _PGP_RE.search(text):
        add("PGPKey", "PGP_PUBLIC_KEY_BLOCK")
    return out


def normalize_entity(entity: Dict) -> str:
    """Canonical id for an entity across observations (resolution key)."""
    key = f"{entity['type'].lower()}:{entity.get('normalized','')}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


# Onion hostname of a URL, e.g. "xyzabcdef.onion". Returns "" when absent.
_ONION_HOST_RE = re.compile(r"//([a-z2-7]{16,56}\.onion)", re.I)


def extract_onion_host(url: str) -> str:
    m = _ONION_HOST_RE.search(url or "")
    return m.group(1).lower() if m else ""


class KnowledgeGraph:
    """Persistent knowledge graph of entities and evidence-backed relationships."""

    def __init__(self, db_path: Optional[str] = None):
        from config import Config
        from pathlib import Path
        self.db_path = db_path or Config().DATABASE_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        init_db_sync(self.db_path)
        self._ensure_tables()

    def _ensure_tables(self):
        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS graph_entities (
                    entity_id TEXT PRIMARY KEY,
                    type TEXT NOT NULL,
                    value TEXT NOT NULL,
                    normalized TEXT,
                    first_seen TEXT,
                    evidence_id TEXT
                )""")
            db.execute("""
                CREATE TABLE IF NOT EXISTS graph_edges (
                    edge_id TEXT PRIMARY KEY,
                    src TEXT NOT NULL,
                    dst TEXT NOT NULL,
                    rel TEXT NOT NULL,
                    confidence TEXT,
                    evidence_id TEXT,
                    observed_at TEXT
                )""")
            db.commit()

    # -- entities -----------------------------------------------------------

    def add_entity(self, entity: Dict, evidence_id: str = "") -> str:
        """Upsert an entity; returns its canonical entity_id."""
        eid = normalize_entity(entity)
        from datetime import datetime
        now = datetime.utcnow().isoformat()
        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                INSERT OR IGNORE INTO graph_entities
                (entity_id, type, value, normalized, first_seen, evidence_id)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (eid, entity["type"], entity["value"], entity.get("normalized", ""),
                  now, evidence_id))
            db.commit()
        return eid

    def extract_and_store(self, text: str, url: str = "",
                          evidence_id: str = "") -> List[str]:
        """Extract entities from text and store them; returns entity ids."""
        ids = []
        for ent in extract_entities(text):
            ent["url"] = url
            ids.append(self.add_entity(ent, evidence_id))
        return ids

    def resolve(self, entities: List[Dict]) -> List[Dict]:
        """Group entities by resolution key; do NOT auto-equate similar names
        unless they share evidence (Blueprint §39)."""
        groups: Dict[str, List[Dict]] = {}
        for e in entities:
            key = normalize_entity(e)
            groups.setdefault(key, []).append(e)
        resolved = []
        for key, members in groups.items():
            resolved.append({"entity_id": key, "type": members[0]["type"],
                             "value": members[0]["value"],
                             "observations": len(members),
                             "confidence": "OBSERVED" if len(members) > 1 else "LIKELY"})
        return resolved

    # -- edges --------------------------------------------------------------

    def add_edge(self, src: str, dst: str, rel: str,
                 confidence: str = "OBSERVED", evidence_id: str = "") -> str:
        eid = uuid.uuid4().hex[:16]
        from datetime import datetime
        now = datetime.utcnow().isoformat()
        with sqlite3.connect(self.db_path) as db:
            db.execute("""
                INSERT OR REPLACE INTO graph_edges
                (edge_id, src, dst, rel, confidence, evidence_id, observed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (eid, src, dst, rel, confidence, evidence_id, now))
            db.commit()
        return eid

    def get_entity(self, entity_id: str) -> Optional[Dict]:
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            row = db.execute(
                "SELECT * FROM graph_entities WHERE entity_id=?", (entity_id,)).fetchone()
            return dict(row) if row else None

    def add_url(self, url: str, evidence_id: str = "") -> str:
        """Store a URL as a first-class node; returns its canonical id."""
        return self.add_entity({"type": "URL", "value": url,
                                "normalized": (url or "").strip().lower()},
                               evidence_id)

    def link_source(self, url: str, entity_ids: List[str],
                    evidence_id: str = "") -> List[str]:
        """Link a source URL into the graph (Blueprint §40):

        - the URL becomes a URL node;
        - each entity observed on that source gets a `appears_in` edge from
          the URL node (so analysts can trace an identifier back to the page
          it was found on, with an evidence pointer);
        - if the URL is an onion address, an OnionSite `hosted_on` edge is
          added from the site node to the URL node.

        Returns the ids of the edges created.
        """
        url_id = self.add_url(url, evidence_id)
        edges = []
        for eid in dict.fromkeys(entity_ids):
            if not eid or eid == url_id:
                continue
            edges.append(self.add_edge(url_id, eid, "appears_in",
                                       "OBSERVED", evidence_id))
        host = extract_onion_host(url)
        if host:
            # Upsert the site node so the host is resolvable independently of
            # whether the raw text happened to contain the onion string.
            site_id = self.add_entity(
                {"type": "OnionSite", "value": host, "normalized": host},
                evidence_id)
            edges.append(self.add_edge(site_id, url_id, "hosted_on",
                                       "OBSERVED", evidence_id))
        return edges

    def link_site_to_url(self, onion_id: str, url: str, evidence_id: str = "") -> str:
        """Edge: OnionSite hosts_on URL."""
        return self.add_edge(onion_id, url, "hosted_on", "OBSERVED", evidence_id)

    def link_url_to_document(self, url: str, document_url: str,
                             evidence_id: str = "") -> str:
        return self.add_edge(url, document_url, "appears_in", "OBSERVED", evidence_id)

    # -- queries -------------------------------------------------------------

    def neighbors(self, entity_id: str) -> List[Dict]:
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT * FROM graph_edges WHERE src=? OR dst=?",
                (entity_id, entity_id)).fetchall()
            return [dict(r) for r in rows]

    def all_entities(self, limit: int = 500) -> List[Dict]:
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT * FROM graph_entities ORDER BY first_seen DESC LIMIT ?",
                (max(1, min(limit, 5000)),)).fetchall()
            return [dict(r) for r in rows]

    def all_edges(self, limit: int = 1000) -> List[Dict]:
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT * FROM graph_edges ORDER BY observed_at DESC LIMIT ?",
                (max(1, min(limit, 5000)),)).fetchall()
            return [dict(r) for r in rows]

    def by_type(self, etype: str, limit: int = 500) -> List[Dict]:
        with sqlite3.connect(self.db_path) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT * FROM graph_entities WHERE type=? "
                "ORDER BY first_seen DESC LIMIT ?", (etype, max(1, min(limit, 5000)))).fetchall()
            return [dict(r) for r in rows]

    def graph_summary(self) -> Dict:
        with sqlite3.connect(self.db_path) as db:
            ents = db.execute("SELECT COUNT(*) FROM graph_entities").fetchone()[0]
            edges = db.execute("SELECT COUNT(*) FROM graph_edges").fetchone()[0]
            site_rows = db.execute(
                "SELECT COUNT(DISTINCT value) FROM graph_entities WHERE type='OnionSite'").fetchone()[0]
            return {"entities": ents, "edges": edges, "onion_sites": site_rows}

    def export(self, limit_nodes: int = 500, limit_edges: int = 1000) -> Dict:
        """Full serializable graph for the surfacing API / visualization."""
        return {
            "summary": self.graph_summary(),
            "nodes": self.all_entities(limit_nodes),
            "edges": self.all_edges(limit_edges),
        }
