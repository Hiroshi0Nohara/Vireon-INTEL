# Vireon-INTEL — Blueprint Gap Analysis & Roadmap

Mapping the 147-section Master Blueprint to the current implementation.
Legend: ✅ implemented · 🔶 partial · ⬜ missing (highest-value missing items prioritized)

## Already implemented (verified this session)
- ✅ One-product unified backend (no separate tool tabs/buttons for upstream projects)
- ✅ Deep Research UI (Perplexity-style question box, cited answer, sources drawer)
- ✅ Custom AI provider config from UI (provider/model/base_url/key; masked; test)
- ✅ OpenAI-compatible provider adapter + Google/Anthropic/OpenRouter
- ✅ Full-text index (SQLite FTS5), local-first + indexed (not live-only)
- ✅ Reranking engine (embedding-style relevance)
- ✅ Context compiler / token-budget (ContextWindowManager) — §46/47/48
- ✅ Citation engine — full URLs, no placeholders (§62/64), format_answer guarantee
- ✅ Onion discovery (seed_loader), onion URL model (§14)
- ✅ Tor layer abstraction + health (§15/16)
- ✅ Acquisition fabric: HTTP → browser(playwright/puppeteer/selenium) → static (§17)
- ✅ Browser escalation + challenge detection + wait/retry (§20, §19, §58) — detects, does not defeat CAPTCHA
- ✅ Forum-aware + pagination traversal (Dread) (§21/22, §24)
- ✅ Watchlists/monitoring + alerts (§69/70)
- ✅ Investigation persistence (§66), crash checkpoint (§74 partial)
- ✅ Screenshot/evidence capture (§17), metadata extraction, IOC/entity extraction (§38 partial)
- ✅ Diagnostics/health (§115/116), security headers, secret hygiene (no hardcoded keys)
- ✅ Cross-platform installers + CD dist (§82/83/84/85), no Docker requirement
- ✅ Playwright + Puppeteer browser runtime (§54/55)
- ✅ Idempotency via content hash (FNV-1a native) + URL dedup (§75 partial)

## Highest-value gaps to implement (prioritized)
1. 🔶 **Evidence & Claim model with provenance + citation validation** (§43/44/124/106, P1)
   — claims must be linked to stored evidence; validator rejects unsupported claims.
2. 🔶 **Duplicate / near-duplicate detection** (§31/32/134) — content-hash + SimHash, mirror detection,
   independent-source counting (not page count).
3. 🔶 **Research Planner + query expansion** (§11/12/90/91) — typed research object, subquestions,
   expansions linked to source query, progress event stream.
4. 🔶 **Contradiction detection** (§45/62) — group conflicting claims, surface in answer.
5. 🔶 **Entity resolution + knowledge graph** (§39/40/93) — Person/Org/Alias/Site/URL/Thread/Post nodes,
   relationship edges with evidence pointers.
6. 🔶 **Temporal index + historical versioning** (§41/42) — first_seen/last_seen, page-change diffs.
7. 🔶 **Corroboration / source-lineage** (§32/60/135) — distinguish independent sources from copies.
8. 🔶 **SBOM + third-party manifest + dependency pinning** (§100/101/102/119) — compliance artifacts.
9. 🔶 **Backup/restore + investigation package** (§72/113/114) — `.vireon-investigation/` portable package.
10. 🔶 **Source reliability + evidence strength model** (§59/125) — authority/originality/independence dims.

## Non-negotiable quality rules (§144) — status
- No fabricated sources ✅ · no fake progress ⬜(implement real event stream) · no hidden truncation ✅
- No silent-failure-as-no-result ✅ · no hardcoded keys ✅ · no source-editing ✅
- No unbounded browser spawn 🔶(bounds exist; enforce per-resource) · no whole-corpus-to-LLM ✅
- No duplicates-as-corroboration 🔶(implement) · no provenance loss ✅ · no single-vendor ✅
- No GPU requirement ✅ · no mandatory Docker ✅ · no silent evidence deletion ⬜(storage pressure)

## Progress
- ✅ **Planner + query expansion** (#3, §11/12): `core/research/planner.py`, wired into research.
- ✅ **Evidence & Claim + citation validation** (#1, §43/44/124/106): `core/research/evidence.py`,
  wired (evidence_ids + citation_validation in results).
- ✅ **Dedup / independent-source** (#2, §31/32/60/134): `core/research/duplicates.py` (SimHash).
- ✅ **SBOM / third-party manifest / lock** (#8, §100/101/102): `build_sbom.py` + artifacts.

## Progress (batch 2)
- ✅ **Contradiction detection** (#4, §45/62): `core/research/contradiction.py` (polarity + numeric conflicts).

## Progress (batch 3)
- ✅ **Temporal index + versioning** (#6, §41/42): `core/research/temporal.py`.
- ✅ **Backup/restore + investigation package** (#9, §72/113/114): `core/backup.py`.

## Progress (batch 4)
- ✅ **Research event stream** (§90-92): `core/research/events.py`, real lifecycle events streamed to UI (no fake counters).
- ✅ **Source reliability / evidence strength** (§59/125) — in progress.

## Progress (batch 5)
- ✅ **Source reliability + evidence strength** (#10, §59/125/126): `core/research/reliability.py`.

## Progress (batch 6)
- ✅ **Entity resolution + knowledge graph** (#5, §38/39/40/93): `core/research/entities.py`,
  wired into research (entity_ids + graph in results).
- ✅ **SECTION 1** Stateful Query Orchestration: `core/research/orchestrator.py` (async job +
  heartbeat, WAITING state, zero drops over long wait).
- ✅ **SECTION 2** Headless AST Form Traversal: `core/research/form_traversal.py` (public
  search-form parse/submit + pagination siblings; authorized/public forms only, no CAPTCHA defeat).
- ✅ **SECTION 3** In-Flight Vector Quantization: `core/research/vector_select.py`
  (semantic selection vs query vector, strict threshold, guaranteed token target
  `<= limit - 150` per §47).

## Progress (batch 7)
- ✅ **Corroboration / source-lineage** (#7, §32/60/135): `core/research/corroboration.py`
  (copy/quote lineage, independent-representative counting, corroboration strength,
  source dependency graph), wired into research (corroboration + source_lineage in results).

## Progress (batch 8) — KG runtime wiring + indexing recall
- ✅ **KG edges now actually written during research** (§40): `core/research/engine.py`
  calls `KnowledgeGraph.link_source()` so each selected source URL is linked to every
  entity observed on it (`appears_in`) and, for onion URLs, to its site node
  (`hosted_on`); every edge carries the evidence pointer. Previously the edge
  loop was dead code (nodes only, `edges` stayed 0).
- ✅ **Knowledge-graph surfacing API** `GET /api/graph` in `app.py` (+ OpenAPI):
  full node/edge export, `?type=` filter, `?entity_id=` neighborhood query, 404 on
  unknown node.
- ✅ **Index recall fix** (`core/search/local_index.py`): FTS5 implicit-AND over
  quoted terms silently returned nothing for partially-matching multi-term
  queries; added an AND→OR fallback so partial matches remain candidates.
- ✅ **Full-body extraction** (`core/research/search_sources.py`): offline FTS now
  forwards the full indexed body (not just the highlight snippet) so fact/entity/
  KG extraction sees the real content.
- ✅ **AI-session cross-loop fix** (`core/ai_client.py`) + **no-key writer guard**
  (`core/research/writer.py`): eliminated `RuntimeError: Event loop is closed` on
  repeated LLM calls and the noisy no-key fallback warning.

## Next implementation batch
- Live Tor field test on a real Tor+browser host.
- CD artifacts to a GitHub Release.
- Rust/Go edge runtime compilation (needs Rust toolchain on target).
