"""Tests for contradiction detection (Blueprint §45)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.research.contradiction import find_contradictions  # noqa: E402


def test_polarity_conflict_detected():
    passages = [
        {"url": "http://a.onion", "content": "The mixer accepts Monero. Monero is supported."},
        {"url": "http://b.onion", "content": "The mixer does not accept Monero. It is not supported."},
    ]
    groups = find_contradictions(passages)
    assert any(g["conflicting"] for g in groups)


def test_numeric_conflict_detected():
    passages = [
        {"url": "http://a.onion", "content": "The fee is 1 percent."},
        {"url": "http://b.onion", "content": "The fee is 3 percent."},
    ]
    groups = find_contradictions(passages)
    assert any(g["conflicting"] for g in groups)


def test_consistent_sources_no_conflict():
    passages = [
        {"url": "http://a.onion", "content": "The mixer accepts Monero. Fee is 1 percent."},
        {"url": "http://c.onion", "content": "The mixer accepts Monero and is fast."},
    ]
    groups = find_contradictions(passages)
    assert not any(g["conflicting"] for g in groups)


def test_empty_returns_none():
    assert find_contradictions([]) == []
