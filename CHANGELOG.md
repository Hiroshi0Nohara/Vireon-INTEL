# Changelog

## 1.0.3 — Dread corrections + native v3 edge runtime + research history

### Verified against the working dread-scraper
Studied https://github.com/aledcuevas/dread-scraper (a verified working Dread
forum scraper) and merged its proven techniques our generic scraper lacked:
- **Dread URL patterns** (main, `?p={page}`, `/search/?q=&sort=best&fuzziness=auto`,
  paginated search).
- **`.title` class selector** for Dread post links (the verified selector).
- **Progressive checkpointing + resume** (save URL list + PAGE every page).
- **Anti-rate-limit pacing** (random sleeps between pages + periodic long breaks).
- **Rendered-browser transport** (browser-use / Tor-Browser) with static fallback.

New unified engine `core/crawlers/dread_scraper.py` (registered as the `dread`
crawler). Cross-verified our `multi_engine_search` endpoints + onion-link regex
against robin's proven `search.py` — they match.

### Native v3 edge runtime (scaffold)
- Rust crate `native/rust/v3/` (`vireon_v3`): v3 address derivation, checksum
  validation, descriptor parsing, C-ABI exports, CLI, and unit tests. Build via
  `native/rust/build_native_rust.sh/.bat` (target machine needs `cargo`).
- Go port `native/rust/v3/go_v3.go` + `build_native_go.sh`.
- Sanity vectors match the verified Python output
  (`derive(00..1f) == aaaqea...kead.onion`). The C native lib remains the
  compiled-and-verified edge layer in this artifact; Rust/Go build on target.

### Research history
- New `research_history` table + `POST /api/research` persists results.
- `GET /api/research/history`, `/api/research/history/<id>`, `DELETE`.
- Each research result is **indexed into the FTS documents** (source
  `deep-research`) so synthesized answers become searchable via
  `/api/local/search`.

# Changelog

## 1.0.3 — Deep-research engine (Perplexity-for-the-onion-web)

### Merged from real source study of four projects
Cloned and studied **scira**, **Perplexica**, **browser-use**, and **cua**; ported
their core techniques into Vireon-INTEL's backend as one fused pipeline (no
separate tools/modules/services):

- **Perplexica**: classifier -> researcher agent loop -> embedding re-ranking ->
  writer with inline `[n]` citations. Ported: `classifier.py`, `search_sources.py`
  (metasearch + dedup), `extractor.py` ("extracted_facts" dense-fact extraction),
  `rerank.py` (cosine relevance; offline n-gram vector fallback), `writer.py`
  (cited answer + SSE streaming).
- **scira**: multi-search-client fusion with domain+URL dedup, clean title/domain
  normalization (in `search_sources.py`).
- **browser-use**: rendered-crawl agent — serialize clickable DOM -> pick action
  (click/scroll) -> observe -> repeat. Ported `core/crawlers/browser_use_agent.py`
  (playwright/selenium/static fallback) and registered as a crawler engine.
- **cua**: isolated worker execution. Ported `core/workers.py` (bounded WorkerPool
  with per-task error envelopes + isolated per-worker SQLite connections).

New UI: **Deep Research** section (ask a question, get synthesized cited answer +
sources, streaming). New API: `POST /api/research`, `POST /api/research/stream`
(SSE), `GET /api/research/engines`.

# Changelog

## 1.0.2 — Turnkey sellable release

### Native acceleration (real DLL/SO)
- `native/vireon_native.c` → `vireon_native.so`/`.dll`/`.dylib`: fast base32
  encode/decode, v3 host validation, FNV-1a 64 content hashing. Loaded by the
  core via `core/native.py` (ctypes) with pure-Python fallback.
- `native/build_native.sh` (Linux/macOS) and `native/build_native.bat` (Windows).

### Deep hidden-service telemetry
- `core/tor/hs_probe.py` + `POST /api/hs/probe`: native v3 address validation →
  descriptor fetch/parse → live HTTP probe over Tor; degrades gracefully.

### crawl4ai integration
- `core/crawlers/crawl4ai_adapter.py`: unified crawler engine (in-process or
  Docker node via `CRAWL4AI_SERVER_URL`), `POST /api/crawl/crawl4ai`.

### Turnkey distribution (CD copy)
- `build_dist.py` assembles `dist/vireon-intel-1.0.2/` + `-cd.zip` + `MANIFEST.json`
  + `SHA256SUMS`, with a pre-provisioned (341-seed) database.
- Auto-provisioning on startup if the onion directory is empty.
- `verify_install.py` post-install verification (15 checks).

### Configuration & schemas
- `config.json` (structured defaults, loaded by the app; env vars override).
- `api/openapi.json` (full REST API spec), `schemas/investigation_export.schema.json`,
  `schemas/ioc.schema.json`.

### Desktop client (buildable on Windows)
- `VireonIntel.sln` + `VireonIntel.Models/Services/Desktop.csproj` → real
  `VireonIntel.Models.dll`, `VireonIntel.Services.dll`, `VireonIntel.Desktop.exe`.

### Sellable modules (all verified)
- Offline FTS5 search index, seed `.onion` discovery, IOC extraction, continuous
  monitoring, per-seat licensing, PDF/CSV report export, masked AI config +
  Google/custom provider support + `/api/ai/test`.

### Security & stability
- Removed leaked hard-coded OpenRouter key (6 files). Keys masked on read.
- Database self-initializes on startup; `/api/investigate` runs on a background
  thread; fixed `AhmiaSearch.get_session()`, `MultiEngineSearch(max_results=)`,
  and aiohttp session leaks.

## 1.0.1
Desktop shell + Flask web app derived from Robin. (Baseline reset.)

## 1.0.0
Initial project state (Robin base + 20+ dark-web scraper projects).
