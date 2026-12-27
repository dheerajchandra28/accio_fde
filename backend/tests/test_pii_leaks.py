import json
import logging
import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.db import init_db
from app.engine.llm import set_payload_observer
from app.logging_filter import install_redacting_log_filter
from app.main import app
from app.tms.client import TmsClient
from app.tms.limiter import KeyedRateLimiter
from tests.test_tms_client import FakeTmsServer


def test_zero_pii_in_llm_payloads_and_logs(tmp_path, monkeypatch, caplog):
    db_url = f"sqlite+pysqlite:///{tmp_path}/pii.db"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ENABLE_EVAL_HOOKS", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "secret-gemini-key-12345")
    get_settings.cache_clear()
    init_db(db_url)
    install_redacting_log_filter()

    captured_payloads: list[str] = []
    set_payload_observer(lambda p: captured_payloads.append(json.dumps(p, ensure_ascii=False)))

    fake = FakeTmsServer()
    fake.events[0]["customer"] = {"name": "Rohan Kulkarni", "phone": "9876543210", "preferred_language": "en"}
    fake.events[0]["address"] = {"line1": "Flat 707, Lotus Residency", "city": "Pune", "pincode": "411021"}
    fake.shipments["DLV0001"]["address"] = dict(fake.events[0]["address"])

    transport = httpx.MockTransport(fake.handler)
    hc = httpx.AsyncClient(transport=transport)
    app.state.tms_client = TmsClient(base_url="https://fake.tms", limiter=KeyedRateLimiter(100), http_client=hc)

    secret_tms_key = "tms-secret-key-xyz987"
    with caplog.at_level(logging.DEBUG):
        with TestClient(app) as client:
            r0 = client.post("/api/eval/conversations", json={"awb": "DLV0001", "tms_api_key": secret_tms_key})
            cid = r0.json()["conversation_id"]
            # Send ambiguous messages containing PII to force LLM calls with history
            client.post(f"/api/eval/conversations/{cid}/messages", json={"text": "My name is Rohan Kulkarni and my number is 9876543210, what should I do?"})
            client.post(f"/api/eval/conversations/{cid}/messages", json={"text": "Please check for Rohan Kulkarni on 9123456789 at Flat 707, Lotus Residency?"})

    set_payload_observer(None)

    assert len(captured_payloads) >= 1
    forbidden_strings = [
        "9876543210", "9123456789", "Rohan Kulkarni",
        "Flat 707", "Lotus Residency", "411021",
        "House 99", "560038", secret_tms_key, "secret-gemini-key-12345",
    ]
    all_llm_text = "\n".join(captured_payloads)
    for secret in forbidden_strings:
        assert secret not in all_llm_text, f"PII/secret leaked to LLM payload: {secret}"

    all_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    for secret in forbidden_strings:
        assert secret not in all_logs, f"PII/secret leaked to logs: {secret}"
