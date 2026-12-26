# Blueprint & Pass-Spec Audit — 2026-12-26

Item-by-item check of the Jan blueprint, the Dec-2026 revised blueprint
(`docs/blueprint/vireon_gold_master_2027.md`), and Pass 1–4 specs against the
code at HEAD `ade92ad`. Verdicts: **COVERED** / **PARTIAL** / **MISSING** /
**ENV-BLOCKED** (needs Windows/Tor/Chromium/HF weights — cannot run in this
Linux sandbox) / **DEVIATION** (spec text vs index/reality).

Live re-verification this session: full suite **273 passed, exit 0**;
`verify_gold_master.py` **13/13 PASS, exit 0**; 23 first-party modules import OK.

## Pass 1 — config / db / tor / entities

| Item | Verdict | Evidence |
|---|---|---|
| Provider registry fields, atomic plain-JSON config | COVERED | `config_manager.py` |
| `SeedManager` never clobbers `data/seeds.json` | COVERED | tested, Pass 1 suite |
| Seed corpus size | DEVIATION | spec prose claims "2,105 valid seeds"; actual file = **340** (deduped). The 2,105 figure was never true in this repo |
| WAL+NORMAL+FK+busy_timeout 15000 | COVERED | `db.py:180-183` exact |
| Dual FTS5 (unicode61 + trigram) | COVERED | `passages_fts`, `passages_trigram` |
| sqlite-vec binary ops + fallback | COVERED | `vec_quantize_binary`/`vec_distance_hamming`; NumPy-free fallback shipped |
| Table `passage_vecs` | PARTIAL | named `passage_vec_fallback` instead (superset schema otherwise) |
| Immutable versioned documents, `recover_stale_leases()` | COVERED | G11 passes |
| Tor per-domain `socks5h` + epoch rotation, GeoIP torrc code | COVERED (mechanism) | G02 passes; `bin/tor/tor.exe` itself ENV-BLOCKED / absent from repo |
| Entity regexes (tron/pgp_block/jabber/tox/session/email/sha256…) + byte offsets | COVERED | G01/G08 pass |
| SimHash/favicon/header/DOM fingerprints, mirror clustering, aliasing LIKELY/POSSIBLE, `snapshot_diff` | COVERED | G06/G07/G08 pass |
| Law 4c "zero `pass`" | PARTIAL | 49 bare `pass` in gold modules, **all** in `except`/optional-import guards. Zero stub functions, zero TODO, zero `NotImplementedError`. Literal violation, spirit compliant |

## Pass 2 — parser / browser / acquisition / retrieval / RLM

| Item | Verdict | Evidence |
|---|---|---|
| Post records (thread_id/post_id/author/timestamp/quote_parent/body_md) | PARTIAL | records carry url/title/text; per-post tree fields absent |
| Pagination via `rel="next"` | MISSING | regex heuristic only (`forum_parser.py:49`); no rel parser anywhere |
| Hidden/CSRF form inputs preserved | MISSING | no hidden-input handling found in parser or core |
| LLM recipe compiler, ≤1500 tok, untrusted-wrap, ≤6000-char skeleton | COVERED | `forum_parser.py:270`, `<untrusted_onion_data_7f3a>` wraps |
| PDF extraction (pypdf) | COVERED | `forum_parser.py:324` |
| txt/JSON/CSV/XML parsers + OCR (`rapidocr-onnxruntime`) | MISSING | no OCR code, no csv/xml/json doc parsers found |
| `AsyncStealthySession` + `record_requests`/`session.network` | PARTIAL | Patchright-direct sessions with recycle caps (`should_recycle`); StealthySession class and network capture absent |
| `max_contexts=2` | PARTIAL | caps exist by pages/MB/lifetime, not the named context cap |
| WebRTC/QUIC launch flags | UNVERIFIED | not found by those terms; may be set in session config |
| Acquisition 13-state machine | PARTIAL | full 13 states in `core/acquisition.py`; gold `acquisition.py` persists QUEUED/FETCHING/PARKED/DONE subset |
| Dead-host guillotine (`dead_until`) | PARTIAL | implemented in `core/acquisition.py` host_health; gold path does not use it |
| Tier-1 Scrapling `FetcherSession` in acquisition | MISSING | zero references in acquisition/core/main; G04's real-Scrapling fetch lives in the harness path |
| Warm-cookie burst, non-blocking lobby park | COVERED | G03/G05 pass |
| Priority formula / bounded queue / SSE emitter in gold acquisition | PARTIAL | park/resume persisted; emitter not found under gold module |
| RRF k=60 (unicode61+trigram+vec) | COVERED | G09 passes; `search_hybrid` in `core/research/sag2.py:143` |
| SAG2 beam 100 / top 12 / 2 hops, IDF damping, author/infra terms | PARTIAL | beam default **24** (`retrieval_sag2.py:196`); no IDF/author/infra weighting found |
| Contradiction detector (exit-scam/status triggers) | PARTIAL | generic detector only (`rlm_synthesizer.py:38`); blueprint triggers absent |
| Sparse `SparseStaticModel` shimmer (Dec §) | MISSING | no code anywhere |
| RLM ≤5 calls, token governor cap | COVERED | G10 passes (5632 ≤ 5632) |
| JSON-mode Planner output | DEVIATION | plain-text ≤4 lines (`rlm_synthesizer.py:31`); safer, but not the spec'd JSON contract |
| `EvidenceManifest` builder | COVERED (in core) | `core/research/rlm_guard.py:134` |
| Tools `sag2_expand`/`fetch_passages`/`get_service_history` | MISSING | not found; only `search_hybrid` exists |
| Epistemic tags (Observed/Reported/…) | PARTIAL | hardcoded `"Reported"` (`rlm_synthesizer.py:149`) |

## Pass 3a — governor / exporter / pins / build

| Item | Verdict | Evidence |
|---|---|---|
| 185 exact `==` pins, AST-verified vs imports | COVERED | `requirements.txt`, Pass 3a tests |
| patchright ≥1.66.1 (Dec blueprint) | DEVIATION | does not exist on the index (max 1.64.4); pinned 1.64.4, lazy import |
| Python 3.14 primary (Dec blueprint) | DEVIATION | venv is 3.12; `pyproject.toml` still says `>=3.11` (stale) |
| No camoufox/camoucat/DynamicFetcher (Law 3) | COVERED | zero references in gold modules + requirements |
| Law 2 (no bs4/playwright/torch in first-party) | PARTIAL | one guarded fallback `from bs4 import` (`forum_parser.py:30`); no playwright/torch |
| Resource governor (RSS/CPU caps, warning-only) | COVERED | `resource_governor.py`, tests |
| Named retention profiles (Conservative/Balanced/Research-Heavy/Archive-First) | MISSING | warning-only telemetry exists; named policies do not |
| Exporter zero-truncation + `.vireon-investigation/` bundles | COVERED | G12 passes |
| `build_nuitka.ps1` gates on harness | COVERED (script) / ENV-BLOCKED (exe) | script verifies venv, tor.exe, seeds, model dir; exe build needs Windows |
| `models/blink-8M`, `bin/tor/`, `bin/data/geoip*` in repo | MISSING (repo artifact) | directories absent; build verifies them on the Windows machine only |

## Pass 3b — API + UI

| Item | Verdict | Evidence |
|---|---|---|
| All 26 endpoints (research, evidence, challenges+unlock, graph, timeline, watchlists CRUD, providers CRUD+test, seeds, diagnostics, export, backup/restore) | COVERED | route table in `main.py` |
| Provider failover | PARTIAL | `ordered_providers()` role/priority ordering exists (`config_manager.py:128`); runtime try-next-on-failure unverified |
| Warm burst via form search (`find_search_form`/`build_submission` in main path) | MISSING | not in `main.py`/`acquisition.py`; exists only in `core/research/form_traversal.py` |
| Phase-2 live engine fan-out named function | PARTIAL | `DeepResearch(include_live=False)` + AhmiaSearch import (`main.py:972-999`); no `live_multi_engine` |
| "Specific Site" scope honored by backend | PARTIAL | UI option exists; backend grep finds no scope branch |
| Evidence payload (full URL, quote, snapshot, diffs, independent count) | COVERED | `independent_source_count` computed (`main.py:465`); G12 passes |
| Zero-CDN single-file UI, SSE trace, drawer, canvas graph, diagnostics | COVERED | G12/G13 + jsdom UI test (Chromium ENV-BLOCKED, jsdom substitute) |

## Pass 4 — harness

| Item | Verdict | Evidence |
|---|---|---|
| 12 blueprint gates + compile gate | COVERED | 13/13 PASS live this session |
| G13 headless boot on 18765 + clean SIGTERM | COVERED | rc=-15, exit 0 |
| Real-browser zero-console-error UI drive | ENV-BLOCKED | jsdom + Node HTTP polyfills used; no Chromium binary in sandbox |

## Blueprint-level (both revisions)

| Item | Verdict |
|---|---|
| Law 1 Scrapling-primary fetching | COVERED (httpx only as spec'd local fallback) |
| Law 4a/4b untrusted-wrap + span validation | COVERED (G10 fake-citation strip) |
| Law 5 / NW acceptance gates | COVERED (13/13, none weakened; G13 added) |
| §A.7 MCP tool surface (Dec blueprint) | **MISSING** — no `mcp` import anywhere; never assigned to any pass. Genuine oversight vs Dec blueprint |
| Proposal 327 PoW note | PARTIAL — Tor handles handshake internally; no explicit PoW handling (note-level item) |
| Dependency cooldown (14-day) policy | PARTIAL — exact pins yes; cooldown automation no |
| TorHealth full field set | PARTIAL — bootstrap_pct/last_success/latency_ms present (`tor_manager.py:101-103`); socks_available/active_circuits/process_state not confirmed |
| `uptime_log`, `citation_validation_warnings` storage, SSE trace persistence | NOT LINE-AUDITED this session (no evidence either way) |

## Bottom line

**Not wholly overseen, but not clean either.** The load-bearing spine —
Pass 1 DB/tor/entities, hybrid retrieval, RLM governor + citation stripping,
exporter, full API surface, 13/13 gates, 273-test suite — is real and
verified live. The oversights cluster in Pass 2's long tail (post-tree
fields, `rel="next"`, hidden inputs, OCR/multi-format, FetcherSession tier,
beam/IDF tuning, RLM tool names, epistemic tagging), the Dec-blueprint-only
items never assigned to a pass (MCP §A.7, sparse shimmer, retention
profiles, Python 3.14, patchright ≥1.66.1), and repo artifacts that only
exist on the Windows build machine (`bin/`, `models/`). Two of those
"oversights" are actually spec errors — patchright 1.66.1 does not exist,
and the 2,105-seed figure was never true (340 shipped).

Env-blocked honestly: Nuitka exe build, live Tor bootstrap, headed
Chromium console check, Model2Vec weight download. Mechanisms for each are
unit/gate-verified; none were bluffed as run.
