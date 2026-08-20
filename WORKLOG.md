# Vireon-INTEL — Session Worklog & Checklist

Running log of what has been done and what is pending. Updated continuously.

## Current state
- Branch: `arena/01a01b56-vireon-intel` · PR #1 OPEN against `main`
- Latest: `c0961d4` — 97 tests passing
- Live server running current code; /api/system/health reports healthy, 8 engines, 347 onion sites
- App boots, all core endpoints return 200 (verified this session)

## Verified this session
- [x] Requirements cleanup: core `requirements.txt` now installs cleanly in a **fresh venv** (removed stdlib names `sqlite3`/`asyncio`/`concurrent.futures`/`mimetypes`, fixed `textblob`/`requests-futures`/`python-magic-bin` pins, moved `ssdeep` + heavy deps to `requirements-heavy.txt`, added `playwright`, `phonenumbers`, `aiohttp-socks`).
- [x] Playwright Python API installed (1.62.0) + added to requirements. Chromium binary NOT downloadable in sandbox (egress blocked) — expected, handled gracefully.
- [x] Live field-test harness design confirmed (see below).

## In progress / completed this session
- [x] Build `live_field_test.py` — end-to-end live pipeline test (query → classify → gather → crawl → budget → cited answer with full links). Passes 8 offline stages, 1 legit SKIP (live).
- [x] Add Puppeteer (Node) wiring option alongside Playwright in the browser-use agent (`_crawl_puppeteer` via node subprocess).
- [x] Browser-install helper scripts: `native/install_browsers.sh` + `.bat` (Playwright Chromium + Puppeteer).
- [x] On-demand schema self-init in `AIClient.get_active_config`, `LocalIndex`, `SeedLoader` so they work standalone (found via harness L6 + seed-docs).
- [x] `requirements.txt` now verified fresh-venv installable.
- [x] New tests: `tests/test_live_field.py` (5) — total 86 passing.

## Still pending
- [x] Multi-page search crawl added to SearchSources (pages through Dread-style results + deep-crawl).
- [x] `format_answer` guarantees a complete full-link `## Sources` block (idempotent, no placeholders).
- [x] Comprehensive `/api/system/health` readiness endpoint.
- [x] `build_dist.py` now ships `live_field_test.py` + `native/install_browsers.sh/.bat` in the CD.
- [ ] Live Tor field test on a Tor+browser machine (CANNOT be done in this sandbox).
- [x] API self-documentation: `/api/openapi.json` + `/api/docs` (62 endpoints).
- [x] Deep Research answer renders as markdown with clickable `[n]` citations linking to source cards.
- [x] CLI `--research` deep-research mode with full-link sources.
- [ ] Attach built CD artifacts to a GitHub Release.
- [x] Recent Research panel in Deep Research UI (view past research + full-link sources).
- [x] Deep-crawled content persists back into FTS index (compounding).
- [ ] Blueprint-driven work (blueprint file not received in sandbox).

## Pending / planned
- [ ] Live Tor field test on a machine with Tor (CANNOT be done in this sandbox).
- [ ] Attach built CD artifacts (`dist/`) to a GitHub Release for durable backup.
- [ ] Continue blueprint-driven work once the blueprint file is provided (not received in sandbox).

## Notes
- Live `.onion` crawling, real CAPTCHA wait-out, and real browser rendering cannot be exercised in this sandbox (no Tor, no browser binary, no egress). All offline logic is unit-tested; live paths are wired with graceful fallbacks and flagged I/U.
