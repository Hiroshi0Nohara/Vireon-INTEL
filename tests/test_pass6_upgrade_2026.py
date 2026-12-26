"""Pass 6 (Dec-2026 upgrade) tests: RapidOCR v3 engine, Arti exe
candidacy, Model2Vec retrieval-model preference, parallel RLM gather
with sub-call budget, and pinned-currency guards.

Every version asserted here was verified against PyPI on 2026-12-26
(see docs/blueprint/vireon_gold_master_2027.md, 2026-12-26 revision).
"""

import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_ocr_rapidocr_v3_engine():
    pytest.importorskip("rapidocr")
    pytest.importorskip("PIL")
    import io
    from PIL import Image, ImageDraw, ImageFont
    import forum_parser
    img = Image.new("RGB", (640, 160), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=64)
    except Exception:
        font = ImageFont.load_default()
    draw.text((20, 40), "VIREON MARKET", fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    res = forum_parser.parse_image_ocr(buf.getvalue())
    assert res["engine"] == "rapidocr"
    assert "VIREON" in res["text"].upper()
    assert res["confidence"] > 0.5


def test_tor_candidates_include_arti_after_ctor(tmp_path, monkeypatch):
    import tor_manager
    names = [c.name for c in tor_manager.TOR_EXE_CANDIDATES]
    assert names[0] == "tor.exe"
    assert "arti.exe" in names
    assert names.index("arti.exe") > names.index("tor.exe")
    arti = tmp_path / "arti.exe"
    arti.write_bytes(b"MZ")
    monkeypatch.setattr(tor_manager, "TOR_EXE_CANDIDATES", [arti])
    assert tor_manager.resolve_tor_exe() == str(arti)


def test_retrieval_model_preference_order():
    from retrieval_sag2 import (RETRIEVAL_MODEL_PREFERENCE, HashingEmbedder,
                                default_embedder)
    assert RETRIEVAL_MODEL_PREFERENCE[0].endswith("potion-retrieval-32M")
    assert RETRIEVAL_MODEL_PREFERENCE[1].endswith("blink-8M")
    # Explicit nonexistent path → hashing fallback, no exception.
    assert isinstance(default_embedder("/nonexistent/model-dir"), HashingEmbedder)


def test_rlm_gather_runs_in_parallel():
    from rlm_synthesizer import RLMSynthesizer
    barrier = threading.Barrier(2, timeout=10)

    class BarrierRetriever:
        def retrieve(self, query, top_k=12):
            # Deadlocks (then breaks) if queries run sequentially.
            barrier.wait()
            return [{"passage_id": 1 if query == "q1" else 2,
                     "text": f"text {query}", "score": 1.0}]

    synth = RLMSynthesizer(lambda messages: "", retriever=BarrierRetriever())
    out = synth.gather_local(["q1", "q2"])
    assert {p["passage_id"] for p in out} == {1, 2}


def test_rlm_subcall_budget_caps_fanout():
    from rlm_synthesizer import RLMSynthesizer
    calls = []

    class CountingRetriever:
        def retrieve(self, query, top_k=12):
            calls.append(query)
            return [{"passage_id": 1, "text": "x", "score": 1.0}]

    synth = RLMSynthesizer(lambda messages: "", retriever=CountingRetriever(),
                           max_subcalls=3)
    synth.gather_local([f"q{i}" for i in range(20)])
    assert len(calls) == 3


def test_requirements_carry_verified_current_pins():
    reqs = open(os.path.join(REPO, "requirements.txt")).read()
    pins = {}
    for line in reqs.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "==" in line:
            n, v = line.split("==", 1)
            pins[n.strip().lower()] = v.strip()
    # Verified against PyPI 2026-12-26 (see blueprint revision).
    assert pins.get("rapidocr") == "3.10.1"
    assert "rapidocr-onnxruntime" not in pins  # stale since Jan 2025; replaced
    assert pins.get("protobuf") == "7.37.1"
    assert pins.get("scrapling") == "0.5.4"
    assert pins.get("patchright") == "1.64.4"  # ≥1.66.1 never existed on PyPI
    assert pins.get("model2vec") == "0.13.0"
    assert pins.get("mcp") == "2.4.1"
    assert pins.get("sqlite-vec") == "0.1.9"  # DiskANN still alpha-only
    # Constraint-blocked bumps must NOT be forced (resolver-verified):
    assert pins.get("tokenizers", "").startswith("0.")  # model2vec needs <1.0
    assert pins.get("pyee", "").startswith("13.")       # patchright needs <15
