"""Tests for duplicate/near-duplicate detection + independent-source counting
(Blueprint §31/32/60/134, rule #9)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.research.duplicates import (  # noqa: E402
    simhash, hamming_distance, deduplicate_sources, sha256_hex,
)


def test_simhash_similar_is_close():
    a = "bitcoin mixer accepts monero no logs" * 4
    b = "bitcoin mixer accepts monero no logs and is fast" * 4  # near copy
    c = "the weather in london is rainy today" * 6
    assert hamming_distance(simhash(a), simhash(b)) < hamming_distance(simhash(a), simhash(c))


def test_exact_copy_is_zero_distance():
    a = "some document text" * 5
    assert hamming_distance(simhash(a), simhash(a)) == 0


def test_mirrors_collapse_to_one_independent():
    a = "bitcoin mixer no logs monero tumbling service" * 4
    docs = [
        {"url": "http://site1.onion", "content": a},
        {"url": "http://mirror.onion", "content": a},
        {"url": "http://other.onion", "content": "unrelated text about cooking recipes" * 5},
    ]
    ind = deduplicate_sources(docs)
    assert len(ind) == 2  # mirror collapsed; not 3 independent
    by_url = {g["url"]: g for g in ind}
    assert by_url["http://site1.onion"]["member_count"] == 2
    assert by_url["http://site1.onion"]["independent_count"] == 1


def test_sha256_hex_deterministic():
    assert sha256_hex("x") == sha256_hex("x")
    assert sha256_hex("x") != sha256_hex("y")
