#!/usr/bin/env bash
# Vireon-INTEL browser install helper (Linux/macOS).
# Installs Playwright Chromium (Python) and Puppeteer (Node) so the rendered-
# crawl agent has a real browser. Requires: python3 venv already set up,
# node/npm for Puppeteer.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "=== [1/2] Playwright (Python) Chromium ==="
source .venv/bin/activate
python -m playwright install chromium 2>/dev/null && echo "Playwright Chromium OK" || echo "WARN: playwright chromium download failed (offline?) - static fallback remains active"

echo
echo "=== [2/2] Puppeteer (Node) ==="
if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
  mkdir -p browser_node
  cd browser_node
  if [ ! -d node_modules/puppeteer ]; then
    npm init -y >/dev/null 2>&1
    npm install puppeteer >/dev/null 2>&1 && echo "Puppeteer installed" || echo "WARN: puppeteer install failed - static fallback remains active"
  else
    echo "Puppeteer already installed"
  fi
  cd ..
else
  echo "WARN: node/npm not found - skipping Puppeteer (Playwright Chromium still used if installed)"
fi

echo
echo "Browser setup complete. The rendered-crawl agent tries Playwright -> Puppeteer -> Selenium -> static."
