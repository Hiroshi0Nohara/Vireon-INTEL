# Vireon-INTEL — Session Worklog & Checklist

Running log of what has been done and what is pending. Updated continuously.

## Current state
- Branch: `arena/01a01b56-vireon-intel` · PR #1 OPEN against `main`
- Latest: `ea06d87` — **127 tests passing**
- Live server running current code; health healthy, 8 crawler engines, 347 onion seeds
- CD dist rebuilt with all blueprint research modules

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
- [ ] Entity resolution + knowledge graph (#5, §39/40/93) — next implementation.
- [ ] Corroboration/source-lineage surfaced in research output (#7, §32/60/135).
- [ ] Attach CD artifacts (`dist/`) to a GitHub Release.
- [ ] Rust/Go edge runtime compilation (scaffold present; needs Rust toolchain on target).

## How to resume
- Pull/push `origin/arena/01a01b56-vireon-intel` (remote + PR #1 are the durable safe copy).
- `python live_field_test.py --query "<q>" --seed-docs` verifies offline stages.
- `python build_dist.py` rebuilds the CD folder + zip.
- `python build_sbom.py` regenerates SBOM/manifest/lock.
