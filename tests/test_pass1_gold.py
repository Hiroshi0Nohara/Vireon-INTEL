"""Pass 1 specification tests: config_manager, db, tor_manager, entities_dedup.
Root-level gold modules exactly as named in Pass 1."""

import asyncio
import os
import stat
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.tor.v3_address import onion_address  # noqa: E402

VALID = onion_address(b"\x2a" * 32)


# --- config_manager --------------------------------------------------------
def test_config_atomic_save_load_and_provider_ordering(tmp_path):
    from config_manager import ConfigManager, Provider
    cfg_path = tmp_path / "data" / "config.json"
    cm = ConfigManager(str(cfg_path))
    cm.add_provider(Provider(name="backup", role="synthesizer", priority=20,
                             model="m-backup", context_window=8192))
    cm.add_provider(Provider(name="primary", role="synthesizer", priority=1,
                             model="m-primary", api_key="k"))
    cm.add_provider(Provider(name="planner1", role="planner", priority=5,
                             enabled=False))
    assert cm.provider_for_role("synthesizer").name == "primary"
    reloaded = ConfigManager(str(cfg_path))
    assert [p.name for p in reloaded.ordered_providers("synthesizer")] == ["primary", "backup"]
    assert reloaded.get_provider("planner1").enabled is False
    assert reloaded.remove_provider("backup") is True
    assert ConfigManager(str(cfg_path)).get_provider("backup") is None
    # no temp debris left behind by atomic writes
    assert not list((tmp_path / "data").glob("*.tmp"))


def test_seed_manager_merges_without_clobbering(tmp_path):
    from config_manager import SeedManager
    sm = SeedManager(str(tmp_path / "seeds.json"))
    assert sm.load_seeds() == []
    out = sm.add_seeds([{"url": f"http://{VALID}/", "tier": "search", "priority": 1}])
    assert out["added"] == 1 and out["total"] == 1
    out2 = sm.add_seeds([{"url": f"http://{VALID}/", "tier": "search", "priority": 1},
                         {"url": "http://otherseed1234567890abcdefghijklmnopqrstuv.onion/",
                          "tier": "user"}])
    assert out2["added"] == 1 and out2["total"] == 2  # dupe skipped, original kept
    assert len(sm.load_seeds()) == 2
    assert sm.load_seeds(tier="search")[0]["url"].endswith(".onion/")


def test_repo_seeds_file_exists_checksum_valid():
    from config_manager import SEEDS_PATH, SeedManager
    from entities_dedup import is_valid_v3_onion
    seeds = SeedManager(str(SEEDS_PATH)).load_seeds()
    assert len(seeds) >= 300  # generated from the bundled seed list
    assert all(is_valid_v3_onion(s["url"]) for s in seeds[:50])


# --- db --------------------------------------------------------------------
def test_db_wal_schema_vec_and_recovery(tmp_path):
    from db import GoldDB
    db_path = str(tmp_path / "vireon.db")
    g = GoldDB(db_path)
    with g.connect() as db:
        mode = db.execute("PRAGMA journal_mode").fetchone()[0]
        tables = {r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
    assert mode.lower() == "wal"
    for t in ("investigations", "frontier", "domain_sessions", "domain_recipes",
              "services", "source_clusters", "documents", "document_diffs",
              "passages", "passages_fts", "passages_trigram", "entities",
              "entity_links", "sag2_hyperedges", "claims", "contradictions",
              "watchlists", "alerts", "audit_log"):
        assert t in tables, t
    # immutable versioning + passages with byte offsets
    r1 = g.add_document("http://x.onion/t", "para one about escrow\n\npara two seized funds")
    assert r1["is_new"] and r1["version"] == 1
    r2 = g.add_document("http://x.onion/t", "para one about escrow\n\npara two seized funds")
    assert not r2["is_new"]
    r3 = g.add_document("http://x.onion/t", "para one CHANGED\n\npara two seized funds")
    assert r3["is_new"] and r3["version"] == 2 and r3["diff"] is not None
    doc = g.get_document(r1["doc_id"])
    assert doc["markdown"].startswith("para one about escrow")
    # trigram substring search through passages_trigram
    with g.connect() as db:
        hits = db.execute(
            "SELECT COUNT(*) FROM passages_trigram WHERE passages_trigram MATCH ?",
            ('"seized funds"',)).fetchone()[0]
    assert hits >= 1
    # vector round-trip: vec0 if extension live, else packed fallback — either way searchable
    backend = g.store_vector(1, [1.0, -1.0, 1.0, -1.0] * 4)
    assert backend in ("vec0", "fallback")
    found = g.vector_search([1.0, -1.0, 1.0, -1.0] * 4, limit=5)
    assert found and found[0]["passage_id"] == 1 and found[0]["distance"] == 0
    # crash recovery
    with g.connect() as db:
        db.execute("INSERT INTO frontier (url, host, state, lease_expires_at,"
                   " created_at, updated_at) VALUES ('http://x.onion/a','x.onion',"
                   "'FETCHING', 10.0, 1.0, 1.0)")
        db.commit()
    assert g.recover_stale_leases(now=100.0) == 1
    assert g.recover_stale_leases(now=100.0) == 0


# --- entities_dedup ---------------------------------------------------------
def test_entities_offsets_kinds_and_dedup_math():
    from entities_dedup import (cluster_mirrors, dom_skeleton_hash,
                                extract_entities, favicon_mmh3,
                                header_order_hash, is_valid_v3_onion,
                                snapshot_diff)
    assert is_valid_v3_onion(VALID)
    bad = VALID[:8] + ("a" if VALID[8] != "a" else "b") + VALID[9:]
    assert not is_valid_v3_onion(bad)
    text = (f"btc bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq xmr "
            f"{'4' + '7' * 94} jabber vendor@jabber.ccc.de tox {'AB' * 38} host {VALID}")
    ents = extract_entities(text)
    raw = text.encode()
    for e in ents:
        assert raw[e["byte_start"]:e["byte_end"]].decode() == e["value"], e
    kinds = {e["kind"] for e in ents}
    assert {"btc", "xmr", "jabber", "tox_id", "onion_v3"} <= kinds, kinds
    docs = [{"url": f"http://m{i}.onion/", "text": "identical mirror body escrow notice " * 10}
            for i in range(3)]
    clusters = cluster_mirrors(docs, threshold=3)
    assert len(clusters) == 1 and clusters[0]["member_count"] == 3
    assert header_order_hash({"Server": "x", "Date": "y"}) == \
        header_order_hash([("server", "a"), ("date", "b")])
    assert dom_skeleton_hash("<div><p>x</p></div>") == dom_skeleton_hash("<div><p>y</p></div>")
    diff = snapshot_diff(f"hello {VALID}", "hello world")
    assert VALID in diff["changed_entities"]["removed"]


# --- tor_manager --------------------------------------------------------------
def test_torrc_builder_and_health_shape(tmp_path):
    from tor_manager import build_torrc, circuit_proxy_url, pick_free_port
    geo = tmp_path / "geoip"; geo.write_text("x")
    torrc = build_torrc(9050, str(tmp_path), geoip=str(geo))
    assert "SocksPort 127.0.0.1:9050 IsolateSOCKSAuth" in torrc
    assert f"GeoIPFile {geo}" in torrc
    assert pick_free_port() > 0
    url = circuit_proxy_url(VALID, epoch=2, port=9150)
    assert url.startswith("socks5h://vireon_") and url.endswith("_2:x@127.0.0.1:9150")


def test_tor_manager_fake_exe_bootstrap_and_health(tmp_path):
    from tor_manager import TorManager
    fake = tmp_path / "faketor"
    fake.write_text("#!/bin/sh\n"
                    "echo '[notice] Tor 0.4.9.18 starting' >&2\n"
                    "echo '[notice] Bootstrapped 50% (conn): Connecting' >&2\n"
                    "echo '[notice] Bootstrapped 100% (done): Done' >&2\n"
                    "sleep 30\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)

    async def _run():
        tm = TorManager(tor_exe=str(fake), socks_port=0)
        # fake tor does not open SOCKS; start() should still report bootstrap via watcher
        started = await tm.start(timeout=5)
        health = tm.get_health()
        await tm.stop()
        return started, health

    _started, health = asyncio.run(_run())
    assert health["bootstrap_pct"] == 100
    assert health["process_state"] in ("running", "stopped", "exited")
    assert health["tor_exe"] == str(fake)
    assert tm_proxy_rotate() == 1


def tm_proxy_rotate():
    from tor_manager import TorManager
    tm = TorManager(tor_exe="/nonexistent/tor")
    assert tm.rotate_circuit(VALID) == 1
    assert tm.rotate_circuit(VALID) == 2
    assert tm.proxy_for(VALID).endswith("_2:x@127.0.0.1:%d" % tm.socks_port)
    return 1
