"""Tests for temporal index + historical versioning (Blueprint §41/42)."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _temporal():
    from core.research.temporal import TemporalIndex
    return TemporalIndex(os.path.join(tempfile.mkdtemp(), "t.db"))


def test_first_observe_is_new():
    t = _temporal()
    r = t.observe("http://x.onion", "hashA", "T")
    assert r["change_type"] == "new"
    assert r["is_new_version"] is True


def test_unchanged_observed():
    t = _temporal()
    t.observe("http://x.onion", "hashA", "T")
    r = t.observe("http://x.onion", "hashA", "T")
    assert r["change_type"] == "unchanged"
    assert r["is_new_version"] is False


def test_change_detected_and_history_preserved():
    t = _temporal()
    t.observe("http://x.onion", "hashA", "T1")
    r = t.observe("http://x.onion", "hashB", "T2")
    assert r["change_type"] == "changed"
    hist = t.history("http://x.onion")
    # old observation preserved
    assert any(h["content_hash"] == "hashA" for h in hist)
    assert any(h["content_hash"] == "hashB" for h in hist)


def test_service_history_summary():
    t = _temporal()
    t.observe("http://x.onion", "a", "T")
    t.observe("http://x.onion", "b", "T2")
    sh = t.service_history()
    assert len(sh) == 1
    assert sh[0]["versions"] == 2
    assert sh[0]["changes"] == 1
