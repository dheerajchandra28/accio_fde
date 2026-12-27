import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.db import init_db
from app.main import app
from app.tms.client import TmsClient
from app.tms.limiter import KeyedRateLimiter
from tests.test_tms_client import FakeTmsServer


def test_ops_auth_metrics_takeover_and_chat(tmp_path, monkeypatch):
    db_url = f"sqlite+pysqlite:///{tmp_path}/ops.db"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("OPS_PASSWORD", "test-ops-pass")
    get_settings.cache_clear()
    init_db(db_url)

    fake = FakeTmsServer()
    transport = httpx.MockTransport(fake.handler)
    hc = httpx.AsyncClient(transport=transport)
    app.state.tms_client = TmsClient(base_url="https://fake.tms", limiter=KeyedRateLimiter(100), http_client=hc)

    with TestClient(app) as client:
        # Unauthenticated metrics rejected
        assert client.get("/api/ops/metrics").status_code == 401
        assert client.post("/api/ops/login", json={"password": "wrong"}).status_code == 401

        token = client.post("/api/ops/login", json={"password": "test-ops-pass"}).json()["token"]
        hdr = {"Authorization": f"Bearer {token}"}

        # Start WhatsApp-style chat and complete prepaid rescue
        c = client.post("/api/chat/start", json={"awb": "DLV0001", "tms_api_key": "ops-key"}).json()
        cid = c["conversation_id"]
        client.post(f"/api/chat/{cid}/messages", json={"text": "I want to pay online"})
        client.post(f"/api/chat/{cid}/messages", json={"text": "Yes"})

        # Start a second chat and test human takeover -> agent stays silent
        c2 = client.post("/api/chat/start", json={"awb": "DLV0002", "tms_api_key": "ops-key"}).json()
        cid2 = c2["conversation_id"]
        assert client.post(f"/api/ops/conversations/{cid2}/takeover", json={"takeover": True}, headers=hdr).status_code == 200
        r_silent = client.post(f"/api/chat/{cid2}/messages", json={"text": "Tomorrow morning"}).json()
        assert r_silent["messages"] == []

        # Metrics & list
        m = client.get("/api/ops/metrics", headers=hdr).json()
        assert m["rescued"] == 1
        assert m["handoff_ops"] == 1
        assert m["cost_per_rescued_inr"] >= 0

        lst = client.get("/api/ops/conversations?state=CLOSED_CONFIRMED", headers=hdr).json()
        assert len(lst["items"]) == 1
        assert lst["items"][0]["awb"] == "DLV0001"
