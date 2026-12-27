from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.engine.service import handle_customer_message, start_conversation
from app.models import Conversation, Message
from app.tms.client import TmsClient

router = APIRouter(prefix="/api/chat", tags=["chat"])

_chat_keys: dict[str, str] = {}


def _get_tms(request: Request) -> TmsClient:
    return getattr(request.app.state, "tms_client", None) or TmsClient()


class StartChatReq(BaseModel):
    awb: str
    tms_api_key: str | None = None


class ChatMsgReq(BaseModel):
    text: str


@router.post("/start")
async def chat_start(body: StartChatReq, request: Request, db: Session = Depends(get_db)):
    api_key = body.tms_api_key or get_settings().tms_api_key
    if not api_key:
        raise HTTPException(status_code=400, detail="Missing tms_api_key")
    tms = _get_tms(request)
    try:
        conv, msgs = await start_conversation(db, tms, api_key, body.awb, channel="live")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    _chat_keys[conv.id] = api_key
    return {"conversation_id": conv.id, "messages": [{"text": m} for m in msgs]}


@router.post("/{conversation_id}/messages")
async def chat_message(
    conversation_id: str, body: ChatMsgReq, request: Request, db: Session = Depends(get_db)
):
    api_key = _chat_keys.get(conversation_id) or get_settings().tms_api_key
    if not api_key:
        raise HTTPException(status_code=400, detail="Missing tms_api_key")
    tms = _get_tms(request)
    try:
        msgs = await handle_customer_message(db, tms, api_key, conversation_id, body.text)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"messages": [{"text": m} for m in msgs]}


@router.get("/{conversation_id}")
def chat_history(conversation_id: str, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.id.asc())
        .all()
    )
    return {
        "conversation_id": conv.id,
        "state": conv.state,
        "human_takeover": conv.human_takeover,
        "messages": [
            {"id": m.id, "direction": m.direction, "sender": m.sender, "text": m.raw_text}
            for m in msgs
        ],
    }
