#!/usr/bin/env python3
"""Vireon-INTEL — Gold Master entry point (Pass 3b).

Boot sequence (web mode):
  1. GoldDB open + `recover_stale_leases()` (crash-safe frontier).
  2. TorManager start (bundled tor.exe; skipped with --no-tor).
  3. Always-Warm background scheduler (low-CPU watchlist/frontier loop,
     governed by ResourceGovernor workers_hint).
  4. FastAPI/uvicorn on 127.0.0.1, ephemeral free port or `--port`.
  5. Native pywebview window unless `--headless` (webbrowser fallback).

The legacy Robin-style CLI (`--cli --research --query ...`) is preserved
byte-for-byte in behavior: deep-research engine print flow, and the basic
investigation flow persisting through ReportGenerator.

Research jobs are Two-Speed: Phase 1 Instant Local Answer (GoldDB hybrid
retrieval + RLM synthesis) -> Phase 2 Live Onion Deepening (frontier
crawl of onion seeds found in evidence, then re-synthesis). Every event
is streamed over SSE with the blueprint event names.
"""

import argparse
import asyncio
import json
import logging
import sys
import threading
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('vireon_intel.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent
DATA_DIR = REPO_ROOT / "data"
UI_DIR = REPO_ROOT / "ui"
VERSION = "2026.12.26"

from config_manager import ConfigManager, Provider, SeedManager  # noqa: E402
from db import GoldDB  # noqa: E402
from entities_dedup import extract_entities, onion_host  # noqa: E402
from tor_manager import TorManager, pick_free_port  # noqa: E402

SSE_EVENTS = ("phase1.ready", "query.expanded", "source.discovered",
              "crawl.waiting", "challenge.detected", "document.indexed",
              "contradiction.detected", "synthesis.delta",
              "citation.validated", "research.completed")
_DEPTH_TIMEOUT_S = {"quick": 20.0, "deep": 60.0, "forensic": 240.0}
_DEPTH_MAX_DEPTH = {"quick": 0, "deep": 1, "forensic": 2}


def print_banner():
    """Print application banner"""
    banner = """
╦  ╦╦╦═╗╔═╗╔═╗╔╗╔   ╦╔╗╔╔╦╗╔═╗╦  
╚╗╔╝║╠╦╝║╣ ║ ║║║║───║║║║ ║ ║╣ ║  
 ╚╝ ╩╩╩═╝╚═╝╝╚╝   ╩╝╚╝ ╩ ╚═╝╩═╝

AI-Powered Dark Web OSINT Tool Suite
Gold Master build — FastAPI workstation + legacy CLI
Version 2026.12.26

⚠️  EDUCATIONAL USE ONLY ⚠️
This tool is for lawful investigative purposes only.
Users must comply with all relevant laws and policies.
    """
    print(banner)


def check_tor_installation():
    """Check if Tor is installed and accessible"""
    import subprocess
    try:
        result = subprocess.run(['tor', '--version'],
                                capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            logger.info("✓ Tor installation verified")
            return True
        logger.warning("⚠ Tor not found in PATH (bundled bin/tor used if present)")
        return False
    except (subprocess.TimeoutExpired, FileNotFoundError):
        logger.warning("⚠ Tor not found in PATH (bundled bin/tor used if present)")
        return False


def setup_directories():
    """Create necessary directories"""
    for directory in ['data', 'reports', 'screenshots', 'logs', 'temp']:
        Path(directory).mkdir(exist_ok=True)
        logger.info(f"✓ Directory created: {directory}")


# ---------------------------------------------------------------------------
# Application state
# ---------------------------------------------------------------------------

class AppState:
    def __init__(self, db, config, seeds, tor, governor, browser_engine=None,
                 transport=None, ui_dir=None):
        self.db = db
        self.config = config
        self.seeds = seeds
        self.tor = tor
        self.governor = governor
        self.browser_engine = browser_engine
        self.transport = transport          # AcquisitionEngine transport override (tests)
        self.ui_dir = Path(ui_dir) if ui_dir else UI_DIR
        self.jobs: dict = {}
        self.jobs_lock = threading.Lock()
        self.unlock_log: dict = {}
        self._started_at = time.time()
        self._watch_last_run: dict = {}


def build_state(db=None, config_manager=None, seed_manager=None, tor_manager=None,
                governor=None, browser_engine=None, transport=None, ui_dir=None,
                recover=True) -> AppState:
    """Assemble runtime state; GoldDB boot always recovers stale leases."""
    from resource_governor import ResourceGovernor
    gold_db = db or GoldDB()
    if recover:
        recovered = gold_db.recover_stale_leases()
        if recovered:
            logger.info(f"Recovered {recovered} stale frontier lease(s) at boot")
    return AppState(
        db=gold_db,
        config=config_manager or ConfigManager(),
        seeds=seed_manager or SeedManager(),
        tor=tor_manager,
        governor=governor or ResourceGovernor(mode="background"),
        browser_engine=browser_engine,
        transport=transport,
        ui_dir=ui_dir,
    )


def build_llm(config: ConfigManager):
    """OpenAI-compatible chat callable from the first enabled synthesizer
    provider, or None when no provider is configured (extractive mode)."""
    provider = config.provider_for_role("synthesizer")
    if provider is None:
        return None

    def _llm(messages):
        import httpx
        resp = httpx.post(
            f"{provider.base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {provider.api_key}"},
            json={"model": provider.model, "messages": messages,
                  "temperature": provider.temperature},
            timeout=provider.timeout_sec)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    return _llm


# ---------------------------------------------------------------------------
# Two-Speed research job
# ---------------------------------------------------------------------------

def _job_event(state: AppState, job: dict, name: str, data: dict) -> None:
    with state.jobs_lock:
        job["events"].append({"event": name, "data": data, "ts": time.time()})


def _extractive_answer(passages):
    """Deterministic no-LLM synthesis: cited evidence digest."""
    lines = []
    for p in passages:
        text = (p.get("text") or "").strip().replace("\n", " ")
        if text:
            lines.append(f"- {text[:280]} [E:{p['passage_id']}]")
    return "Local evidence digest:\n" + ("\n".join(lines) if lines else
                                          "No local evidence found.")


def _passages_from_hits(hits):
    return [{"passage_id": int(h["passage_id"]), "url": h.get("url", ""),
             "text": h.get("text", "")} for h in hits]


def _run_research_job(state: AppState, job: dict) -> None:
    from retrieval_sag2 import HybridRetriever
    from rlm_synthesizer import RLMSynthesizer, detect_contradictions
    started = time.time()
    job["status"] = "running"
    try:
        query = job["query"]
        retriever = HybridRetriever(state.db)
        retriever.ensure_vectors()
        llm = build_llm(state.config)

        # ---- Phase 1: instant local answer --------------------------------
        hits = retriever.retrieve(query, top_k=12)
        passages = _passages_from_hits(hits)
        _job_event(state, job, "query.expanded",
                   {"sub_queries": [query]})
        for p in passages:
            _job_event(state, job, "source.discovered",
                       {"url": p["url"], "passage_id": p["passage_id"]})
        _job_event(state, job, "phase1.ready",
                   {"sources": len(passages)})

        for contra in detect_contradictions(passages):
            _job_event(state, job, "contradiction.detected", contra)

        if llm is not None and passages:
            synth = RLMSynthesizer(llm, max_calls=5)
            result = synth.synthesize(query, passages=passages)
            answer = result["answer"]
            job["citations"] = result["citations"]
            _job_event(state, job, "synthesis.delta",
                       {"answer": answer, "phase": 1})
            _job_event(state, job, "citation.validated",
                       {"count": len(result["citations"]),
                        "warnings": result["warnings"]})
        else:
            answer = _extractive_answer(passages)
            job["citations"] = [{"evidence_id": p["passage_id"],
                                 "full_url": p["url"]} for p in passages]
            _job_event(state, job, "synthesis.delta",
                       {"answer": answer, "phase": 1})
            _job_event(state, job, "citation.validated",
                       {"count": len(passages), "extractive": True})
        job["answer"] = answer
        job["sources"] = passages
        job["doc_ids"] = sorted({hits[i].get("doc_id") for i in range(len(hits))
                                 if hits[i].get("doc_id") is not None})

        # ---- Phase 2: live onion deepening ----------------------------------
        scope = (job.get("scope") or "Live+Local").lower()
        depth_key = (job.get("depth") or "Deep").lower()
        _specific = scope.startswith("specific")
        _site_url = (job.get("site_url") or "").strip()
        if _specific and not _site_url:
            _job_event(state, job, "crawl.skipped",
                       {"reason": "specific-site scope without site_url"})
        if scope != "local-only" and not (_specific and not _site_url):
            seed_urls = []
            if _specific:
                if not _site_url.startswith(("http://", "https://")):
                    _site_url = "http://" + _site_url
                seed_urls.append(_site_url)
            else:
                for p in passages:
                    for e in extract_entities(p.get("text") or ""):
                        if e["kind"] == "onion_v3":
                            seed_urls.append(f"http://{e['value']}/")
            if seed_urls:
                from acquisition import AcquisitionEngine
                engine = AcquisitionEngine(
                    state.db, transport=state.transport, tor_manager=state.tor,
                    max_depth=_DEPTH_MAX_DEPTH.get(depth_key, 1), workers=2)
                before_docs = state.db.stats().get("documents", 0)
                for u in dict.fromkeys(seed_urls):
                    engine.enqueue(u, depth=0)
                engine.run_sync(timeout_s=_DEPTH_TIMEOUT_S.get(depth_key, 60.0))
                stats = engine.stats
                if stats.get("parked"):
                    _job_event(state, job, "crawl.waiting",
                               {"parked": stats["parked"]})
                if stats.get("challenged"):
                    _job_event(state, job, "challenge.detected",
                               {"challenged": stats["challenged"]})
                after_docs = state.db.stats().get("documents", 0)
                if after_docs > before_docs:
                    _job_event(state, job, "document.indexed",
                               {"new_documents": after_docs - before_docs})
                    hits2 = retriever.retrieve(query, top_k=12)
                    passages2 = _passages_from_hits(hits2)
                    known = {p["passage_id"] for p in passages}
                    fresh = [p for p in passages2 if p["passage_id"] not in known]
                    if fresh:
                        for p in fresh:
                            _job_event(state, job, "source.discovered",
                                       {"url": p["url"], "passage_id": p["passage_id"],
                                        "phase": 2})
                        merged = passages2
                        if llm is not None:
                            synth2 = RLMSynthesizer(llm, max_calls=5)
                            result2 = synth2.synthesize(query, passages=merged)
                            job["answer"] = result2["answer"]
                            job["citations"] = result2["citations"]
                            _job_event(state, job, "synthesis.delta",
                                       {"answer": result2["answer"], "phase": 2})
                        else:
                            job["answer"] = _extractive_answer(merged)
                            job["citations"] = [
                                {"evidence_id": p["passage_id"], "full_url": p["url"]}
                                for p in merged]
                            _job_event(state, job, "synthesis.delta",
                                       {"answer": job["answer"], "phase": 2})
                        job["sources"] = merged

        job["status"] = "completed"
        _job_event(state, job, "research.completed",
                   {"status": "completed", "sources": len(job["sources"]),
                    "elapsed_s": round(time.time() - started, 2)})
    except Exception as exc:  # job must always terminate with a completion event
        job["status"] = "failed"
        job["error"] = f"{type(exc).__name__}: {exc}"
        _job_event(state, job, "research.completed",
                   {"status": "failed", "error": job["error"]})
    finally:
        try:
            with state.db.connect() as conn:
                conn.execute(
                    "UPDATE investigations SET status=?, updated_at=? "
                    "WHERE research_id=?",
                    (job["status"], time.time(), job["research_id"]))
                conn.commit()
        except Exception:
            logger.debug("suppressed exception (law-4c)", exc_info=True)


def _get_job(state: AppState, research_id: str):
    with state.jobs_lock:
        return state.jobs.get(research_id)


# ---------------------------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------------------------

def _app_with_state(state: AppState):
    from fastapi import FastAPI, Request
    from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

    app = FastAPI(title="Vireon-INTEL Gold Master", version=VERSION)
    app.state.vireon = state

    def _db_rows(sql, params=()):
        with state.db.connect() as conn:
            cur = conn.execute(sql, params)
            cols = [d[0] for d in cur.description] if cur.description else []
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def _provider_view(p):
        view = p.to_dict()
        if view.get("api_key"):
            view["api_key"] = "***" + view["api_key"][-4:]
        return view

    # -- root / UI -------------------------------------------------------------
    @app.get("/")
    async def root():
        index = state.ui_dir / "index.html"
        if not index.exists():
            return JSONResponse({"error": "ui/index.html missing",
                                 "hint": "Pass 3b UI not built"}, status_code=404)
        return FileResponse(str(index), media_type="text/html")

    @app.get("/ui")
    async def ui_alias():
        return await root()

    # -- research ---------------------------------------------------------------
    @app.post("/api/research")
    async def create_research(payload: dict):
        query = (payload.get("query") or "").strip()
        if not query:
            return JSONResponse({"error": "query is required"}, status_code=400)
        research_id = uuid.uuid4().hex[:16]
        job = {
            "research_id": research_id, "query": query,
            "scope": payload.get("scope", "Live+Local"),
            "site_url": payload.get("site_url") or payload.get("target_url")
            or payload.get("site") or "",
            "depth": payload.get("depth", "Deep"),
            "status": "queued", "events": [], "answer": "",
            "sources": [], "citations": [], "doc_ids": [],
            "created_at": time.time(),
        }
        with state.jobs_lock:
            state.jobs[research_id] = job
        try:
            with state.db.connect() as conn:
                conn.execute(
                    "INSERT INTO investigations (query, status, research_id,"
                    " created_at, updated_at) VALUES (?, 'running', ?, ?, ?)",
                    (query, research_id, time.time(), time.time()))
                conn.commit()
        except Exception:
            logger.debug("suppressed exception (law-4c)", exc_info=True)
        threading.Thread(target=_run_research_job, args=(state, job),
                         daemon=True).start()
        return {"research_id": research_id, "status": "queued"}

    @app.get("/api/research/{research_id}/stream")
    async def research_stream(research_id: str):
        job = _get_job(state, research_id)
        if job is None:
            return JSONResponse({"error": "unknown research_id"}, status_code=404)

        async def gen():
            cursor = 0
            while True:
                events = job["events"]
                while cursor < len(events):
                    ev = events[cursor]
                    cursor += 1
                    yield (f"event: {ev['event']}\n"
                           f"data: {json.dumps(ev['data'], default=str)}\n\n")
                if job["status"] in ("completed", "failed") and cursor >= len(events):
                    break
                await asyncio.sleep(0.2)

        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.get("/api/research/{research_id}")
    async def get_research(research_id: str):
        job = _get_job(state, research_id)
        if job is None:
            return JSONResponse({"error": "unknown research_id"}, status_code=404)
        return {
            "research_id": job["research_id"], "query": job["query"],
            "scope": job.get("scope"), "depth": job.get("depth"),
            "status": job["status"], "answer": job["answer"],
            "sources": job["sources"], "citations": job["citations"],
            "candidate_count": len(job["sources"]),
            "events": [e["event"] for e in job["events"]],
            "error": job.get("error"),
            "created_at": job["created_at"],
        }

    @app.get("/api/investigations")
    async def list_investigations():
        with state.jobs_lock:
            jobs = sorted(state.jobs.values(), key=lambda j: -j["created_at"])
        persisted = []
        try:
            persisted = _db_rows(
                "SELECT id, query, status, research_id, created_at, updated_at "
                "FROM investigations ORDER BY created_at DESC LIMIT 100")
        except Exception:
            persisted = []
        return {"investigations": [
            {"research_id": j["research_id"], "query": j["query"],
             "status": j["status"], "scope": j.get("scope"),
             "depth": j.get("depth"), "created_at": j["created_at"],
             "source_count": len(j["sources"])} for j in jobs],
            "persisted": persisted}

    # -- evidence -----------------------------------------------------------------
    @app.get("/api/evidence/{evidence_id}")
    async def get_evidence(evidence_id: int):
        rows = _db_rows(
            "SELECT p.id AS passage_id, p.doc_id, p.byte_start, p.byte_end,"
            " p.text, d.url, d.title, d.version, d.markdown, d.raw_html_zstd,"
            " d.sha256, d.fetched_at FROM passages p"
            " JOIN documents d ON d.id=p.doc_id WHERE p.id=?", (evidence_id,))
        if not rows:
            return JSONResponse({"error": "unknown evidence_id"}, status_code=404)
        row = rows[0]
        row["quote"] = row.get("text") or ""
        from exporter import _maybe_decompress
        raw = _maybe_decompress(row.pop("raw_html_zstd", None))
        row["snapshot_html"] = raw.decode("utf-8", "ignore") if raw else ""
        row["snapshot_markdown"] = row.get("markdown") or ""
        row["diff_history"] = _db_rows(
            "SELECT id, from_version, to_version, diff_json, created_at "
            "FROM document_diffs WHERE url=? ORDER BY created_at", (row["url"],))
        hosts = set()
        for d in _db_rows("SELECT url FROM documents WHERE sha256=?", (row["sha256"],)):
            hosts.add(onion_host(d["url"]) or d["url"])
        row["independent_source_count"] = max(1, len(hosts))
        host = onion_host(row["url"])
        svc = _db_rows("SELECT favicon_mmh3, header_order_hash, dom_skeleton_hash "
                       "FROM services WHERE host=?", (host,))
        row["infra"] = svc[0] if svc else {"favicon_mmh3": None,
                                           "header_order_hash": None,
                                           "dom_skeleton_hash": None}
        return row

    # -- challenges ------------------------------------------------------------------
    @app.get("/api/challenges")
    async def list_challenges():
        now = time.time()
        rows = _db_rows(
            "SELECT url, host, state, resume_at, attempts, last_error, updated_at "
            "FROM frontier WHERE state IN ('CHALLENGE','PARKED') "
            "ORDER BY host, updated_at DESC")
        out = []
        for r in rows:
            kind = "WAITING_LOBBY" if r["state"] == "PARKED" else "CHALLENGE_REQUIRED"
            out.append({**r, "kind": kind,
                        "resume_in_s": max(0.0, (r["resume_at"] or now) - now)
                        if r["state"] == "PARKED" else None,
                        "unlocked": host_locked(state, r["host"])})
        return {"challenges": out, "unlock_log": state.unlock_log}

    @app.post("/api/challenges/{host}/unlock")
    async def unlock_challenge(host: str, payload: dict = None):
        url = ((payload or {}).get("url")) or f"http://{host}/"
        threading.Thread(target=_unlock_worker, args=(state, host, url),
                         daemon=True).start()
        return {"started": True, "host": host, "url": url}

    # -- graph / timeline -------------------------------------------------------------
    @app.get("/api/graph/{research_id}")
    async def graph(research_id: str):
        job = _get_job(state, research_id) if research_id != "all" else None
        doc_filter = None
        if job is not None and job.get("doc_ids"):
            doc_filter = job["doc_ids"]
        nodes, edges, seen_nodes, seen_edges = [], [], set(), set()

        def _node(nid, ntype, label, url=""):
            if nid not in seen_nodes:
                seen_nodes.add(nid)
                nodes.append({"id": nid, "type": ntype, "label": label, "url": url})

        doc_rows = _db_rows("SELECT id, url, title FROM documents")
        doc_url = {d["id"]: d["url"] for d in doc_rows}
        for d in doc_rows:
            if doc_filter is None or d["id"] in doc_filter:
                _node(f"doc:{d['id']}", "document", d["url"], d["url"])
        for erow in _db_rows(
                "SELECT e.kind, e.value, p.doc_id FROM entities e "
                "JOIN passages p ON p.id=e.passage_id"):
            if doc_filter is not None and erow["doc_id"] not in doc_filter:
                continue
            did = erow["doc_id"]
            _node(f"doc:{did}", "document", doc_url.get(did, ""), doc_url.get(did, ""))
            eid = f"entity:{erow['kind']}:{erow['value']}"
            _node(eid, "entity", erow["value"])
            key = (f"doc:{did}", eid)
            if key not in seen_edges:
                seen_edges.add(key)
                edges.append({"source": key[0], "target": key[1],
                              "relation": "contains"})
        for r in _db_rows("SELECT src_value, dst_value, relation FROM entity_links"):
            src, dst = f"entity:value:{r['src_value']}", f"entity:value:{r['dst_value']}"
            _node(src, "entity", r["src_value"])
            _node(dst, "entity", r["dst_value"])
            edges.append({"source": src, "target": dst, "relation": r["relation"]})
        return {"research_id": research_id, "nodes": nodes, "edges": edges}

    @app.get("/api/timeline/{research_id}")
    async def timeline(research_id: str):
        events = []
        for d in _db_rows("SELECT url, version, title, fetched_at FROM documents"):
            events.append({"ts": d.get("fetched_at"), "type": "document",
                           "url": d["url"], "version": d.get("version"),
                           "title": d.get("title") or ""})
        for r in _db_rows("SELECT url, from_version, to_version, created_at "
                          "FROM document_diffs"):
            events.append({"ts": r.get("created_at"), "type": "diff", "url": r["url"],
                           "from_version": r.get("from_version"),
                           "to_version": r.get("to_version")})
        events.sort(key=lambda e: (e["ts"] or 0, e["url"] or ""))
        return {"research_id": research_id, "events": events}

    # -- watchlists / alerts -------------------------------------------------------------
    @app.get("/api/watchlists")
    async def list_watchlists():
        return {"watchlists": _db_rows(
            "SELECT id, topic, query, interval_sec, enabled, created_at "
            "FROM watchlists ORDER BY created_at DESC")}

    @app.post("/api/watchlists")
    async def create_watchlist(payload: dict):
        topic = (payload.get("topic") or "").strip()
        if not topic:
            return JSONResponse({"error": "topic is required"}, status_code=400)
        with state.db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO watchlists (topic, query, interval_sec, enabled,"
                " created_at) VALUES (?, ?, ?, ?, ?)",
                (topic, payload.get("query"), int(payload.get("interval_sec", 300)),
                 1 if payload.get("enabled", True) else 0, time.time()))
            conn.commit()
            wid = cur.lastrowid
        return {"id": wid, "topic": topic}

    @app.delete("/api/watchlists/{watchlist_id}")
    async def delete_watchlist(watchlist_id: int):
        with state.db.connect() as conn:
            cur = conn.execute("DELETE FROM watchlists WHERE id=?", (watchlist_id,))
            conn.commit()
        if cur.rowcount == 0:
            return JSONResponse({"error": "unknown watchlist"}, status_code=404)
        return {"deleted": watchlist_id}

    @app.get("/api/alerts")
    async def list_alerts():
        return {"alerts": _db_rows(
            "SELECT id, watchlist_id, severity, title, snippet, url, created_at,"
            " status FROM alerts ORDER BY created_at DESC LIMIT 200")}

    # -- providers --------------------------------------------------------------------------
    @app.get("/api/providers")
    async def list_providers():
        return {"providers": [_provider_view(p) for p in state.config.providers]}

    @app.post("/api/providers")
    async def add_provider(payload: dict):
        provider = Provider.from_dict(payload)
        if not provider.name:
            return JSONResponse({"error": "name is required"}, status_code=400)
        state.config.add_provider(provider)
        return {"provider": _provider_view(provider)}

    @app.put("/api/providers/{name}")
    async def update_provider(name: str, payload: dict):
        existing = state.config.get_provider(name)
        if existing is None:
            return JSONResponse({"error": "unknown provider"}, status_code=404)
        merged = {**existing.to_dict(), **payload, "name": name}
        provider = Provider.from_dict(merged)
        state.config.add_provider(provider)
        return {"provider": _provider_view(provider)}

    @app.delete("/api/providers/{name}")
    async def remove_provider(name: str):
        if not state.config.remove_provider(name):
            return JSONResponse({"error": "unknown provider"}, status_code=404)
        return {"deleted": name}

    @app.post("/api/providers/{name}/test")
    async def test_provider(name: str):
        provider = state.config.get_provider(name)
        if provider is None:
            return JSONResponse({"error": "unknown provider"}, status_code=404)
        import httpx
        url = f"{provider.base_url.rstrip('/')}/models"
        headers = {"Authorization": f"Bearer {provider.api_key}"} if provider.api_key else {}
        started = time.time()
        try:
            resp = httpx.get(url, headers=headers, timeout=10.0)
            return {"name": name, "ok": resp.status_code < 400,
                    "status": resp.status_code,
                    "latency_ms": round((time.time() - started) * 1000, 1),
                    "url": url}
        except Exception as exc:
            return {"name": name, "ok": False, "status": None,
                    "latency_ms": round((time.time() - started) * 1000, 1),
                    "error": f"{type(exc).__name__}: {exc}", "url": url}

    # -- seeds ---------------------------------------------------------------------------------
    @app.get("/api/seeds")
    async def list_seeds(tier: str = None):
        seeds = state.seeds.load_seeds(tier=tier)
        return {"seeds": seeds, "count": len(seeds)}

    @app.post("/api/seeds")
    async def add_seeds(payload: dict):
        incoming = payload.get("seeds")
        if incoming is None and payload.get("url"):
            incoming = [{"url": payload["url"], "tier": payload.get("tier", "user"),
                         "priority": payload.get("priority", 50)}]
        result = state.seeds.add_seeds(incoming or [])
        result["seeds"] = state.seeds.load_seeds()
        return result

    # -- diagnostics / export / backup ------------------------------------------------------------
    @app.get("/api/diagnostics")
    async def diagnostics():
        with state.jobs_lock:
            active = sum(1 for j in state.jobs.values()
                         if j["status"] in ("queued", "running"))
            total_jobs = len(state.jobs)
        frontier_states = {}
        try:
            frontier_states = {r["state"]: r["n"] for r in _db_rows(
                "SELECT state, COUNT(*) AS n FROM frontier GROUP BY state")}
        except Exception:
            logger.debug("suppressed exception (law-4c)", exc_info=True)
        return {
            "version": VERSION,
            "uptime_s": round(time.time() - state._started_at, 1),
            "tor": state.tor.get_health() if state.tor else {"process_state": "disabled (--no-tor)"},
            "governor": state.governor.health(),
            "db": state.db.stats(),
            "frontier": frontier_states,
            "jobs": {"total": total_jobs, "active": active},
            "providers": len(state.config.providers),
            "seeds": len(state.seeds.load_seeds()),
        }

    @app.post("/api/export/{research_id}")
    async def export_research(research_id: str, payload: dict = None):
        from exporter import Exporter
        fmt = ((payload or {}).get("format") or "bundle").lower()
        out_dir = DATA_DIR / "exports" / f"{research_id}-{time.strftime('%Y%m%d%H%M%S')}"
        out_dir.mkdir(parents=True, exist_ok=True)
        exporter = Exporter(state.db)
        job = _get_job(state, research_id)
        inv_id = None
        if fmt == "bundle":
            result = exporter.export_bundle(out_dir)
            return {"format": fmt, "research_id": research_id,
                    "bundle_dir": result["bundle_dir"],
                    "manifest": result["manifest"]}
        target = out_dir / f"report.{fmt}"
        if fmt == "html":
            info = exporter.export_html(target)
        elif fmt in ("md", "markdown"):
            info = exporter.export_markdown(target)
        elif fmt == "json":
            info = exporter.export_json(target)
        elif fmt.startswith("csv"):
            kind = fmt[3:].strip("-") or "sources"
            info = exporter.export_csv(kind, out_dir / f"{kind}.csv")
        else:
            return JSONResponse({"error": f"unknown format {fmt!r}"}, status_code=400)
        return {"format": fmt, "research_id": research_id, **info,
                "job_found": job is not None}

    @app.post("/api/backup")
    async def create_backup(payload: dict = None):
        from exporter import Exporter
        dest = ((payload or {}).get("path")
                or str(DATA_DIR / "backups"
                       / f"vireon-backup-{time.strftime('%Y%m%d%H%M%S')}.zip"))
        info = Exporter(state.db).create_backup(dest)
        return {"path": info["path"], "sha256": info["db_sha256"],
                "bytes": info["bytes"]}

    @app.post("/api/restore")
    async def restore_backup(payload: dict):
        from exporter import Exporter
        path = (payload or {}).get("path")
        if not path:
            return JSONResponse({"error": "path is required"}, status_code=400)
        try:
            result = Exporter(state.db).restore_backup(path)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return result

    return app


def host_locked(state: AppState, host: str) -> bool:
    """True when a warm domain session exists for host (cookies saved)."""
    try:
        with state.db.connect() as conn:
            row = conn.execute(
                "SELECT cookies_json FROM domain_sessions WHERE host=?",
                (host,)).fetchone()
        return bool(row and row[0])
    except Exception:
        return False


def _unlock_worker(state: AppState, host: str, url: str) -> None:
    """HITL pinned-browser unlock + warm-cookie burst harvest (worker thread)."""
    from acquisition import AcquisitionEngine
    try:
        if state.browser_engine is not None:
            engine_browser = state.browser_engine
        else:
            from browser_engine import BrowserEngine
            engine_browser = BrowserEngine()
        from forum_parser import detect_challenge as detect_page_challenge

        def _is_ch(html_text: str) -> bool:
            return detect_page_challenge(html_text) is not None

        result = engine_browser.solve_challenge_hitl(url, _is_ch)
        cookies_json = json.dumps(result.get("cookies") or [])
        eng = AcquisitionEngine(state.db, transport=state.transport,
                                tor_manager=state.tor)
        epoch = state.tor.circuit_epoch(host) if state.tor else 0
        if result.get("solved") and cookies_json != "[]":
            eng._save_domain_cookies(host, cookies_json, epoch)
        # Warm-cookie burst: reset this host's parked/challenged rows to
        # QUEUED (enqueue alone INSERT-OR-IGNOREs existing rows), then drain.
        with state.db.connect() as conn:
            rows = conn.execute(
                "SELECT url FROM frontier WHERE host=? AND state IN"
                " ('QUEUED','CHALLENGE','PARKED')", (host,)).fetchall()
            conn.execute(
                "UPDATE frontier SET state='QUEUED', resume_at=NULL, lease_expires_at=NULL"
                " WHERE host=? AND state IN ('CHALLENGE','PARKED')", (host,))
            conn.commit()
        burst = len(rows)
        # Form-search warm burst: if the unlocked page exposes a public
        # search form, submit it once (host label as probe term) so
        # search-gated sub-boards enter the frontier warm.
        form_search_urls = []
        try:
            from core.research.form_traversal import FormTraversal
            _form = FormTraversal().find_search_form(result.get("html") or "", url)
            if _form and _form.get("fields"):
                _sub = FormTraversal().build_submission(
                    _form, host.split(".")[0] or "index")
                if _sub.get("url"):
                    form_search_urls.append(_sub["url"])
                    eng.enqueue(_sub["url"], depth=1)
        except Exception:
            form_search_urls = []
        if burst or form_search_urls:
            eng.run_sync(timeout_s=120.0)
        state.unlock_log[host] = {
            "solved": bool(result.get("solved")), "url": url,
            "cookies": len(result.get("cookies") or []),
            "burst_requeued": burst, "form_search_urls": form_search_urls,
            "finished_at": time.time()}
    except Exception as exc:
        state.unlock_log[host] = {"solved": False, "url": url,
                                  "error": f"{type(exc).__name__}: {exc}",
                                  "finished_at": time.time()}


def create_app(db=None, config_manager=None, seed_manager=None, tor_manager=None,
               governor=None, browser_engine=None, transport=None, ui_dir=None,
               recover=True):
    """FastAPI application factory (TestClient-friendly; DI for tests)."""
    state = build_state(db=db, config_manager=config_manager,
                        seed_manager=seed_manager, tor_manager=tor_manager,
                        governor=governor, browser_engine=browser_engine,
                        transport=transport, ui_dir=ui_dir, recover=recover)
    return _app_with_state(state)


# ---------------------------------------------------------------------------
# Always-Warm scheduler
# ---------------------------------------------------------------------------

def _warm_scheduler(state: AppState, stop_event: threading.Event,
                    interval_s: float = 20.0) -> None:
    """Low-CPU background loop: lease recovery, frontier drain when the
    governor allows workers, and watchlist alert checks."""
    from acquisition import AcquisitionEngine
    while not stop_event.is_set():
        try:
            state.db.recover_stale_leases()
            if state.governor.workers_hint(2) > 0:
                with state.db.connect() as conn:
                    queued = conn.execute(
                        "SELECT COUNT(*) FROM frontier WHERE state='QUEUED'"
                    ).fetchone()[0]
                if queued:
                    eng = AcquisitionEngine(state.db, transport=state.transport,
                                            tor_manager=state.tor, workers=2)
                    eng.run_sync(timeout_s=30.0)
            _watchlist_sweep(state)
        except Exception as exc:
            logger.debug(f"warm scheduler tick failed: {exc}")
        stop_event.wait(interval_s)


def _watchlist_sweep(state: AppState) -> None:
    """New evidence matching enabled watchlists -> alerts rows (real)."""
    now = time.time()
    with state.db.connect() as conn:
        watchlists = conn.execute(
            "SELECT id, topic, query, interval_sec FROM watchlists WHERE enabled=1"
        ).fetchall()
        for wid, topic, query, interval_s in watchlists:
            term = (query or topic or "").strip()
            if not term:
                continue
            last = state._watch_last_run.get(wid, 0.0)
            rows = conn.execute(
                "SELECT p.text, d.url, d.fetched_at FROM passages p "
                "JOIN documents d ON d.id=p.doc_id WHERE p.text LIKE ? "
                "AND d.fetched_at > ? ORDER BY d.fetched_at DESC LIMIT 5",
                (f"%{term}%", last)).fetchall()
            for text, url, fetched_at in rows:
                conn.execute(
                    "INSERT INTO alerts (watchlist_id, severity, title, snippet,"
                    " url, created_at, status) VALUES (?, 'medium', ?, ?, ?, ?, 'new')",
                    (wid, f"Watchlist hit: {topic}", (text or "")[:240], url, fetched_at))
            if rows:
                conn.commit()
            state._watch_last_run[wid] = now


# ---------------------------------------------------------------------------
# Serve path
# ---------------------------------------------------------------------------

async def serve_async(args) -> int:
    import uvicorn

    tor = TorManager()  # constructed always; started unless --no-tor
    if not args.no_tor:
        try:
            ok = await tor.start(timeout=45.0)
            logger.info(f"Tor bootstrap: {'ready' if ok else 'partial'} "
                        f"({tor.get_health()['bootstrap_pct']}%)")
        except Exception as exc:
            logger.warning(f"Tor unavailable ({exc}); continuing without Tor")

    state = build_state(tor_manager=tor)
    app = _app_with_state(state)

    stop_event = threading.Event()
    scheduler = threading.Thread(target=_warm_scheduler, args=(state, stop_event),
                                 daemon=True)
    scheduler.start()

    port = int(args.port) if args.port else pick_free_port()
    host = args.host or "127.0.0.1"
    display_host = "127.0.0.1" if host == "0.0.0.0" else host
    url = f"http://{display_host}:{port}"
    config = uvicorn.Config(app, host=host, port=port, log_level="info")
    server = uvicorn.Server(config)
    logger.info(f"Vireon-INTEL workstation at {url} (headless={args.headless})")

    try:
        if args.headless:
            await server.serve()
        else:
            try:
                import webview  # pywebview (optional at runtime)
            except Exception:
                import webbrowser
                webbrowser.open(url)
                await server.serve()
            else:
                thread = threading.Thread(
                    target=lambda: asyncio.run(server.serve()), daemon=True)
                thread.start()
                webview.create_window("Vireon-INTEL", url, width=1440, height=900)
                webview.start()
                server.should_exit = True
                thread.join(timeout=10)
    finally:
        stop_event.set()
    return 0


# ---------------------------------------------------------------------------
# CLI (legacy-compatible) + entry points
# ---------------------------------------------------------------------------

async def main(argv=None):
    """Main application entry point (async core; see cli() wrapper)."""
    try:
        from app import create_app as _flask_create_app  # noqa: F401  (legacy import parity)
        from config import Config  # noqa: F401
        from utils.database import init_database
    except ImportError as e:
        print(f"Import error: {e}")
        print("Some modules may not be available. Continuing with gold modules...")

        async def init_database():  # type: ignore
            return None  # legacy fallback stub: DB init is a no-op here

    parser = argparse.ArgumentParser(
        description='Vireon-INTEL: AI-Powered Dark Web OSINT Tool Suite'
    )
    parser.add_argument('--port', '-p', type=int, default=0,
                        help='Port for the web interface (default: ephemeral free port)')
    parser.add_argument('--host', default='127.0.0.1',
                        help='Host to bind to (default: 127.0.0.1)')
    parser.add_argument('--debug', action='store_true', help='Enable debug mode')
    parser.add_argument('--headless', action='store_true',
                        help='Serve without opening the pywebview window (automation)')
    parser.add_argument('--no-tor', action='store_true',
                        help='Do not start the bundled Tor manager (offline testing)')
    parser.add_argument('--cli', action='store_true',
                        help='Run in CLI mode (Robin-style)')
    parser.add_argument('--query', '-q', type=str, help='Search query for CLI mode')
    parser.add_argument('--model', '-m', type=str,
                        default='deepseek/deepseek-r1-0528:free',
                        help='AI model to use (default: deepseek/deepseek-r1-0528:free)')
    parser.add_argument('--threads', '-t', type=int, default=5,
                        help='Number of concurrent threads (default: 5)')
    parser.add_argument('--output', '-o', type=str, help='Output filename for reports')
    parser.add_argument('--research', action='store_true',
                        help='Run the deep-research engine (Perplexity-style cited answer) instead of a basic investigation')
    parser.add_argument('--max-context', type=int, default=6000,
                        help='Max context tokens for the research engine (default: 6000)')

    args = parser.parse_args(argv)
    print_banner()
    setup_directories()
    check_tor_installation()
    await init_database()

    if args.cli:
        if not args.query:
            print("Error: --query is required in CLI mode")
            sys.exit(1)

        logger.info(f"🔍 Starting CLI investigation: {args.query}")
        logger.info(f"🤖 Using AI model: {args.model}")
        logger.info(f"🧵 Using {args.threads} threads")

        # Deep-research mode: run the full Perplexity-style pipeline.
        if args.research:
            try:
                from core.ai_client import AIClient
                from core.research.engine import DeepResearch
                ai_client = AIClient()
                dr = DeepResearch(ai_client=ai_client, include_live=False)
                logger.info("🧠 Running deep-research engine (classify -> gather -> budget -> cite)...")
                result = dr.research(args.query, mode="balanced",
                                     max_context_tokens=args.max_context)
                print("\n" + "=" * 60)
                print("ANSWER")
                print("=" * 60)
                ans = result["answer"]
                print(ans if isinstance(ans, str) else "".join(ans))
                print("\n" + "=" * 60)
                print(f"SOURCES ({len(result.get('sources', []))})")
                print("=" * 60)
                for i, s in enumerate(result.get("sources", []), start=1):
                    print(f"{i}. {s.get('title')} — {s.get('url')}")
                logger.info(f"✅ Deep research complete ({result.get('candidate_count', 0)} candidates, "
                            f"{len(result.get('sources', []))} cited sources)")
                return
            except Exception as e:
                logger.error(f"Deep research failed: {e}")
                sys.exit(1)

        # Perform search and analysis
        try:
            try:
                from core.ai_client import AIClient
                from core.search.ahmia_search import AhmiaSearch
                from core.analyzers.metadata_extractor import MetadataExtractor
                from utils.report_generator import ReportGenerator

                ai_client = AIClient()
                search_engine = AhmiaSearch()
                metadata_extractor = MetadataExtractor()
                report_generator = ReportGenerator()

                refined_query = await ai_client.refine_query(args.query, args.model)
                logger.info(f"🧠 Refined query: {refined_query}")

                search_results = await search_engine.search(refined_query, max_results=50)
                logger.info(f"🔎 Found {len(search_results)} initial results")

                analyzed_results = []
                for result in search_results:
                    metadata = await metadata_extractor.extract(result['url'])
                    analyzed_results.append({
                        'url': result['url'],
                        'title': result.get('title', ''),
                        'description': result.get('description', ''),
                        'metadata': metadata
                    })

                summary = await ai_client.generate_summary(args.query, analyzed_results, args.model)

                # Persist, then render through the real sync ReportGenerator API
                # (the old code awaited a non-existent legacy method).
                import json as _json
                import shutil
                from utils.database import get_db
                db = get_db()
                cursor = db.execute(
                    "INSERT INTO investigations (query, refined_query, status,"
                    " results_count, summary, created_at)"
                    " VALUES (?, ?, 'completed', ?, ?, CURRENT_TIMESTAMP)",
                    (args.query, refined_query, len(analyzed_results), summary))
                investigation_id = cursor.lastrowid
                for r in analyzed_results:
                    db.execute(
                        "INSERT INTO crawl_results (investigation_id, url, title,"
                        " description, metadata, created_at)"
                        " VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                        (investigation_id, r['url'], r.get('title', ''),
                         r.get('description', ''), _json.dumps(r.get('metadata', {}))))
                db.commit()
                db.close()
                report_path = report_generator.generate_investigation_report(investigation_id)
                if args.output:
                    out_name = args.output if args.output.endswith('.html') else args.output + '.html'
                    Path('reports').mkdir(exist_ok=True)
                    shutil.copy(report_path, Path('reports') / out_name)
                    report_path = str(Path('reports') / out_name)

                logger.info(f"📊 Investigation complete! Report saved to: {report_path}")

            except ImportError as e:
                logger.warning(f"⚠ Some modules not available: {e}")
                logger.info("🔍 Running basic search mode...")

                logger.info(f"🔎 Searching for: {args.query}")
                output_file = args.output or f"basic_search_{args.query.replace(' ', '_')}"
                Path('reports').mkdir(exist_ok=True)
                with open(f"reports/{output_file}.txt", "w") as f:
                    f.write(f"Basic Search Report\n")
                    f.write(f"Query: {args.query}\n")
                    f.write(f"Model: {args.model}\n")
                    f.write(f"Threads: {args.threads}\n")
                    f.write(f"Note: Advanced features require additional modules to be installed.\n")

                logger.info(f"📊 Basic report saved to: reports/{output_file}.txt")

        except Exception as e:
            logger.error(f"❌ Investigation failed: {str(e)}")
            sys.exit(1)
    else:
        logger.info("🌐 Starting Vireon-INTEL workstation (Gold Master)...")
        return await serve_async(args)


def cli():
    """Synchronous console-script entry point (pyproject/setup.py).

    `main()` is async, so registering it directly as a console script
    returned a coroutine that was never awaited. This wrapper is what
    `vireon-intel` / `vireon` commands actually call."""
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("👋 Vireon-INTEL shutdown requested by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"💥 Fatal error: {str(e)}")
        sys.exit(1)
