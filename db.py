"""Single-file SQLite WAL store (Gold Master Pass 1, Dec-2026 rev).

Canonical paths (Windows target; honored on every OS):
  database : data/vireon.db        (override: VIREON_GOLD_DB env / constructor)
Pragmas: journal_mode=WAL, synchronous=NORMAL, foreign_keys=ON,
busy_timeout=15000.

Vector leg: tries to load the `sqlite_vec` extension and create a
`vec0` table with 1-bit (`bit[N]`) binary quantization
(`vec_quantize_binary` / `vec_distance_hamming`). If the extension cannot
load on a host, it transparently falls back to a pure-Python packed-bit
BLOB table with Hamming/cosine computed locally — retrieval never breaks.
The vec table is created lazily by `ensure_vec_table(dim)` once an embedding
dimension is known (Model2Vec blink-8M is loaded by retrieval_sag2.py).

Documents are IMMUTABLE versioned snapshots: re-adding identical content is
idempotent (UNIQUE(url, sha256)); changed content appends a new version and
a `document_diffs` row. Passages carry exact byte offsets into the stored
markdown. Dual FTS5: unicode61 (general) + trigram (exact substrings).
"""

import logging

log = logging.getLogger(__name__)

import hashlib
import os
import sqlite3
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_DB_PATH = str(REPO_ROOT / "data" / "vireon.db")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS investigations (
    id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT NOT NULL,
    status TEXT DEFAULT 'pending', research_id TEXT,
    created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS frontier (
    id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL UNIQUE,
    host TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'QUEUED',
    priority REAL NOT NULL DEFAULT 0, circuit_epoch INTEGER NOT NULL DEFAULT 0,
    cookies_json TEXT, user_agent TEXT, resume_at REAL, lease_expires_at REAL,
    attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT,
    created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS idx_frontier_state ON frontier(state, priority DESC, created_at ASC);
CREATE TABLE IF NOT EXISTS domain_sessions (
    host TEXT PRIMARY KEY, circuit_epoch INTEGER NOT NULL DEFAULT 0,
    cookies_json TEXT, user_agent TEXT, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS domain_recipes (
    host TEXT PRIMARY KEY, recipe_json TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'llm',
    created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS services (
    host TEXT PRIMARY KEY, first_seen REAL, last_seen REAL, uptime_json TEXT,
    favicon_mmh3 TEXT, header_order_hash TEXT, dom_skeleton_hash TEXT);
CREATE TABLE IF NOT EXISTS source_clusters (
    id INTEGER PRIMARY KEY AUTOINCREMENT, cluster_key TEXT NOT NULL UNIQUE,
    representative_url TEXT, member_count INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL, version INTEGER NOT NULL,
    title TEXT, raw_html_zstd BLOB, markdown TEXT NOT NULL,
    sha256 TEXT NOT NULL, simhash64 INTEGER, fetched_at REAL NOT NULL,
    UNIQUE(url, sha256));
CREATE INDEX IF NOT EXISTS idx_documents_url ON documents(url, fetched_at);
CREATE TABLE IF NOT EXISTS document_diffs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL,
    from_version INTEGER, to_version INTEGER, diff_json TEXT NOT NULL,
    created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS passages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id INTEGER NOT NULL
        REFERENCES documents(id) ON DELETE CASCADE,
    byte_start INTEGER NOT NULL, byte_end INTEGER NOT NULL, text TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(
    text, content='passages', content_rowid='id', tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS passages_fts_ai AFTER INSERT ON passages BEGIN
    INSERT INTO passages_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER IF NOT EXISTS passages_fts_ad AFTER DELETE ON passages BEGIN
    INSERT INTO passages_fts(passages_fts, rowid, text) VALUES('delete', old.id, old.text); END;
CREATE VIRTUAL TABLE IF NOT EXISTS passages_trigram USING fts5(
    text, content='passages', content_rowid='id', tokenize='trigram');
CREATE TRIGGER IF NOT EXISTS passages_tri_ai AFTER INSERT ON passages BEGIN
    INSERT INTO passages_trigram(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER IF NOT EXISTS passages_tri_ad AFTER DELETE ON passages BEGIN
    INSERT INTO passages_trigram(passages_trigram, rowid, text) VALUES('delete', old.id, old.text); END;
CREATE TABLE IF NOT EXISTS passage_vec_fallback (
    passage_id INTEGER PRIMARY KEY, dim INTEGER NOT NULL, packed BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS entities (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, value TEXT NOT NULL,
    passage_id INTEGER REFERENCES passages(id) ON DELETE CASCADE,
    byte_start INTEGER, byte_end INTEGER);
CREATE INDEX IF NOT EXISTS idx_entities_value ON entities(value);
CREATE TABLE IF NOT EXISTS entity_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT, src_value TEXT NOT NULL, dst_value TEXT NOT NULL,
    relation TEXT NOT NULL, evidence_json TEXT, weight REAL DEFAULT 1.0,
    UNIQUE(src_value, dst_value, relation));
CREATE TABLE IF NOT EXISTS sag2_hyperedges (
    id INTEGER PRIMARY KEY AUTOINCREMENT, entity_value TEXT NOT NULL,
    passage_id INTEGER NOT NULL REFERENCES passages(id) ON DELETE CASCADE,
    weight REAL NOT NULL DEFAULT 1.0, UNIQUE(entity_value, passage_id));
CREATE TABLE IF NOT EXISTS claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT, entity TEXT, claim_text TEXT NOT NULL,
    kind TEXT, passage_id INTEGER REFERENCES passages(id) ON DELETE SET NULL,
    cluster_id INTEGER, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS contradictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, claim_a_id INTEGER, claim_b_id INTEGER,
    entity TEXT, reason TEXT, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS watchlists (
    id INTEGER PRIMARY KEY AUTOINCREMENT, topic TEXT NOT NULL, query TEXT,
    interval_sec INTEGER DEFAULT 300, enabled INTEGER DEFAULT 1,
    created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, watchlist_id INTEGER, severity TEXT,
    title TEXT, snippet TEXT, url TEXT, created_at REAL NOT NULL, status TEXT DEFAULT 'new');
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL, detail_json TEXT,
    created_at REAL NOT NULL);
"""


def _compress(raw: bytes) -> bytes:
    """Zstd when available (stdlib 3.14 compression.zstd / zstandard pkg),
    zlib fallback otherwise — the BLOB column name is the contract."""
    try:
        from compression import zstd  # Python 3.14+
        return zstd.compress(raw)
    except Exception:
        log.debug("suppressed exception (law-4c)", exc_info=True)
    try:
        import zstandard
        return zstandard.ZstdCompressor().compress(raw)
    except Exception:
        log.debug("suppressed exception (law-4c)", exc_info=True)
    import zlib
    return zlib.compress(raw)


def _decompress(blob: bytes) -> bytes:
    try:
        from compression import zstd
        return zstd.decompress(blob)
    except Exception:
        log.debug("suppressed exception (law-4c)", exc_info=True)
    try:
        import zstandard
        return zstandard.ZstdDecompressor().decompress(blob, max_output_size=1 << 26)
    except Exception:
        log.debug("suppressed exception (law-4c)", exc_info=True)
    import zlib
    return zlib.decompress(blob)


def pack_bits(vector: Sequence[float]) -> bytes:
    """Sign-bit packing (1-bit quantization) without numpy."""
    out = bytearray((len(vector) + 7) // 8)
    for i, v in enumerate(vector):
        if v >= 0:
            out[i // 8] |= (1 << (7 - (i % 8)))
    return bytes(out)


def hamming_packed(a: bytes, b: bytes) -> int:
    return sum(bin(x ^ y).count("1") for x, y in zip(a, b))


class GoldDB:
    """The single-file Gold Master database (data/vireon.db)."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or os.environ.get("VIREON_GOLD_DB") or DEFAULT_DB_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.vec_available = False
        self.vec_dim: Optional[int] = None
        with self.connect() as db:
            db.executescript(_SCHEMA)
            self._try_load_vec(db)
        self.recover_stale_leases()

    # -- connections --------------------------------------------------------
    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=NORMAL")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=15000")
        return db

    def _try_load_vec(self, db: sqlite3.Connection) -> bool:
        try:
            import sqlite_vec
            db.enable_load_extension(True)
            sqlite_vec.load(db)
            self.vec_available = True
            return True
        except Exception:
            self.vec_available = False
            return False

    def ensure_vec_table(self, dim: int) -> bool:
        """Create passage_vecs as vec0(bit[dim]) when the extension is live.
        Returns True when the vec0 path is usable for this dimension."""
        if not self.vec_available:
            return False
        if self.vec_dim == dim:
            return True
        try:
            with self.connect() as db:
                self._try_load_vec(db)
                if not self.vec_available:
                    return False
                db.execute("DROP TABLE IF EXISTS passage_vecs")
                db.execute(
                    f"CREATE VIRTUAL TABLE passage_vecs USING vec0(embedding bit[{int(dim)}])")
                db.commit()
            self.vec_dim = dim
            return True
        except Exception:
            self.vec_available = False
            return False

    # -- crash recovery -------------------------------------------------------
    def recover_stale_leases(self, now: Optional[float] = None) -> int:
        """Reset expired FETCHING frontier rows back to QUEUED (idempotent)."""
        now = time.time() if now is None else now
        with self.connect() as db:
            cur = db.execute(
                "UPDATE frontier SET state='QUEUED', lease_expires_at=NULL, updated_at=?"
                " WHERE state='FETCHING' AND lease_expires_at IS NOT NULL"
                " AND lease_expires_at<?", (now, now))
            db.commit()
            return cur.rowcount

    # -- documents / passages ---------------------------------------------------
    def add_document(self, url: str, markdown: str, raw_html: bytes = b"",
                     title: str = "", now: Optional[float] = None) -> Dict:
        """Append an immutable version. Identical content is idempotent.
        Returns {doc_id, version, is_new, diff} (diff vs previous version)."""
        now = time.time() if now is None else now
        markdown = markdown or ""
        sha = hashlib.sha256(markdown.encode("utf-8", "ignore")).hexdigest()
        from entities_dedup import simhash64
        sim_u = simhash64(markdown)
        # SQLite INTEGER is signed 64-bit; store the unsigned SimHash in
        # two's-complement form so values >= 2**63 don't overflow.
        sim = sim_u - (1 << 64) if sim_u >= (1 << 63) else sim_u
        with self.connect() as db:
            existing = db.execute(
                "SELECT id, version FROM documents WHERE url=? AND sha256=?",
                (url, sha)).fetchone()
            if existing:
                return {"doc_id": existing["id"], "version": existing["version"],
                        "is_new": False, "diff": None}
            prev = db.execute(
                "SELECT id, version, markdown FROM documents WHERE url=?"
                " ORDER BY version DESC LIMIT 1", (url,)).fetchone()
            version = (prev["version"] + 1) if prev else 1
            cur = db.execute(
                "INSERT INTO documents (url, version, title, raw_html_zstd, markdown,"
                " sha256, simhash64, fetched_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (url, version, title, _compress(raw_html or b""), markdown, sha, sim, now))
            doc_id = cur.lastrowid
            self._insert_passages(db, doc_id, markdown)
            self._insert_entities(db, doc_id, markdown)
            diff = None
            if prev:
                from entities_dedup import snapshot_diff
                diff = snapshot_diff(prev["markdown"], markdown)
                db.execute(
                    "INSERT INTO document_diffs (url, from_version, to_version,"
                    " diff_json, created_at) VALUES (?, ?, ?, ?, ?)",
                    (url, prev["version"], version,
                     __import__("json").dumps(diff), now))
            db.commit()
            return {"doc_id": doc_id, "version": version, "is_new": True, "diff": diff}

    def _insert_passages(self, db, doc_id: int, markdown: str) -> None:
        """Paragraph passages with exact byte offsets into the markdown."""
        offset = 0
        for para in markdown.split("\n\n"):
            text = para.strip()
            if not text:
                offset += len(para) + 2
                continue
            start = markdown.find(text, offset)
            if start < 0:
                start = offset
            b_start = len(markdown[:start].encode("utf-8", "ignore"))
            b_end = b_start + len(text.encode("utf-8", "ignore"))
            db.execute(
                "INSERT INTO passages (doc_id, byte_start, byte_end, text)"
                " VALUES (?, ?, ?, ?)", (doc_id, b_start, b_end, text))
            offset = start + len(text)

    def _insert_entities(self, db, doc_id: int, markdown: str) -> None:
        from entities_dedup import extract_entities
        # map document byte offsets back to passages for evidence pointers
        passages = db.execute(
            "SELECT id, byte_start, byte_end FROM passages WHERE doc_id=?",
            (doc_id,)).fetchall()
        for e in extract_entities(markdown):
            pid = None
            for p in passages:
                if p["byte_start"] <= e["byte_start"] < p["byte_end"]:
                    pid = p["id"]
                    break
            db.execute(
                "INSERT INTO entities (kind, value, passage_id, byte_start, byte_end)"
                " VALUES (?, ?, ?, ?, ?)",
                (e["kind"], e["value"], pid, e["byte_start"], e["byte_end"]))
            if pid is not None:
                db.execute(
                    "INSERT OR IGNORE INTO sag2_hyperedges (entity_value, passage_id, weight)"
                    " VALUES (?, ?, 1.0)", (e["value"].lower(), pid))

    def get_document(self, doc_id: int) -> Optional[Dict]:
        with self.connect() as db:
            row = db.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        if not row:
            return None
        doc = dict(row)
        if doc.get("simhash64") is not None:
            doc["simhash64"] = doc["simhash64"] & ((1 << 64) - 1)
        return doc

    def get_passage(self, passage_id: int) -> Optional[Dict]:
        with self.connect() as db:
            row = db.execute(
                "SELECT p.*, d.url AS doc_url, d.title AS doc_title"
                " FROM passages p JOIN documents d ON d.id=p.doc_id WHERE p.id=?",
                (passage_id,)).fetchone()
        return dict(row) if row else None

    def document_versions(self, url: str) -> List[Dict]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT id, url, version, title, sha256, simhash64, fetched_at"
                " FROM documents WHERE url=? ORDER BY version", (url,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            if d.get("simhash64") is not None:
                d["simhash64"] = d["simhash64"] & ((1 << 64) - 1)
            out.append(d)
        return out

    # -- vectors ------------------------------------------------------------------
    def store_vector(self, passage_id: int, vector: Sequence[float]) -> str:
        """Store a 1-bit quantized embedding. Returns 'vec0' or 'fallback'."""
        dim = len(vector)
        if self.ensure_vec_table(dim):
            try:
                with self.connect() as db:
                    self._try_load_vec(db)
                    payload = "[" + ",".join("1" if v >= 0 else "0" for v in vector) + "]"
                    db.execute(
                        "INSERT OR REPLACE INTO passage_vecs(rowid, embedding)"
                        " VALUES (?, vec_quantize_binary(?))", (passage_id, payload))
                    db.commit()
                return "vec0"
            except Exception:
                self.vec_available = False
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO passage_vec_fallback (passage_id, dim, packed)"
                " VALUES (?, ?, ?)", (passage_id, dim, pack_bits(vector)))
            db.commit()
        return "fallback"

    def vector_search(self, query_vector: Sequence[float], limit: int = 12) -> List[Dict]:
        """Hamming nearest neighbors over BOTH backends (vec0 when live,
        packed-bit fallback rows always). Returns [{passage_id, distance, backend}]."""
        dim = len(query_vector)
        out: Dict[int, Dict] = {}
        if self.ensure_vec_table(dim):
            try:
                with self.connect() as db:
                    self._try_load_vec(db)
                    payload = "[" + ",".join("1" if v >= 0 else "0" for v in query_vector) + "]"
                    rows = db.execute(
                        "SELECT rowid, vec_distance_hamming(embedding,"
                        " vec_quantize_binary(?)) AS dist FROM passage_vecs"
                        " ORDER BY dist LIMIT ?", (payload, limit)).fetchall()
                for r in rows:
                    out[r[0]] = {"passage_id": r[0], "distance": float(r[1]),
                                 "backend": "vec0"}
            except Exception:
                self.vec_available = False
        qpacked = pack_bits(query_vector)
        with self.connect() as db:
            rows = db.execute(
                "SELECT passage_id, packed, dim FROM passage_vec_fallback"
                " WHERE dim=?", (dim,)).fetchall()
        scored = sorted(
            (hamming_packed(qpacked, r["packed"]), r["passage_id"]) for r in rows)
        for dist, pid in scored[:limit]:
            if pid not in out:
                out[pid] = {"passage_id": pid, "distance": float(dist),
                            "backend": "fallback"}
        return sorted(out.values(), key=lambda d: (d["distance"], d["passage_id"]))[:limit]

    # -- misc -----------------------------------------------------------------------
    def audit(self, event: str, detail: Optional[Dict] = None) -> None:
        import json as _json
        with self.connect() as db:
            db.execute(
                "INSERT INTO audit_log (event, detail_json, created_at) VALUES (?, ?, ?)",
                (event, _json.dumps(detail or {}), time.time()))
            db.commit()

    def stats(self) -> Dict[str, int]:
        tables = ["investigations", "frontier", "documents", "passages",
                  "entities", "claims", "contradictions", "alerts", "watchlists"]
        out = {}
        with self.connect() as db:
            for t in tables:
                try:
                    out[t] = db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                except sqlite3.Error:
                    out[t] = 0
        out["vec_available"] = 1 if self.vec_available else 0
        return out


def init_db(db_path: Optional[str] = None) -> GoldDB:
    return GoldDB(db_path)


def recover_stale_leases(db_path: Optional[str] = None,
                         now: Optional[float] = None) -> int:
    """Module-level crash-recovery helper (Pass 1 spec)."""
    return GoldDB(db_path).recover_stale_leases(now=now)
