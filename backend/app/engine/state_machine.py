from datetime import datetime, timezone
from typing import Any
from sqlalchemy.orm import Session

from app.engine.address_parser import parse_address_locally
from app.engine.dates import available_options, parse_date_slot_from_text, validate_date_and_slot
from app.engine.llm import classify_with_gemini
from app.engine.normalize import detect_language, normalize_text
from app.engine.pii import mask_pii
from app.engine.rules import check_deterministic_rules
from app.engine.templates import render_template
from app.logging_filter import set_sensitive_terms
from app.models import Conversation, Message, NdrEvent, OptOut
from app.tms.client import TmsClient, TmsError


def _reason_text(reason: str, lang: str) -> str:
    texts = {
        "sunday": {
            "en": "we do not deliver on Sundays.",
            "hinglish": "Sunday ko delivery nahi hoti.",
            "hi": "रविवार को डिलीवरी नहीं होती है।",
            "ta": "ஞாயிற்றுக்கிழமை டெலிவரி இல்லை.",
        },
        "out_of_range": {
            "en": "that date is outside today to 3 days ahead.",
            "hinglish": "yeh date aaj se 3 din ki range ke bahar hai.",
            "hi": "यह तारीख आज से 3 दिन की सीमा से बाहर है।",
            "ta": "இந்த தேதி இன்று முதல் 3 நாட்களுக்குள் இல்லை.",
        },
        "slot_passed": {
            "en": "that time slot for today has already passed.",
            "hinglish": "aaj ka yeh slot nikal chuka hai.",
            "hi": "आज का यह स्लॉट समाप्त हो चुका है।",
            "ta": "இன்றைய இந்த நேரம் கடந்துவிட்டது.",
        },
        "missing_date": {
            "en": "please mention a date (today, tomorrow, or day after tomorrow).",
            "hinglish": "kripya date batayein (aaj, kal, ya parso).",
            "hi": "कृपया तारीख बताएं (आज, कल या परसों)।",
            "ta": "தயவுசெய்து தேதியை குறிப்பிடவும் (இன்று, நாளை, நாளை மறுநாள்).",
        },
        "missing_slot": {
            "en": "please also pick a slot (morning, afternoon, or evening).",
            "hinglish": "kripya slot bhi batayein (morning, afternoon, ya evening).",
            "hi": "कृपया स्लॉट भी चुनें (सुबह, दोपहर या शाम)।",
            "ta": "தயவுசெய்து நேரத்தையும் தேர்ந்தெடுக்கவும் (காலை, மதியம், மாலை).",
        },
    }
    return texts.get(reason, texts["out_of_range"]).get(lang, texts.get(reason, texts["out_of_range"])["en"])


def _format_options(opts: list[dict[str, str]]) -> str:
    return ", ".join(f"{o['date']} ({o['slot']})" for o in opts[:3])


async def process_customer_turn(
    db: Session,
    tms: TmsClient,
    api_key: str,
    conv: Conversation,
    ndr: NdrEvent,
    raw_text: str,
    *,
    ref_now: datetime | None = None,
) -> list[str]:
    # Register PII terms for log scrubbing during this request
    set_sensitive_terms([
        ndr.customer_name or "",
        ndr.customer_phone_raw or "",
        ndr.orig_line1 or "",
        ndr.orig_pincode or "",
    ])

    in_addr = conv.state == "COLLECT_ADDRESS"
    masked_in = mask_pii(
        raw_text,
        customer_name=ndr.customer_name,
        phone=ndr.customer_phone_raw,
        orig_line1=ndr.orig_line1,
        orig_city=ndr.orig_city,
        orig_pincode=ndr.orig_pincode,
        in_address_context=in_addr,
    )

    db.add(Message(
        conversation_id=conv.id,
        direction="in",
        sender="customer",
        raw_text=raw_text,
        masked_text=masked_in,
    ))
    db.commit()

    # Terminal / takeover gates -> zero writes, silent for OPTED_OUT & human_takeover
    if conv.human_takeover or conv.state == "OPTED_OUT":
        return []
    if conv.state in ("CLOSED_CONFIRMED", "CLOSED_ABUSIVE", "HANDOFF_OPS"):
        return []

    # Update language from substantive message
    lang = detect_language(raw_text, conv.language)
    conv.language = lang

    if conv.state == "REMINDED":
        conv.state = "OPEN"

    norm_raw = normalize_text(raw_text)
    rule = check_deterministic_rules(norm_raw, state=conv.state)

    # Check date/slot deterministically even if rule didn't fire yet
    day_off, slot_val, exp_date = parse_date_slot_from_text(norm_raw, ref_now=ref_now)
    has_date_or_slot = (day_off is not None) or (exp_date is not None) or (slot_val is not None)

    intent = rule.intent if rule else None
    if intent is None and has_date_or_slot:
        intent = "reattempt"

    # If still None and we're in COLLECT_ADDRESS, treat as address continuation
    if intent is None and conv.state == "COLLECT_ADDRESS":
        intent = "address"

    # Call Gemini ONLY when deterministic rules did not resolve
    if intent is None:
        history = [
            {"sender": m.sender, "masked_text": m.masked_text}
            for m in db.query(Message)
            .filter(Message.conversation_id == conv.id)
            .order_by(Message.id.asc())
            .all()
        ][:-1]
        llm_res, cost_inr = await classify_with_gemini(
            masked_in, state=conv.state, reason_code=ndr.reason_code, masked_history=history
        )
        conv.llm_cost_inr = float(conv.llm_cost_inr or 0) + cost_inr
        if llm_res:
            intent = llm_res.intent
            if day_off is None and llm_res.day_offset is not None:
                day_off = llm_res.day_offset
            if slot_val is None and llm_res.slot is not None:
                slot_val = llm_res.slot
        else:
            intent = "unclear"

    replies: list[str] = []

    def _emit(tpl_key: str, **kw: Any) -> None:
        txt = render_template(tpl_key, lang, **kw)
        replies.append(txt)
        masked_out = mask_pii(
            txt,
            customer_name=ndr.customer_name,
            phone=ndr.customer_phone_raw,
            orig_line1=ndr.orig_line1,
            orig_city=ndr.orig_city,
            orig_pincode=ndr.orig_pincode,
            in_address_context=("address" in tpl_key),
        )
        db.add(Message(
            conversation_id=conv.id,
            direction="out",
            sender="agent",
            raw_text=txt,
            masked_text=masked_out,
            template_key=tpl_key,
            intent=intent,
        ))

    # --- Dispatch transitions ---
    if intent == "stop":
        conv.state = "OPTED_OUT"
        conv.closed_at = datetime.now(timezone.utc)
        conv.closed_reason = "opt_out"
        if not db.query(OptOut).filter(OptOut.tenant_id == ndr.tenant_id, OptOut.phone_hash == ndr.customer_phone_hash).first():
            db.add(OptOut(tenant_id=ndr.tenant_id, phone_hash=ndr.customer_phone_hash, source_ndr_id=ndr.ndr_id))
        await tms.execute_write(
            db, api_key, tenant_id=ndr.tenant_id, ndr_id=ndr.ndr_id, awb=ndr.awb,
            conversation_id=conv.id, action="opt-out", payload={},
        )
        _emit("opt_out_confirmed")
        db.commit()
        return replies

    if intent == "abuse":
        conv.state = "CLOSED_ABUSIVE"
        conv.closed_at = datetime.now(timezone.utc)
        conv.closed_reason = "abuse"
        _emit("close_politely", awb=ndr.awb)
        db.commit()
        return replies

    if intent == "discount_refund":
        _emit("no_promise")
        db.commit()
        return replies

    if intent == "off_topic":
        _emit("redirect", brand=ndr.brand or "Dellivery", awb=ndr.awb)
        db.commit()
        return replies

    # Confirmation handling
    if conv.state == "AWAITING_CONFIRM":
        if intent == "confirm":
            draft = dict(conv.draft_slots or {})
            action_type = draft.get("action")
            if action_type == "reattempt":
                payload = {"date": draft["date"], "slot": draft["slot"], "note": "Customer confirmed via chat"}
                res = await tms.execute_write(
                    db, api_key, tenant_id=ndr.tenant_id, ndr_id=ndr.ndr_id, awb=ndr.awb,
                    conversation_id=conv.id, action="reattempt", payload=payload,
                )
                conv.state = "CLOSED_CONFIRMED"
                conv.closed_at = datetime.now(timezone.utc)
                conv.closed_reason = "reattempt"
                if res.confirmed:
                    _emit("done_reattempt", awb=ndr.awb, date=draft["date"], slot=draft["slot"])
                else:
                    _emit("queued_pending", awb=ndr.awb)
            elif action_type == "address":
                addr_payload = {
                    "line1": draft["line1"],
                    "landmark": draft["landmark"],
                    "city": draft.get("city") or ndr.orig_city or "",
                    "pincode": draft["pincode"],
                }
                res = await tms.execute_write(
                    db, api_key, tenant_id=ndr.tenant_id, ndr_id=ndr.ndr_id, awb=ndr.awb,
                    conversation_id=conv.id, action="address", payload=addr_payload,
                )
                # Also write reattempt ONLY if customer also explicitly provided a valid slot
                if draft.get("also_reattempt_date") and draft.get("also_reattempt_slot"):
                    await tms.execute_write(
                        db, api_key, tenant_id=ndr.tenant_id, ndr_id=ndr.ndr_id, awb=ndr.awb,
                        conversation_id=conv.id, action="reattempt",
                        payload={
                            "date": draft["also_reattempt_date"],
                            "slot": draft["also_reattempt_slot"],
                            "note": "Customer provided slot with address",
                        },
                    )
                conv.state = "CLOSED_CONFIRMED"
                conv.closed_at = datetime.now(timezone.utc)
                conv.closed_reason = "address"
                if res.confirmed:
                    _emit("done_address", awb=ndr.awb, pincode=draft["pincode"])
                else:
                    _emit("queued_pending", awb=ndr.awb)
            elif action_type == "prepaid":
                res = await tms.execute_write(
                    db, api_key, tenant_id=ndr.tenant_id, ndr_id=ndr.ndr_id, awb=ndr.awb,
                    conversation_id=conv.id, action="payment-mode", payload={"mode": "prepaid"},
                )
                conv.state = "CLOSED_CONFIRMED"
                conv.closed_at = datetime.now(timezone.utc)
                conv.closed_reason = "prepaid"
                if res.confirmed:
                    link = (res.response or {}).get("payment_link") or f"https://pay.dellivery.example/{ndr.awb}"
                    _emit("done_prepaid", awb=ndr.awb, payment_link=link)
                else:
                    _emit("queued_pending", awb=ndr.awb)
            elif action_type == "rto":
                res = await tms.execute_write(
                    db, api_key, tenant_id=ndr.tenant_id, ndr_id=ndr.ndr_id, awb=ndr.awb,
                    conversation_id=conv.id, action="rto", payload={"reason": "Customer confirmed return"},
                )
                conv.state = "CLOSED_CONFIRMED"
                conv.closed_at = datetime.now(timezone.utc)
                conv.closed_reason = "rto"
                if res.confirmed:
                    _emit("done_rto", awb=ndr.awb)
                else:
                    _emit("queued_pending", awb=ndr.awb)
            db.commit()
            return replies

        if intent == "deny":
            conv.state = "OPEN"
            conv.draft_slots = {}
            _emit("ask_options_after_no")
            db.commit()
            return replies

    # New or updated proposals
    if intent == "prepaid":
        conv.draft_slots = {"action": "prepaid"}
        conv.state = "AWAITING_CONFIRM"
        conv.unclear_count = 0
        _emit("confirm_prepaid", awb=ndr.awb, cod_amount=ndr.cod_amount)
        db.commit()
        return replies

    if intent == "rto":
        conv.draft_slots = {"action": "rto"}
        conv.state = "AWAITING_CONFIRM"
        conv.unclear_count = 0
        _emit("confirm_rto", awb=ndr.awb)
        db.commit()
        return replies

    if intent == "address":
        parsed = parse_address_locally(norm_raw)
        draft = dict(conv.draft_slots or {})
        if draft.get("action") != "address":
            draft = {"action": "address", "city": ndr.orig_city or ""}

        if parsed.line1:
            draft["line1"] = parsed.line1
        if parsed.landmark:
            draft["landmark"] = parsed.landmark

        # Pincode validation: 5 digits -> reject; 6 digits -> check TMS serviceability
        if parsed.has_5digit_pin:
            draft.pop("pincode", None)
            conv.draft_slots = draft
            conv.state = "COLLECT_ADDRESS"
            _emit("bad_pincode")
            db.commit()
            return replies

        if parsed.pincode and len(parsed.pincode) == 6:
            try:
                p_res = await tms.check_pincode(api_key, parsed.pincode, priority=0)
                if not (p_res.get("valid") and p_res.get("serviceable")):
                    draft.pop("pincode", None)
                    conv.draft_slots = draft
                    conv.state = "COLLECT_ADDRESS"
                    _emit("bad_pincode")
                    db.commit()
                    return replies
                draft["pincode"] = parsed.pincode
            except TmsError:
                draft.pop("pincode", None)
                conv.draft_slots = draft
                conv.state = "COLLECT_ADDRESS"
                _emit("bad_pincode")
                db.commit()
                return replies

        # Check if customer also gave a valid slot in the same message
        if has_date_or_slot:
            ds = validate_date_and_slot(day_off, slot_val, explicit_date=exp_date, ref_now=ref_now)
            if ds.valid:
                draft["also_reattempt_date"] = ds.date_str
                draft["also_reattempt_slot"] = ds.slot

        conv.draft_slots = draft
        if draft.get("line1") and draft.get("landmark") and draft.get("pincode"):
            conv.state = "AWAITING_CONFIRM"
            conv.unclear_count = 0
            _emit(
                "confirm_address",
                awb=ndr.awb,
                line1=draft["line1"],
                landmark=draft["landmark"],
                city=draft.get("city") or ndr.orig_city or "",
                pincode=draft["pincode"],
            )
        else:
            conv.state = "COLLECT_ADDRESS"
            _emit("ask_address_fields")
        db.commit()
        return replies

    if intent == "reattempt":
        draft = dict(conv.draft_slots or {})
        # If customer is correcting only slot or only date in AWAITING_CONFIRM, merge with draft
        if conv.state == "AWAITING_CONFIRM" and draft.get("action") == "reattempt":
            if day_off is None and exp_date is None and draft.get("day_offset") is not None:
                day_off = draft.get("day_offset")
            if slot_val is None and draft.get("slot"):
                slot_val = draft.get("slot")

        ds = validate_date_and_slot(day_off, slot_val, explicit_date=exp_date, ref_now=ref_now)
        if not ds.valid:
            opts = _format_options(ds.valid_options or available_options(ref_now))
            _emit("invalid_date_slot", reason_text=_reason_text(ds.error_reason or "out_of_range", lang), options=opts)
            db.commit()
            return replies

        conv.draft_slots = {
            "action": "reattempt",
            "date": ds.date_str,
            "day_offset": ds.day_offset,
            "slot": ds.slot,
        }
        conv.state = "AWAITING_CONFIRM"
        conv.unclear_count = 0
        _emit("confirm_reattempt", awb=ndr.awb, date=ds.date_str, slot=ds.slot)
        db.commit()
        return replies

    # Fallback: unclear
    conv.unclear_count = (conv.unclear_count or 0) + 1
    if conv.unclear_count >= 2:
        conv.state = "HANDOFF_OPS"
        conv.human_takeover = True
        _emit("handoff_ops", awb=ndr.awb)
    else:
        _emit("ask_clarify")
    db.commit()
    return replies
