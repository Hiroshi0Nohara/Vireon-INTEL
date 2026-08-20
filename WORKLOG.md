# Vireon-INTEL — Session Worklog & Checklist

Running log of what has been done and what is pending. Updated continuously.

## Current state
- Branch: `arena/01a01b56-vireon-intel` · PR #1 OPEN against `main`
- Latest: `55b8dc3` — **99 tests passing**
- Live server running current code; `/api/system/health` healthy, 8 crawler engines, 347 onion seeds
- CD dist (`dist/vireon-intel-1.0.2/` + `-cd.zip`) rebuilt with all latest changes; boots healthy

## Verified this session
- [x] Requirements cleanup: core `requirements.txt` installs cleanly in a **fresh venv** (removed stdlib names `sqlite3`/`asyncio`/`concurrent.futures`/`mimetypes`, fixed `textblob`/`requests-futures`/`python-magic-bin` pins, moved `ssdeep`+heavy deps to `requirements-heavy.txt`, added `playwright`/`phonenumbers`/`aiohttp-socks`). Windows reqs synced.
- [x] Playwright Python API installed (1.62.0) + in requirements. Chromium binary NOT downloadable in sandbox (egress blocked) — handled gracefully.
- [x] Puppeteer transport added to browser-use agent (`_crawl_puppeteer` via node subprocess) + browser-install helpers (`native/install_browsers.sh/.bat`).
- [x] Live field-test harness `live_field_test.py`: 8 offline stages PASS, 1 legit SKIP (live). Exits 0 offline.
- [x] On-demand schema self-init in `AIClient.get_active_config`, `LocalIndex`, `SeedLoader` (fixes standalone use — found via harness).
- [x] Comprehensive `/api/system/health` readiness endpoint (DB counts, engines, browsers, monitoring).
- [x] `/api/openapi.json` + `/api/docs` self-documenting API (62 endpoints).
- [x] Security headers on all responses (nosniff/DENY/no-referrer/Server).
- [x] Deep Research answer renders as markdown with clickable `[n]` citations → source cards.
- [x] Recent Research panel in Deep Research UI (view past research + full-link sources).
- [x] Deep-crawled content persists back into FTS index (compounding).
- [x] `format_answer` guarantees a complete full-link `## Sources` block (idempotent, no placeholders).
- [x] Sources filtered to real crawlable http URLs (internal `research://`/`data:` excluded).
- [x] Multi-page search crawl in `SearchSources`.
- [x] CLI `--research` deep-research mode.
- [x] No leaked API key in any tracked code (verified).

## Still pending (cannot be done in this sandbox)
- [ ] **Live Tor field test** on a real Tor+browser host (running `live_field_test.py --live`). All offline logic verified; live hit must be exercised on a live box.
- [ ] Attach built CD artifacts (`dist/`) to a GitHub Release for durable backup.
- [ ] Blueprint-driven work — **the blueprint file was NOT received** in the sandbox (`/home/user/uploads/` did not exist). Proceeded with established direction; re-read blueprint when provided.

## How to resume
- Pull/push `origin/arena/01a01b56-vireon-intel` (the remote + PR #1 are the durable safe copy).
- Run `python live_field_test.py --query "<q>" --seed-docs` to verify offline stages.
- Run `python build_dist.py` to rebuild the CD folder + zip.
