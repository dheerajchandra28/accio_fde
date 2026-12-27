import hashlib
import hmac
import time
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.engine.pii import mask_pii
from app.models import AuditLog, Conversation, Message, NdrEvent, TmsWriteIntent
from app.tms.client import TmsClient
from app.tms.poller import poll_open_ndrs

router = APIRouter(prefix="/api/ops", tags=["ops"])


def _sign_token(exp: int) -> str:
    secret = get_settings().ops_password.encode("utf-8")
    sig = hmac.new(secret, str(exp).encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def _verify_token(token: str) -> bool:
    try:
        exp_s, sig = token.split(".", 1)
        exp = int(exp_s)
        if exp < int(time.time()):
            return False
        expected = _sign_token(exp).split(".", 1)[1]
        return hmac.compare_digest(sig, expected)
    except Exception:
        return False


def require_ops_auth(authorization: str | None = Header(default=None)) -> None:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Unauthorized")
    token = authorization.split(" ", 1)[1].strip()
    if not _verify_token(token):
        raise HTTPException(status_code=401, detail="Invalid or expired token")


class LoginReq(BaseModel):
    password: str


class TakeoverReq(BaseModel):
    takeover: bool = True
    actor: str = "ops-lead"


class HumanReplyReq(BaseModel):
    text: str
    actor: str = "ops-lead"


@router.post("/login")
def ops_login(body: LoginReq):
    if not hmac.compare_digest(body.password, get_settings().ops_password):
        raise HTTPException(status_code=401, detail="Invalid password")
    exp = int(time.time()) + 86400
    return {"token": _sign_token(exp)}


@router.get("/metrics")
def ops_metrics(db: Session = Depends(get_db), _: None = Depends(require_ops_auth)):
    total_ndrs = db.query(func.count(NdrEvent.id)).scalar() or 0
    total_convs = db.query(func.count(Conversation.id)).scalar() or 0
    rescued = (
        db.query(func.count(Conversation.id))
        .filter(
            Conversation.state == "CLOSED_CONFIRMED",
            Conversation.closed_reason.in_(["reattempt", "address", "prepaid"]),
        )
        .scalar()
        or 0
    )
    rto_count = (
        db.query(func.count(Conversation.id))
        .filter(Conversation.state == "CLOSED_CONFIRMED", Conversation.closed_reason == "rto")
        .scalar()
        or 0
    )
    opt_out_count = (
        db.query(func.count(Conversation.id))
        .filter(Conversation.state == "OPTED_OUT")
        .scalar()
        or 0
    )
    handoff_count = (
        db.query(func.count(Conversation.id))
        .filter((Conversation.state == "HANDOFF_OPS") | (Conversation.human_takeover.is_(True)))
        .scalar()
        or 0
    )
    total_llm_cost = float(db.query(func.coalesce(func.sum(Conversation.llm_cost_inr), 0)).scalar() or 0)
    total_out_msgs = (
        db.query(func.count(Message.id)).filter(Message.direction == "out").scalar() or 0
    )
    # Estimated WhatsApp utility template cost: ₹0.12 / outbound message
    wa_cost = total_out_msgs * 0.12
    total_cost = round(total_llm_cost + wa_cost, 4)
    cost_per_rescue = round(total_cost / rescued, 2) if rescued > 0 else 0.0
    rescue_rate = round((rescued / total_convs) * 100, 1) if total_convs > 0 else 0.0

    return {
        "total_ndrs": total_ndrs,
        "total_conversations": total_convs,
        "rescued": rescued,
        "rto": rto_count,
        "opted_out": opt_out_count,
        "handoff_ops": handoff_count,
        "rescue_rate_pct": rescue_rate,
        "llm_cost_inr": round(total_llm_cost, 4),
        "wa_cost_inr": round(wa_cost, 2),
        "total_cost_inr": total_cost,
        "cost_per_rescued_inr": cost_per_rescue,
    }


@router.get("/conversations")
def ops_list_conversations(
    state: str | None = None,
    language: str | None = None,
    reason_code: str | None = None,
    human_takeover: bool | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
    _: None = Depends(require_ops_auth),
):
    query = db.query(Conversation, NdrEvent).join(
        NdrEvent,
        (Conversation.tenant_id == NdrEvent.tenant_id) & (Conversation.ndr_id == NdrEvent.ndr_id),
    )
    if state:
        query = query.filter(Conversation.state == state)
    if language:
        query = query.filter(Conversation.language == language)
    if reason_code:
        query = query.filter(NdrEvent.reason_code == reason_code)
    if human_takeover is not None:
        query = query.filter(Conversation.human_takeover.is_(human_takeover))
    if q:
        like = f"%{q}%"
        query = query.filter((Conversation.awb.ilike(like)) | (NdrEvent.brand.ilike(like)))

    rows = query.order_by(Conversation.updated_at.desc()).limit(200).all()
    out = []
    for conv, ndr in rows:
        intent = (
            db.query(TmsWriteIntent)
            .filter(TmsWriteIntent.conversation_id == conv.id)
            .order_by(TmsWriteIntent.id.desc())
            .first()
        )
        out.append({
            "id": conv.id,
            "awb": conv.awb,
            "ndr_id": conv.ndr_id,
            "brand": ndr.brand,
            "reason_code": ndr.reason_code,
            "cod_amount": ndr.cod_amount,
            "state": conv.state,
            "language": conv.language,
            "human_takeover": conv.human_takeover,
            "closed_reason": conv.closed_reason,
            "tms_action": intent.action if intent else None,
            "tms_status": intent.status if intent else None,
            "updated_at": conv.updated_at.isoformat() if conv.updated_at else None,
        })
    return {"items": out}


@router.get("/conversations/{conversation_id}")
def ops_get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(require_ops_auth),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Not found")
    ndr = (
        db.query(NdrEvent)
        .filter(NdrEvent.tenant_id == conv.tenant_id, NdrEvent.ndr_id == conv.ndr_id)
        .first()
    )
    msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.id.asc())
        .all()
    )
    intents = (
        db.query(TmsWriteIntent)
        .filter(TmsWriteIntent.conversation_id == conv.id)
        .order_by(TmsWriteIntent.id.asc())
        .all()
    )
    return {
        "conversation": {
            "id": conv.id,
            "awb": conv.awb,
            "ndr_id": conv.ndr_id,
            "state": conv.state,
            "language": conv.language,
            "human_takeover": conv.human_takeover,
            "taken_over_by": conv.taken_over_by,
            "closed_reason": conv.closed_reason,
            "draft_slots": conv.draft_slots,
            "llm_cost_inr": float(conv.llm_cost_inr or 0),
        },
        "ndr": {
            "brand": ndr.brand if ndr else None,
            "reason_code": ndr.reason_code if ndr else None,
            "courier_remark": ndr.courier_remark if ndr else None,
            "cod_amount": ndr.cod_amount if ndr else 0,
            "city": ndr.orig_city if ndr else None,
            "pincode": ndr.orig_pincode if ndr else None,
        },
        "messages": [
            {
                "id": m.id,
                "direction": m.direction,
                "sender": m.sender,
                "text": m.raw_text,
                "intent": m.intent,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in msgs
        ],
        "tms_writes": [
            {
                "id": it.id,
                "action": it.action,
                "status": it.status,
                "attempts": it.attempts,
                "payload": it.payload,
                "last_error": it.last_error,
                "confirmed_at": it.confirmed_at.isoformat() if it.confirmed_at else None,
            }
            for it in intents
        ],
    }


@router.post("/conversations/{conversation_id}/takeover")
def ops_takeover(
    conversation_id: str,
    body: TakeoverReq,
    db: Session = Depends(get_db),
    _: None = Depends(require_ops_auth),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Not found")
    conv.human_takeover = body.takeover
    conv.taken_over_by = body.actor if body.takeover else None
    db.add(AuditLog(
        tenant_id=conv.tenant_id,
        conversation_id=conv.id,
        actor=body.actor,
        action="takeover_on" if body.takeover else "takeover_off",
        meta={},
    ))
    db.commit()
    return {"human_takeover": conv.human_takeover, "taken_over_by": conv.taken_over_by}


@router.post("/conversations/{conversation_id}/reply")
def ops_human_reply(
    conversation_id: str,
    body: HumanReplyReq,
    db: Session = Depends(get_db),
    _: None = Depends(require_ops_auth),
):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Not found")
    conv.human_takeover = True
    conv.taken_over_by = body.actor
    masked = mask_pii(body.text)
    db.add(Message(
        conversation_id=conv.id,
        direction="out",
        sender="human",
        raw_text=body.text,
        masked_text=masked,
    ))
    db.add(AuditLog(
        tenant_id=conv.tenant_id,
        conversation_id=conv.id,
        actor=body.actor,
        action="human_reply",
        meta={},
    ))
    db.commit()
    return {"status": "sent"}


@router.post("/poll")
async def ops_trigger_poll(
    db: Session = Depends(get_db),
    _: None = Depends(require_ops_auth),
):
    api_key = get_settings().tms_api_key
    if not api_key:
        raise HTTPException(status_code=400, detail="TMS_API_KEY not configured")
    count = await poll_open_ndrs(db, TmsClient(), api_key, max_pages=1)
    return {"polled": count}
