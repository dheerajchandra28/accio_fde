from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.config import get_settings
from app.engine.pii import mask_pii
from app.engine.templates import render_template
from app.models import Conversation, Message, NdrEvent, OptOut


def process_no_reply_reminders(db: Session, *, now: datetime | None = None) -> dict[str, int]:
    """Send at most ONE reminder for silent OPEN conversations, then handoff to ops."""
    settings = get_settings()
    cur = now or datetime.now(timezone.utc)
    rem_cutoff = cur - timedelta(minutes=settings.reminder_after_minutes)
    ops_cutoff = cur - timedelta(minutes=settings.ops_handoff_after_minutes)

    reminded_count = 0
    handoff_count = 0

    open_convs = (
        db.query(Conversation)
        .filter(
            Conversation.state.in_(["OPEN", "REMINDED"]),
            Conversation.human_takeover.is_(False),
        )
        .all()
    )

    for conv in open_convs:
        ndr = (
            db.query(NdrEvent)
            .filter(NdrEvent.tenant_id == conv.tenant_id, NdrEvent.ndr_id == conv.ndr_id)
            .first()
        )
        if not ndr:
            continue
        # Never message opted-out phone
        if db.query(OptOut).filter(OptOut.tenant_id == conv.tenant_id, OptOut.phone_hash == ndr.customer_phone_hash).first():
            conv.state = "OPTED_OUT"
            continue

        last_in = (
            db.query(Message)
            .filter(Message.conversation_id == conv.id, Message.direction == "in")
            .first()
        )
        if last_in is not None:
            continue

        created = conv.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)

        if conv.state == "OPEN" and conv.reminder_sent_at is None and created <= rem_cutoff:
            lang = conv.language if conv.language != "bilingual" else "en"
            txt = render_template("reminder", lang, awb=conv.awb)
            masked = mask_pii(txt, customer_name=ndr.customer_name, phone=ndr.customer_phone_raw)
            db.add(Message(
                conversation_id=conv.id,
                direction="out",
                sender="agent",
                raw_text=txt,
                masked_text=masked,
                template_key="reminder",
            ))
            conv.state = "REMINDED"
            conv.reminder_sent_at = cur
            reminded_count += 1
        elif conv.state == "REMINDED" and conv.reminder_sent_at is not None and created <= ops_cutoff:
            conv.state = "HANDOFF_OPS"
            conv.human_takeover = True
            handoff_count += 1

    db.commit()
    return {"reminded": reminded_count, "handoff": handoff_count}
