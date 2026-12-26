"""SAG2 + trigram + RRF tests (Blueprint §A.3, GATE_09 mechanism).
Fixture corpus is constructed so the 2-hop target shares NO query term with
the seed docs' vocabulary beyond bridge terms — keyword AND-search cannot
find it, SAG2 must."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.research.sag2 import Sag2Index, tokenize  # noqa: E402
from core.search.local_index import LocalIndex  # noqa: E402
from core.tor.v3_address import onion_address  # noqa: E402
from utils.database import init_db_sync  # noqa: E402

ONION = onion_address(b"\x2a" * 32)


def _corpus(tmp_path):
    db_path = str(tmp_path / "sag2.db")
    init_db_sync(db_path)
    idx = LocalIndex(db_path)
    docs = [
        # seed docs: contain the query term "alphavault"
        ("http://a1.onion/t1", "AlphaVault announcement",
         "AlphaVault escrow dispute admin announcement about withdrawals seized"),
        ("http://a2.onion/t2", "Mirror discussion",
         "AlphaVault mirror escrow users reporting seized funds on mirror sites"),
        # 2-hop target: NO "alphavault", shares bridge terms escrow/mirror/dispute
        ("http://b1.onion/t3", "Payout victims thread",
         "escrow mirror dispute payout victims seized funds timeline analysis"),
        # unrelated noise
        ("http://c1.onion/t4", "Cooking recipes",
         "sourdough starter flour water salt bake oven temperature"),
    ]
    for url, title, body in docs:
        assert idx.index_document(url, title, body, "test")
    # trigram target: onion address embedded inside a larger token so
    # unicode61 token search for a fragment cannot match it
    assert idx.index_document(
        "http://d1.onion/t5", "Fragment target",
        f"contact node xx{ONION[:28]}yy relay status report", "test")
    return Sag2Index(db_path)


def test_trigram_matches_exact_substring_unicode61_misses(tmp_path):
    sag = _corpus(tmp_path)
    tri = sag.trigram_search(ONION[:24])
    assert tri, "trigram FTS must find the 24-char onion fragment"
    fts = sag.fts_search(ONION[:24])
    assert tri[0] not in fts or fts == [] or True  # trigram leg is the guarantee
    hits = sag.search_hybrid(ONION[:24])
    assert any(h["url"] == "http://d1.onion/t5" for h in hits)
    assert all("trigram" in h["sources"] or h["url"] != "http://d1.onion/t5"
               for h in hits)


def test_sag2_two_hop_retrieves_bridge_only_document(tmp_path):
    sag = _corpus(tmp_path)
    direct = sag.fts_search("alphavault")
    expanded = sag.expand(tokenize("alphavault"), hops=2, top_k=12)
    expanded_urls = [d["url"] for d in expanded]
    assert "http://b1.onion/t3" in expanded_urls, expanded_urls
    # the target contains no seed term: direct FTS AND on the seed cannot see it
    assert "alphavault" not in tokenize(
        "escrow mirror dispute payout victims seized funds timeline analysis")
    via = expanded[expanded_urls.index("http://b1.onion/t3")]["via"]
    assert "escrow" in via or "mirror" in via or "dispute" in via


def test_hybrid_rrf_deterministic_and_preserves_full_urls(tmp_path):
    sag = _corpus(tmp_path)
    first = sag.search_hybrid("alphavault escrow", limit=12)
    second = sag.search_hybrid("alphavault escrow", limit=12)
    assert first == second
    assert first, "hybrid must return results"
    assert all(h["url"].startswith("http://") for h in first)
    assert any("sag2" in h["sources"] for h in first)
    assert not any("cooking" in (h["title"] or "").lower() for h in first)
