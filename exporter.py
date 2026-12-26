"""Investigation exporter + verified backup/restore (Gold Pass 3a).

Exports (full URLs, ZERO truncation everywhere):
  * White-label HTML / Markdown reports — 100% self-contained, inline
    CSS only, zero external CSS/JS/fonts/CDN.
  * JSON (single document) and CSV (sources/entities/evidence/timeline).
  * Portable `.vireon-investigation/` directory bundles:
    manifest.json, investigation.json, sources.json, evidence.json,
    entities.json, graph.json, timeline.json, report.md, report.html,
    snapshots/ (per-version document texts + raw HTML when decompressable).

Backup/restore:
  * `create_backup(dest_zip)` — SQLite-online-backup snapshot of the
    live DB into a zip with a SHA-256 manifest.
  * `restore_backup(src_zip)` — verifies the SHA-256 manifest BEFORE
    touching the live DB, takes a pre-restore snapshot
    (`<db>.pre-restore-<timestamp>`), then restores. A checksum mismatch
    raises ValueError with the live DB untouched.
"""

import logging

log = logging.getLogger(__name__)

import csv
import hashlib
import html as html_lib
import io
import json
import sqlite3
import time
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

BUNDLE_DIRNAME = ".vireon-investigation"
BUNDLE_FORMAT = "vireon-investigation/1"
BACKUP_FORMAT = "vireon-backup/1"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _maybe_decompress(blob) -> Optional[bytes]:
    if not blob:
        return None
    try:
        import zstandard
        return zstandard.ZstdDecompressor().decompress(bytes(blob))
    except Exception:
        log.debug("suppressed exception (law-4c)", exc_info=True)
    try:
        import zlib
        return zlib.decompress(bytes(blob))
    except Exception:
        return None


def _rows(db, sql: str, params=()) -> List[Dict]:
    with db.connect() as conn:
        cur = conn.execute(sql, params)
        cols = [d[0] for d in cur.description] if cur.description else []
        return [dict(zip(cols, row)) for row in cur.fetchall()]


class Exporter:
    def __init__(self, db):
        self.db = db

    # -- data collection ------------------------------------------------------
    def _documents(self, inv_id: Optional[int] = None) -> List[Dict]:
        # GoldDB documents carry no investigation FK; inv_id accepted for
        # API stability and recorded in exports when provided.
        return _rows(self.db,
                     "SELECT id, url, version, title, sha256, simhash64, fetched_at"
                     " FROM documents ORDER BY fetched_at, url, version")

    def _passages(self) -> List[Dict]:
        return _rows(self.db,
                     "SELECT p.id AS passage_id, p.doc_id, p.byte_start, p.byte_end,"
                     " p.text, d.url FROM passages p JOIN documents d ON d.id=p.doc_id"
                     " ORDER BY p.doc_id, p.byte_start")

    def _entities(self) -> List[Dict]:
        return _rows(self.db,
                     "SELECT kind, value, COUNT(*) AS occurrences,"
                     " GROUP_CONCAT(passage_id) AS passage_ids"
                     " FROM entities GROUP BY kind, value ORDER BY kind, value")

    def _graph(self) -> Dict:
        nodes, edges, seen_nodes = [], [], set()

        def _node(nid, ntype, label, url=""):
            if nid not in seen_nodes:
                seen_nodes.add(nid)
                nodes.append({"id": nid, "type": ntype, "label": label, "url": url})

        doc_url = {d["id"]: d["url"] for d in self._documents()}
        for pid_doc in _rows(self.db, "SELECT DISTINCT doc_id FROM passages"):
            _node(f"doc:{pid_doc['doc_id']}", "document",
                  doc_url.get(pid_doc["doc_id"], ""), doc_url.get(pid_doc["doc_id"], ""))
        ent_rows = _rows(self.db,
                         "SELECT e.kind, e.value, p.doc_id FROM entities e"
                         " JOIN passages p ON p.id=e.passage_id")
        seen_edges = set()
        for r in ent_rows:
            eid = f"entity:{r['kind']}:{r['value']}"
            _node(eid, "entity", r["value"])
            key = (f"doc:{r['doc_id']}", eid, "contains")
            if key not in seen_edges:
                seen_edges.add(key)
                edges.append({"source": key[0], "target": key[1], "relation": "contains"})
        for r in _rows(self.db, "SELECT src_value, dst_value, relation FROM entity_links"):
            src, dst = f"entity:value:{r['src_value']}", f"entity:value:{r['dst_value']}"
            _node(src, "entity", r["src_value"])
            _node(dst, "entity", r["dst_value"])
            edges.append({"source": src, "target": dst, "relation": r["relation"]})
        return {"nodes": nodes, "edges": edges}

    def _timeline(self) -> List[Dict]:
        events = []
        for d in self._documents():
            events.append({"ts": d.get("fetched_at"), "type": "document",
                           "url": d["url"], "version": d.get("version"),
                           "title": d.get("title") or ""})
        for r in _rows(self.db, "SELECT url, from_version, to_version, created_at FROM document_diffs"):
            events.append({"ts": r.get("created_at"), "type": "diff", "url": r["url"],
                           "from_version": r.get("from_version"),
                           "to_version": r.get("to_version")})
        events.sort(key=lambda e: (e["ts"] or 0, e["url"] or ""))
        return events

    def _investigation(self, inv_id: Optional[int]) -> Dict:
        if inv_id is not None:
            rows = _rows(self.db, "SELECT * FROM investigations WHERE id=?", (inv_id,))
            if rows:
                return rows[0]
        counts = self.db.stats() if hasattr(self.db, "stats") else {}
        return {"id": inv_id, "title": "Vireon-INTEL investigation export",
                "counts": counts}

    def collect(self, inv_id: Optional[int] = None) -> Dict:
        return {
            "investigation": self._investigation(inv_id),
            "sources": self._documents(inv_id),
            "evidence": self._passages(),
            "entities": self._entities(),
            "graph": self._graph(),
            "timeline": self._timeline(),
        }

    # -- report rendering --------------------------------------------------------
    def _html_report(self, data: Dict) -> str:
        esc = html_lib.escape
        inv = data["investigation"]
        title = esc(str(inv.get("title") or inv.get("name") or "Investigation"))
        rows_sources = "\n".join(
            f"<tr><td>{esc(doc['url'])}</td><td>{esc(doc.get('title') or '')}</td>"
            f"<td>v{esc(str(doc.get('version')))}</td><td>{esc(doc.get('sha256') or '')}</td></tr>"
            for doc in data["sources"])
        rows_entities = "\n".join(
            f"<tr><td>{esc(e['kind'])}</td><td>{esc(e['value'])}</td>"
            f"<td>{esc(str(e['occurrences']))}</td></tr>" for e in data["entities"])
        rows_timeline = "\n".join(
            f"<li>[{esc(str(ev.get('ts')))}] {esc(ev['type'])} — {esc(ev.get('url') or '')}</li>"
            for ev in data["timeline"])
        return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{title} — Vireon-INTEL export</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem;background:#0b0e13;color:#dbe4f0}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #26303f;padding:.3rem .5rem;font-size:.85rem}}
a{{color:#8ab4ff}}h1,h2{{color:#fff}}</style></head><body>
<h1>{title}</h1>
<p>Generated {esc(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))} ·
{len(data['sources'])} source versions · {len(data['evidence'])} passages ·
{len(data['entities'])} distinct entities</p>
<h2>Sources (full URLs)</h2>
<table><tr><th>URL</th><th>Title</th><th>Version</th><th>SHA-256</th></tr>{rows_sources}</table>
<h2>Entities</h2>
<table><tr><th>Kind</th><th>Value</th><th>Occurrences</th></tr>{rows_entities}</table>
<h2>Timeline</h2><ul>{rows_timeline}</ul>
</body></html>"""

    def _markdown_report(self, data: Dict) -> str:
        inv = data["investigation"]
        lines = [f"# {inv.get('title') or inv.get('name') or 'Investigation'}",
                 "",
                 f"Generated {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} · "
                 f"{len(data['sources'])} source versions · {len(data['evidence'])} passages · "
                 f"{len(data['entities'])} distinct entities", "",
                 "## Sources", "",
                 "| URL | Title | Version | SHA-256 |", "|---|---|---|---|"]
        for doc in data["sources"]:
            lines.append(f"| {doc['url']} | {doc.get('title') or ''} "
                         f"| v{doc.get('version')} | {doc.get('sha256') or ''} |")
        lines += ["", "## Entities", "", "| Kind | Value | Occurrences |", "|---|---|---|"]
        for e in data["entities"]:
            lines.append(f"| {e['kind']} | {e['value']} | {e['occurrences']} |")
        lines += ["", "## Timeline", ""]
        for ev in data["timeline"]:
            lines.append(f"- [{ev.get('ts')}] {ev['type']} — {ev.get('url') or ''}")
        return "\n".join(lines) + "\n"

    # -- format exports -------------------------------------------------------------
    def export_html(self, path, inv_id: Optional[int] = None) -> Dict:
        return self._write_text(path, self._html_report(self.collect(inv_id)))

    def export_markdown(self, path, inv_id: Optional[int] = None) -> Dict:
        return self._write_text(path, self._markdown_report(self.collect(inv_id)))

    def export_json(self, path, inv_id: Optional[int] = None) -> Dict:
        payload = json.dumps(self.collect(inv_id), indent=2, ensure_ascii=False, default=str)
        return self._write_text(path, payload + "\n")

    def _write_text(self, path, content: str) -> Dict:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return {"path": str(p), "bytes": p.stat().st_size, "sha256": _sha256_file(p)}

    def export_csv(self, kind: str, path, inv_id: Optional[int] = None) -> Dict:
        data = self.collect(inv_id)
        table = {
            "sources": (["url", "title", "version", "sha256", "fetched_at"],
                        [{k: d.get(k, "") for k in ("url", "title", "version", "sha256", "fetched_at")}
                         for d in data["sources"]]),
            "entities": (["kind", "value", "occurrences"],
                         [{k: e.get(k, "") for k in ("kind", "value", "occurrences")}
                          for e in data["entities"]]),
            "evidence": (["passage_id", "url", "byte_start", "byte_end", "text"],
                         [{k: e.get(k, "") for k in ("passage_id", "url", "byte_start", "byte_end", "text")}
                          for e in data["evidence"]]),
            "timeline": (["ts", "type", "url", "version", "from_version", "to_version"],
                         [{k: e.get(k, "") for k in ("ts", "type", "url", "version", "from_version", "to_version")}
                          for e in data["timeline"]]),
        }
        if kind not in table:
            raise ValueError(f"unknown csv kind: {kind!r} (expected {sorted(table)})")
        fieldnames, rows = table[kind]
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return {"path": str(p), "bytes": p.stat().st_size, "sha256": _sha256_file(p)}

    # -- bundle ---------------------------------------------------------------------
    def export_bundle(self, out_root, inv_id: Optional[int] = None) -> Dict:
        root = Path(out_root) / BUNDLE_DIRNAME
        snap_dir = root / "snapshots"
        snap_dir.mkdir(parents=True, exist_ok=True)
        data = self.collect(inv_id)

        files: Dict[str, Dict] = {}

        def _put(name: str, content: str) -> None:
            target = root / name
            target.write_text(content, encoding="utf-8")
            files[name] = {"sha256": _sha256_file(target), "bytes": target.stat().st_size}

        _put("investigation.json", json.dumps(data["investigation"], indent=2, default=str) + "\n")
        _put("sources.json", json.dumps(data["sources"], indent=2, ensure_ascii=False, default=str) + "\n")
        _put("evidence.json", json.dumps(data["evidence"], indent=2, ensure_ascii=False, default=str) + "\n")
        _put("entities.json", json.dumps(data["entities"], indent=2, ensure_ascii=False, default=str) + "\n")
        _put("graph.json", json.dumps(data["graph"], indent=2, ensure_ascii=False, default=str) + "\n")
        _put("timeline.json", json.dumps(data["timeline"], indent=2, ensure_ascii=False, default=str) + "\n")
        _put("report.md", self._markdown_report(data))
        _put("report.html", self._html_report(data))

        # Snapshots: one text file per document version + raw HTML if present.
        snap_rows = _rows(self.db, "SELECT id, url, version, markdown, raw_html_zstd FROM documents")
        for row in snap_rows:
            stem = f"doc{row['id']:05d}_v{row['version']}"
            (snap_dir / f"{stem}.md").write_text(row.get("markdown") or "", encoding="utf-8")
            raw = _maybe_decompress(row.get("raw_html_zstd"))
            if raw:
                (snap_dir / f"{stem}.html").write_bytes(raw)
        for snap in sorted(snap_dir.iterdir()):
            if snap.is_file():
                files[f"snapshots/{snap.name}"] = {
                    "sha256": _sha256_file(snap), "bytes": snap.stat().st_size}

        manifest = {
            "format": BUNDLE_FORMAT,
            "created_at": time.time(),
            "investigation_id": inv_id,
            "counts": {"sources": len(data["sources"]), "evidence": len(data["evidence"]),
                       "entities": len(data["entities"]),
                       "graph_nodes": len(data["graph"]["nodes"]),
                       "graph_edges": len(data["graph"]["edges"])},
            "files": files,
        }
        (root / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return {"bundle_dir": str(root), "manifest": manifest}

    # -- backup / restore --------------------------------------------------------------
    def _live_db_path(self) -> Path:
        candidate = getattr(self.db, "db_path", None) or getattr(self.db, "path", None)
        if candidate:
            return Path(candidate)
        with self.db.connect() as conn:
            row = conn.execute("PRAGMA database_list").fetchone()
        return Path(row[2])

    def create_backup(self, dest_zip) -> Dict:
        live = self._live_db_path()
        tmp = Path(str(dest_zip) + ".tmp-db")
        tmp.parent.mkdir(parents=True, exist_ok=True)
        src = sqlite3.connect(str(live))
        dst = sqlite3.connect(str(tmp))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        db_sha = _sha256_file(tmp)
        manifest = {"format": BACKUP_FORMAT, "created_at": time.time(),
                    "db_sha256": db_sha, "db_bytes": tmp.stat().st_size,
                    "app": "Vireon-INTEL"}
        dest = Path(dest_zip)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
            zf.write(tmp, "vireon.db")
        tmp.unlink(missing_ok=True)
        result = {"path": str(dest), "bytes": dest.stat().st_size,
                  "db_sha256": db_sha, "manifest": manifest}
        if hasattr(self.db, "audit"):
            self.db.audit("backup.create", {"path": str(dest), "db_sha256": db_sha})
        return result

    def restore_backup(self, src_zip) -> Dict:
        src = Path(src_zip)
        with zipfile.ZipFile(src) as zf:
            names = zf.namelist()
            if "manifest.json" not in names or "vireon.db" not in names:
                raise ValueError(f"not a Vireon backup (contents: {names})")
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            expected = manifest.get("db_sha256")
            tmp = Path(str(src) + ".restore-tmp-db")
            tmp.write_bytes(zf.read("vireon.db"))
        actual = _sha256_file(tmp)
        if not expected or actual != expected:
            tmp.unlink(missing_ok=True)
            raise ValueError(
                f"SHA-256 mismatch (expected {expected}, got {actual}); "
                "live DB untouched")
        live = self._live_db_path()
        pre_restore = None
        if live.exists():
            pre_restore = live.with_name(
                f"{live.name}.pre-restore-{time.strftime('%Y%m%d%H%M%S')}")
            src_conn = sqlite3.connect(str(live))
            dst_conn = sqlite3.connect(str(pre_restore))
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
                src_conn.close()
        restore_conn = sqlite3.connect(str(tmp))
        live_conn = sqlite3.connect(str(live))
        try:
            restore_conn.backup(live_conn)
        finally:
            live_conn.close()
            restore_conn.close()
            tmp.unlink(missing_ok=True)
        if hasattr(self.db, "audit"):
            self.db.audit("backup.restore", {"src": str(src), "db_sha256": actual,
                                             "pre_restore": str(pre_restore) if pre_restore else None})
        return {"restored": True, "db_sha256": actual,
                "pre_restore_snapshot": str(pre_restore) if pre_restore else None,
                "live_db": str(live)}
