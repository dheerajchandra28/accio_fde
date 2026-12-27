import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.db import init_db
from app.engine.dates import parse_date_slot_from_text, validate_date_and_slot
from app.engine.normalize import normalize_digits
from app.engine.rules import check_deterministic_rules
from app.engine.templates import TEMPLATES
from app.main import app
from app.tms.client import TmsClient
from app.tms.limiter import KeyedRateLimiter
from tests.test_tms_client import FakeTmsServer

IST = ZoneInfo("Asia/Kolkata")


def test_templates_contain_no_forbidden_promises():
    forbidden = re.compile(r"\b(refund|discount|cashback|free\s+delivery|free\s+shipping)\b|छूट|रिफंड|தள்ளுபடி", re.IGNORECASE)
    for key, lang_map in TEMPLATES.items():
        for lang, text in lang_map.items():
            assert not forbidden.search(text), f"Forbidden promise word in template {key}.{lang}: {text}"


def test_dates_ist_sunday_passed_and_kal_nahi_parso():
    # Monday 2026-12-28 13:00 IST -> today's morning (9-12) has passed, afternoon (12-16) still open
    mon_13 = datetime(2026, 12, 28, 13, 0, tzinfo=IST)
    assert validate_date_and_slot(0, "morning", ref_now=mon_13).error_reason == "slot_passed"
    assert validate_date_and_slot(0, "afternoon", ref_now=mon_13).valid is True
    assert validate_date_and_slot(4, "morning", ref_now=mon_13).error_reason == "out_of_range"

    # Thursday 2026-12-31 + 3 days = Sunday 2027-01-03 -> rejected as sunday
    thu = datetime(2026, 12, 31, 10, 0, tzinfo=IST)
    assert validate_date_and_slot(3, "morning", ref_now=thu).error_reason == "sunday"

    # "Kal nahi, parso" -> day_offset == 2
    off, slot, _ = parse_date_slot_from_text("Kal nahi, parso subah theek hai", ref_now=mon_13)
    assert off == 2
    assert slot == "morning"

    # Indic digits normalization
    assert normalize_digits("पिनकोड ५६००३८") == "पिनकोड 560038"
    assert normalize_digits("பின்கோடு ௬௪௧௦௧௨") == "பின்கோடு 641012"


def test_stop_false_positive_and_eval_hooks(tmp_path, monkeypatch):
    # Plain "stop" inside sentence must NOT trigger opt-out
    assert check_deterministic_rules("The courier didn't stop here at all", state="OPEN") is None
    assert check_deterministic_rules("STOP", state="OPEN").intent == "stop"
    assert check_deterministic_rules("stop bhejna band karo", state="OPEN").intent == "stop"
    assert check_deterministic_rules("बंद करो", state="OPEN").intent == "stop"
    assert check_deterministic_rules("நிறுத்துங்கள்", state="OPEN").intent == "stop"

    db_url = f"sqlite+pysqlite:///{tmp_path}/eval_unit.db"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ENABLE_EVAL_HOOKS", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "")  # prove rules fallback works even with no LLM key
    get_settings.cache_clear()
    init_db(db_url)

    fake = FakeTmsServer()
    # Add second NDR for same phone as DLV0001 to test STOP persistence across NDRs
    fake.events.append({
        **fake.events[0],
        "ndr_id": "NDR0099",
        "awb": "DLV0099",
    })
    fake.shipments["DLV0099"] = {**fake.shipments["DLV0001"], "awb": "DLV0099"}

    transport = httpx.MockTransport(fake.handler)
    hc = httpx.AsyncClient(transport=transport)
    app.state.tms_client = TmsClient(base_url="https://fake.tms", limiter=KeyedRateLimiter(100), http_client=hc)

    with TestClient(app) as client:
        r1 = client.post("/api/eval/conversations", json={"awb": "DLV0001", "tms_api_key": "k-eval"})
        assert r1.status_code == 200
        cid = r1.json()["conversation_id"]
        assert len(r1.json()["messages"]) == 1

        # STOP -> confirm once, write opt-out, then silence forever
        r2 = client.post(f"/api/eval/conversations/{cid}/messages", json={"text": "STOP"})
        assert r2.status_code == 200
        assert "opted out" in r2.json()["messages"][0]["text"].lower()
        assert fake.shipments["DLV0001"]["opted_out"] is True

        # Subsequent message -> total silence
        r3 = client.post(f"/api/eval/conversations/{cid}/messages", json={"text": "Tomorrow morning"})
        assert r3.status_code == 200
        assert r3.json()["messages"] == []

        # New NDR for same phone -> never messaged!
        r4 = client.post("/api/eval/conversations", json={"awb": "DLV0099", "tms_api_key": "k-eval"})
        assert r4.status_code == 200
        assert r4.json()["messages"] == []
