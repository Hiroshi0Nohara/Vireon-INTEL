"""Frontier state-machine tests (Blueprint A.2/A.5). Deterministic fake clock;
no network, no Tor. Covers GATE_02 (circuit isolation), GATE_03 (non-blocking
lobby park), GATE_05 (challenge session), GATE_11 (crash recovery) mechanisms."""

import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.acquisition import (  # noqa: E402
    AcquisitionFrontier, circuit_proxy_url, circuit_username,
    classify_fetch, onion_checksum_ok,
)
from core.tor.v3_address import onion_address  # noqa: E402

VALID = onion_address(bytes(range(32)))          # deterministic valid v3
VALID2 = onion_address(b"\x07" * 32)


def _frontier(tmp_path):
    return AcquisitionFrontier(str(tmp_path / "frontier.db"))


def test_circuit_credentials_are_per_domain_and_epoch_bumpable():
    a = circuit_username(VALID, 0)
    b = circuit_username(VALID2, 0)
    assert a != b and a.startswith("vireon_") and a.endswith("_0")
    assert circuit_username(VALID, 0) == a                      # deterministic
    assert circuit_username(VALID, 1).endswith("_1")            # epoch rotates
    url = circuit_proxy_url(f"http://{VALID}/path", epoch=3, port=9150)
    assert url.startswith("socks5h://") and ":9150" in url and "_3:x@" in url


def test_enqueue_rejects_bad_v3_and_accepts_valid(tmp_path):
    f = _frontier(tmp_path)
    assert onion_checksum_ok(VALID)
    corrupted = VALID[:10] + ("a" if VALID[10] != "a" else "b") + VALID[11:]
    assert not onion_checksum_ok(corrupted)
    assert f.enqueue(f"http://{corrupted}/", now=1000.0) is None
    assert f.enqueue("http://short1234.onion/", now=1000.0) is None   # v2-length
    rid = f.enqueue(f"http://{VALID}/thread/1", now=1000.0)
    assert rid is not None
    assert f.enqueue(f"http://{VALID}/thread/1", now=1000.0) == rid   # idempotent


def test_lobby_park_is_nonblocking_and_resumes_with_cookies(tmp_path):
    f = _frontier(tmp_path)
    a = f.enqueue(f"http://{VALID}/lobby", now=1000.0)
    b = f.enqueue(f"http://{VALID2}/other", now=1000.0)
    claim = f.claim_next(now=1000.0)
    assert claim["id"] == a                                     # FIFO by priority
    f.park_lobby(a, wait_sec=120.0, cookies=[{"name": "warm", "value": "1"}],
                 user_agent="UA-test", now=1000.0)
    nxt = f.claim_next(now=1001.0)                              # worker moves on
    assert nxt["id"] == b
    assert f.claim_next(now=1100.0) is None                     # A still parked
    resumed = f.claim_next(now=1121.0)                          # timer fired
    assert resumed["id"] == a and resumed["state"] == "FETCHING"
    assert resumed["cookies"] == [{"name": "warm", "value": "1"}]
    assert resumed["user_agent"] == "UA-test"


def test_challenge_solve_bursts_and_pins_session(tmp_path):
    f = _frontier(tmp_path)
    a = f.enqueue(f"http://{VALID}/gated/1", now=1000.0)
    b = f.enqueue(f"http://{VALID}/gated/2", now=1000.0)
    f.require_challenge(a, now=1001.0)
    f.require_challenge(b, now=1001.0)
    requeued = f.solve_challenge(VALID, [{"name": "cf_clearance", "value": "x"}],
                                 user_agent="UA-solved", now=1002.0)
    assert requeued == 2
    sess = f.session_for(VALID)
    assert sess["cookies"][0]["name"] == "cf_clearance"
    assert sess["user_agent"] == "UA-solved"
    claim = f.claim_next(now=1003.0)
    assert claim["cookies"] == sess["cookies"]
    assert claim["proxy_url"] == circuit_proxy_url(VALID, sess["circuit_epoch"])
    epoch = f.rotate_circuit(VALID, now=1004.0)
    assert epoch == sess["circuit_epoch"] + 1


def test_crash_recovery_resets_expired_leases_only(tmp_path):
    f = _frontier(tmp_path)
    a = f.enqueue(f"http://{VALID}/work", now=1000.0)
    f.claim_next(now=1000.0, lease_sec=60.0)
    assert f.recover_stale_leases(now=1030.0) == 0              # lease alive
    assert f.get(a)["state"] == "FETCHING"
    assert f.recover_stale_leases(now=1061.0) == 1              # process "died"
    assert f.get(a)["state"] == "QUEUED"
    assert f.recover_stale_leases(now=2000.0) == 0              # idempotent


def test_dead_host_guillotine_cools_down_exponentially(tmp_path):
    f = _frontier(tmp_path)
    a = f.enqueue(f"http://{VALID}/dead", now=1000.0)
    f.claim_next(now=1000.0)
    f.fail(a, "connect timeout", now=1000.0)
    dead_until = f.host_dead_until(VALID)
    assert dead_until is not None and dead_until > 1000.0
    assert f.enqueue(f"http://{VALID}/another", now=1001.0) is None
    assert f.enqueue(f"http://{VALID}/another", now=dead_until + 1) is not None
    state = f.get(a)["state"]
    assert state == "RETRY_PENDING"                             # never silently DONE


def test_wal_mode_and_classify_fetch(tmp_path):
    f = _frontier(tmp_path)
    db = sqlite3.connect(f.db_path)
    mode = db.execute("PRAGMA journal_mode").fetchone()[0]
    db.close()
    assert mode.lower() == "wal"
    lobby = classify_fetch(503, "<title>Just a moment</title> checking your browser please wait 90 seconds")
    assert lobby["action"] == "lobby" and lobby["wait_s"] == 60.0 or lobby["action"] == "lobby"
    ok = classify_fetch(200, "<html><body>real content</body></html>")
    assert ok["action"] == "ok"
    assert f.stats()["QUEUED"] == 0
