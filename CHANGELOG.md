# Changelog

## 1.0.4 — Knowledge-graph runtime wiring, index recall, AI-session fix

### Knowledge graph now writes edges + surfaces via API (Blueprint §39/40/93)
- Research runs now call `KnowledgeGraph.link_source()` for every selected source:
  the source URL is stored as a node and linked to each entity extracted on that
  page via an `appears_in` edge; onion URLs additionally get a `hosted_on` edge to
  their site node. Every edge carries the evidence pointer. (Previously only nodes
  were persisted and the edge loop was dead code.)
- New `GET /api/graph` endpoint surfaces the graph: full node/edge export,
  `?type=` node-type filter, `?entity_id=` neighborhood query (404 on unknown
  node). Added to `api/openapi.json`.

### Index recall (core/search/local_index.py)
FTS5 treats whitespace-separated quoted terms as implicit AND, so a multi-term
research query silently dropped documents that matched only some terms. `search()`
now retries with an OR of the same tokens when the AND pass yields nothing, so
partial matches remain candidates instead of vanishing from discovery.

### Full-body extraction (core/research/search_sources.py)
`offline_fts` now forwards the full indexed body (not just the FTS highlight
snippet) downstream, so entity/fact/knowledge-graph extraction sees the real
content rather than a ~40-word window.

### AI-session fix (core/ai_client.py) + no-key writer guard (core/research/writer.py)
- The aiohttp session was reused across `asyncio.run()` event loops, raising
  `RuntimeError: Event loop is closed` on every LLM call after the first. The
  session is now keyed to the running loop and rebuilt on loop change.
- With no API key configured, the writer emits the deterministic fully-cited
  fallback without attempting a doomed request or logging a misleading warning.

### Tests
Suite grew from 153 → **159 passing**: KG edge wiring + graph API coverage,
index OR-recall, partial-match research discovery, no-key writer fallback, and
cross-loop AI-session recreation.

## 1.0.3 — Live-pipeline hardening (token-limit workaround + full-link citing + anti-bot waits)

### Token-limit workaround (`core/research/context.py`)
After deep-crawling many pages the raw content can exceed the LLM context window.
`ContextWindowManager` now:
- estimates tokens (chars/token heuristic),
- chunks long scraped text into overlapping token-budgeted windows,
- selects the most relevant chunks that fit a caller-specified `max_context_tokens`
  budget, and
- preserves the **full URL** on every chunk.
The research engine (`research(..., max_context_tokens=...)`) passes only the
budgeted chunks to the writer, so the AI never exceeds its input limit regardless
of how much was scraped.

### Full-link citing
`writer._build_context` no longer truncates content arbitrarily; it renders the
pre-budgeted chunks with their complete URLs. The fallback answer lists full
URLs (no placeholder/`sknj…` patterns). The UI renders each source URL as a
clickable, break-all full link.

### Anti-bot challenge handling (`core/crawlers/challenges.py`)
Detects CAPTCHA / browser-check / ddos-guard / Cloudflare challenge pages by
title/meta/text/JS-hook signals, and reports a recommended wait. The Dread
scraper now detects challenges and waits (default 1-3 min, Dread-style) before
retrying (up to a configurable count). It does NOT solve CAPTCHAs.

### Tests
`tests/test_live_pipeline.py` (10 tests): token estimation, chunk budget,
context budget selection + full-URL preservation, research pipeline token-budget,
writer full-URL citing, fallback no-placeholder, challenge detection (challenge +
normal), recommended-wait range, and Dread challenge-wait wiring.

# Changelog

## 1.0.3 — Final cross-verification pass (pryingdeep / tor-onion-site-scraper / Darkweb-data-Crawler / darknet-market-scraper / dark-web-scraper cluster / onion-nmap / dizzy)

### Genuinely-unique techniques ported
1. **Favicon fingerprinting (pryingdeep / Shodan).** `core/analyzers/favicon_hash.py`
   computes the MurmurHash3-32-of-base64 favicon hash (Shodan `http.favicon.hash`)
   in pure Python, mirroring pryingdeep's Go. `EnhancedCrawler.favicon_hash()`
   finds the site favicon and hashes it, enabling cross-service correlation.
2. **Phone E.164 normalization (pryingdeep / libphonenumber).**
   `core/analyzers/phone_normalizer.py` normalizes raw phone strings into E.164
   (with `phonenumbers` lib + fallback).
3. **HEAD availability check (tor-onion-site-scraper).**
   `LinkVerifier.check_availability_head()` does a lightweight HEAD probe,
   falling back to GET if HEAD is rejected.
4. **Keyword occurrence counting (Darkweb-data-Crawler).**
   `ContentAnalyzer.count_keyword_occurrences(text, keywords)` counts how many
   times each keyword appears in a page.

### Verified-correct (already covered, no change)
- darknet-market-scraper: structured product/vendor/price/category extraction
  already in `MarketplaceScraper.extract_product_data`.
- Dark-web-scraper: random-UA rotation + structured parsers already covered.
- docker-onion-nmap: needs nmap/proxychains infra (out of passive-OSINT scope).
- dizzy-datasets: research dataset, not code.

### Fixture-based tests
`tests/test_cross_verify_final.py` (10 tests): favicon hash determinism/difference/
equality + crawler method, phone E.164, HEAD-check presence/structure, keyword
occurrence counts, marketplace product-field coverage.

# Changelog

## 1.0.3 — Cross-verification pass (TorBoT / onioff / darkdump / darknet_forum / onion-crawler)

### Real gaps found and fixed
1. **TorBoT exposure probing.** `core/crawlers/torbot_crawler.py` gained
   `probe_exposures()`: probes a target for publicly-exposed `.git/config`,
   `.svn`, `.htaccess`, `robots.txt`, `web.config` (TorBoT's signature ops-sec
   check), capturing leaked content and distinguishing soft-404s.
2. **onioff bare-.onion tolerance + title capture.** `seed_loader` now accepts
   bare `.onion` hosts (no scheme) and normalizes to `http://`, matching
   onioff's `readFile`. `link_verifier.verify_detailed` now extracts the page
   `<title>` (onioff reports title alongside ACTIVE/INACTIVE status).
3. **darknet_forum exponential-backoff retry.** Added `core/retry.py`
   (`retry_with_exponential_backoff` sync + `retry_async`) as a reusable policy.

### Verified-correct (already covered, no change)
- darkdump: keyword-frequency + sentiment already in `ContentAnalyzer`.
- onion-crawler: Tor-SOCKS requests pattern already in `tor_manager`.

### Fixture-based cross-verification tests
`tests/test_cross_verify_scrape.py` (11 tests): TorBoT exposure probe presence/
structure, onioff bare-onion normalization + title in verifier, darkdump
sentiment/keywords coverage, retry decorator behaviour (sync + async), and
tor_manager socks5h pattern.

# Changelog

## 1.0.3 — Cross-verification pass (OnionIngestor / darc / midnight_sea)

### Real gaps found and fixed
1. **Real screenshots (darc).** `utils/screenshot_capture.py` only produced a
   placeholder image. Ported darc's verified technique: load page in a real
   browser, resize to full document scroll-height, capture full-page PNG.
   Now tries **playwright → selenium → placeholder** so it never crashes without
   a browser, and persists the actual PNG bytes.
2. **Adaptive anti-bot pacing (midnight_sea).** `core/crawlers/pacing.py` ports
   midnight_sea's token-bucket Budget: randomized delay within an adaptive
   window + connection budget, so request cadence is not machine-gun regular.
   Wired into `base_crawler.rate_limit` and the Dread scraper (replacing fixed
   uniform sleeps).
3. **OnionIngestor validation** cross-verified: our seed `.onion` regex
   `[a-z2-7]{16,56}\.onion` matches OnionIngestor's validated pattern.

### Fixture-based cross-verification tests added
`tests/test_cross_verify_ingestion.py` (9 tests): onion validation regex,
screenshot real-capture path + PNG persistence + sanitized filename, adaptive
pacer window/budget, and that Dread + base_crawler use the pacer.

# Changelog

## 1.0.3 — Cross-verification pass against the 20+ mixed repos

### Real bugs found and fixed via cross-verification
1. **OnionSearch per-engine selectors** (`core/search/multi_engine_search.py`):
   our generic `<a href>` scan missed results for engines that wrap links in
   redirect/query params. Ported OnionSearch's verified selectors: Ahmia
   `li.result h4` + `redirect_url=` unwrap+unquote, OnionLand double-encoded
   `l` param, Haystack/Evosearch `url` param, Phobos `.serp .titles`, tor66
   after-`<hr>`, deeplink `<tr>` cells, torgle `#page`, tormax
   `#search-results article`, plus darksearchio JSON. `ahmia_search` also
   updated to the verified `redirect_url` extraction with `cite` fallback.
2. **Schema conflict** (`core/crawlers/enhanced_crawler.py` + `api/enhanced_routes.py`):
   `EnhancedCrawler()` instantiated at import time in `enhanced_routes` created a
   `crawl_results` table with a DIFFERENT schema than the canonical one, breaking
   `init_db_sync()` ("no such column: investigation_id"). Fixed by moving the
   enhanced crawler to its own `enhanced_crawl_results` table.
3. **Link classification** (`enhanced_crawler`): urljoin against a `.onion` base
   mislabeled relative links as `.onion`; now classifies by raw href scheme
   (mailto/tel/file/onion/external) per TorCrawl.py.
4. **Dread** (prior pass): verified URL patterns, `.title` selector, checkpoint/
   resume, rate-limit pacing, rendered transport.

### Verified-correct (matches the working repos, no change needed)
- `multi_engine_search` endpoints + onion-link regex match robin's `search.py`.
- `email_extractor` covers TorBot's `mailto:`-href emails (searches raw HTML).
- Seed-based discovery is more robust than VigilantOnion's dead `/discover` endpooint.
- darkdump confirms Ahmia `ahmiaResultsPage` container + title-from-`a` (ours is compatible).

### Native v3 edge runtime (scaffold) + Research history
- Rust crate `native/rust/v3/` + Go port `go_v3.go` (build on target machine).
- `research_history` table; `POST /api/research` persists; results indexed into
  FTS and searchable via `/api/local/search`.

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
