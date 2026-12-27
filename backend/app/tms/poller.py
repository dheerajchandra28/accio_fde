import hashlib
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import NdrEvent, PollState, TmsWriteIntent
from app.tms.client import TmsClient, get_or_create_tenant


def hash_phone(phone: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())[-10:]
    pepper = get_settings().opt_out_pepper
    return hashlib.sha256(f"{pepper}:{digits}".encode("utf-8")).hexdigest()


def upsert_ndr_event(db: Session, tenant_id: int, raw: dict[str, Any]) -> NdrEvent:
    cust = raw.get("customer") or {}
    addr = raw.get("address") or {}
    ndr_id = raw["ndr_id"]

    existing = (
        db.query(NdrEvent)
        .filter(NdrEvent.tenant_id == tenant_id, NdrEvent.ndr_id == ndr_id)
        .first()
    )
    if existing:
        existing.raw_payload = raw
        existing.attempt_no = raw.get("attempt_no", existing.attempt_no)
        existing.reason_code = raw.get("reason_code", existing.reason_code)
        db.commit()
        return existing

    ev = NdrEvent(
        tenant_id=tenant_id,
        ndr_id=ndr_id,
        awb=raw["awb"],
        brand=raw.get("brand"),
        reason_code=raw["reason_code"],
        courier_remark=raw.get("courier_remark"),
        attempt_no=raw.get("attempt_no", 1),
        attempted_at=raw.get("attempted_at"),
        payment_mode=raw.get("payment_mode", "COD"),
        cod_amount=raw.get("cod_amount", 0),
        customer_name=cust.get("name"),
        customer_phone_hash=hash_phone(cust.get("phone", "")),
        customer_phone_raw=cust.get("phone"),
        preferred_language=cust.get("preferred_language"),
        orig_line1=addr.get("line1"),
        orig_city=addr.get("city"),
        orig_pincode=addr.get("pincode"),
        raw_payload=raw,
        status="open",
    )
    db.add(ev)
    try:
        db.commit()
        db.refresh(ev)
        return ev
    except IntegrityError:
        db.rollback()
        return (
            db.query(NdrEvent)
            .filter(NdrEvent.tenant_id == tenant_id, NdrEvent.ndr_id == ndr_id)
            .one()
        )


async def poll_open_ndrs(
    db: Session, client: TmsClient, api_key: str, *, max_pages: int | None = None
) -> int:
    tenant = get_or_create_tenant(db, api_key)
    page = 1
    total = 0
    while True:
        res = await client.get_ndr_page(api_key, status="open", page=page, per_page=50, priority=2)
        items = res.get("data") or []
        for item in items:
            upsert_ndr_event(db, tenant.id, item)
            total += 1
        next_page = res.get("next_page")
        ps = db.query(PollState).filter(PollState.tenant_id == tenant.id).first()
        if not ps:
            ps = PollState(tenant_id=tenant.id, last_page=page, last_polled_at=datetime.now(timezone.utc))
            db.add(ps)
        else:
            ps.last_page = page
            ps.last_polled_at = datetime.now(timezone.utc)
        db.commit()
        if not next_page or (max_pages and page >= max_pages):
            break
        page = next_page
    return total


async def reconcile_uncertain_writes(db: Session, client: TmsClient, api_key: str, tenant_id: int) -> int:
    pending = (
        db.query(TmsWriteIntent)
        .filter(
            TmsWriteIntent.tenant_id == tenant_id,
            TmsWriteIntent.status.in_(["pending", "uncertain"]),
        )
        .all()
    )
    confirmed_count = 0
    for intent in pending:
        res = await client._send_and_reconcile(db, api_key, intent)
        if res.confirmed:
            confirmed_count += 1
    return confirmed_count
