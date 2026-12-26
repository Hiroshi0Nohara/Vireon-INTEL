#!/usr/bin/env python3
"""Vireon-INTEL Gold Master verification harness (Blueprint §C, Dec-2026 rev).

Runs the 12 deterministic gates against the REAL mechanisms shipped in this
repository, using a local multi-route mock "darknet ecosystem" HTTP server
(lobby page, CAPTCHA gate, forum with form search + pagination + hidden
2-hop link) on an ephemeral localhost port. No Tor, no external network,
no LLM — every gate is reproducible offline on any host.

Exit code 0 iff all 12 gates PASS. Evidence over prose: nothing here is
declared done by inspection, only by these assertions executing.
"""

import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# Isolate all runtime state (DB, reports, logs) in a temp workspace BEFORE
# importing repo modules (Config reads env at class-definition time).
WORK = Path(tempfile.mkdtemp(prefix="vireon-gold-"))
os.chdir(WORK)
os.environ.setdefault("DATABASE_PATH", str(WORK / "data" / "vireon_intel.db"))
REPO_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT))

RESULTS = []


def gate(name):
    def deco(fn):
        def run():
            try:
                detail = fn() or ""
                RESULTS.append((name, True, detail))
                print(f"[PASS] {name}" + (f" -- {detail}" if detail else ""))
            except Exception as exc:  # gate failure must be loud, not swallowed
                RESULTS.append((name, False, f"{type(exc).__name__}: {exc}"))
                print(f"[FAIL] {name} -- {type(exc).__name__}: {exc}")
        return run
    return deco


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)


# --------------------------------------------------------------------------
# Mock darknet ecosystem
# --------------------------------------------------------------------------
class MockInternet:
    def __init__(self, valid_onion: str):
        self.valid_onion = valid_onion
        self.lobby_hits = 0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # quiet
                pass

            def _send(self, code, body):
                data = body.encode()
                self.send_response(code)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                parsed = urlparse(self.path)
                path, qs = parsed.path, parse_qs(parsed.query)
                cookie = self.headers.get("Cookie", "")
                if path == "/lobby":
                    outer.lobby_hits += 1
                    if "warm=1" in cookie:
                        return self._send(200, "<html><title>Lobby</title>"
                                          "<body>unlocked content after lobby</body></html>")
                    return self._send(503, "<html><title>Checking your browser</title>"
                                      "<body>please wait 2 seconds, redirecting...</body></html>")
                if path == "/other":
                    return self._send(200, "<html><title>Other</title><body>other site</body></html>")
                if path == "/":
                    return self._send(200, """<html><title>Forum Home</title><body>
                        <form action="/search" method="GET"><input name="q"></form>
                        <a href="/board1">General Board</a></body></html>""")
                if path == "/search":
                    page = int(qs.get("page", ["1"])[0])
                    if page >= 3:
                        return self._send(200, f"""<html><title>Results</title><body>
                            <p>post by vendor: see http://{outer.valid_onion}/hidden-thread</p>
                            </body></html>""")
                    nxt = page + 1
                    return self._send(200, f"""<html><title>Results</title><body>
                        results page {page}
                        <a href="/search?q=alpha&page={nxt}">page {nxt}</a></body></html>""")
                if path.startswith("/gated"):
                    if "solved=1" in cookie:
                        return self._send(200, "<html><title>Gated</title>"
                                          "<body>gated content unlocked</body></html>")
                    return self._send(200, """<html><title>Captcha</title><body>
                        prove you are human <script src="/hcaptcha.js"></script>
                        </body></html>""")
                return self._send(404, "nope")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *a):
        self.server.shutdown()


def fetch(url, cookies=None):
    """Stdlib fetcher for the mock ecosystem (test double for the Tor fetch
    path; the frontier/classifier logic under test is transport-agnostic)."""
    headers = {"User-Agent": "GoldMasterGate/1.0"}
    if cookies:
        headers["Cookie"] = "; ".join(f"{c['name']}={c['value']}" for c in cookies)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            body, status = r.read().decode("utf-8", "ignore"), r.status
    except urllib.error.HTTPError as e:
        body, status = e.read().decode("utf-8", "ignore"), e.code
    m = re.search(r"<title>(.*?)</title>", body, re.I | re.S)
    return status, body, (m.group(1) if m else "")


STATE = {}


def _compile_first_party() -> None:
    """Blueprint law 5: py_compile every gold-critical first-party module
    before the gates run (vendored darkweb_scrapers/ is out of scope)."""
    import py_compile
    files = ["app.py", "main.py", "config.py", "models.py",
             "utils/database.py", "utils/report_generator.py",
             "core/acquisition.py", "core/snapshots.py",
             "core/research/sag2.py", "core/research/rlm_guard.py",
             "core/research/aliasing.py", "core/research/form_traversal.py",
             "core/research/duplicates.py", "core/tor/v3_address.py",
             "core/crawlers/challenges.py", "core/search/local_index.py",
             "verify_gold_master.py"]
    for rel in files:
        py_compile.compile(str(REPO_ROOT / rel), doraise=True)
    print(f"[PASS] COMPILE_FIRST_PARTY -- {len(files)} modules")


def main():
    _compile_first_party()
    from core.tor.v3_address import onion_address
    valid = onion_address(b"\x2a" * 32)
    valid2 = onion_address(b"\x07" * 32)
    STATE.update(valid=valid, valid2=valid2)

    with MockInternet(valid) as mock:
        STATE["mock"] = mock
        for fn in _GATES:
            fn()
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\nGold Master gates: {passed}/{len(_GATES)} PASS")
    return 0 if passed == len(_GATES) else 1


# --------------------------------------------------------------------------
# Gates
# --------------------------------------------------------------------------
@gate("GATE_01_V3_CHECKSUM")
def g01():
    from core.tor.v3_address import address_checksum_ok
    valid = STATE["valid"]
    check(address_checksum_ok(valid), "valid v3 rejected")
    bad = valid[:20] + ("a" if valid[20] != "a" else "b") + valid[21:]
    check(not address_checksum_ok(bad), "1-bit corrupted v3 accepted")
    check(not address_checksum_ok("3g2upl4pq6kufc4m.onion"), "v2-length accepted")
    return "valid accepted; corrupted + v2 rejected"


@gate("GATE_02_CIRCUIT_ISOLATION")
def g02():
    from core.acquisition import circuit_proxy_url, circuit_username
    a, b = STATE["valid"], STATE["valid2"]
    check(circuit_username(a, 0) != circuit_username(b, 0), "hosts share credential")
    check(circuit_username(a, 0) == circuit_username(a, 0), "non-deterministic")
    check(circuit_username(a, 1).endswith("_1"), "epoch bump broken")
    url = circuit_proxy_url(f"http://{a}/x", epoch=2)
    check(url.startswith("socks5h://") and "_2:x@" in url, f"bad proxy url {url}")
    return "per-domain socks5h credentials; epoch rotation clean"


@gate("GATE_03_WAITING_LOBBY_NONBLOCKING")
def g03():
    from core.acquisition import AcquisitionFrontier, classify_fetch
    mock = STATE["mock"]
    f = AcquisitionFrontier(str(WORK / "g03.db"))
    t0 = time.time()
    lobby = f.enqueue(f"{mock.base}/lobby", now=t0)
    other = f.enqueue(f"{mock.base}/other", now=t0)
    claim = f.claim_next(now=t0)
    check(claim["id"] == lobby, "FIFO claim order broken")
    status, body, title = fetch(f"{mock.base}/lobby")
    cls = classify_fetch(status, body, title)
    check(cls["action"] == "lobby", f"503 lobby not classified: {cls}")
    f.park_lobby(lobby, cls["wait_s"], cookies=[{"name": "warm", "value": "1"}], now=t0)
    nxt = f.claim_next(now=t0)  # worker must NOT block on the lobby
    check(nxt and nxt["id"] == other, "worker blocked on lobby instead of moving on")
    check(f.claim_next(now=t0 + 1) is None, "lobby resumed before its timer")
    resumed = f.claim_next(now=t0 + cls["wait_s"] + 0.1)
    check(resumed["id"] == lobby, "lobby row did not resume after wait")
    status, body, _t = fetch(f"{mock.base}/lobby", cookies=resumed["cookies"])
    check(status == 200 and "unlocked" in body, "warm-cookie resume fetch failed")
    f.complete(lobby, now=t0 + 3)
    f.complete(other, now=t0 + 3)
    return "parked 2s lobby, fetched other site meanwhile, resumed with warm cookie"


@gate("GATE_04_DEEP_TRAVERSAL_AND_2HOP")
def g04():
    from core.research.form_traversal import FormTraversal
    from core.acquisition import onion_checksum_ok
    mock, valid2 = STATE["mock"], STATE["valid"]  # mock ecosystem links `valid`
    ft = FormTraversal()
    _s, home, _t = fetch(f"{mock.base}/")
    form = ft.find_search_form(home, mock.base, "q")
    check(form is not None, "search form not detected on homepage")
    submission = ft.build_submission(form, "alpha")
    check("q=alpha" in submission["url"], f"bad submission {submission}")
    visited, page_html, url = [], "", submission["url"]
    for _ in range(5):
        _s, page_html, _t = fetch(url)
        visited.append(url)
        siblings = [u for u in ft.pagination_siblings(page_html, mock.base)
                    if u not in visited]
        if not siblings:
            break
        url = siblings[0]
    check(len(visited) >= 3, f"pagination traversal stopped at {visited}")
    check(valid2 in page_html, "hidden 2-hop onion link not mined on page 3")
    check(onion_checksum_ok(f"http://{valid2}/hidden-thread"), "2-hop link fails checksum")
    return f"form submit -> {len(visited)} pages -> mined valid 2-hop onion"


@gate("GATE_05_CAPTCHA_COOKIE_BURST")
def g05():
    from core.acquisition import AcquisitionFrontier, classify_fetch
    mock = STATE["mock"]
    f = AcquisitionFrontier(str(WORK / "g05.db"))
    t0 = time.time()
    row = f.enqueue(f"{mock.base}/gated", now=t0)
    claim = f.claim_next(now=t0)
    status, body, title = fetch(f"{mock.base}/gated")
    cls = classify_fetch(status, body, title)
    check(cls["action"] == "challenge", f"captcha not classified: {cls}")
    f.require_challenge(row, now=t0)
    requeued = f.solve_challenge("127.0.0.1", [{"name": "solved", "value": "1"}],
                                 user_agent="GateUA/1.0", now=t0 + 1)
    check(requeued == 1, "solved session did not requeue burst")
    claim = f.claim_next(now=t0 + 2)
    check(claim["cookies"] and claim["cookies"][0]["value"] == "1", "session not pinned")
    status, body, _t = fetch(f"{mock.base}/gated", cookies=claim["cookies"])
    check(status == 200 and "unlocked" in body, "post-solve fetch failed")
    burst = 0
    for sub in ("/gated/sub1", "/gated/sub2"):
        sid = f.enqueue(f"{mock.base}{sub}", now=t0 + 3)
        c2 = f.claim_next(now=t0 + 3)
        s2, b2, _t2 = fetch(f"{mock.base}{sub}", cookies=c2["cookies"])
        if s2 == 200 and "unlocked" in b2:
            burst += 1
            f.complete(sid, now=t0 + 4)
    check(burst == 2, f"burst harvested {burst}/2 gated sub-pages")
    return "CHALLENGE_REQUIRED -> solved session pinned -> 2/2 burst pages"


@gate("GATE_06_MIRROR_AND_INFRA_COLLAPSE")
def g06():
    from core.research.duplicates import DedupEngine
    body = "AlphaVault official mirror announcement escrow notice " * 12
    docs = [{"url": f"http://m{i}.onion/thread", "content": body,
             "favicon_mmh3": "abc123"} for i in range(3)]
    groups = DedupEngine.group_independent_sources(docs)
    check(len(groups) == 1, f"3 mirrors grouped as {len(groups)} independent sources")
    check(groups[0]["member_count"] == 3, "member_count != 3")
    independent = sum(g["independent_count"] for g in groups)
    collapsed = len(docs) - independent
    check(independent == 1 and collapsed == 2, "independent/mirror accounting wrong")
    return "3 mirrors -> independent_source_count=1, mirrors_collapsed=2"


@gate("GATE_07_SNAPSHOT_TIME_MACHINE_DIFF")
def g07():
    from core.snapshots import SnapshotStore
    store = SnapshotStore(str(WORK / "g07.db"))
    v1 = "admin announcement\nescrow is safe\nguaranteed payouts daily"
    r1 = store.store("http://x.onion/thread/1", v1, now=1000.0)
    check(r1["is_new"], "first snapshot not stored")
    r_same = store.store("http://x.onion/thread/1", v1, now=1001.0)
    check(not r_same["is_new"], "identical re-fetch created duplicate version")
    v2 = "admin announcement\nescrow is safe\nEXIT SCAMMED - funds seized"
    r2 = store.store("http://x.onion/thread/1", v2, now=1002.0)
    check(r2["is_new"], "mutated page version not stored")
    check(store.get(r1["version_id"])["body"] == v1, "old snapshot was overwritten")
    diff = r2["diff"]
    check(any("EXIT SCAMMED" in l for l in diff["added"]), "added claim not in diff")
    check(any("guaranteed payouts" in l for l in diff["removed"]), "removed claim not in diff")
    return "v1 preserved verbatim; v2 diff detects added/removed claims"


@gate("GATE_08_ZERO_LLM_ENTITY_AND_STYLOMETRY")
def g08():
    from core.research.aliasing import correlate_aliases, extract_entities
    valid = STATE["valid"]
    text = ("pay bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq or "
            + "4" + "7" * 94 + " eth 0x" + "aB" * 20 +
            f" pgp 1234 5678 9ABC DEF0 1234 5678 9ABC DEF0 1234 5678 host {valid}")
    ents = extract_entities(text)
    raw = text.encode()
    for e in ents:
        check(raw[e["byte_start"]:e["byte_end"]].decode() == e["value"],
              f"offset mismatch for {e}")
    kinds = {e["kind"] for e in ents}
    check({"btc", "xmr", "eth", "pgp_fingerprint", "onion_v3"} <= kinds, f"kinds={kinds}")
    base = ("escrow release after confirmation vendor note: "
            "funds held three confirmations dispute opened here")
    a = [{"text": base, "ts": 1766291100}, {"text": base + " again", "ts": 1766377500}]
    b = [{"text": base.replace("three", "3"), "ts": 1766463900}]
    rel = correlate_aliases(a, b)
    check(rel["label"] == "LIKELY" and rel["shared_4grams"] > 0, f"alias corr: {rel}")
    return f"entities w/ exact byte offsets; stylometry={rel['stylometry']} circadian={rel['circadian']}"


@gate("GATE_09_HYBRID_FTS_VEC_SAG2")
def g09():
    from core.research.sag2 import Sag2Index
    from core.search.local_index import LocalIndex
    from utils.database import init_db_sync
    db_path = str(WORK / "g09.db")
    init_db_sync(db_path)
    idx = LocalIndex(db_path)
    for i in range(100):
        idx.index_document(f"http://f{i}.onion/p", f"Filler {i}",
                           f"unrelated filler passage {i} cooking weather sports",
                           "filler")
    idx.index_document("http://a1.onion/t1", "AlphaVault announcement",
                       "AlphaVault escrow dispute admin announcement withdrawals seized")
    idx.index_document("http://a2.onion/t2", "Mirror discussion",
                       "AlphaVault mirror escrow users reporting seized funds on mirror sites")
    idx.index_document("http://b1.onion/t3", "Payout victims",
                       "escrow mirror dispute payout victims seized funds timeline")
    idx.index_document("http://d1.onion/t5", "Fragment",
                       f"contact node xx{STATE['valid'][:28]}yy relay status")
    sag = Sag2Index(db_path)
    tri = sag.trigram_search(STATE["valid"][:24])
    check(tri, "trigram FTS missed exact onion fragment")
    expanded = [d["url"] for d in sag.expand(["alphavault"], hops=2, top_k=12)]
    check("http://b1.onion/t3" in expanded, f"2-hop target missing: {expanded}")
    hybrid = sag.search_hybrid("alphavault escrow", limit=12)
    check(any("sag2" in h["sources"] for h in hybrid), "hybrid lacks sag2 leg")
    check(all(h["url"].startswith("http://") for h in hybrid), "url truncated")
    return "100 passages; trigram substring hit; 2-hop bridge doc retrieved; RRF fused"


@gate("GATE_10_RLM_FREE_API_TOKEN_CAP")
def g10():
    from core.research.context import estimate_tokens
    from core.research.rlm_guard import ProviderBudget, SpanValidator, fit_slices
    budget = ProviderBudget(context_window=8192, output_reserve=1024, system_reserve=512)
    corpus = [{"text": "lorem ipsum onion mirror escrow " * 8000, "id": i} for i in range(20)]
    check(estimate_tokens("".join(c["text"] for c in corpus)) > 100_000, "corpus too small")
    fitted = fit_slices(corpus, budget, system_prompt="sys")
    joined = "sys" + "".join(c["text"] for c in fitted["kept"])
    check(estimate_tokens(joined) <= budget.prompt_budget,
          f"prompt {estimate_tokens(joined)} > budget {budget.prompt_budget}")
    text = "AlphaVault seized escrow funds according to the admin post."
    v = SpanValidator.from_records({104: {
        "url": "http://x.onion/d/thread/4821?page=3#p912", "text": text,
        "byte_start": 11, "byte_end": 34, "retrieved_at": "2026-12-24T00:45:12Z",
        "independent_source_count": 2}})
    out = v.validate("Seized [E:104]. Rumor [E:999999].")
    check("[E:999999]" not in out["answer"], "hallucinated citation survived")
    check(out["citations"][0]["full_url"].endswith("#p912"), "url truncated")
    check(out["citations"][0]["verbatim_quote"] == text[11:34], "quote slice wrong")
    return f"8192-token cap held ({fitted['prompt_tokens']}<= {budget.prompt_budget}); fake [E:999999] stripped"


@gate("GATE_11_CRASH_RECOVERY")
def g11():
    from core.acquisition import AcquisitionFrontier
    f = AcquisitionFrontier(str(WORK / "g11.db"))
    t0 = time.time()
    row = f.enqueue(f"{STATE['mock'].base}/other", now=t0)
    f.claim_next(now=t0, lease_sec=60.0)
    check(f.recover_stale_leases(now=t0 + 30) == 0, "live lease reset early")
    check(f.recover_stale_leases(now=t0 + 61) == 1, "expired lease not recovered")
    check(f.get(row)["state"] == "QUEUED", "recovered row not QUEUED")
    again = f.claim_next(now=t0 + 62)
    check(again["id"] == row, "recovered row not reclaimable")
    f.complete(row, now=t0 + 63)
    check(f.recover_stale_leases(now=t0 + 1000) == 0, "recovery not idempotent")
    import sqlite3
    with sqlite3.connect(f.db_path) as db:
        n = db.execute("SELECT COUNT(*) FROM frontier").fetchone()[0]
    check(n == 1, f"duplicate rows after recovery: {n}")
    return "expired FETCHING lease -> QUEUED -> completed once, zero duplicates"


@gate("GATE_12_OFFLINE_UI_AND_EXPORT")
def g12():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    c = app.test_client()
    home = c.get("/")
    check(home.status_code == 200, f"UI status {home.status_code}")
    body = home.get_data(as_text=True)
    check("fonts.googleapis.com" not in body and "cdn." not in body.lower(),
          "CDN dependency found in UI")
    check(c.get("/api/status").get_json()["status"] == "online", "status endpoint down")
    ing = c.post("/api/local/ingest", json={"documents": [{
        "url": "http://goldgate.onion/doc", "title": "Gold Gate",
        "body": "offline goldgate document about alphavault escrow",
        "category": "gate"}]})
    check(ing.get_json().get("indexed") == 1, f"ingest failed: {ing.get_json()}")
    found = c.get("/api/local/search?q=goldgate").get_json()
    check(found["count"] >= 1, "offline local search found nothing")
    # exports: HTML report + portable investigation package
    from utils.database import get_db
    from utils.report_generator import ReportGenerator
    db = get_db()
    cur = db.execute("INSERT INTO investigations (query, status, created_at)"
                     " VALUES ('gold gate query', 'completed', CURRENT_TIMESTAMP)")
    inv_id = cur.lastrowid
    db.execute("INSERT INTO crawl_results (investigation_id, url, title, created_at)"
               " VALUES (?, 'http://goldgate.onion/doc', 'Gold', CURRENT_TIMESTAMP)", (inv_id,))
    db.commit(); db.close()
    report = ReportGenerator().generate_investigation_report(inv_id)
    check(Path(report).exists(), "HTML report export missing")
    from core.backup import InvestigationPackage
    pkg = InvestigationPackage(output_dir=str(WORK / "exports")).build(
        {"id": inv_id, "query": "gold gate query"}, [], [], "answer")
    check(Path(pkg, "manifest.json").exists(), "investigation package incomplete")
    return "zero-CDN UI 200 offline; local search hit; HTML + package exports written"


_GATES = [g01, g02, g03, g04, g05, g06, g07, g08, g09, g10, g11, g12]

if __name__ == "__main__":
    sys.exit(main())
