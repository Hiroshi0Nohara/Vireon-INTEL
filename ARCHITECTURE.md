# Vireon-INTEL — Architecture

## Data flow

```
[seed list / Ahmia / multi-engine]  --discover-->  onion_sites
        |                                            |
        v                                            v
[crawler engines: torbot|onion|forum|enhanced|crawl4ai]  -> crawl_results
        |
        +---> documents  --(FTS5 trigger)-->  docs_fts   (offline search)
        +---> crawl_results  --(report)-->  HTML / PDF / CSV
        +---> monitor_keywords  --(scan)-->  alerts
        +---> ioc_extractor  -->  report IOC sections / /api/analyze/iocs
```

## Module map

| Module | Responsibility | Interface |
|---|---|---|
| `core/tor_manager.py` | Tor SOCKS proxy + identity rotation | `is_connected()`, `new_identity()` |
| `core/tor/v3_address.py` | Native v3 address derivation + descriptor parse | `onion_address`, `parse_descriptor` |
| `core/tor/hs_probe.py` | Hidden-service telemetry probe | `probe(address)` |
| `native/vireon_native.c` | Native acceleration (base32, FNV-1a, v3 host) | `core/native.py` ctypes bridge |
| `core/search/ahmia_search.py` | Ahmia .onion search | `search(query, max_results)` |
| `core/search/multi_engine_search.py` | OnionSearch-style multi-engine | `search(query, engines, max_results)` |
| `core/crawlers/*.py` | Unified crawler engines (incl. crawl4ai) | `crawl(url)`, `batch_crawl(urls, n)` |
| `core/search/local_index.py` | Offline FTS5 index | `index_document`, `search`, `import_directory` |
| `core/acquisition.py` | Persisted frontier state machine (13 states, WAL): non-blocking `WAITING_LOBBY` park, per-domain `socks5h` circuit credentials, dead-host guillotine, stale-lease crash recovery | `enqueue`, `claim_next`, `park_lobby`, `solve_challenge`, `recover_stale_leases` |
| `core/research/sag2.py` | SAG2 embedding-free 2-hop hypergraph + trigram FTS + RRF(k=60) hybrid fusion | `expand`, `trigram_search`, `search_hybrid` |
| `core/research/rlm_guard.py` | Token-budget governor (`window - reserves - 1024` on the joined prompt), untrusted-data wrapping, deterministic `[E:<id>]` span validator | `fit_slices`, `wrap_untrusted`, `SpanValidator` |
| `core/research/aliasing.py` | Zero-LLM entity extraction with byte offsets; stylometry + circadian alias correlation | `extract_entities`, `correlate_aliases` |
| `core/snapshots.py` | Append-only document versions + line diff (deleted-page time machine) | `store`, `versions`, `diff_texts` |
| `core/data/seed_loader.py` | Seed .onion discovery | `load_bundled_seedlist`, `list_sites` |
| `core/analyzers/ioc_extractor.py` | IOC extraction | `extract(text)`, `counts` |
| `core/monitor.py` | Keyword monitoring + scheduler | `run_cycle`, `add_keyword`, `list_alerts` |
| `core/licensing.py` | Per-seat licensing | `generate_key`, `validate_key`, `activate` |
| `core/ai_client.py` | Multi-provider AI | `refine_query`, `generate_summary`, `test_connection` |
| `utils/report_generator.py` | HTML/PDF/CSV reports | `generate_investigation_report`, `generate_pdf_report` |
| `utils/database.py` | SQLite schema + queries | `init_db_sync`, `get_db` |
| `app.py` | Flask app factory + API routes | `create_app()` |


## Gold Master verification (Dec-2026)

```bash
python verify_gold_master.py   # COMPILE_FIRST_PARTY + 12 blueprint gates vs a local mock ecosystem; exit 0 iff all pass
python -m pytest tests -q      # 239 tests (includes the harness via subprocess)
python verify_install.py       # post-install smoke checks; exit 0 = ready
```

## Native acceleration
`native/vireon_native.c` compiles to `vireon_native.so`/`.dll`/`.dylib`. The
Python core loads it via `core/native.py` (ctypes) for fast base32 encode/decode,
v3 host charset validation, and FNV-1a 64 content hashing. Pure-Python fallbacks
keep the product fully functional if the library is absent.

## Concurrency model
- Flask serves requests (gthread worker).
- Each investigation runs on a background daemon thread with its own event loop.
- Monitoring runs on a daemon scheduler thread.
- Crawlers use `asyncio.gather` / `ThreadPoolExecutor`.

## Data model (SQLite)
`investigations`, `crawl_results`, `ai_configs`, `keyword_alerts`, `forum_posts`,
`link_verifications`, `email_extractions`, `screenshots`, `onion_sites`,
`documents` + `docs_fts` (FTS5), `analysis_results`, `monitor_keywords`,
`alerts`, `license_info`. All created idempotently by `init_db_sync()` on boot.

## Desktop client (optional)
`VireonIntel.sln` builds `VireonIntel.Models.dll`, `VireonIntel.Services.dll`, and
`VireonIntel.Desktop.exe` (WPF) on Windows with the .NET 8 SDK via `build_win.bat`.

## Deep-research engine (Perplexity-for-the-onion-web)

Merges techniques from scira, Perplexica, browser-use, and cua into a single
core pipeline (no separate tools/services):

```
query -> classifier (dark-web / forum / general + standalone follow-up)
      -> search_sources gather (offline FTS + seed dir + Ahmia + multi-engine)
      -> deep-crawl top candidates (browser-use rendered agent / crawl4ai),
         worker-parallel (cua-style isolated WorkerPool)
      -> dense fact extraction (Perplexica "extracted_facts" prompt)
      -> embedding re-ranking by cosine relevance (Perplexica RAG)
      -> writer synthesizes a cited answer with inline [n] citations
```

Modules:
| Module | Ported technique |
|---|---|
| `core/research/classifier.py` | Perplexica query classification |
| `core/research/search_sources.py` | Perplexica metasearch + scira multi-client dedup |
| `core/research/extractor.py` | Perplexica scrapeURL "extracted_facts" |
| `core/research/rerank.py` | Perplexica embedding re-ranking (offline n-gram vectors) |
| `core/research/writer.py` | Perplexica writer with [n] citations + streaming |
| `core/research/engine.py` | orchestrates the full pipeline |
| `core/crawlers/browser_use_agent.py` | browser-use action loop (DOM serialize -> act -> observe) |
| `core/workers.py` | cua-style isolated worker pool |

API: `POST /api/research` (full result), `POST /api/research/stream` (SSE),
`GET /api/research/engines`. UI: **Deep Research** section.

## Dread forum scraper (corrected from verified working repo)

`core/crawlers/dread_scraper.py` implements the exact Dread URL patterns,
`.title` post-link selector, progressive checkpointing, anti-rate-limit pacing,
and rendered-browser transport proven by the working `dread-scraper` repo
(aledcuevas). Registered as the `dread` crawler engine. Our `multi_engine_search`
endpoints + onion-link extraction were cross-verified against robin's `search.py`
and match.

## Native v3 edge runtime (Rust / Go scaffold)

`native/rust/v3/` provides a Cargo crate (`vireon_v3`) and a Go port
(`go_v3.go`) implementing v3 address derivation, checksum validation, descriptor
parsing, C-ABI exports, and a CLI. Build with `native/rust/build_native_rust.sh`
(Rust) or `build_native_go.sh` (Go) on the target machine. The C native library
(`vireon_native`) remains the compiled-and-verified edge layer in this build;
Rust/Go compile on targets with the corresponding toolchain. Sanity vectors
match the Python implementation.

## Research history

`POST /api/research` persists results to `research_history` and indexes the
synthesized answer into the FTS documents (source `deep-research`), so deep-
research results are searchable via `/api/local/search`. Endpoints:
`GET /api/research/history`, `GET/DELETE /api/research/history/<id>`.

## Cross-verified ingest-layer techniques (OnionIngestor / darc / midnight_sea)

- **Screenshots (darc):** `utils/screenshot_capture.capture_screenshot` loads the
  page in a real browser, sizes the window to the full document scroll-height,
  and captures a full-page PNG. Transport: playwright -> selenium -> placeholder.
- **Anti-bot pacing (midnight_sea):** `core/crawlers/pacing.py` is a token-bucket
  budget with a randomized delay window and a connection budget. Used by
  `base_crawler.rate_limit` and the Dread scraper so traffic is not regular.
- **Onion validation (OnionIngestor):** our seed regex `[a-z2-7]{16,56}\.onion`
  matches OnionIngestor's validated pattern.
- **Fixture tests:** `tests/test_cross_verify_ingestion.py` locks these in.

## Live-pipeline mechanisms
- **Token-limit workaround:** `core/research/context.py` (ContextWindowManager)
  estimates tokens, chunks scraped text into overlapping windows, and selects
  only the most-relevant chunks within `max_context_tokens`. The writer only
  ever sees budgeted context, so the AI never exceeds its input limit.
- **Full-link citing:** writer renders pre-budgeted chunks with complete URLs;
  UI shows each source as a clickable full link.
- **Anti-bot waits:** `core/crawlers/challenges.py` detects CAPTCHA/browser-check/
  ddos-guard/Cloudflare pages; the Dread scraper waits the documented 1-3 minutes
  and retries (does not solve CAPTCHAs).
