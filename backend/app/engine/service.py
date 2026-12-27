import uuid
from datetime import datetime
from sqlalchemy.orm import Session

from app.engine.pii import mask_pii
from app.engine.state_machine import process_customer_turn
from app.engine.templates import render_template
from app.models import Conversation, Message, NdrEvent, OptOut
from app.tms.client import TmsClient, get_or_create_tenant
from app.tms.poller import upsert_ndr_event


async def start_conversation(
    db: Session,
    tms: TmsClient,
    api_key: str,
    awb: str,
    *,
    channel: str = "live",
) -> tuple[Conversation, list[str]]:
    tenant = get_or_create_tenant(db, api_key)
    ndr = db.query(NdrEvent).filter(NdrEvent.tenant_id == tenant.id, NdrEvent.awb == awb).first()
    if not ndr:
        raw_ndr = await tms.get_ndr_by_awb(api_key, awb, priority=0)
        if not raw_ndr:
            raise ValueError(f"NDR not found for AWB {awb}")
        ndr = upsert_ndr_event(db, tenant.id, raw_ndr)

    # Check tenant-level STOP opt-out by phone hash
    opted_out = (
        db.query(OptOut)
        .filter(OptOut.tenant_id == tenant.id, OptOut.phone_hash == ndr.customer_phone_hash)
        .first()
    )
    pref_lang = ndr.preferred_language if ndr.preferred_language in ("en", "hi", "ta") else "bilingual"

    conv = Conversation(
        id=str(uuid.uuid4()),
        tenant_id=tenant.id,
        ndr_id=ndr.ndr_id,
        awb=ndr.awb,
        channel=channel,
        state="OPTED_OUT" if opted_out else "OPEN",
        language=pref_lang,
        draft_slots={},
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)

    if opted_out:
        return conv, []

    opener = render_template(
        "opener",
        pref_lang,
        name=ndr.customer_name or "Customer",
        brand=ndr.brand or "Dellivery",
        awb=ndr.awb,
        cod_amount=ndr.cod_amount,
        remark=ndr.courier_remark or ndr.reason_code,
    )
    masked_out = mask_pii(
        opener,
        customer_name=ndr.customer_name,
        phone=ndr.customer_phone_raw,
        orig_line1=ndr.orig_line1,
        orig_city=ndr.orig_city,
        orig_pincode=ndr.orig_pincode,
    )
    db.add(Message(
        conversation_id=conv.id,
        direction="out",
        sender="agent",
        raw_text=opener,
        masked_text=masked_out,
        template_key="opener",
    ))
    db.commit()
    return conv, [opener]


async def handle_customer_message(
    db: Session,
    tms: TmsClient,
    api_key: str,
    conversation_id: str,
    text: str,
    *,
    ref_now: datetime | None = None,
) -> list[str]:
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise ValueError("Conversation not found")
    ndr = (
        db.query(NdrEvent)
        .filter(NdrEvent.tenant_id == conv.tenant_id, NdrEvent.ndr_id == conv.ndr_id)
        .one()
    )
    return await process_customer_turn(db, tms, api_key, conv, ndr, text, ref_now=ref_now)
