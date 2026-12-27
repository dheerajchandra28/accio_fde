import asyncio
import hashlib
import json
import random
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Tenant, TmsWriteIntent
from app.tms.limiter import KeyedRateLimiter, get_rate_limiter, hash_api_key


def canonical_json(data: dict[str, Any]) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def build_idempotency_key(tenant_id: int, ndr_id: str, action: str, payload: dict[str, Any]) -> str:
    raw = f"{tenant_id}|{ndr_id}|{action}|{canonical_json(payload)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass
class WriteResult:
    confirmed: bool
    status: str  # confirmed | uncertain | failed
    intent_id: int
    response: dict[str, Any] | None = None
    error: str | None = None


class TmsError(Exception):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def get_or_create_tenant(db: Session, api_key: str, name: str | None = None) -> Tenant:
    kh = hash_api_key(api_key)
    tenant = db.query(Tenant).filter(Tenant.key_hash == kh).first()
    if tenant:
        return tenant
    tenant = Tenant(key_hash=kh, name=name)
    db.add(tenant)
    try:
        db.commit()
        db.refresh(tenant)
        return tenant
    except IntegrityError:
        db.rollback()
        return db.query(Tenant).filter(Tenant.key_hash == kh).one()


class TmsClient:
    def __init__(
        self,
        base_url: str | None = None,
        limiter: KeyedRateLimiter | None = None,
        http_client: httpx.AsyncClient | None = None,
        max_deadline_seconds: float = 20.0,
    ):
        self.base_url = (base_url or get_settings().tms_base_url).rstrip("/")
        self.limiter = limiter or get_rate_limiter()
        self._external_client = http_client
        self.max_deadline_seconds = max_deadline_seconds

    async def _request(
        self,
        api_key: str,
        method: str,
        path: str,
        *,
        priority: int = 0,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        deadline_seconds: float | None = None,
    ) -> dict[str, Any]:
        deadline = time.monotonic() + (deadline_seconds or self.max_deadline_seconds)
        attempt = 0
        req_headers = {"Authorization": f"Bearer {api_key}", **(headers or {})}

        async def _do(client: httpx.AsyncClient) -> dict[str, Any]:
            nonlocal attempt
            while True:
                attempt += 1
                await self.limiter.acquire(api_key, priority=priority)
                try:
                    resp = await client.request(
                        method,
                        f"{self.base_url}{path}",
                        headers=req_headers,
                        json=json_body,
                        timeout=8.0,
                    )
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    if time.monotonic() >= deadline:
                        raise TmsError(f"TMS transport/timeout error: {type(exc).__name__}") from exc
                    await self._backoff(attempt, deadline)
                    continue

                if resp.status_code == 429:
                    retry_after = float(resp.headers.get("Retry-After", "1.5"))
                    self.limiter.notify_retry_after(api_key, retry_after)
                    if time.monotonic() + min(retry_after, 5.0) >= deadline:
                        raise TmsError("TMS 429 rate limit exceeded deadline", status_code=429)
                    await asyncio.sleep(min(retry_after, max(0.1, deadline - time.monotonic())))
                    continue

                if 500 <= resp.status_code < 600:
                    if time.monotonic() >= deadline:
                        raise TmsError(f"TMS {resp.status_code} exceeded deadline", status_code=resp.status_code)
                    await self._backoff(attempt, deadline)
                    continue

                if 400 <= resp.status_code < 500:
                    raise TmsError(f"TMS {resp.status_code}: {resp.text[:200]}", status_code=resp.status_code)

                return resp.json()

        if self._external_client is not None:
            return await _do(self._external_client)
        async with httpx.AsyncClient() as client:
            return await _do(client)

    async def _backoff(self, attempt: int, deadline: float) -> None:
        base = min(4.0, 0.25 * (2 ** (attempt - 1)))
        delay = random.uniform(0.5 * base, base)
        remaining = deadline - time.monotonic()
        if remaining > 0:
            await asyncio.sleep(min(delay, remaining))

    async def get_ndr_page(
        self, api_key: str, *, status: str = "open", page: int = 1, per_page: int = 50, priority: int = 2
    ) -> dict[str, Any]:
        return await self._request(
            api_key, "GET", f"/v1/ndr?status={status}&page={page}&per_page={per_page}", priority=priority
        )

    async def get_ndr_by_awb(self, api_key: str, awb: str, *, priority: int = 0) -> dict[str, Any] | None:
        res = await self._request(api_key, "GET", f"/v1/ndr?awb={awb}", priority=priority)
        items = res.get("data") or []
        return items[0] if items else None

    async def get_shipment(self, api_key: str, awb: str, *, priority: int = 0) -> dict[str, Any]:
        return await self._request(api_key, "GET", f"/v1/shipments/{awb}", priority=priority)

    async def check_pincode(self, api_key: str, pincode: str, *, priority: int = 0) -> dict[str, Any]:
        return await self._request(api_key, "GET", f"/v1/pincodes/{pincode}", priority=priority)

    @staticmethod
    def _matches_shipment_state(action: str, payload: dict[str, Any], shipment: dict[str, Any]) -> bool:
        if action == "reattempt":
            na = shipment.get("next_attempt") or {}
            return (
                na.get("date") == payload.get("date")
                and na.get("slot") == payload.get("slot")
                and shipment.get("status") == "REATTEMPT_SCHEDULED"
            )
        if action == "address":
            addr = shipment.get("address") or {}
            return addr.get("line1") == payload.get("line1") and addr.get("pincode") == payload.get("pincode")
        if action == "payment-mode":
            return str(shipment.get("payment_mode", "")).startswith("PREPAID")
        if action == "rto":
            return shipment.get("status") == "RTO_CONFIRMED"
        if action == "opt-out":
            return shipment.get("opted_out") is True
        return False

    async def execute_write(
        self,
        db: Session,
        api_key: str,
        *,
        tenant_id: int,
        ndr_id: str,
        awb: str,
        conversation_id: str | None,
        action: str,
        payload: dict[str, Any],
    ) -> WriteResult:
        idem_key = build_idempotency_key(tenant_id, ndr_id, action, payload)

        intent = db.query(TmsWriteIntent).filter(TmsWriteIntent.idempotency_key == idem_key).first()
        if intent and intent.status == "confirmed":
            return WriteResult(confirmed=True, status="confirmed", intent_id=intent.id, response=intent.tms_response)

        if not intent:
            intent = TmsWriteIntent(
                tenant_id=tenant_id,
                ndr_id=ndr_id,
                awb=awb,
                conversation_id=conversation_id,
                action=action,
                payload=payload,
                idempotency_key=idem_key,
                status="pending",
            )
            db.add(intent)
            try:
                db.commit()
                db.refresh(intent)
            except IntegrityError:
                db.rollback()
                # Either identical idempotency key raced OR uq_active_reattempt_per_ndr blocked a second reattempt
                existing = db.query(TmsWriteIntent).filter(TmsWriteIntent.idempotency_key == idem_key).first()
                if existing:
                    intent = existing
                    if intent.status == "confirmed":
                        return WriteResult(
                            confirmed=True, status="confirmed", intent_id=intent.id, response=intent.tms_response
                        )
                elif action == "reattempt":
                    active = (
                        db.query(TmsWriteIntent)
                        .filter(
                            TmsWriteIntent.tenant_id == tenant_id,
                            TmsWriteIntent.ndr_id == ndr_id,
                            TmsWriteIntent.action == "reattempt",
                        )
                        .first()
                    )
                    return WriteResult(
                        confirmed=(active.status == "confirmed") if active else False,
                        status=active.status if active else "failed",
                        intent_id=active.id if active else 0,
                        response=active.tms_response if active else None,
                        error="Active reattempt already exists for this NDR",
                    )
                else:
                    raise

        return await self._send_and_reconcile(db, api_key, intent)

    async def _send_and_reconcile(self, db: Session, api_key: str, intent: TmsWriteIntent) -> WriteResult:
        intent.status = "inflight"
        intent.attempts += 1
        db.commit()

        path = f"/v1/shipments/{intent.awb}/{intent.action}"
        try:
            resp = await self._request(
                api_key,
                "POST",
                path,
                priority=0,
                json_body=intent.payload,
                headers={"Idempotency-Key": intent.idempotency_key},
            )
            intent.status = "confirmed"
            intent.tms_response = resp
            intent.confirmed_at = datetime.now(timezone.utc)
            intent.last_error = None
            db.commit()
            return WriteResult(confirmed=True, status="confirmed", intent_id=intent.id, response=resp)
        except TmsError as exc:
            intent.last_error = str(exc)
            if exc.status_code is not None and 400 <= exc.status_code < 500 and exc.status_code != 429:
                intent.status = "failed"
                db.commit()
                return WriteResult(confirmed=False, status="failed", intent_id=intent.id, error=str(exc))

            # Lost response / 5xx / 429 / timeout -> reconcile via GET /v1/shipments/{awb}
            try:
                shipment = await self.get_shipment(api_key, intent.awb, priority=0)
                if self._matches_shipment_state(intent.action, intent.payload, shipment):
                    intent.status = "confirmed"
                    intent.tms_response = shipment
                    intent.confirmed_at = datetime.now(timezone.utc)
                    intent.last_error = None
                    db.commit()
                    return WriteResult(confirmed=True, status="confirmed", intent_id=intent.id, response=shipment)
            except TmsError:
                pass

            intent.status = "uncertain"
            db.commit()
            return WriteResult(confirmed=False, status="uncertain", intent_id=intent.id, error=str(exc))
