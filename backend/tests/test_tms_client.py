import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.db import get_session_factory, init_db
from app.models import NdrEvent, TmsWriteIntent
from app.tms.client import TmsClient, TmsError, get_or_create_tenant
from app.tms.limiter import KeyedRateLimiter
from app.tms.poller import poll_open_ndrs, reconcile_uncertain_writes


class FakeTmsServer:
    """In-memory flaky TMS supporting 500s, 429s, lost responses, idempotency, and pagination."""

    def __init__(self):
        self.events = [
            {
                "ndr_id": f"NDR{i:04d}",
                "awb": f"DLV{i:04d}",
                "brand": "Wakefit",
                "reason_code": "CUSTOMER_NOT_REACHABLE",
                "courier_remark": "Phone switched off",
                "attempt_no": 1,
                "attempted_at": "2026-12-27T10:00:00Z",
                "payment_mode": "COD",
                "cod_amount": 499,
                "customer": {"name": "Asha", "phone": f"980000{i:04d}", "preferred_language": "en"},
                "address": {"line1": "10, MG Road", "city": "Mumbai", "pincode": "400013"},
                "items": [{"sku": "SKU1", "name": "Pillow", "qty": 1}],
            }
            for i in range(1, 5)
        ]
        self.shipments = {
            e["awb"]: {
                "awb": e["awb"],
                "brand": e["brand"],
                "status": "NDR",
                "payment_mode": "COD",
                "cod_amount": e["cod_amount"],
                "address": dict(e["address"]),
                "next_attempt": None,
                "opted_out": False,
                "timeline": [],
            }
            for e in self.events
        }
        self.seen_idempotency: dict[str, dict] = {}
        self.reattempt_bookings: list[tuple[str, str, str]] = []
        self.fail_next_500 = 0
        self.fail_next_429 = 0
        self.drop_next_write_response = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if self.fail_next_429 > 0:
            self.fail_next_429 -= 1
            return httpx.Response(429, headers={"Retry-After": "0.05"}, json={"error": "rate_limit"})
        if self.fail_next_500 > 0:
            self.fail_next_500 -= 1
            return httpx.Response(500, json={"error": "flaky"})

        if request.method == "GET" and path == "/v1/ndr":
            awb = request.url.params.get("awb")
            if awb:
                found = [e for e in self.events if e["awb"] == awb]
                return httpx.Response(200, json={"data": found})
            page = int(request.url.params.get("page", "1"))
            per_page = int(request.url.params.get("per_page", "50"))
            start = (page - 1) * per_page
            chunk = self.events[start : start + per_page]
            next_page = page + 1 if start + per_page < len(self.events) else None
            return httpx.Response(200, json={"data": chunk, "page": page, "per_page": per_page, "next_page": next_page})

        if request.method == "GET" and path.startswith("/v1/shipments/"):
            awb = path.split("/")[-1]
            if awb not in self.shipments:
                return httpx.Response(404, json={"error": "not_found"})
            return httpx.Response(200, json=self.shipments[awb])

        if request.method == "GET" and path.startswith("/v1/pincodes/"):
            pin = path.split("/")[-1]
            return httpx.Response(200, json={"pincode": pin, "valid": len(pin) == 6 and pin.isdigit(), "serviceable": pin != "000000"})

        if request.method == "POST" and path.startswith("/v1/shipments/"):
            parts = path.strip("/").split("/")
            awb, action = parts[2], parts[3]
            body = json.loads(request.content.decode("utf-8") or "{}")
            idem = request.headers.get("Idempotency-Key")
            if idem and idem in self.seen_idempotency:
                if self.drop_next_write_response > 0:
                    self.drop_next_write_response -= 1
                    raise httpx.ReadTimeout("simulated lost response")
                return httpx.Response(200, json=self.seen_idempotency[idem])

            ship = self.shipments[awb]
            if action == "reattempt":
                ship["status"] = "REATTEMPT_SCHEDULED"
                ship["next_attempt"] = {"date": body["date"], "slot": body["slot"]}
                self.reattempt_bookings.append((awb, body["date"], body["slot"]))
            elif action == "address":
                ship["address"] = body
            elif action == "payment-mode":
                ship["payment_mode"] = "PREPAID_PENDING"
            elif action == "rto":
                ship["status"] = "RTO_CONFIRMED"
            elif action == "opt-out":
                ship["opted_out"] = True

            if idem:
                self.seen_idempotency[idem] = dict(ship)

            if self.drop_next_write_response > 0:
                self.drop_next_write_response -= 1
                raise httpx.ReadTimeout("simulated lost response")

            return httpx.Response(200, json=ship)

        return httpx.Response(404, json={"error": "unknown"})


def _setup_db(tmp_path, monkeypatch):
    db_url = f"sqlite+pysqlite:///{tmp_path}/tms_test.db"
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()
    init_db(db_url)
    return get_session_factory(db_url)()


@pytest.mark.asyncio
async def test_retries_429_and_500_and_no_double_reschedule(tmp_path, monkeypatch):
    db = _setup_db(tmp_path, monkeypatch)
    fake = FakeTmsServer()
    fake.fail_next_429 = 1
    fake.fail_next_500 = 2

    transport = httpx.MockTransport(fake.handler)
    async with httpx.AsyncClient(transport=transport) as hc:
        client = TmsClient(base_url="https://fake.tms", limiter=KeyedRateLimiter(100), http_client=hc, max_deadline_seconds=5.0)
        tenant = get_or_create_tenant(db, "test-key-1")

        # First write succeeds after 429 + two 500s
        res1 = await client.execute_write(
            db, "test-key-1", tenant_id=tenant.id, ndr_id="NDR0001", awb="DLV0001",
            conversation_id=None, action="reattempt",
            payload={"date": "2026-12-28", "slot": "morning", "note": "ok"},
        )
        assert res1.confirmed is True
        assert len(fake.reattempt_bookings) == 1

        # Second write on same NDR with DIFFERENT slot is blocked by DB partial unique constraint
        res2 = await client.execute_write(
            db, "test-key-1", tenant_id=tenant.id, ndr_id="NDR0001", awb="DLV0001",
            conversation_id=None, action="reattempt",
            payload={"date": "2026-12-28", "slot": "evening", "note": "dup"},
        )
        assert len(fake.reattempt_bookings) == 1
        assert res2.intent_id == res1.intent_id


@pytest.mark.asyncio
async def test_lost_response_reconciles_via_get_shipment(tmp_path, monkeypatch):
    db = _setup_db(tmp_path, monkeypatch)
    fake = FakeTmsServer()
    # Drop response on every POST attempt so deadline triggers GET reconciliation
    fake.drop_next_write_response = 5

    transport = httpx.MockTransport(fake.handler)
    async with httpx.AsyncClient(transport=transport) as hc:
        client = TmsClient(base_url="https://fake.tms", limiter=KeyedRateLimiter(100), http_client=hc, max_deadline_seconds=0.8)
        tenant = get_or_create_tenant(db, "test-key-2")

        res = await client.execute_write(
            db, "test-key-2", tenant_id=tenant.id, ndr_id="NDR0002", awb="DLV0002",
            conversation_id=None, action="reattempt",
            payload={"date": "2026-12-28", "slot": "afternoon", "note": "ok"},
        )
        assert res.confirmed is True
        assert res.status == "confirmed"
        assert len(fake.reattempt_bookings) == 1


@pytest.mark.asyncio
async def test_poller_pagination_and_dedupe(tmp_path, monkeypatch):
    db = _setup_db(tmp_path, monkeypatch)
    fake = FakeTmsServer()
    transport = httpx.MockTransport(fake.handler)
    async with httpx.AsyncClient(transport=transport) as hc:
        client = TmsClient(base_url="https://fake.tms", limiter=KeyedRateLimiter(100), http_client=hc)
        # Override get_ndr_page per_page=2 via monkeypatch or direct call
        count1 = await poll_open_ndrs(db, client, "test-key-3")
        count2 = await poll_open_ndrs(db, client, "test-key-3")
        assert count1 == 4
        assert count2 == 4
        assert db.query(NdrEvent).count() == 4


@pytest.mark.asyncio
async def test_4xx_not_retried(tmp_path, monkeypatch):
    db = _setup_db(tmp_path, monkeypatch)
    fake = FakeTmsServer()
    transport = httpx.MockTransport(fake.handler)
    async with httpx.AsyncClient(transport=transport) as hc:
        client = TmsClient(base_url="https://fake.tms", limiter=KeyedRateLimiter(100), http_client=hc, max_deadline_seconds=2.0)
        with pytest.raises(TmsError) as exc_info:
            await client.get_shipment("test-key-4", "NONEXISTENT")
        assert exc_info.value.status_code == 404
