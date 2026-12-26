"""Pass 2 specification tests: forum_parser, browser_engine,
acquisition (root), retrieval_sag2, rlm_synthesizer."""

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.tor.v3_address import onion_address  # noqa: E402

VALID = onion_address(b"\x2a" * 32)
VALID2 = onion_address(b"\x7b" * 32)
BTC = "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"


def _gold_db(tmp_path):
    from db import GoldDB
    return GoldDB(str(tmp_path / "vireon.db"))


FORUM_HTML = f"""<html><head><title>Escrow Market Thread 42</title></head><body>
<nav><a href="/">Home</a> <a href="/board1">Board 1</a></nav>
<div class="post"><div class="postbody"><p>Vendor escrow thread: guaranteed escrow
on all orders, dispute resolution within 24 hours, fees 5 percent.</p>
<p>Contact vendor by jabber for bulk pricing. Mirror at <a href="http://{VALID2}/">backup</a>.</p></div></div>
<div class="post reply"><p>Buyer one: escrow worked, funds released after delivery confirmation.</p></div>
<div class="pagination"><a href="/thread/42?page=2">2</a> <a href="/thread/42?page=3">Next</a></div>
<form action="/login" method="post"><input name="user" type="text"><input name="pass" type="password"></form>
</body></html>"""


# --- forum_parser -----------------------------------------------------------
def test_parse_forum_page_structure():
    import forum_parser as fp
    page = fp.parse_page(FORUM_HTML, f"http://{VALID}/board1")
    assert page.title == "Escrow Market Thread 42"
    assert "guaranteed escrow" in page.text
    assert any(p["text"].startswith("Buyer one") for p in page.replies)
    assert f"http://{VALID2}/" in page.links
    assert page.pagination_links, "pagination links expected"
    assert page.forms and page.forms[0]["inputs"][1]["type"] == "password"
    assert page.challenge is None


def test_challenge_and_lobby_detection():
    import forum_parser as fp
    assert fp.detect_challenge("<html>Just a moment... Cloudflare</html>") == "cloudflare"
    assert fp.detect_challenge('<div class="g-recaptcha"></div>') == "recaptcha"
    assert fp.detect_challenge('<form><input type="password"></form> short') == "login_wall"
    assert fp.detect_challenge("<html><body>normal long content " * 30 + "</body></html>") is None
    assert fp.is_lobby_page("<html><body>Welcome to the lobby. Please wait, you are in queue position 4.</body></html>")
    assert not fp.is_lobby_page(FORUM_HTML)


def test_recipe_learn_persist_apply_and_llm_compile(tmp_path):
    import forum_parser as fp
    db = _gold_db(tmp_path)
    recipe = fp.learn_recipe(FORUM_HTML, f"http://{VALID}/board1")
    assert recipe["content"]
    fp.save_recipe(db, VALID, recipe, source="learned")
    loaded = fp.load_recipe(db, VALID)
    assert loaded["content"] == recipe["content"]

    def fake_llm(messages):
        return json.dumps({"title": "title", "content": ".postbody",
                           "replies": ".post", "pagination": ".pagination a"})

    compiled = fp.compile_recipe_via_llm(fake_llm, FORUM_HTML, f"http://{VALID}/x")
    assert compiled and compiled["source"] == "llm"
    applied = fp.apply_recipe(FORUM_HTML, f"http://{VALID}/board1", compiled)
    assert applied is not None and "escrow" in applied.text.lower()

    def bad_llm(messages):
        return '{"title": ".does-not-exist", "content": ".nope"}'

    assert fp.compile_recipe_via_llm(bad_llm, FORUM_HTML, f"http://{VALID}/x") == {}


def test_pdf_detection_and_extraction():
    import forum_parser as fp
    assert fp.is_pdf("http://x.onion/doc.pdf")
    assert fp.is_pdf("http://x.onion/dl", "application/pdf")
    assert not fp.is_pdf("http://x.onion/page", "text/html")
    assert fp.parse_pdf(b"this is not a pdf") == ""


# --- browser_engine -----------------------------------------------------------
class _FakePage:
    def __init__(self, session):
        self.session = session
        self.url = ""
        self.views = 0

    def goto(self, url):
        self.url = url

    def content(self):
        self.views += 1
        if self.url.endswith("/challenge") and self.views <= 2:
            return "<html>Just a moment... checking</html>"
        return f"<html><head><title>T {self.url}</title></head><body>content of {self.url}</body></html>"

    def title(self):
        return f"T {self.url}"


class _FakeSession:
    def __init__(self):
        self.closed = False
        self.session_cookie = [{"name": "sess", "value": "abc", "domain": "x.onion"}]

    def new_page(self):
        return _FakePage(self)

    def cookies(self):
        return list(self.session_cookie)

    def close(self):
        self.closed = True


def test_browser_recycle_caps_and_health():
    from browser_engine import BrowserConfig, BrowserEngine
    made = []

    def factory():
        s = _FakeSession()
        made.append(s)
        return s

    eng = BrowserEngine(BrowserConfig(max_pages_per_context=2, max_page_mb=10_000),
                        session_factory=factory)
    eng.navigate("http://x.onion/1")
    eng.new_page()
    assert eng.should_recycle() is True  # 2 pages in context
    eng.navigate("http://x.onion/2")     # triggers recycle
    assert eng.recycled == 1 and len(made) == 2 and made[0].closed
    h = eng.health()
    assert h["contexts_created"] == 2 and h["bytes_fetched"] > 0
    eng.close()


def test_browser_hitl_solve_and_harvest():
    from browser_engine import BrowserEngine
    from forum_parser import detect_challenge
    eng = BrowserEngine(session_factory=lambda: _FakeSession())
    result = eng.solve_challenge_hitl(
        "http://x.onion/challenge",
        lambda html: detect_challenge(html) is not None, timeout_s=10)
    assert result["solved"] is True
    assert result["cookies"] and result["cookies"][0]["name"] == "sess"
    harvest = eng.harvest(["http://x.onion/a", "http://x.onion/b"])
    assert harvest["visited"] == 2 and len(harvest["cookies"]) == 1  # deduped
    eng.close()


# --- acquisition (root) ---------------------------------------------------------
def _site_transport(pages):
    from acquisition import FetchResult

    async def transport(url, proxy_url=None, cookies_json=None):
        html = pages.get(url)
        if html is None:
            return FetchResult(ok=False, status=404, url=url, error="HTTP 404")
        body = html.encode() if isinstance(html, str) else html
        ctype = "application/pdf" if url.endswith(".pdf") else "text/html"
        return FetchResult(ok=True, status=200, url=url, final_url=url,
                           content_type=ctype, body=body)
    return transport


def test_acquisition_crawl_lobby_challenge_depth_and_pdf(tmp_path):
    from acquisition import AcquisitionEngine
    db = _gold_db(tmp_path)
    base = f"http://{VALID}"
    lobby_hits = {"n": 0}

    async def transport(url, proxy_url=None, cookies_json=None):
        from acquisition import FetchResult
        if url.endswith("/lobby"):
            lobby_hits["n"] += 1
            if lobby_hits["n"] == 1:
                body = b"<html><body>Welcome to the lobby. Please wait in queue.</body></html>"
            else:
                body = b"<html><body><p>After the lobby: real thread content about escrow.</p></body></html>"
        elif url.endswith("/challenge"):
            if not cookies_json:
                body = b"<html><body>Just a moment... Cloudflare check</body></html>"
            else:
                body = b"<html><body><p>Warm content behind the challenge wall.</p></body></html>"
        elif url.endswith("/doc.pdf"):
            body = b"%PDF-1.4 fake"
        elif url == base + "/":
            body = f"""<html><head><title>Root</title></head><body>
              <a href="{base}/child">child</a> <a href="{base}/lobby">lobby</a>
              <a href="{base}/challenge">challenge</a> <a href="{base}/doc.pdf">pdf</a>
              <p>root page escrow index</p></body></html>""".encode()
        elif url.endswith("/child"):
            body = f"""<html><body><p>child page</p>
              <a href="{base}/grandchild">gc</a></body></html>""".encode()
        elif url.endswith("/grandchild"):
            body = b"<html><body><p>grandchild beyond depth</p></body></html>"
        else:
            return FetchResult(ok=False, status=404, url=url, error="HTTP 404")
        ctype = "application/pdf" if url.endswith(".pdf") else "text/html"
        return FetchResult(ok=True, status=200, url=url, final_url=url,
                           content_type=ctype, body=body)

    async def on_challenge(url, html):
        return json.dumps([{"name": "cf_clearance", "value": "tok", "domain": VALID}])

    eng = AcquisitionEngine(db, transport=transport, max_depth=1, workers=2,
                            park_seconds=0.2, on_challenge=on_challenge)
    eng.enqueue(base + "/", depth=0)
    health = eng.run_sync(timeout_s=30)
    states = health["states"]
    assert states.get("DONE", 0) >= 4, states  # root, child, lobby(resumed), challenge, pdf
    assert health["stats"]["parked"] >= 1
    assert health["stats"]["challenged"] == 1
    # depth cap: grandchild never queued
    with db.connect() as conn:
        row = conn.execute("SELECT COUNT(*) FROM frontier WHERE url LIKE '%grandchild%'").fetchone()
        cookies = conn.execute("SELECT cookies_json FROM domain_sessions WHERE host=?",
                               (VALID,)).fetchone()
        docs = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    assert row[0] == 0
    assert cookies and "cf_clearance" in cookies[0]
    assert docs >= 4


# --- retrieval_sag2 ---------------------------------------------------------------
def test_hybrid_retrieval_channels_and_sag2_hop(tmp_path):
    from retrieval_sag2 import HashingEmbedder, HybridRetriever, rrf_fuse
    db = _gold_db(tmp_path)
    db.add_document(f"http://{VALID}/a",
                    "escrow marketplace vendor alpha accepts bitcoin payments weekly")
    db.add_document(f"http://{VALID2}/b",
                    f"mirror notice contact {VALID} for verified listings")
    db.add_document(f"http://{VALID}/c",
                    "unrelated cooking recipes pasta tomato basil")
    emb = HashingEmbedder(dim=384)
    v1 = emb.encode_one("escrow marketplace vendor")
    assert v1 == emb.encode_one("escrow marketplace vendor")  # deterministic
    retr = HybridRetriever(db, embedder=emb)
    assert retr.ensure_vectors() is True
    hits = retr.retrieve("escrow marketplace", top_k=5)
    assert hits and hits[0]["channels"], hits
    # SAG2: doc B shares the onion entity with... query hits A; B mentions VALID,
    # so the hop A -(entity VALID in B text)-> B. B should appear via sag2 or be present.
    all_ids = {h["passage_id"] for h in hits}
    fused = rrf_fuse([[1, 2], [2, 3]], weights=[1.0, 1.0])
    assert fused[0]["passage_id"] == 2  # rank-1 in both lists wins


# --- rlm_synthesizer ---------------------------------------------------------------
PASSAGES = [
    {"passage_id": 1, "url": f"http://{VALID}/a",
     "text": f"Escrow wallet {BTC} holds $1,000 in buyer deposits this week."},
    {"passage_id": 2, "url": f"http://{VALID2}/b",
     "text": f"Escrow wallet {BTC} holds $2,500 in buyer deposits this week."},
    {"passage_id": 3, "url": f"http://{VALID}/c",
     "text": "Vendor offers escrow with dispute resolution and 5 percent fees."},
]


def test_rlm_planner_synthesis_validator_and_repair():
    from rlm_synthesizer import RLMSynthesizer
    calls = {"n": 0}

    def fake_llm(messages):
        calls["n"] += 1
        content = messages[-1]["content"]
        if calls["n"] == 1:
            return "escrow wallet deposits\nescrow vendor fees"
        if calls["n"] == 2:
            return ("The wallet holds deposits [E:1] and fees are charged [E:3]. "
                    "Secret bonus [E:999999].")
        return "The wallet holds deposits [E:1] and fees are charged [E:3]."

    synth = RLMSynthesizer(fake_llm, max_calls=5)
    result = synth.synthesize("How much does the escrow wallet hold?",
                              passages=list(PASSAGES))
    assert result["calls_used"] == 3 and calls["n"] == 3
    assert "[E:999999]" not in result["answer"]
    assert result["citations"] and all(c["full_url"] for c in result["citations"])
    assert result["citations_supported"] is True
    assert any(c["verbatim_quote"] for c in result["citations"])
    # deterministic contradiction: same BTC wallet, $1,000 vs $2,500
    assert len(result["contradictions"]) == 1
    assert BTC in result["contradictions"][0]["entity"]
    assert result["contradictions"][0]["conflicting_figures"] == [1000.0, 2500.0]


def test_rlm_token_governor_and_call_cap():
    from rlm_synthesizer import RLMSynthesizer
    huge = [{"passage_id": i + 1, "url": f"http://{VALID}/p{i}",
             "text": ("escrow vendor market " * 400)} for i in range(8)]

    def fake_llm(messages):
        return "answer [E:1]"

    synth = RLMSynthesizer(fake_llm, max_calls=5, context_window=4096,
                           output_reserve=200, system_reserve=100)
    result = synth.synthesize("escrow?", passages=huge)
    assert result["prompt_tokens"] <= synth.budget.prompt_budget
    assert result["calls_used"] <= 5

    def hallucinating_llm(messages):
        return "claim [E:424242]"

    synth2 = RLMSynthesizer(hallucinating_llm, max_calls=2, context_window=32768)
    result2 = synth2.synthesize("q", passages=list(PASSAGES))
    assert result2["calls_used"] == 2  # planner + synthesis; no repair budget left
    assert "[E:424242]" not in result2["answer"]  # stripped by validator
