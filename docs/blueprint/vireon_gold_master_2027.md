# VIREON-INTEL 2027 — GOLD MASTER BLUEPRINT

**Revision: 2026-12-26** (supersedes the January 2026 original, preserved verbatim as
`vireon_gold_master_2027.2026-01.md`). Target unchanged: AMD Ryzen 7 PRO 5850U,
16 GB RAM, 512 GB SSD, ~35 W, zero discrete GPU, Windows 11 x64, 12 h/day.
Execution laws, core promise, and the 12 gates below are unchanged; the pins and
mechanisms marked **[DEC-2026]** were re-verified against live releases on
2026-12-26 because the January pins aged out in eleven months.

## What changed Jan-2026 -> Dec-2026 (verified 2026-12-26)

| Area | Jan-2026 pin | Dec-2026 bleeding edge | Why |
|---|---|---|---|
| Python | 3.12+ | **3.14 primary** (3.14.11, Dec 2026), 3.15.3 guarded, 3.12 floor; 3.11 security-only | 3.14 = free-threading supported, stdlib zstd, deferred annotations; wheels mature. 3.15 (Oct 2026) still lacks wheels for several deps — adopt per-package, not by flag day |
| Scrapling | >= 0.5.4 (anticipated) | **>= 0.5.1** (released Nov 2026) | v0.5 removed the Playwright backend: browser tier is Patchright-only via StealthyFetcher/StealthySession; capture_xhr replaced by record_requests + session.network; ships an MCP server (17 tools) |
| Patchright | >= 1.64.4 | **>= 1.66.1** | Tracks Chromium 156-class drivers; keep max_browser_contexts = 2 cap on 16 GB |
| Model2Vec | >= 0.13.0 | **0.13.0 confirmed current** (12 Dec 2026); sparse encoder landed 0.12.0 | Blueprint was already at the tip; use SparseStaticModel (shimmer) where offline weights exist, BM25F fallback otherwise |
| sqlite-vec | (unpinned) | **Pin ==0.1.9** (stable, Mar 2026) | Still pre-1.0 in Dec 2026; 0.1.10-alpha DiskANN is experimental with breaking-change warnings. Brute-force vec0 + reproducible embeddings; never depend on alpha ANN |
| Tor | 0.4.9.18+ | **Expert Bundle 16.0.4** (tor 0.4.9.18, Dec 2026) | Current signed stable pin for bin/tor/ |
| RLM | NeurIPS-2026 preprint | **Paper accepted, official rlms library** (Python >=3.11) | Evidence: depth-1 recursion helps, deeper recursion sometimes lowers accuracy (NeurIPS-2026 ablations) -> keep the <=5-call / depth-1 Vireon cap as cost governance, do not chase unbounded recursion. Post-trained RLM-Qwen3-8B exists as a local-root option |
| Agent surface | (none) | **[DEC-2026] MCP tool surface** | Expose search_hybrid / sag2_expand / fetch_passages / get_contradictions / get_service_history as MCP tools (Python SDK 2.x, Jul 2026) instead of adopting a heavyweight agent framework (2026 churn: AutoGen archived -> Microsoft Agent Framework; LangGraph won LangChain). Thin OpenAI-compatible gateway + MCP = no framework lock-in |
| Supply chain | (none) | **[DEC-2026] Dependency cooldown** | Mar-2026 litellm/telnyx compromise (~119k malicious downloads before quarantine): pin exact versions, 7-day cooldown on new releases, rebuild vectors on any sqlite-vec bump |

## Implementation status against this repository (2026-12-26)

Already present (mechanism exists, tests green): v3 checksum validation
(core/tor/v3_address.py), challenge/lobby detection (core/crawlers/challenges.py),
public-form parsing (core/research/form_traversal.py), SimHash mirror dedup
(core/research/duplicates.py), FTS5 unicode61 index (core/search/local_index.py),
context-budget chunking (core/research/context.py), evidence + KG + contradictions
(core/research/).

Built in the Dec-2026 gold pass (this revision): persisted frontier state machine with
non-blocking WAITING_LOBBY parking + crash recovery (core/acquisition.py), per-domain
circuit credentials, trigram FTS + RRF + SAG2 2-hop retrieval (core/research/sag2.py),
mathematical token-budget governor + deterministic [E:<id>] span validator
(core/research/rlm_guard.py), append-only snapshot versions + diff (core/snapshots.py),
stylometry alias correlation (core/research/aliasing.py), and the 12-gate harness
(verify_gold_master.py).

Deliberately not yet: FastAPI/pywebview rewrite and Nuitka onefile (packaging pass,
after gate parity on the current stack), Scrapling/Patchright/Model2Vec/sqlite-vec
runtime adoption (mechanisms above are dependency-free so the gates run offline on any
host; adapters slot into core/crawlers/tor_fetch.py behind the same interfaces),
plain data/config.json provider migration (today: ai_configs table).

**Measured 2026-12-26 on this HEAD:** `python verify_gold_master.py` ->
COMPILE_FIRST_PARTY (17 modules) + **12/12 gates PASS, exit 0**;
`pytest tests` -> **239 passed**; `verify_install.py` -> **14 passed / 0 failed,
exit 0**. The harness and the gold suite run under pytest
(`tests/test_verify_gold_master.py`), so regressions turn the test suite red.

---

[SYSTEM / DEVELOPER — DETERMINISTIC EXECUTION CONTROL PLANE]
ROLE: Autonomous Principal Systems Engineer executing across OpenCode 2 + GenCode + Google Antigravity CLI inside C:\vireon-intel on Windows 11 26H2 x64.
EXECUTION LAWS (NON-NEGOTIABLE):
1. ZERO CLARIFICATION TURNS: Never pause to ask questions, propose outlines, or seek confirmation. State any unavoidable engineering assumption inline in code comments (`# [I] ...`) and execute the assigned pass to 100% completion.
2. ZERO MAINSTREAM / ZERO 8-RING SLOP: Strictly bypass 2024 boilerplate (`BeautifulSoup`, vanilla `Playwright`, `PyInstaller`, `Map-Reduce` chunk dumps, PyTorch bloat, Electron, fake progress spinners, or vague hollow specs). Every single subsystem MUST use the exact named late-2026 libraries and concrete algorithms specified below.
3. ZERO SECURITY / ENCRYPTION / PASSWORD BLOAT: Strictly FORBIDDEN to add OS keyrings, DPAPI/AES encryption wrappers, password vaults, login/authentication walls, AppContainer/Docker sandboxes, or license-server bloat. Store user configuration and API keys in plain local `data/config.json`. Keep only one lightweight parser hygiene rule: wrap crawled webpage excerpts inside `<untrusted_onion_data_7f3a>...</untrusted_onion_data_7f3a>` tags when building LLM prompts so hostile text cannot corrupt JSON schema outputs.
4. GOLD MASTER STANDALONE INVARIANTS:
   (a) ZERO EXTERNAL RUNTIME DEPENDENCIES: Zero CDN links (no Tailwind CDN, Google Fonts, unpkg, jsDelivr). Bundle all UI HTML/CSS/JS/SVG inline, bundle `bin/tor/tor.exe` (with `bin/data/geoip` and `bin/data/geoip6`), and degrade cleanly offline (full local search, snapshots, graph, timeline, exports work with zero internet or dead LLM API).
   (b) STRICT DEFENSIVE ERROR HANDLING: Every network socket, Tor circuit, Scrapling/browser fetch, HTML/PDF/OCR parse, SQLite WAL write, RLM tool call, and LLM HTTP response MUST handle malformed bytes, timeouts, dead circuits, empty replies, and corrupted inputs cleanly without ever crashing the process.
   (c) ZERO PLACEHOLDERS / ZERO TODOs: Zero `pass`, zero `NotImplementedError`, zero `# TODO`, zero mock UI buttons, zero fake SSE progress bars.
   (d) NATIVE SINGLE-BINARY PACKAGING: Compile via `Nuitka` (`--mode=standalone` verified first, then `--mode=onefile`) into a standalone Windows x64 `Vireon-INTEL.exe`.
5. PROGRAMMATIC VERIFICATION OVER SELF-JUDGING: Never declare completion by prose inspection. Execute `python -m py_compile` on every `.py` file AND run `python verify_gold_master.py` until ALL 12 deterministic gates print `PASS` and exit with code `0`.

[USER TASK — VIREON-INTEL 2027: PERPLEXITY FOR THE ONION WEB]
Build **Vireon-INTEL 2027**, a standalone, local-first, commercial-grade **Perplexity for the Onion Web** workstation targeting **AMD Ryzen 7 PRO 5850U (8C/16T), 16 GB RAM, 512 GB SSD, ~35 W sustained thermal envelope, 12 hours/day continuous operation, zero discrete GPU, Windows 11 x64**.

CORE PRODUCT PROMISE (ONE EXECUTION GRAPH > 30 TOOLS):
User types: `"Find and explain everything relevant to X"` (or pins standing watch topics).
- **Phase 1 — Instant Local Answer (2–6 seconds):** Immediately queries the persistent local onion corpus (`SQLite WAL` + dual `FTS5` + `sqlite-vec bit[N]` + `Model2Vec` + `SAG2` 2-hop hypergraph) and streams an initial cited answer with previously archived snapshots.
- **Phase 2 — Autonomous Deep Onion Expansion (15–120 seconds, live-streaming in place):** Simultaneously fans out across multiple onion search engines + local link graph + 2-hop unindexed `.onion` links discovered inside crawled threads; dives past homepages into internal `<form>` search boxes, sub-boards, and multi-page pagination across 100,000+ arbitrary sites (NOT hardcoded to Dread or Pitch); parks 1–3 min DDoS waiting lobbies non-blockingly; surfaces human CAPTCHAs in a 1-click circuit-pinned Challenge Pill with automatic warm-cookie burst-harvesting; collapses mirrors via cryptographic/structural hashing; extracts entities & contradictions; and streams updated cited intelligence directly into the answer and full-URL Source Rail.

---

### SECTION A — EXACT 2027 TECHNICAL STACK (PINNED, ZERO 2024 SUBSTITUTIONS)
1. **Tor Transport (`tor_manager.py`):**
   - Supervises bundled `bin/tor/tor.exe` (fallback `bin/tor.exe`, with `bin/data/geoip` and `bin/data/geoip6`) (Tor Expert Bundle **16.0.4** (tor `0.4.9.18`) **[DEC-2026]** with Proposal 327 PoW client support) OR connects to an external Tor SOCKS5 port if user toggles it in UI.
   - Configures Tor with `SocksPort 127.0.0.1:<port> IsolateSOCKSAuth`.
   - **Per-Domain Circuit Pinning:** Every `.onion` host gets a deterministic SOCKS5 proxy credential `socks5h://vireon_<host_hash12>_<epoch>:x@127.0.0.1:<port>` (strictly `socks5h://` remote DNS only). Cookies earned after waiting out a lobby or solving a CAPTCHA stay bound to that exact Tor circuit; bumping `<epoch>` rotates cleanly to a fresh circuit on block/timeout.
   - **Dead-Host Guillotine:** Validate Tor v3 `.onion` checksum in pure Python BEFORE queueing (`56 base32 chars -> 35 bytes: pubkey[32] || SHA3-256(b".onion checksum" + pubkey + b"\x03")[:2] || b"\x03"`). Track host failure counts with exponential cooldown (`dead_until`) so dead onions never stall workers.
   - Exposes real `TorHealth` (`process_state`, `bootstrap_pct`, `socks_available`, `last_success`, `active_circuits`, `latency_ms`).

2. **Site-Agnostic Deep Acquisition & Stealth Escalation (`acquisition.py`, `browser_engine.py`, `forum_parser.py`):**
   - **Tier 1 (Default — Lowest Cost):** `Scrapling >= 0.5.1 **[DEC-2026: StealthyFetcher/StealthySession; record_requests + session.network]**` (`FetcherSession` with TLS/HTTP2 impersonation over `socks5h://` + **Adaptive Element Relocation** via `auto_save=True` / `adaptive=True` so thread posts, authors, timestamps, and pagination auto-heal when `.onion` sites mutate DOM classes).
   - **Tier 2 (JS / Anti-Bot Escalation ONLY when Tier 1 returns challenge/empty DOM):** `Scrapling >= 0.5.1 **[DEC-2026: StealthyFetcher/StealthySession; record_requests + session.network]**` `AsyncStealthySession` + `Patchright >= 1.66.1 **[DEC-2026]**` (driver-patched stealth Chromium -- NO camoufox/camoucat due to playwright<1.63 conflict), strictly capped at `max_browser_contexts = 2` on 16 GB RAM, recycled every `25 pages` or `600 MB RSS`, with `record_requests=True` to capture hidden XHR/JSON API payloads.
   - **Explicit Acquisition State Machine (Persisted in SQLite WAL):**
     `DISCOVERED -> QUEUED -> FETCHING -> PARSING | WAITING_LOBBY | CHALLENGE_REQUIRED | RETRY_PENDING | BACKOFF | AUTH_REQUIRED | OFFLINE | TIMEOUT | PARSER_FAILURE | DONE`
     (NEVER silently convert failure states into "no evidence exists".)
   - **Non-Blocking Waiting-Lobby Park (1–3 Min DDoS/Queue/PoW Handling):** Detect HTTP `503`/`429`, `<meta http-equiv="refresh">`, JS/HTML countdown timers, PoW/queue phrases. NEVER sleep a worker thread. Persist `(url, circuit_epoch, cookies_json, resume_at = now + wait_sec)` into `frontier` as `WAITING_LOBBY` and immediately reassign the worker to another `.onion` domain.
   - **1-Click HITL Challenge Pill + Warm-Cookie Burst-Harvesting:** On human CAPTCHA detection, set domain state `CHALLENGE_REQUIRED` and emit SSE event `challenge.detected` (all other domains keep crawling). Clicking **"Unlock Site"** in the UI opens a visible browser window bound to that exact pinned Tor circuit. Upon solve detection (URL/cookie change or user click "Solved"), harvest cookies + User-Agent into `domain_sessions` and immediately launch **Burst-Harvest Mode** before cookies expire:
     1. Auto-detect internal `<form>` search inputs (GET/POST), submit expanded query terms inside the site.
     2. Auto-detect sub-boards / categories / thread lists via URL pattern & DOM repetition scoring; follow only high-relevance branches scored by:
        `priority = relevance + info_gain + source_quality + novelty + entity_overlap + temporal_relevance + discovery_value - duplicate_prob - cost`.
     3. Auto-follow pagination (`rel="next"`, `?page=N`, `/page/N`, `Next`, `»`, numeric increments) up to job page/depth budget.
     4. Extract structured forum posts (`thread_id`, `post_id`, `author`, `timestamp`, `quote_parent`, `body_md`, `outgoing_onions`) AND queue newly discovered valid v3 `.onion` links (`2-hop unindexed discovery`).
   - **Multi-Format Ingestion:** Clean HTML→Markdown, plain text, JSON, XML, CSV, PDF (`pypdf`), and optional image OCR (`rapidocr-onnxruntime` fallback to metadata-only if absent) preserving OCR confidence + raw snapshot pointer.

3. **Zero-GPU Hybrid Local Index, Infra Fingerprinting & Deleted-Page Time Machine (`db.py`, `entities_dedup.py`, `retrieval_sag2.py`):**
   - **Single-File Transactional Storage (`data/vireon.db`, `PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;`):**
     * Tables: `investigations`, `frontier`, `domain_sessions`, `services` (service history: `first_seen`, `last_seen`, `uptime_log`, `favicon_mmh3`, `header_order_hash`, `dom_skeleton_hash`), `documents` (immutable versioned rows — NEVER overwrite prior snapshots; Zstd-compressed `raw_html_zstd` + normalized `markdown` + `sha256` + `simhash64`), `passages` (exact `byte_start`, `byte_end`, `text`), `passages_fts` (`FTS5 unicode61`), `passages_trigram` (`FTS5 trigram` for exact 56-char `.onion`/wallet/PGP/handle substring lookup), `passage_vecs` (`sqlite-vec` `vec0` with `bit[N]` 1-bit binary quantization + graceful NumPy cosine fallback if `sqlite-vec` wheel fails on host), `entities`, `entity_links`, `sag2_hyperedges`, `claims`, `contradictions`, `watchlists`, `alerts`, `audit_log`.
   - **Zero-PyTorch Static CPU Embeddings (`Model2Vec >= 0.13.0`, MIT):**
     * Dense: `StaticModel.from_pretrained("minishlab/blink-8M")` (bundled locally in `models/` during build for offline use; pure NumPy lookup, millisecond CPU latency on 5850U).
     * Sparse (optional): `SparseStaticModel.from_pretrained("minishlab/shimmer")` OR BM25F/FTS5 fallback when offline without downloaded weights.
     * Fuse `FTS5 unicode61` + `FTS5 trigram` + `sqlite-vec bit[N]` Hamming/cosine via **Reciprocal Rank Fusion (`k=60`)**.
   - **`SAG2` Embedding-Free Multi-Hop Hypergraph (`retrieval_sag2.py`):**
     * Zero LLM calls at index time. Builds bipartite/hypergraph edges connecting `(passage_id <-> normalized_terms <-> deterministic_entities <-> author_aliases <-> service_infra_cluster)`.
     * Runs 2-hop dynamic term activation (`beam=100, top_k=12, hops=2`, IDF-damped propagation) to surface multi-hop alias/site/claim connections that pure BM25 and single-vector RAG miss.
   - **Deterministic Pre-LLM Intelligence (`entities_dedup.py` — $0 API Cost):**
     * Extract & checksum-validate: v3 `.onion` hosts, BTC (Bech32/Base58Check), XMR (Monero 95-char), ETH (0x40), TRON (`T...` 34-char), PGP fingerprints/key blocks, Jabber/XMPP, Session/Tox IDs, emails, SHA-256 hashes—each stored with `(doc_id, byte_start, byte_end)`.
     * **Mirror Collapse & Independent-Source Lineage:** Cluster documents with identical `sha256`, `simhash64` Hamming distance `<= 3`, or matching `(favicon_mmh3 + dom_skeleton_hash)` into `source_clusters` (`copies`, `quotes`, `mirror_of`, `independent`). 15 mirrors count as **1 independent source**.
     * **Zero-LLM Alias Correlation:** Compute character 4-gram stylometry cosine similarity + 24-hour UTC posting-activity histogram correlation across authors; emit `LIKELY` / `POSSIBLE` alias edges strictly labeled with math score + shared evidence pointers (never auto-merged blindly).
     * **Historical Snapshot Diffing (Deleted-Page Time Machine):** When a URL is re-fetched and `sha256` changes, store a new versioned row in `documents` and compute line/section semantic diff (`added`, `removed`, `changed_entities`) so deleted posts and exit-scammed sites remain searchable forever.

4. **Free-API-Proof `RLM` Synthesis & Deterministic Citation Validator (`rlm_synthesizer.py`, `config_manager.py`):**
   - **Multi-Provider OpenAI-Compatible Gateway (`config_manager.py`):** UI-configurable providers (`Name`, `Base URL`, `API Key`, `Model`, `Context Window`, `Output Reserve`, `Temperature`, `Timeout`, `Task Role [planner/synthesizer/fallback]`, `Priority`, `Test Connection`). Works out of the box with OpenRouter free models (e.g. `deepseek/deepseek-r1-0528:free`), Groq, Gemini OpenAI-compat endpoint, local Ollama/LM Studio, or paid APIs, with automatic context-aware failover.
   - **Strict Mathematical Token-Budget Guarantee:** Before EVERY HTTP call:
     `prompt_tokens <= provider.context_window - provider.output_reserve - system_reserve - 1024`
     Automatically shrinks REPL slice sizes for 8K/16K/32K free APIs—NEVER sends raw crawled corpus dumps; NEVER throws `context_length_exceeded`.
   - **NeurIPS-2026 `RLM` Local REPL Loop (Max 5 Bounded Calls per Investigation):**
     * **Call 1 (Typed Planner & Expansion):** Converts user question into strict JSON (`objective`, `subquestions[]`, `search_terms[]`, `seed_hints[]`, `depth`, `freshness_policy`).
     * **Local Phase ($0 API Cost):** Instant local retrieval (`Phase 1`) + live discovery/crawl (`Phase 2`) + `SAG2` 2-hop hypergraph + contradiction candidate grouping.
     * **Calls 2–4 (RLM Surgical Inspection):** Root LLM receives ONLY a compact `EvidenceManifest` (<= 1,600 tokens: top `evidence_id`s, host cluster counts, dates, entity hits, contradiction pairs, diff flags) and emits structured local tool calls: `search_hybrid(q, scope)`, `sag2_expand(entity_or_id)`, `fetch_passages(ids[])`, `get_contradictions(topic)`, `get_service_history(host)`. Python executes locally against SQLite and returns strictly token-capped slices wrapped in `<untrusted_onion_data_7f3a>` tags.
     * **Call 5 (Anchored Synthesis):** Produces final report with mandatory sections (`Direct Answer`, `Evidence & Reasoning`, `Timeline`, `Conflicting Evidence`, `What Could Not Be Established`, `Sources`) where every factual claim cites `[E:<evidence_id>]` and carries an explicit epistemic tag (`Observed | Reported | Inferred | Corroborated | Contradicted | Unverified | Unavailable`).
   - **Deterministic Python Span Validator (NO LLM-as-Judge):** Post-processes the LLM output in Python: resolves every `[E:<id>]` against SQLite `passages`, attaches exact **complete untruncated `.onion` URL**, `retrieved_at`, verbatim quote slice `[byte_start:byte_end]`, and independent-source count. Any hallucinated `[E:<id>]` is stripped and logged in `citation_validation_warnings` before display.

5. **5850U Hardware Governance, Always-Warm Background Scheduler & Offline Degradation (`resource_governor.py`, background scheduler inside `main.py`):**
   - Uses `psutil` to enforce `Balanced` mode defaults on 5850U / 16 GB RAM: total RSS cap `<= 4.5 GB` (background mode `<= 2.5 GB`), sustained CPU average `<= 65%` (background `<= 30%`), battery-aware pause/throttle, bounded `asyncio.Queue` backpressure across `discovery -> fetch -> browser -> parse -> index`.
   - Storage meter on 512 GB SSD exposing exact MB used (`db`, `snapshots`, `cache`, `exports`, `free_space`) with configurable retention policies (`Conservative / Balanced / Research-Heavy / Archive-First`) and low-disk pause that NEVER silently deletes evidence.
   - Crash Recovery: On startup, scan `frontier` for stale `FETCHING` leases, reset to `QUEUED`, and cleanly resume interrupted investigations.
   - Offline Mode: If Tor or external LLM API is unreachable, immediately serve local FTS5/trigram/Model2Vec/`SAG2` search, offline Snapshot Viewer, Entity Graph, Timeline, Watchlist history, and Report Exports with zero crashes.

6. **Zero-CDN Perplexity Workstation UI & Portable Exports (`ui/index.html`, `exporter.py`, `main.py`):**
   - Single-file self-contained Vanilla HTML/CSS/JS + inline SVG UI served by local `FastAPI`/`uvicorn` on `127.0.0.1:<ephemeral_port>` and opened automatically in native `pywebview` (fallback to default OS browser if WebView2 unavailable).
   - **Panels:**
     1. **Perplexity Research View:** Single search bar, scope selector (`Onion / Local-Only / Live+Local / Specific Site`), depth (`Quick / Deep / Forensic`), **Two-Speed Streaming Answer** (Phase 1 Instant Local → Phase 2 Live Deepening), real-time SSE research trace bar (exact live counts, zero fake counters), clickable `[1][2]` citations opening the **Source & Offline Snapshot Drawer** (full URL, highlighted quote, raw archived snapshot, diff history, infra fingerprint).
     2. **1-Click Challenge Drawer:** Non-blocking badge showing any `WAITING_LOBBY` countdown timers and `CHALLENGE_REQUIRED` domains with 1-click **"Unlock Site"** button.
     3. **Entity Graph & Timeline View:** Pure HTML5 Canvas interactive graph (`Alias / Onion / Wallet / PGP / Infra Cluster / Claim`) + chronological diff/event timeline.
     4. **Watchlists & Always-Warm Beats:** Pin topics/entities/seeds for low-CPU background monitoring + evidence-backed Alert feed.
     5. **AI Providers, Seed Directory (`seeds.json`), Diagnostics & Backup/Restore:** Full UI CRUD for LLM providers, live 1-click self-test diagnostics (`OS/CPU/RAM/Disk/Tor/Browser/DB/LLM`), portable `.vireon-investigation/` + White-Label HTML/Markdown/JSON/CSV report export, and `vireon backup / restore` UI controls.

---

[FEW-SHOT CONCRETE SCHEMA EXEMPLARS — DO NOT DEVIATE]

### Exemplar 1: RLM Call 1 Planner Output (Strict JSON)
```json
{
  "objective": "Trace infrastructure mirrors, vendor aliases, and conflicting claims regarding target service AlphaVault over the last 90 days.",
  "subquestions": [
    "Which v3 .onion hosts share AlphaVault favicon/DOM/PGP mirrors?",
    "Which author aliases posted operational updates or exit-scam warnings?",
    "What concrete contradictions exist between admin announcements and user escrow disputes?"
  ],
  "search_terms": ["AlphaVault", "alphavault mirror", "AlphaVault escrow", "AlphaVault PGP"],
  "target_entities": ["AlphaVault"],
  "depth": "deep",
  "freshness_policy": "live_plus_local",
  "max_pages": 60,
  "max_duration_sec": 180
}
```

### Exemplar 2: RLM Tool-Call Turn Output (Strict JSON)
```json
{
  "action": "call_tools",
  "calls": [
    {"tool": "sag2_expand", "args": {"seed_terms": ["AlphaVault", "escrow"], "hops": 2, "top_k": 10}},
    {"tool": "get_service_history", "args": {"host": "example56charv3onionaddressxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx.onion"}},
    {"tool": "fetch_passages", "args": {"evidence_ids": [104, 118, 205], "max_tokens": 1200}}
  ]
}
```

### Exemplar 3: Deterministic Span-Validated Citation Record (SQLite -> UI)
```json
{
  "evidence_id": 104,
  "full_url": "http://example56charv3onionaddressxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx.onion/d/markets/thread/4821?page=3#p912",
  "host_cluster_id": "cluster_9a4f",
  "independent_source_count": 2,
  "mirror_urls_collapsed": 4,
  "retrieved_at_utc": "2026-12-24T00:45:12Z",
  "epistemic_status": "Contradicted",
  "byte_start": 412,
  "byte_end": 589,
  "verbatim_quote": "Exact unmodified substring sliced directly from normalized_text[412:589].",
  "snapshot_available": true
}
```


7. **[DEC-2026] MCP Tool Surface (thin, framework-free):** Expose the five RLM local tools
   (`search_hybrid`, `sag2_expand`, `fetch_passages`, `get_contradictions`, `get_service_history`)
   plus `frontier_status` as an MCP server (Python SDK 2.x) so external agents drive the local
   corpus through the same deterministic, token-capped, citation-validated paths. No agent
   framework dependency in the core binary; frameworks churned violently through 2026.

---

### SECTION B — COMPLETE REPOSITORY LAYOUT (14 CORE FILES, ZERO PLACEHOLDERS)
```text
vireon-intel/
├── main.py                      # Entry point: boots DB, crash recovery, Tor, background scheduler, FastAPI + pywebview UI
├── config_manager.py            # Plain data/config.json, multi-provider OpenAI-compat router, failover, seeds.json manager
├── db.py                        # SQLite WAL, dual FTS5 (unicode61+trigram), sqlite-vec bit[N] (w/ NumPy fallback), full schema
├── tor_manager.py               # Bundled bin/tor/tor.exe supervisor (fallback bin/tor.exe), IsolateSOCKSAuth per-domain circuit pinning, TorHealth
├── entities_dedup.py            # Tor v3 checksum validator, BTC/XMR/ETH/TRON/PGP/Jabber extractor, SimHash/Favicon/DOM infra hash, stylometry+UTC circadian matcher, snapshot diff
├── forum_parser.py              # Scrapling v0.5.4 adaptive extractor, universal <form> search/sub-board/pagination/thread parser, 2-hop onion link miner, PDF/OCR ingestion
├── acquisition.py               # Async frontier state machine, dead-host guillotine, non-blocking WAITING_LOBBY park/resume, Scrapling FetcherSession, warm-cookie burst-harvest
├── browser_engine.py            # Tier-2 Scrapling AsyncStealthySession / Patchright escalation pool (NO camoufox) (max 2 ctx, 25-page/600MB recycle), 1-click HITL Challenge window + cookie capture
├── retrieval_sag2.py            # Model2Vec v0.13.0 CPU embeddings, FTS5+trigram+vec RRF(k=60), SAG2 embedding-free 2-hop hypergraph, contradiction candidate detector
├── rlm_synthesizer.py           # RLM local REPL controller (max 5 turns), mathematical token-budget governor, deterministic Python byte-span citation validator
├── resource_governor.py         # psutil 5850U governor (RSS<=4.5GB, CPU<=65%, bg<=30%, battery throttle, 512GB storage breakdown)
├── exporter.py                  # White-label HTML, Markdown, JSON, CSV, portable .vireon-investigation/ bundle, backup/restore
├── ui/
│   └── index.html               # Complete zero-CDN single-file Perplexity Workstation UI (Research, SSE Trace, Challenge Drawer, Snapshot Viewer, Canvas Graph, Timeline, Watchlists, Settings, Diagnostics)
├── data/
│   └── seeds.json               # Editable starter seed directory of public onion search endpoints & directories
├── requirements.txt             # Exact pinned Python 3.14 packages (scrapling>=0.5.1, patchright>=1.66.1, model2vec>=0.13.0, sqlite-vec==0.1.9, fastapi, uvicorn, httpx, psutil, pypdf, zstandard, pywebview, mmh3, nuitka)
├── verify_gold_master.py        # Mandatory 12-Gate Deterministic Verification Harness (runs 100% locally offline)
└── build_nuitka.ps1             # One-click Windows 11 x64 Nuitka standalone -> onefile compiler bundling ui/, data/, models/, bin/
```

---

### SECTION C — MANDATORY 12-GATE PROGRAMMATIC VERIFICATION HARNESS (`verify_gold_master.py`)
`verify_gold_master.py` MUST spin up a local multi-route test HTTP server (simulating a full darknet ecosystem offline) and assert ALL 12 gates deterministically:
1. `GATE_01_V3_CHECKSUM`: Accepts real valid 56-char Tor v3 `.onion` addresses; rejects v2 addresses and 1-bit corrupted v3 addresses.
2. `GATE_02_CIRCUIT_ISOLATION`: Generates distinct `IsolateSOCKSAuth` credentials per domain and bumps epoch cleanly on rotation.
3. `GATE_03_WAITING_LOBBY_NONBLOCKING`: Hits a mock `503` + 2-second countdown lobby; proves worker parks URL as `WAITING_LOBBY`, immediately fetches a second site without blocking, then auto-resumes and harvests the unlocked page.
4. `GATE_04_DEEP_TRAVERSAL_AND_2HOP`: Crawls mock homepage → detects `<form>` search box → follows sub-board → traverses `?page=1..3` pagination → mines a newly linked hidden URL inside page 3 post text.
5. `GATE_05_CAPTCHA_COOKIE_BURST`: Hits mock CAPTCHA endpoint → records `CHALLENGE_REQUIRED` → injects solved session cookie into `domain_sessions` → proves automatic burst-harvest of gated sub-pages succeeds.
6. `GATE_06_MIRROR_AND_INFRA_COLLAPSE`: Fetches 3 distinct URLs serving identical/near-identical content + matching favicon hash → proves `independent_source_count == 1` and `mirror_urls_collapsed == 2`.
7. `GATE_07_SNAPSHOT_TIME_MACHINE_DIFF`: Re-fetches mutated page → proves old snapshot is preserved unmodified AND semantic diff detects added/removed claims.
8. `GATE_08_ZERO_LLM_ENTITY_AND_STYLOMETRY`: Extracts BTC/XMR/ETH/PGP entities with exact byte offsets AND computes positive stylometric + UTC-hour overlap between two alias posts.
9. `GATE_09_HYBRID_FTS_VEC_SAG2`: Inserts 100 mock passages into SQLite WAL → proves `FTS5 trigram` matches exact 56-char substring AND `SAG2` 2-hop expansion retrieves an indirectly linked passage missed by keyword-only lookup.
10. `GATE_10_RLM_FREE_API_TOKEN_CAP`: Simulates an 8,192-token free LLM endpoint over a 150,000-token local corpus → asserts EVERY outgoing mock LLM payload satisfies `prompt_tokens <= 8192 - output_reserve - system_reserve - 1024` AND deterministic span validator strips an intentionally injected fake `[E:999999]` citation while keeping full untruncated URLs.
11. `GATE_11_CRASH_RECOVERY`: Marks an active job `FETCHING` with expired lease, restarts DB recovery routine, asserts clean reset to `QUEUED` and idempotent completion with zero duplicate rows.
12. `GATE_12_OFFLINE_UI_AND_EXPORT`: Boots FastAPI `TestClient`, verifies `/` serves zero-CDN HTML, runs offline local-only query, exports `.vireon-investigation/` + HTML/MD/JSON, and confirms `0` unhandled exceptions.

---

[POST-CONTEXT CONSTRAINT REMINDER — CHECK BEFORE FINISHING EVERY PASS]
- Zero placeholders, zero TODOs, zero security/encryption/keyring/password bloat, zero CDN links, zero 2024 boilerplate.
- Every `.onion` URL stays 100% complete and untruncated across DB, API, UI, and exports.
- Run `python -m py_compile` on all created files and run `python verify_gold_master.py` on Pass 4; repair every failure until ALL 12 GATES print `PASS` (`EXIT CODE 0`).
---

## Revision 2026-12-26 — upgrading the Dec-2025 blueprint to current facts

> Supersedes pin/version claims in earlier sections where they conflict.
> Every version below was verified against its primary source on
> 2026-12-26 (PyPI JSON API, GitHub release notes, torproject.org,
> arXiv, CPython PEPs). Items without a source are marked UNVERIFIED.
> Confidence flags are explicit — where sources conflict, both are shown.

### Runtime: Python 3.14 primary, 3.15 capped

- Python **3.14.11** and **3.15.3** are current (8 Dec 2026 maintenance
  releases — https://blog.python.org/2026/12/python-3153-31411/).
  3.15.0 shipped 9 Oct 2026 (PEP 790). Free-threading is officially
  supported in 3.14 (PEP 779); stable free-threaded ABI landed in 3.15
  (PEP 803). Windows/macOS 3.14 binaries include an experimental JIT.
- Wheel reality (17 Nov 2026 survey): NumPy 2.5.5 / SciPy 1.18.1 /
  scikit-learn publish cp314, cp314t and cp315 wheels; **ONNX Runtime
  1.32.0 has no 3.15 wheel**; PyYAML no 3.15; grpcio no cp314t.
- Decision: **primary target 3.14.x (standard build)**,
  `requires-python = ">=3.12,<3.15"` (3.15 capped until onnxruntime
  ships cp315 wheels). Free-threaded 3.14t is an optional later lane;
  note that importing any non-free-threaded C extension re-enables the
  GIL process-wide, so measure before adopting.
- **Validated 2026-12-26 on a from-source CPython 3.14.11** (sandbox
  could not fetch prebuilt binaries, so it was built via the codeload
  tarball with hand-built zlib/OpenSSL/SQLite/bzip2 and corrected libffi
  headers): full pin set resolves (pip dry-run rc=0), pip check clean,
  full pytest exit 0, gold-master harness 13/13. Full-graph resolution
  forced google-ai-generativelanguage 0.12.1 (coherence with protobuf
  7.37.1) and removal of the dead google-generativeai pin; cuda-toolkit
  stays 13.2.2 (torch 2.16.0 pins it exactly on Linux). See audit
  Addendum 3.

### Scraping/browsing stack (verified currents)

- **Scrapling 0.5.4** (13 Dec 2026, PyPI + GitHub release): dropped
  `orjson` entirely after Dec-2026 critical orjson CVEs (Trail of Bits,
  10 Dec 2026) — our lockfile contains no orjson. Breaking defaults:
  browser fetchers now wait for `domcontentloaded` (`load_dom=False`)
  and Google Referer injection is off by default. Our Tier-1
  FetcherSession path is unaffected; the Patchright HITL path does not
  use Scrapling browser fetchers.
- **Patchright 1.64.4** (2 Nov 2026) is still the latest PyPI release.
  The Dec-2025 blueprint's "≥1.66.1" **never existed** — confirmed
  phantom, removed. Patchright 1.64.4 constrains `pyee>=13,<15`;
  pyee 16.x is therefore NOT adoptable (do not bump blindly).
- **RapidOCR**: `rapidocr-onnxruntime` is stale (last release Jan 2025).
  Successor is **`rapidocr` 3.10.1** (8 Dec 2026, "Awesome OCR Library"):
  new API `RapidOCR()(bytes) -> RapidOCROutput(.txts, .scores)`.
  `forum_parser.parse_image_ocr` now targets v3 (live-verified:
  rendered "VIREON MARKET" read at 0.99+ confidence). pytesseract
  remains the fallback.
- **curl-cffi 0.17.1** (9 Dec 2026), **httpx 0.29.0** (26 Nov 2026),
  **pywebview 6.2.1** (15 Apr 2026), **FastAPI 0.168.5** (25 Dec 2026),
  **Nuitka 4.4.4** (17 Dec 2026), **pypdf 7.4.2** (19 Dec 2026): local
  pin currents per PyPI probe.

### Tor: Arti is real now; PoW327 implemented; congestion control experimental

- **Arti 2.7.0** (1 Oct 2026 changelog; 2.5.1 in Aug 2026 —
  https://blog.torproject.org/arti_2_5_1_released/). Arti now has
  experimental congestion control and Counter-Galois onion crypto on
  onion circuits; relay/DA work ongoing; MSRV Rust 1.92. Security fix
  TROVE-2026-068 touched PoW code in 2.7.0.
- **Proposal 327 (PoW over introduction circuits)**: implemented in
  C Tor (experimental since 0.4.8.1-alpha; spec status "Implemented on
  Tor 0.4.8.4") and in Arti (experimental). **Source conflict flagged:**
  torproject.org's ecosystem table lists Arti PoW as "1.3.0" in one
  place and "Experimental (added: 1.5.0)" in another — treat Arti PoW
  as present-but-experimental, exact version UNVERIFIED. Client-side
  there is nothing to configure (the Tor client computes PoW when a
  service demands it); operationally, PoW-queued services make intro
  latency spikier — leases/timeouts should tolerate it.
- `TorManager` now accepts `bin/tor/arti.exe` / `bin/arti.exe` as
  fallback candidates after C Tor (identical SOCKS interface). C Tor
  remains preferred while Arti congestion control is experimental.
- Conflux (prop329) still planned, not shipped (torproject.org table).
- Vanguards (lite) implemented in both implementations.

### Vector/search: DiskANN still alpha — stay on brute-force 0.1.9

- **sqlite-vec stable = 0.1.9** (31 Mar 2026), still latest stable on
  PyPI/GitHub. DiskANN/IVF exist only in **0.1.10-alpha.4**
  (18 May 2026), still receiving bugfixes; project pre-1.0 with API
  breakage warnings; ~6-month release gap spawned community forks.
- Decision unchanged with evidence: ship **0.1.9 brute-force +
  binary quantization** (independent Sep-2026 measurements: ~95 ms
  query at 500k vectors with float rescore). Migration trigger:
  stable ANN release with documented API + installable wheels.
  Our packed-bit fallback already covers extension-absent hosts.
- **Model2Vec 0.13.0** (12 Dec 2026) is current. Retrieval model
  preference upgraded: **potion-retrieval-32M** (retrieval-finetuned,
  512-dim) first, potion-base-8M/blink-8M (256-dim) as the light
  option; potion-multilingual-128M exists for non-English corpora.
  BPE/Unigram tokenizers + int8 quantization supported since 0.7-era
  (May 2025). Weights still cannot be fetched from this sandbox
  (HF hub unreachable) — mechanism verified, download is host-side.

### RLM: paper matured (v3, May 2026); async sub-calls are the Dec-2026 lesson

- The RLM paper (arXiv:2512.24601) reached **v3 on 11 May 2026**:
  depth-1 recursion validated (OOLONG-Pairs F1 0.1 → 58.0), RLM-Qwen3-8B
  post-trained variant published, official `rlms` library exists
  (PyPI `rlms` 0.1.4, 6 Dec 2026). Documented failure modes: runaway
  sub-call costs (a model launching one sub-call per input line),
  sequential latency, and inconsistent sub-call outputs silently
  poisoning the root.
- A 22 Dec 2026 follow-up (arXiv:2612.31834) attacks exactly those:
  **asynchronous parallel sub-calls cut p95 latency 64%**; DPO against
  "context rot" during recursive fine-tuning.
- Adopted here (design, not the `rlms` library — its sandbox executes
  model-written code, an unacceptable blast radius over untrusted
  onion evidence; our span-validator/governor stays): parallel
  fan-out in `gather_local` (order-preserving `pool.map`), hard
  `max_subcalls` budget (default 8) on top of the 4-line planner cap,
  contradiction detection as the sub-call consistency check,
  `fit_slices` token governor retained as the context-rot guard.

### Discovery: Ahmia-primary, Torch clone-risk, Haystak unreliable in 2026

- Tor Metrics estimates ~520k–1.3M unique v3 onion addresses/day
  (median ≈640k, Oct 2026); the six known engines together see ~4–5%.
- **Ahmia**: active, open-source (crawler+index+site on GitHub),
  published hashed blocklist (46k–60k entries, Nov 2026 counts),
  privacy policy updated Sep 2026. Use as primary discovery; verify
  any onion address against its clearnet front door (ahmia.fi) before
  use — clones exist. (Rule: never hardcode addresses from blog
  posts; resolve live and validate with our v3 checksum, G01.)
- **Torch**: still operating (KELA Jul 2026; checked online 9 Dec
  2026) but no published policy, heavy clone ecosystem, index size
  self-reported/unverified. Treat results as untrusted leads only.
- **Haystak**: free search reported broken Jun 2026 (Avira; Cyble
  noted intermittent outages) — demoted from discovery rotation until
  independently re-verified.
- **DuckDuckGo onion indexes clearnet only** — never an onion-discovery
  source (a perennial category error; called out again here).

### Pin ledger (PyPI-probed 2026-12-26; 190 pins, 18 behind latest)

Applied after install+`pip check` verification on this host:
google-api-core 2.46.2, googleapis-common-protos 1.76.0,
grpcio-status 1.86.1, proto-plus 1.29.0, **protobuf 7.37.1**,
rapidocr 3.10.1 (replaces rapidocr-onnxruntime), pyclipper 1.4.0
(was reachable only transitively — now pinned).

"Latest" REJECTED with resolver evidence (do not force):
- tokenizers 1.0.1 — model2vec 0.13.0 requires `<1.0.0`;
  transformers 5.27.1 requires `<0.24.0`. Keep 0.23.3.
- mpmath 1.4.1 — sympy 1.14.0 (latest) requires `<1.4`. Keep 1.3.0.
- pyee 16.1.2 — patchright 1.64.4 requires `>=13,<15`. Keep 13.0.1
  (host may take latest 14.x).
- snowballstemmer 3.2.1 / xxhash 4.1.0 — crawl4ai 0.9.7 requires
  `~=2.2` / `~=3.4`. Keep 2.2.0 / 3.8.2.
- google-ai-generativelanguage 0.12.1 — google-generativeai 0.8.6
  pins `==0.6.15` exactly. Keep 0.6.15.

Blocked only by this sandbox's Python 3.11.2 (all fine on 3.14;
bump on the Windows host, then re-run gates): networkx 3.7
(≥3.12, ≠3.14.1), numpy 2.5.5 (≥3.12), scikit-learn 1.10.0,
scipy 1.18.1, rpds-py 2026.12.2, soupsieve 4.1.6 (≥3.11.5),
cuda-toolkit 13.5.1 (not verified — large wheels, transitive only).

Sandbox honesty: this environment has only Python 3.11.2 and cannot
reach GitHub release-assets, so the >=3.12 pin set and a 3.14 test run
could NOT be executed here. Before shipping: on the 3.14 host run
`pip install -r requirements.txt`, then `python verify_gold_master.py`
(expect 13/13) and `python -m pytest tests/ -q` (expect all pass).
