"""Smoke tests for Vireon-INTEL. No network or Tor required."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def make_client():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_homepage():
    assert make_client().get("/").status_code == 200


def test_status():
    assert make_client().get("/api/status").get_json()["status"] == "online"


def test_ai_config_has_no_embedded_key():
    data = make_client().get("/api/ai/config").get_json()
    assert "api_key" in data
    if data["api_key"]:
        assert "sk-or-v1" not in data["api_key"]


def test_seed_directory_load():
    c = make_client()
    assert c.get("/api/directory").get_json()["total"] > 0


def test_local_index_search():
    c = make_client()
    c.post("/api/local/ingest", json={"documents": [{
        "url": "http://smoketest.onion", "title": "Smoke Test",
        "body": "This document mentions bitcoin and a vendor marketplace.",
        "category": "test"}]})
    assert c.get("/api/local/search?q=bitcoin").get_json()["count"] >= 1


def test_ioc_extraction():
    from core.analyzers.ioc_extractor import IOCExtractor
    r = IOCExtractor().extract("Email a@b.com, BTC bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh, "
                               "onion http://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion/")
    assert r["emails"] == ["a@b.com"]
    assert r["bitcoin"] and r["onion"]


def test_ioc_endpoint():
    d = make_client().post("/api/analyze/iocs", json={"text": "email a@b.com"}).get_json()
    assert d["success"] is True and d["iocs"]["emails"] == ["a@b.com"]


def test_monitor_keywords_and_alerts():
    import uuid
    kw = f"kw-{uuid.uuid4().hex[:8]}"
    c = make_client()
    assert c.post("/api/monitor/keywords", json={"keyword": kw}).get_json()["success"] is True
    c.post("/api/local/ingest", json={"documents": [{
        "url": "http://monitor.onion", "title": "M",
        "body": f"this is about {kw} mixers", "category": "t"}]})
    scan = c.post("/api/monitor/scan").get_json()
    assert scan["content_alerts"] >= 1


def test_license_generate_validate():
    from core.licensing import LicenseManager
    m = LicenseManager()
    key = m.generate_key("ACME", edition="professional", seats=1)
    assert m.validate_key(key)["success"] is True
    assert m.validate_key(key[:-3] + "abc")["success"] is False


def test_crawl4ai_unavailable_falls_back(monkeypatch):
    import sys
    # Simulate an environment without crawl4ai installed (it is optional;
    # the fallback path must work whether or not the package is present).
    monkeypatch.setitem(sys.modules, "crawl4ai", None)
    from core.crawlers.crawl4ai_adapter import Crawl4AIAdapter
    a = Crawl4AIAdapter(server_url=None)
    assert a.is_available() is False
    assert a.get_available_engines()[0]["available"] is False
