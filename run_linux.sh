#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d ".venv" ]; then
    echo "[ERROR] Run ./install_linux.sh first." >&2; exit 1
fi
source .venv/bin/activate
HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-5000}"
echo "Starting Vireon-INTEL on http://${HOST}:${PORT}  (Ctrl+C to stop)"
exec python main.py --host "$HOST" --port "$PORT"
