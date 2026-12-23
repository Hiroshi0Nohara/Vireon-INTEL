#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "==============================================="
echo "   Vireon-INTEL - Linux Installation"
echo "==============================================="
PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "[ERROR] $PYTHON not found. Install Python 3.11+ first." >&2
    exit 1
fi
echo "[OK] Python: $("$PYTHON" --version)"

echo "Installing system packages (Tor, build tools)..."
if command -v apt-get >/dev/null 2>&1; then
    sudo apt-get update -y || true
    sudo apt-get install -y python3-venv python3-pip build-essential libssl-dev \
        libffi-dev tor curl gcc || true
fi

echo "Creating virtual environment..."
if [ ! -d ".venv" ]; then
    "$PYTHON" -m venv .venv
fi
source .venv/bin/activate
python -m pip install --upgrade pip

echo "Installing Python dependencies..."
pip install -r requirements.txt || { echo "core subset"; pip install -r requirements_windows.txt; }

echo "Building native library..."
bash native/build_native.sh || echo "[WARN] native build failed (fallback active)"

mkdir -p data logs reports screenshots temp

if command -v tor >/dev/null 2>&1 && ! pgrep -x tor >/dev/null 2>&1; then
    tor >/dev/null 2>&1 & sleep 2; echo "Tor started (SOCKS 9050)."
fi

echo
echo "Installation complete. Run: ./run_linux.sh   then  python verify_install.py"
