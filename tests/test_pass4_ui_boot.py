"""Pass 4 item 4: real headless boot + browser-console verification.

Boots `main.py --headless --no-tor --port 18765` as a subprocess against a
scratch GoldDB, seeds evidence, then loads the served workstation UI in
Node/jsdom and drives it like a user: offline research query over real
SSE -> clickable citations -> Source & Snapshot drawer -> Entity Graph
canvas view -> Diagnostics view. Asserts ZERO console errors.

Environment boundary (documented, not hidden): this sandbox has no
Chromium binary and the Playwright browser CDN is outside the allowed
network hosts, so a headed-browser run is impossible here. jsdom executes
the page's real inline script against the real HTTP server; only the two
APIs jsdom does not implement are polyfilled (CanvasRenderingContext2D
no-op proxy; a working EventSource/fetch over Node http). On a Windows
host with a browser, the same flow runs under pywebview/Edge unchanged.
Requires `node` (+ npm for a one-time jsdom install into a temp dir);
skipped only when node itself is absent.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

import pytest

from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 18765

NODE_SCRIPT = r"""
const http = require('http');
const { JSDOM, VirtualConsole } = require('jsdom');

const BASE = 'http://127.0.0.1:18765';
const errors = [];
const vc = new VirtualConsole();
vc.on('error', (...a) => errors.push('console.error: ' + a.join(' ')));
vc.on('jsdomError', (e) => errors.push('jsdomError: ' + (e.detail && e.detail.message || e.message || String(e))));

function httpRequest(method, url, body) {
  return new Promise((resolve, reject) => {
    const u = new URL(url, BASE);
    const req = http.request({hostname: u.hostname, port: u.port, path: u.pathname + u.search,
      method, headers: body ? {'Content-Type':'application/json'} : {}}, (res) => {
      let data = '';
      res.on('data', (c) => data += c);
      res.on('end', () => resolve({status: res.statusCode, text: data}));
    });
    req.on('error', reject);
    if (body) req.write(body);
    req.end();
  });
}

class RealEventSource {
  constructor(url) {
    this._listeners = {};
    const full = new URL(url, BASE);
    this._req = http.get({hostname: full.hostname, port: full.port, path: full.pathname + full.search}, (res) => {
      let buf = '', evName = 'message', dataLines = [];
      const flush = () => {
        if (dataLines.length) {
          const ev = {type: evName, data: dataLines.join('\n')};
          (this._listeners[evName] || []).forEach(f => f(ev));
          if (this.onmessage) this.onmessage(ev);
        }
        evName = 'message'; dataLines = [];
      };
      res.on('data', (chunk) => {
        buf += chunk.toString();
        let idx;
        while ((idx = buf.indexOf('\n')) >= 0) {
          const line = buf.slice(0, idx).replace(/\r$/, '');
          buf = buf.slice(idx + 1);
          if (line === '') flush();
          else if (line.startsWith('event:')) evName = line.slice(6).trim();
          else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
        }
      });
    });
    this._req.on('error', (e) => { if (this.onerror) this.onerror(e); });
  }
  addEventListener(name, fn) { (this._listeners[name] = this._listeners[name] || []).push(fn); }
  close() { if (this._req) this._req.destroy(); }
}

const sleep = (ms) => new Promise(r => setTimeout(r, ms));
async function waitFor(fn, label, timeoutMs = 30000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    try { if (fn()) return; } catch (e) { /* keep waiting */ }
    await sleep(200);
  }
  throw new Error('timeout waiting for: ' + label);
}

(async () => {
  const page = await httpRequest('GET', BASE + '/');
  if (page.status !== 200) throw new Error('root page status ' + page.status);
  const dom = new JSDOM(page.text, {
    url: BASE + '/',
    resources: 'usable',
    runScripts: 'dangerously',
    pretendToBeVisual: true,
    virtualConsole: vc,
    beforeParse(window) {
      window.addEventListener('error', (e) => errors.push('window.error: ' + (e.message || String(e))));
      // Canvas 2D is unavailable in jsdom: no-op proxy (draw calls verified
      // to execute without throwing; pixels are a headed-browser concern).
      window.HTMLCanvasElement.prototype.getContext = function () {
        return new Proxy({}, {
          get: (t, prop) => (typeof prop === 'symbol' ? undefined : () => undefined),
          set: () => true
        });
      };
      window.EventSource = RealEventSource;
      window.fetch = async (path, opts) => {
        const url = path.startsWith('http') ? path : BASE + path;
        const r = await httpRequest((opts && opts.method) || 'GET', url, opts && opts.body);
        return {ok: r.status >= 200 && r.status < 300, status: r.status,
                json: async () => JSON.parse(r.text), text: async () => r.text};
      };
    }
  });
  const { document } = dom.window;
  await new Promise(res => {
    if (document.readyState === 'complete') res();
    else dom.window.addEventListener('load', res);
  });
  await sleep(1200); // let boot-time polls (challenges) settle
  if (errors.length) throw new Error('console errors at boot: ' + errors.join(' | '));

  // Offline research query through the real UI + real SSE stream.
  document.querySelector('#query-input').value = 'escrow vendor';
  document.querySelector('#scope-select').value = 'Local-Only';
  document.querySelector('#depth-select').value = 'Quick';
  document.querySelector('#run-btn').click();
  await waitFor(() => document.querySelector('#answer-area .cite'),
                'cited answer to render');
  const cite = document.querySelector('#answer-area .cite');
  cite.click(); // open Source & Snapshot drawer
  await waitFor(() => document.querySelector('#drawer').classList.contains('open'),
                'drawer to open');
  const drawerUrl = document.querySelector('#drawer-url').textContent;
  if (!drawerUrl.includes('.onion')) throw new Error('drawer URL not a full onion URL: ' + drawerUrl);
  const quote = document.querySelector('#drawer-quote').textContent;
  if (!quote.trim()) throw new Error('drawer quote empty');

  // Entity Graph view (canvas interactions must not throw).
  document.querySelector('[data-view="graph"]').click();
  await waitFor(() => /nodes/.test(document.querySelector('#graph-info').textContent),
                'graph to load');
  const cv = document.querySelector('#graph-canvas');
  cv.dispatchEvent(new dom.window.MouseEvent('mousedown', {clientX: 300, clientY: 200, bubbles: true}));
  cv.dispatchEvent(new dom.window.MouseEvent('mousemove', {clientX: 340, clientY: 230, bubbles: true}));
  cv.dispatchEvent(new dom.window.MouseEvent('mouseup', {clientX: 340, clientY: 230, bubbles: true}));
  await sleep(300);

  // Diagnostics view.
  document.querySelector('[data-view="diagnostics"]').click();
  await waitFor(() => document.querySelector('#diag-content').textContent.includes('governor'),
                'diagnostics to load');

  if (errors.length) throw new Error('console errors during flow: ' + errors.join(' | '));
  console.log('UI_FLOW_OK drawer_url=' + drawerUrl);
  console.log('CONSOLE_ERRORS=0');
  dom.window.close();
  process.exit(0);
})().catch((e) => {
  console.error('UI_FLOW_FAILED: ' + (e && e.stack || e));
  console.error('CONSOLE_ERRORS=' + errors.length + ' ' + errors.join(' | '));
  process.exit(1);
});
"""


def _port_open(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


@pytest.fixture(scope="module")
def live_server(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node not available in this environment (UI boot check needs Node/jsdom)")
    if _port_open(PORT):
        pytest.fail(f"port {PORT} already in use; cannot run headless boot check")
    work = Path(tmp_path_factory.mktemp("ui-boot"))
    db_path = str(work / "boot.db")
    env = dict(os.environ)
    env["VIREON_GOLD_DB"] = db_path
    env["DATABASE_PATH"] = str(work / "data" / "vireon_intel.db")
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        [sys.executable, os.path.join(REPO, "main.py"), "--headless", "--no-tor",
         "--port", str(PORT)],
        cwd=str(work), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.time() + 60
        while time.time() < deadline and not _port_open(PORT):
            if proc.poll() is not None:
                pytest.fail(f"headless server exited early rc={proc.returncode}")
            time.sleep(0.25)
        if not _port_open(PORT):
            pytest.fail("headless server never listened on 18765")
        from core.tor.v3_address import onion_address
        from db import GoldDB
        host = onion_address(b"\x2a" * 32)
        GoldDB(db_path).add_document(
            f"http://{host}/boot-thread",
            "boot ui escrow vendor thread offline evidence for drawer check")
        yield f"http://127.0.0.1:{PORT}"
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)


def test_headless_boot_ui_zero_console_errors(live_server):
    node = shutil.which("node")
    npm = shutil.which("npm")
    assert node and npm, "node/npm required for the jsdom UI check"
    ui_dir = Path(tempfile.mkdtemp(prefix="vireon-ui-check-"))
    if not (ui_dir / "node_modules" / "jsdom").exists():
        init = subprocess.run([npm, "init", "-y"], cwd=str(ui_dir),
                              capture_output=True, text=True, timeout=120)
        assert init.returncode == 0, init.stderr[-1000:]
        install = subprocess.run([npm, "install", "jsdom"], cwd=str(ui_dir),
                                 capture_output=True, text=True, timeout=600)
        assert install.returncode == 0, install.stderr[-1500:]
    script = ui_dir / "check.js"
    script.write_text(NODE_SCRIPT, encoding="utf-8")
    r = subprocess.run([node, str(script)], cwd=str(ui_dir),
                       capture_output=True, text=True, timeout=300)
    out = r.stdout + r.stderr
    assert "CONSOLE_ERRORS=0" in out, out[-3000:]
    assert "UI_FLOW_OK" in out, out[-3000:]
    assert r.returncode == 0, out[-3000:]
