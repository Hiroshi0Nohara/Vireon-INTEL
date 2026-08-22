# Vireon-INTEL — Session Worklog & Checklist

Running log of what has been done and what is pending. Updated continuously.

## Current state
- Branch: `arena/01a01b56-vireon-intel` · PR #1 OPEN against `main`
- **159 tests passing** · live server healthy, 8 crawler engines, 347 onion seeds
- Knowledge graph **fully wired at runtime** (edges + surfacing API) · index recall fix · AI-session fix

## Finalization pass (this session)
- ✅ **KG edges now written during research** (§40): research links every source URL to the entities extracted on that page (`appears_in`) and, for onion URLs, to its site node (`hosted_on`); every edge carries the evidence pointer. Previously only nodes were stored; the edge loop was dead code.
- ✅ **Knowledge-graph surfacing API** `GET /api/graph` (full export, `?type=`, `?entity_id=` neighborhood, 404 on unknown node) — added to OpenAPI.
- ✅ **Index recall fix** (`core/search/local_index.py`): FTS5 implicit-AND over quoted terms silently dropped partially-matching docs; added an AND→OR fallback so multi-term research queries still surface real candidates.
- ✅ **Full-body extraction** (`core/research/search_sources.py`): offline FTS now passes the full indexed body (not just the highlight snippet) downstream so entity/fact/KG extraction sees the real content.
- ✅ **AI-session fix** (`core/ai_client.py`): aiohttp session was reused across `asyncio.run()` loops → `RuntimeError: Event loop is closed` on every LLM call after the first. Session is now keyed to the running loop and rebuilt on loop change.
- ✅ **No-key writer guard** (`core/research/writer.py`): with no API key configured the writer emits the deterministic fully-cited fallback without attempting a doomed request / misleading log warning.

## Blueprint progress (147-section Master Blueprint, file at docs/ gap analysis)
Implemented this session after reading the blueprint:
- ✅ **Research Planner + Query Expansion** (§11/12): `core/research/planner.py` — typed research object, expansions linked to source query, forum/temporal detection, subquestions. Wired into research flow.
- ✅ **Evidence & Claim model + citation validation** (§43/44/124/106, P1): `core/research/evidence.py` — evidence store, claims, citation validator. Wired (evidence_ids + citation_validation in results).
- ✅ **Duplicate/near-duplicate + independent-source counting** (§31/32/60/134, rule #9): `core/research/duplicates.py` (SimHash). Mirrors collapse to one independent source.
- ✅ **Contradiction detection** (§45/62): `core/research/contradiction.py` (polarity + numeric conflicts).
- ✅ **Temporal index + historical versioning** (§41/42): `core/research/temporal.py` (page_versions, first/last_seen, change detection).
- ✅ **Backup/restore + investigation package** (§72/113/114): `core/backup.py`.
- ✅ **SBOM + third-party manifest + dependency lock** (§100/101/102/119): `build_sbom.py` + sbom.json + THIRD_PARTY_MANIFEST.json + requirements.lock.txt.
- ✅ **Research event stream** (§61/90-92): `core/research/events.py` — real lifecycle events streamed to UI (no fake counters), progress rendered.
- ✅ **Source reliability + evidence strength** (§59/125/126): `core/research/reliability.py` — Observed/Reported/Corroborated/Contradicted labels.

## Prior session work (already done + committed)
- ✅ Clean requirements (fresh-venv installable), Playwright + Puppeteer, live_field_test.py harness (8 offline stages), on-demand schema self-init, /api/system/health, /api/docs + openapi, security headers, markdown answer rendering with [n] citations, Recent Research UI, multi-page search crawl, CLI --research mode, compounding FTS index, full-link citing guarantee.

## Still pending (cannot be done in this sandbox / roadmap)
- [ ] **Live Tor field test** on a real Tor+browser host (`live_field_test.py --live`) — all offline logic verified.
- [x] **CD artifacts built + GitHub Release v1.0.4 created** (notes published). Binary asset
      upload to `uploads.github.com` is blocked in the sandbox (EOF) — attach
      `dist/vireon-intel-1.0.4-cd.zip` + `dist/SHA256SUMS` from a normal host, or
      re-run `python build_dist.py` there.
- [ ] Rust/Go edge runtime compilation (scaffold present; needs Rust toolchain on target).

Resolved from prior pending list: entity resolution + knowledge graph (#5) and
corroboration/source-lineage (#7) are now implemented, tested, and surfaced
(research result fields + `GET /api/graph`).

## How to resume
- Pull/push `origin/arena/01a01b56-vireon-intel` (remote + PR #1 are the durable safe copy).
- `python live_field_test.py --query "<q>" --seed-docs` verifies offline stages.
- `python build_dist.py` rebuilds the CD folder + zip.
- `python build_sbom.py` regenerates SBOM/manifest/lock.
