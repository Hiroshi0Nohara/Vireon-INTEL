# Vireon-INTEL — Deployment Guide

Cross-platform deployment for the web application. **The app is self-initializing:
`create_app()` creates the SQLite schema on startup and auto-provisions the onion
seed directory**, so it boots under `flask run`, `gunicorn`, `waitress`, or uwsgi
with no separate setup step.

## Requirements
Python **3.11+**, Git, Tor (recommended for live crawling; offline search/IOC/
monitoring work without it), ~1 GB disk. Optional: .NET 8 SDK + MinGW gcc for the
desktop client / native DLL build.

## Linux

```bash
chmod +x install_linux.sh run_linux.sh native/build_native.sh
./install_linux.sh     # system packages + venv + deps + native build + starts Tor
./run_linux.sh         # dev server -> http://localhost:5000
python verify_install.py
```

### Production (gunicorn)
```bash
source .venv/bin/activate
gunicorn --config deploy/gunicorn.conf.py app:create_app
```

### systemd
```bash
sudo useradd -r -s /usr/sbin/nologin vireon   # once
sudo cp deploy/vireon-intel.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now vireon-intel
```
Edit the unit for `WorkingDirectory`/`ExecStart` and your API keys.

## Windows

```bat
install_windows.bat    REM venv + deps (into venv) + native DLL + dirs
run_windows.bat        REM http://localhost:5000
python verify_install.py
```

## Configuration (env / `.env` / `config.json`)

| Variable / key | Default | Purpose |
|---|---|---|
| `HOST` / `PORT` | `0.0.0.0` / `5000` | bind |
| `DATABASE_PATH` | `data/vireon_intel.db` | SQLite |
| `TOR_PROXY_HOST` / `TOR_PROXY_PORT` | `127.0.0.1` / `9050` | Tor SOCKS |
| `TOR_CONTROL_PORT` | `9051` | Tor control (identity rotation) |
| `OPENROUTER_API_KEY` etc. | *(empty)* | AI keys (never shipped) |
| `MONITOR_INTERVAL_SECONDS` | `300` | monitoring cycle |
| `CRAWL4AI_SERVER_URL` | *(unset)* | optional crawl4ai node |
| `VIREON_LICENSE_SECRET` | dev fallback | vendor license signing secret |

`config.json` provides structured defaults; environment variables override them.

## Optional crawl4ai rendering node

```bash
docker run -p 11235:11235 unclecode/crawl4ai
export CRAWL4AI_SERVER_URL=http://127.0.0.1:11235
```
Or in-process: `pip install -r requirements_crawl4ai.txt`.

## Optional desktop client (Windows)

```bat
build_win.bat
```
Produces `VireonIntel.Models.dll`, `VireonIntel.Services.dll`,
`VireonIntel.Desktop.exe` and the native `vireon_native.dll`.

## First-run checklist
1. Boot, open dashboard.
2. Settings → AI Configuration: enter your own key, press **Test connection**.
3. Search Index → **Load Bundled Seed List** (auto-loaded if empty).
4. Settings → License: activate a vendor-issued key.
5. Monitoring: add keywords, run a scan.
6. Ensure Tor is running for live `.onion` access.

## Verify
```bash
python verify_install.py   # all required checks
python -m pytest tests/    # 16 passing
curl http://localhost:5000/api/status
```
