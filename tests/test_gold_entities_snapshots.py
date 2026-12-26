"""Entities-with-offsets, stylometry, snapshot time-machine tests
(Blueprint §A.3, GATE_07/GATE_08 mechanisms)."""

import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.research.aliasing import correlate_aliases, extract_entities  # noqa: E402
from core.snapshots import SnapshotStore  # noqa: E402
from core.tor.v3_address import onion_address  # noqa: E402

ONION = onion_address(b"\x11" * 32)
BTC = "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"
XMR = "4" + "7" * 94                       # 95-char Monero-shaped
ETH = "0x" + "aB" * 20
PGP_FP = "1234 5678 9ABC DEF0 1234 5678 9ABC DEF0 1234 5678"


def test_extract_entities_exact_byte_offsets_and_kinds():
    text = (f"pay {BTC} or {XMR} eth {ETH} pgp {PGP_FP} "
            f"mail vendor@example.onion host {ONION} sha {'f'*64}")
    ents = extract_entities(text)
    kinds = {e["kind"] for e in ents}
    assert {"btc", "xmr", "eth", "pgp_fingerprint", "onion_v3", "sha256"} <= kinds
    raw = text.encode()
    for e in ents:
        assert raw[e["byte_start"]:e["byte_end"]].decode() == e["value"], e
    bad = ONION[:5] + ("a" if ONION[5] != "a" else "b") + ONION[6:]
    assert all(e["value"] != bad for e in extract_entities(f"host {bad}"))


def test_stylometry_and_circadian_correlation_labels():
    base = crowd = ("escrow release after confirmation vendor note: "
                    "funds held three confirmations dispute opened here")
    posts_a = [{"text": base, "ts": datetime(2026, 12, 20, 3, 15, tzinfo=timezone.utc).timestamp()},
               {"text": base + " again", "ts": datetime(2026, 12, 21, 3, 40, tzinfo=timezone.utc).timestamp()}]
    posts_b = [{"text": base.replace("three", "3"), "ts": datetime(2026, 12, 22, 3, 5, tzinfo=timezone.utc).timestamp()}]
    same = correlate_aliases(posts_a, posts_b)
    assert same["stylometry"] > 0.8 and same["circadian"] > 0.9
    assert same["label"] == "LIKELY" and same["shared_4grams"] > 0
    other = [{"text": "completely different cooking recipe text about "
                      "sourdough baking temperatures and flour ratios",
              "ts": datetime(2026, 12, 22, 15, 5, tzinfo=timezone.utc).timestamp()}]
    diff = correlate_aliases(posts_a, other)
    assert diff["label"] == "UNRELATED" and diff["circadian"] < 0.2


def test_snapshot_versions_preserve_old_and_diff_mutations(tmp_path):
    store = SnapshotStore(str(tmp_path / "snap.db"))
    v1_body = "admin announcement\nescrow is safe\nguaranteed payouts daily"
    r1 = store.store("http://x.onion/thread/1", v1_body, now=1000.0)
    assert r1["is_new"] and r1["diff"] is None
    again = store.store("http://x.onion/thread/1", v1_body, now=1001.0)
    assert not again["is_new"] and again["version_id"] == r1["version_id"]
    v2_body = "admin announcement\nescrow is safe\nEXIT SCAMMED - site seized"
    r2 = store.store("http://x.onion/thread/1", v2_body, now=1002.0)
    assert r2["is_new"] and r2["version_id"] != r1["version_id"]
    old = store.get(r1["version_id"])
    assert old["body"] == v1_body                       # preserved unmodified
    diff = r2["diff"]
    assert any("EXIT SCAMMED" in line for line in diff["added"])
    assert any("guaranteed payouts" in line for line in diff["removed"])
    assert len(store.versions("http://x.onion/thread/1")) == 2
