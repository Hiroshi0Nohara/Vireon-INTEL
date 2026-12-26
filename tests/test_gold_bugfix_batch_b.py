"""Regression tests for gold bugfix batch B: fabricated stats endpoints,
per-document indexing connections, shared-client close race, buffered SSE."""

import os
import sqlite3
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _client():
    from app import create_app
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_trends_are_real_db_counts_not_fabricated():
    c = _client()
    data = c.get("/api/statistics/trends").get_json()
    assert len(data["labels"]) == 7 and len(data["investigations_trend"]) == 7
    assert data["labels"][-1] == datetime.utcnow().strftime("%m-%d")
    assert all(isinstance(v, int) and v >= 0 for v in data["investigations_trend"])
    assert data["investigations_trend"] != [10, 15, 8, 12, 20, 18, 25]
    inv = c.get("/api/investigations/trends").get_json()
    assert len(inv["success_rate"]) == 7
    assert all(0 <= v <= 100 for v in inv["success_rate"])


def test_top_domains_and_alerts_are_real_rows():
    from config import Config
    host = "goldbatchb.onion"
    with sqlite3.connect(Config.DATABASE_PATH) as db:
        for i in range(3):
            db.execute(
                "INSERT INTO crawl_results (investigation_id, url, title,"
                " created_at) VALUES (NULL, ?, 't', CURRENT_TIMESTAMP)",
                (f"http://{host}/p{i}",))
        db.commit()
    c = _client()
    domains = c.get("/api/analytics/top-domains").get_json()["domains"]
    match = [d for d in domains if d["domain"] == host]
    assert match and match[0]["count"] >= 3
    alerts = c.get("/api/alerts/recent").get_json()["alerts"]
    assert isinstance(alerts, list)
    health = c.get("/api/system/health").get_json()
    assert health["uptime"] != "24h 15m" and "h" in health["uptime"]


def test_index_many_batches_and_counts(tmp_path):
    from core.search.local_index import LocalIndex
    from utils.database import init_db_sync
    db_path = str(tmp_path / "batch.db")
    init_db_sync(db_path)
    idx = LocalIndex(db_path)
    docs = [{"url": f"http://b{i}.onion/", "title": f"D{i}",
             "body": f"batch body number {i} alphavault", "category": "t"}
            for i in range(60)]
    out = idx.index_many(docs)
    assert out == {"indexed": 60, "failed": 0}
    assert idx.search("alphavault", limit=100) and len(idx.search("alphavault", limit=100)) == 60
    # upsert path still works through the shared helper
    assert idx.index_document("http://b0.onion/", "D0-upd", "alphavault updated body")
    assert idx.stats()["documents"] == 60


def test_shared_clients_not_closed_by_investigation_and_sse_streams():
    src = open(os.path.join(os.path.dirname(__file__), "..", "app.py"),
               encoding="utf-8").read()
    assert "await ai_client.close()" not in src.split("def run_investigation")[1].split("@app.route('/api/statistics'")[0]
    c = _client()
    resp = c.post("/api/research/stream", json={"query": "test topic"},
                  buffered=False)
    assert resp.status_code == 200
    assert "text/event-stream" in resp.content_type
    import itertools
    body = b"".join(itertools.islice(resp.iter_encoded(), 300)).decode(
        "utf-8", "ignore")
    assert "data:" in body
