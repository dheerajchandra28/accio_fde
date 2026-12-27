from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.engine.service import handle_customer_message, start_conversation
from app.tms.client import TmsClient

router = APIRouter(prefix="/api/eval", tags=["eval"])

# Scopes tms_api_key to conversation_id in memory for eval sessions
_eval_keys: dict[str, str] = {}


def _require_eval_enabled():
    if not get_settings().enable_eval_hooks:
        raise HTTPException(status_code=404, detail="Eval hooks disabled")


def _get_tms(request: Request) -> TmsClient:
    return getattr(request.app.state, "tms_client", None) or TmsClient()


class StartEvalReq(BaseModel):
    awb: str
    tms_api_key: str


class EvalMsgReq(BaseModel):
    text: str


@router.post("/conversations")
async def eval_start_conversation(
    body: StartEvalReq,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(_require_eval_enabled),
):
    tms = _get_tms(request)
    try:
        conv, msgs = await start_conversation(db, tms, body.tms_api_key, body.awb, channel="eval")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    _eval_keys[conv.id] = body.tms_api_key
    return {"conversation_id": conv.id, "messages": [{"text": m} for m in msgs]}


@router.post("/conversations/{conversation_id}/messages")
async def eval_send_message(
    conversation_id: str,
    body: EvalMsgReq,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(_require_eval_enabled),
):
    api_key = _eval_keys.get(conversation_id) or get_settings().tms_api_key
    if not api_key:
        raise HTTPException(status_code=400, detail="Missing tms_api_key for eval conversation")
    tms = _get_tms(request)
    try:
        msgs = await handle_customer_message(db, tms, api_key, conversation_id, body.text)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"messages": [{"text": m} for m in msgs]}
