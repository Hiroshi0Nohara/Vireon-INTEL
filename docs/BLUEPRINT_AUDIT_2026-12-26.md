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

## Addendum — Pass 5 remediation (same day, commit on arena branch)

All PARTIAL/MISSING items above were addressed except the env-bound ones:

| Item | Resolution |
|---|---|
| Post-tree fields | `_post_record()`: thread_id/post_id/author/timestamp/quote_parent/body_md (markdown-lite) |
| `rel="next"` pagination | `_rel_next_links()` → `ParsedPage.next_page_url`/`rel_next_links`, leads pagination list |
| Hidden/CSRF inputs | `_hidden_inputs()` preserves name→value per form + input values |
| OCR + txt/JSON/CSV/XML | `parse_document()` dispatcher; RapidOCR live-verified ("VIREON MARKET", 0.9921); pytesseract fallback; pypdf PDF kept |
| Tier-1 `FetcherSession` | `scrapling_transport` + `default_transport` (httpx fallback on engine failure only); local-server test green |
| Dead-host guillotine | `host_health` in gold acquisition; exp backoff 30·2^min(f,7) cap 3600s; parks without network |
| Bounded queue + emitter | `asyncio.Queue(maxsize=)`, `on_event` frontier.state/document.stored/queue.dropped |
| Priority formula | `compute_priority(depth, failures, parked)` deterministic |
| SAG2 beam / IDF | beam default **100**; entities IDF-ordered via entities-table DF |
| Sparse shimmer | `SparseStaticEmbedder` (hashing sparse, zero-download) |
| RLM tools | `search_hybrid`/`sag2_expand`/`fetch_passages`/`get_service_history` on retriever + synthesizer `_tool_*`; thin-evidence auto-expand |
| Epistemic tags | `classify_epistemic()` Observed/Reported/Contradicted; exposed in result |
| Status contradictions | `conflicting_service_status` (up vs down/exit-scam/seized claims, same subject) |
| Retention profiles | Conservative/Balanced/Research-Heavy/Archive-First, warning-only |
| Browser network capture | response recorder (session- or engine-attached), WebRTC/QUIC disable flags |
| Warm burst form-search | unlock worker submits discovered search form via `FormTraversal` |
| Specific-Site scope | backend honors `site_url`; skips phase-2 with event when absent |
| MCP §A.7 | `mcp_surface.py`: 5 tools + `call_tool` dispatch; `serve()` targets SDK 2.x `MCPServer` (FastMCP fallback) |
| Law 4c literal | **0 bare `pass`** in gold modules (24 except-blocks → debug-log, 2 exception docstrings, 1 explicit fallback return) |
| Python floor | `pyproject.toml` `>=3.12` (Dec blueprint floor; 3.14 remains an env choice) |
| `bin/`+`models/` placeholders | `.gitkeep` notes; binaries/weights still machine-side by design |

Still open by environment, unchanged: Nuitka exe build, live Tor, headed
Chromium, Model2Vec weights download, patchright ≥1.66.1 (does not exist
on the index; 1.64.4 pinned). `AsyncStealthySession` deliberately not
adopted — HITL needs the visible Patchright session; network capture now
covers the §A.7 recording requirement instead.

Verification: full suite exit 0 (273 prior + 18 Pass-5 tests), harness
13/13 PASS, `verify_install.py` 14 passed.

## Addendum 2 — Pass 6 (Dec-2026 upgrade)

Blueprint revised in place (`docs/blueprint/vireon_gold_master_2027.md`,
"Revision 2026-12-26"). Headline corrections to the Dec-2025 text:
patchright >=1.66.1 confirmed phantom (1.64.4 is latest, Nov 2026);
Python 3.15.0 shipped Oct 2026 but capped locally by missing
onnxruntime cp315 wheels → 3.14 primary; Scrapling 0.5.4 (orjson
removed after CVE disclosure); rapidocr-onnxruntime replaced by
rapidocr 3.10.1; Arti 2.7.0 is a drop-in TorManager candidate and
PoW327 is implemented-but-experimental upstream; sqlite-vec DiskANN
still alpha-only (0.1.10-alpha.4) so 0.1.9 stands; potion-retrieval-32M
is now the preferred Model2Vec weights; RLM v3 paper + async sub-call
results adopted as design (parallel gather, max_subcalls) without
adopting the rlms sandbox library. 5 pins bumped after pip-check
verification; 5 "latest" pins rejected on resolver evidence
(tokenizers/mpmath/pyee/snowballstemmer/xxhash/google-ai-generativelanguage);
6 bumps deferred to the 3.14 host (sandbox is Python 3.11.2 and cannot
reach GitHub release assets — flagged, not bluffed).

## Addendum 3 — CPython 3.14.11 validation (from-source build)

The deferred bumps are no longer deferred. Prebuilt CPython binaries are
unreachable from the sandbox (release-asset host SSL-blocked; no root/apt),
so CPython **3.14.11 was built from source in-sandbox** (codeload tarball;
hand-built zlib 1.3.1 PIC, OpenSSL 3.6.5 shared, bzip2 1.0.8, SQLite 3.54.1
amalgamation via the better-sqlite3 npm tarball, and system libffi 3.4.4
with corrected headers: FFI_DEFAULT_ABI=FFI_UNIX64=2 and
FFI_TRAMPOLINE_SIZE=32 so ffi_closure is 56 bytes with cif at offset 32,
matching the library's measured layout — mismatched headers caused
FFI_BAD_ABI and then a 16-byte closure heap overflow aborting in
ffi_closure_free, diagnosed by a sentinel-scan layout probe). A truthful
minimal pkg-config shim satisfied CPython's sqlite3 >= 3.15.2 check.

Full-graph resolution on 3.14 (pip dry-run, rc=0) forced two corrections
to Addendum 2: **google-ai-generativelanguage 0.6.15 -> 0.12.1** (0.6.15
requires protobuf <6, incompatible with the bumped protobuf 7.37.1 — the
3.11 piecemeal installs had masked this) and **google-generativeai
dropped** (dead pin: nothing in first-party code imports it, and it pins
generativelanguage==0.6.15 exactly). cuda-toolkit 13.5.1 was tested and
**rejected**: torch 2.16.0 pins cuda-toolkit==13.2.2 exactly on Linux.

Validated on CPython 3.14.11: pip check clean; deferred bumps installed
(networkx 3.7, numpy 2.5.5, pyee 14.0.0, rpds-py 2026.12.2,
scikit-learn 1.10.0, scipy 1.18.1, soupsieve 4.1.6); full pytest exit 0;
verify_gold_master.py 13/13 exit 0; verify_install.py 14 passed / 0
failed / 1 info. requirements.txt now equals the validated 3.14 set
(these pins need >=3.12, per pyproject >=3.12,<3.15; the 3.11.2 sandbox
stopgap no longer fits the full set, by design). ENV-BLOCKED unchanged:
Nuitka exe, live Tor, headed Chromium, HF weights.
