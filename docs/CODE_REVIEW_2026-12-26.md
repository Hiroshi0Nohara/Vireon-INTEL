# Code Review — 2026-12-26 (branch `arena/76781317-vireon-intel`, base `41f336f`)

Method: static audit of first-party code (`app.py`, `main.py`, `core/`, `utils/`,
`api/`, `static/`, `tests/`, packaging, scripts) plus measured runs in a clean
venv (`/tmp/vv`, Python 3.11.2): `pip install -r requirements.txt` OK (~32 s),
`pytest tests` → **210 collected, all passed, exit 0** (~7 s),
`python verify_install.py` → **14 passed / 1 failed, exit 1**,
`ruff check` (defaults) on first-party code → **1,239 findings**,
`compileall` clean. No `eval`/`exec`/`shell=True`/`pickle` in first-party code;
SQL is parameterized almost everywhere. .NET SDK is absent in the sandbox, so
the WPF solution was reviewed statically only.

Items are ordered highest-value first. **P0 = fix before any wider exposure.**

---

## P0 — Security / correctness emergencies

### 1. Live GitHub PAT committed in `push_to_github.sh:4`
A `ghp_…` classic token (redacted here) is embedded in a tracked script that
also runs `git add .` + `git push --force` to `main`. Deleting the file does
**not** fix it — the token is in history, clones and forks. Revoke/rotate it
immediately, purge history, replace the script with `gh`/env-based auth, and
add secret scanning (gitleaks) to CI/pre-commit.

### 2. No authentication on any route, bound to `0.0.0.0`
63 routes (`app.py` ×48, `api/enhanced_routes.py` ×15) with zero auth checks,
while `main.py` defaults `--host 0.0.0.0`, `run_linux.sh` defaults
`HOST=0.0.0.0`, and `deploy/gunicorn.conf.py` binds `0.0.0.0:5000`. Worst
surface: `POST /api/ai/config` (`app.py:243`, overwrite provider/`base_url`/key),
`POST /api/local/ingest` with `directory` (`app.py:759` →
`core/search/local_index.py:116` `import_directory()` recursively reads any
server-readable dir, exfiltratable later via `/api/local/search`),
`POST /api/seed/load` path (`app.py:777`), `DELETE /api/research/history/<id>`,
`POST /api/tor/new-identity`, license activation. Anyone on the network gets
local-file disclosure + SSRF + LLM-key redirection. Add auth (token/session),
default-bind `127.0.0.1`, and an ingest-root allowlist.

### 3. License keys forgeable with the shipped default secret; licensing never enforced
`core/licensing.py:26-28` falls back to a hard-coded secret when
`VIREON_LICENSE_SECRET` is unset — anyone with this repo can mint valid
"enterprise" keys. Nothing gates features on `status()` (only
`/api/license/*` endpoints read it), and `machine_fingerprint()` (hostname +
MAC via `uuid.getnode()`) is unstable under Docker. Fail closed without the
env secret; enforce at feature boundaries or drop the claim.

### 4. Tor-only/onion-only invariant bypassed; TLS verification disabled in 3 fetchers
`core/crawlers/tor_fetch.py` is well-built (Tor-only, onion-only per-hop,
capped bodies) but only 4 modules use it. `metadata_extractor.py:40`,
`link_verifier.py:60`, forum/onion/torbot crawlers fetch arbitrary URLs on
plain sessions (SSRF incl. `169.254.169.254`/`localhost`), and
`enhanced_crawler.py:320`, `core/scrapers/universal_scraper.py:406`,
`core/search/multi_engine_search.py:291` pass `verify=False`. Route all
fetching through `tor_fetch.url_policy_problem()`; remove `verify=False`.

### 5. Plaintext API keys at rest and in backups; `include_secrets` ignored
Keys are stored unencrypted in `ai_configs.api_key` (`app.py:277`), masked on
GET by `_mask_key` (`app.py:234`, leaks first/last 4 chars), and
`core/backup.py:38-52` `create(include_secrets=False)` still zips the whole
DB — manifest notwithstanding. `restore()` (`core/backup.py:57`) overwrites
the live DB with no pre-restore snapshot or schema validation despite its
docstring. Encrypt at rest (env/KMS), redact before backup, snapshot on restore.

---

## P1 — Concrete bugs

### 6. Documented CLI mode always fails at the report step
`main.py:251` awaits `report_generator.generate_report(query=…, results=…,
summary=…, filename=…)`, but `utils/report_generator.py` has no such method
(only sync `generate_investigation_report()` at line 30). Any
`python main.py --cli --query …` run that gets past search dies with
`AttributeError` → exit 1. `result['title']`/`['description']` indexing in the
same block can also `KeyError`. Add a CLI smoke test with mocked engines.

### 7. Installed console script is a coroutine that never runs
`pyproject.toml:90` and `setup.py:142` register `vireon-intel = main:main`,
but `main.py:103` is `async def main()`. Measured: `main.main()` returns a
coroutine object — the installed command no-ops with a "never awaited"
warning. Add a sync `cli()` wrapper (`asyncio.run(main())`).

### 8. `pip install .` is broken; three dependency definitions disagree
Measured diff: 15 packages in `requirements.txt` missing from
`pyproject.toml` (incl. `aiosqlite` imported by `utils/database.py`,
`phonenumbers` by `core/analyzers/phone_normalizer.py`, `playwright`,
`psutil`, `aiohttp-socks`) and 6 vice-versa; `requirements.lock.txt` contains
an unresolved `aiohttp-socks  # unresolved` line. `setup.py` duplicates
pyproject metadata with yet another list, and `pyproject.toml:94` omits
packages `core.research`, `core.data`, `core.tor`, `core.scrapers`, `api`.
Pick one source of truth and generate the lockfile from it.

### 9. `Config()` creates a literal `sqlite:` directory in the cwd
`config.py:103` does `makedirs(dirname(abspath(DATABASE_URL)))`; with the
default `sqlite:///vireon_intel.db` that creates `./sqlite:/` (observed
during test runs). 28 `Config()` instantiations repeat the side effects, and
9 call sites bypass `DATABASE_PATH` with hard-coded `'data/vireon_intel.db'`
(e.g. `app.py:125,603`, `core/crawlers/enhanced_crawler.py:64,377,580`), so an
env override silently splits stats/index/health across two databases. Parse
the sqlite URL once; single settings object; no I/O in constructors.

### 10. One investigation's cleanup closes clients shared with concurrent ones
`app.py:585-596` closes the factory-singleton `ai_client` and every search
engine in `run_investigation()`'s `finally`. Two concurrent investigations
(each on its own thread/`asyncio.run`) race: the first finisher kills the
aiohttp sessions the second is using. Per-job clients or refcounting; never
close shared objects from a job.

### 11. `verify_install.py` fails on a clean checkout
`verify_install.py:44` requires `config.json`, which does not exist in the
repo and which `config.py:14-21` treats as optional. Measured: 14 passed /
1 failed, exit 1 — so the documented post-install gate is red for everyone.
Ship `config.json.example` or drop the requirement.

### 12. SQLite: leaked connections, no WAL/busy-timeout under an 8-thread server
`utils/database.py:209` `get_db()` opens a fresh connection that route
handlers never close (7 call sites in `app.py`); 58 raw `sqlite3.connect`
sites in first-party code; zero `journal_mode=WAL`/`busy_timeout` anywhere —
while gunicorn runs 8 gthreads plus monitor/background writers. Expect
intermittent `database is locked`. WAL + `busy_timeout=5000` + context-manager
connections (or `flask.g`-scoped) fix the class.

### 13. Stored XSS in newer JS; no CSP
Older code escapes via `escapeHtml` (`static/js/app.js:314`…), but newer
renderers interpolate scraped, attacker-controlled fields straight into
`innerHTML`: `app.js:1091` (search `r.title/r.url/r.snippet`), `:1106`,
`:1114`, `:1129`. `app.py:51-58` sets no `Content-Security-Policy` (and a
deprecated `X-XSS-Protection`). Escape everywhere (or `textContent`/`<template>`)
and add a CSP.

### 14. Health/stats endpoints ship fabricated numbers
`app.py:627-665` hard-codes trend arrays and `example.onion` top-domains;
`app.py:731` reports `'uptime': '24h 15m'` forever; `total_tools: 30`
(`app.py:154,615`) vs 8 actual tools in `/api/tools`. Operators and the
dashboard consume fiction. Compute from the DB/process start or remove.

---

## P1 — Repository rot (clone cost, supply chain, licensing)

### 15. 7,965 of 8,154 tracked files are vendored_dump; 395 MB tracked
`darkweb_scrapers/` contains 25 upstream repos cloned at HEAD by
`clone_darkweb_repo.sh` (unpinned), plus root binaries `robin-main.zip`
(17 MB), `RobinMind.zip`, `DeepSeekConnect.7z`, `VireonIntel.exe`, a 60 MB
notebook, a 19 MB jar, parquet datasets and a 6.7 MB `geckodriver` — all
tracked despite `.gitignore` listing `*.zip`/`*.exe`/`*.7z` (ignore rules
don't untrack). Every clone/CI pays ~400 MB. Move references to submodules
(pinned SHAs) or external manifests; purge binaries; add a size test.

### 16. MIT root license vs vendored GPL code; manifest contradicts the tree
Root `LICENSE` is MIT, but the tree vendors GPL-3.0 projects (Robin,
OnionScan, …) while `THIRD_PARTY_MANIFEST.json` claims upstreams are
"architectural references… NOT vendored dependencies" — visibly false.
Combined with commercial licensing (`core/licensing.py`), this is legal
exposure. Audit provenance per file; keep GPL out of the distributable or
comply explicitly; fix the manifest.

### 17. `Core/` vs `core/` collide on case-insensitive filesystems; dead duplicate trees
Legacy `Core/*.py` (5 files, referenced by nothing outside itself — measured
zero imports from `app.py`/`main.py`/`tests/`) sits next to the real `core/`
package (61 files). On Windows/macOS (a supported target:
`install_windows.bat`) the two directories merge and corrupt the checkout.
Same pattern: dead `Scrapers/*.py`, and a parallel C# implementation
(`Services/`, `Models/`, `Views/`) with no tests. Delete/archive the legacy
trees; one canonical tree per platform.

---

## P2 — DX, tests, docs, performance

### 18. `create_app()` monolith with heavyweight side effects
`app.py` is 1,136 lines / 48 closure routes; every factory call instantiates
3 search engines + 8 crawlers + 4 analyzers, runs `init_db_sync`, loads seed
data, and starts scheduler/logger threads. Ten test files call it repeatedly;
`api/enhanced_routes.py` instantiates its own components at import time.
Extract blueprints/extensions, lazy-init engines, and make a testing factory
cheap (tmp DB via env).

### 19. Test blind spots and DB-coupled tests
210 tests pass, but `api/enhanced_routes.py` (15 routes),
`utils/report_generator.py`, `core/workers.py`, `core/activity_logger.py`,
`models.py` have no direct tests; `tests/test_smoke.py` has no DB isolation
(no `tmp_path`/env override) so tests write the real `data/vireon_intel.db`;
`pytest-asyncio` emits a loop-scope deprecation warning. Add route tests for
the enhanced blueprint, isolate the DB per test, gate coverage in CI.

### 20. No CI or lint gate despite the tooling being declared
No `.github/` at repo root, no pre-commit config, though `pyproject.toml`
dev-extras list black/flake8/mypy/pre-commit. Measured Ruff defaults on
first-party code: **1,239 findings** (86 unused imports, 240 broad-except,
18 bare-except), 3 `F821` undefined names in dead code at
`core/search/torch_search.py:246-249`, 692 lines >88 chars. A PR workflow
(pytest + ruff + gitleaks + pip-audit) would have caught items #1, #8, #19.

### 21. Docs and version drift; OpenAPI serves a stale static file
README links five missing docs (`docs/installation.md`, `user-guide.md`,
`api.md`, `development.md`, `security.md` — only `BLUEPRINT_GAP_ANALYSIS.md`
exists), clone URL is `yourusername`, and `pyproject.toml` project URLs point
at a nonexistent `github.com/vireon-intel`. Versions disagree: 1.0.0
(README/pyproject/setup/`app.py:199`), 1.0.2 (`app.py:874`, csproj),
1.0.4 (CHANGELOG head). `/api/openapi.json` returns the static file verbatim
when present (`app.py:918-…`, 31 paths) instead of generating from the live
url_map (63 rules) as its docstring promises.

### 22. Unsafe defaults: `DEBUG=True`, hard-coded flask secret
`config.py:33-34`: `SECRET_KEY` falls back to a published dev string and
`DEBUG` defaults true; the default config class is `DevelopmentConfig`
(`config.py:165`). The `verify_install` boot log showed `flask_debug: true`.
Fail closed in production: require `SECRET_KEY`, default `DEBUG=False`.

### 23. Error-handling and time hygiene
173 `print()` calls in first-party code; `data = request.get_json()` without
`or {}` at `app.py:302` (and several in `enhanced_routes.py`) turns empty
bodies into 500s instead of 400s; 55 deprecated naive `datetime.utcnow()`
sites (ruff DTZ003) mixed with SQLite `CURRENT_TIMESTAMP`. Route through
logging, guard JSON parsing centrally, use `datetime.now(timezone.utc)`.

### 24. Per-document connections in bulk indexing
`core/search/local_index.py:79-105`: `index_many()` calls
`index_document()` per doc, each opening/committing/closing a SQLite
connection — `import_directory()` over a large tree pays a connect + fsync
per file. Batch into one transaction (executemany/UPSERT) and measure.

### 25. "Streaming" research endpoint buffers everything first
`app.py` `/api/research/stream`: `generate()` runs `dr.research(stream=True)`
to completion, then yields the collected events and word-splits the answer.
Clients see nothing until the run finishes, despite the "streamed live"
docstring. Pipe events through a queue/generator as they are produced.

### 26. Three native v3 implementations, one tested
`native/vireon_native.c` (C), `native/rust/v3/src/*.rs` (Rust),
`native/rust/v3/go_v3.go` (Go, in the Rust dir), plus Python
`core/tor/v3_address.py`. Only the Python one has tests
(`tests/test_v3_address.py`). Pick a canonical implementation per target,
delete or clearly quarantine the rest, and add shared test vectors.

---

## Suggested order of attack

1. Revoke the PAT (#1) and add auth/bind fix (#2) before exposing the server anywhere.
2. License secret + fetch-policy unification (#3, #4), key encryption/backup (#5).
3. CLI/entry-point/packaging fixes with smoke tests (#6–#8), `verify_install` (#11), config (#9, #22).
4. Concurrency: shared-client close (#10), SQLite WAL/busy-timeout (#12), XSS/CSP (#13), honest health (#14).
5. Prune vendored dump + fix licensing story (#15–#17); split `create_app` (#18).
6. CI + test isolation + lint gate (#19, #20); docs/version/OpenAPI (#21); hygiene/perf (#23–#26).
