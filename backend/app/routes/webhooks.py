from typing import Any
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.tms.client import get_or_create_tenant
from app.tms.poller import upsert_ndr_event

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/tms")
def tms_webhook(
    payload: dict[str, Any],
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    api_key = get_settings().tms_api_key
    if authorization and authorization.lower().startswith("bearer "):
        api_key = authorization.split(" ", 1)[1].strip()
    if not api_key:
        raise HTTPException(status_code=400, detail="No tenant key configured")
    event = payload.get("data") or payload.get("event") or payload
    if not isinstance(event, dict) or "ndr_id" not in event or "awb" not in event:
        raise HTTPException(status_code=422, detail="Invalid NDR webhook payload")
    tenant = get_or_create_tenant(db, api_key)
    ndr = upsert_ndr_event(db, tenant.id, event)
    return {"status": "ok", "ndr_id": ndr.ndr_id}
