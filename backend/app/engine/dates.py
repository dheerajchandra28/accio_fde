from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import re

IST = ZoneInfo("Asia/Kolkata")

SLOT_WINDOWS = {
    "morning": (9, 12),
    "afternoon": (12, 16),
    "evening": (16, 20),
}


@dataclass
class DateSlotResult:
    valid: bool
    date_str: str | None = None
    day_offset: int | None = None
    slot: str | None = None
    error_reason: str | None = None  # sunday | out_of_range | slot_passed | missing_date | missing_slot
    valid_options: list[dict[str, str]] | None = None


def now_ist(override_now: datetime | None = None) -> datetime:
    if override_now is not None:
        return override_now.astimezone(IST) if override_now.tzinfo else override_now.replace(tzinfo=IST)
    return datetime.now(IST)


def available_options(ref_now: datetime | None = None, limit: int = 4) -> list[dict[str, str]]:
    now = now_ist(ref_now)
    opts: list[dict[str, str]] = []
    for offset in range(0, 4):
        d = (now + timedelta(days=offset)).date()
        if d.weekday() == 6:  # Sunday
            continue
        for slot, (_, end_h) in SLOT_WINDOWS.items():
            if offset == 0 and now.hour >= end_h:
                continue
            opts.append({"date": d.isoformat(), "slot": slot})
            if len(opts) >= limit:
                return opts
    return opts


def validate_date_and_slot(
    day_offset: int | None,
    slot: str | None,
    *,
    explicit_date: str | None = None,
    ref_now: datetime | None = None,
) -> DateSlotResult:
    now = now_ist(ref_now)
    today = now.date()

    target_date = None
    if explicit_date:
        try:
            target_date = datetime.strptime(explicit_date, "%Y-%m-%d").date()
            day_offset = (target_date - today).days
        except ValueError:
            return DateSlotResult(valid=False, error_reason="out_of_range", valid_options=available_options(now))
    elif day_offset is not None:
        target_date = today + timedelta(days=day_offset)

    if target_date is None:
        return DateSlotResult(valid=False, slot=slot, error_reason="missing_date", valid_options=available_options(now))

    if day_offset is not None and (day_offset < 0 or day_offset > 3):
        return DateSlotResult(
            valid=False, date_str=target_date.isoformat(), day_offset=day_offset, slot=slot,
            error_reason="out_of_range", valid_options=available_options(now),
        )

    if target_date.weekday() == 6:
        return DateSlotResult(
            valid=False, date_str=target_date.isoformat(), day_offset=day_offset, slot=slot,
            error_reason="sunday", valid_options=available_options(now),
        )

    if not slot or slot not in SLOT_WINDOWS:
        return DateSlotResult(
            valid=False, date_str=target_date.isoformat(), day_offset=day_offset, slot=slot,
            error_reason="missing_slot", valid_options=available_options(now),
        )

    _, end_h = SLOT_WINDOWS[slot]
    if day_offset == 0 and now.hour >= end_h:
        return DateSlotResult(
            valid=False, date_str=target_date.isoformat(), day_offset=day_offset, slot=slot,
            error_reason="slot_passed", valid_options=available_options(now),
        )

    return DateSlotResult(valid=True, date_str=target_date.isoformat(), day_offset=day_offset, slot=slot)


# Negation-aware extraction: "kal nahi, parso" -> ignore "kal", keep "parso"
_NEGATED_DAY_RE = re.compile(
    r"(?:today|aaj|आज|இன்று|tomorrow|kal|कल|நாளை|sunday|रविवार|ஞாயிறு)\s*(?:nahi|nhi|not|mat|नहीं|मत|வேண்டாம்|இல்லை)",
    re.IGNORECASE,
)
_NEGATED_PREFIX_RE = re.compile(
    r"(?:not|nahi)\s+(?:today|tomorrow|kal|aaj)",
    re.IGNORECASE,
)


def parse_date_slot_from_text(text: str, ref_now: datetime | None = None) -> tuple[int | None, str | None, str | None]:
    """Returns (day_offset, slot, explicit_date_str)."""
    now = now_ist(ref_now)
    cleaned = _NEGATED_DAY_RE.sub(" ", text)
    cleaned = _NEGATED_PREFIX_RE.sub(" ", cleaned)
    low = cleaned.lower()

    day_offset: int | None = None
    explicit_date: str | None = None

    # Check explicit YYYY-MM-DD
    m_iso = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", low)
    if m_iso:
        explicit_date = m_iso.group(1)

    if explicit_date is None:
        if any(k in low for k in ["day after tomorrow", "parso", "परसों", "परसो", "நாளை மறுநாள்", "மறுநாள்"]):
            day_offset = 2
        elif any(k in low for k in ["in 3 days", "3 days", "teen din", "तीन दिन", "3 நாள்"]):
            day_offset = 3
        elif any(k in low for k in ["tomorrow", "kal", "कल", "நாளை"]):
            day_offset = 1
        elif any(k in low for k in ["today", "aaj", "आज", "இன்று"]):
            day_offset = 0
        elif any(k in low for k in ["next week", "agle hafte", "अगले हफ्ते", "அடுத்த வாரம்", "in 5 days", "5 days", "in 4 days"]):
            day_offset = 5
        else:
            # Weekday names (e.g. "Sunday", "Monday")
            weekdays = {
                "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
                "friday": 4, "saturday": 5, "sunday": 6,
                "रविवार": 6, "ஞாயிறு": 6, "ஞாயிற்றுக்கிழமை": 6,
            }
            for name, wd in weekdays.items():
                if name in low:
                    diff = (wd - now.weekday()) % 7
                    if diff == 0 and wd == 6:
                        day_offset = 0
                    elif diff == 0:
                        diff = 7
                    day_offset = diff
                    break

    slot: str | None = None
    # Handle slot negation like "morning nahi evening"
    neg_slot = re.sub(r"(?:morning|subah|afternoon|dopahar|evening|shaam|காலை|மதியம்|மாலை)\s*(?:nahi|nhi|not|नहीं|இல்லை|வேண்டாம்)", " ", low)
    if any(k in neg_slot for k in ["morning", "subah", "सुबह", "सवेरे", "காலை"]):
        slot = "morning"
    elif any(k in neg_slot for k in ["afternoon", "dopahar", "दोपहर", "மதியம்", "பிற்பகல்"]):
        slot = "afternoon"
    elif any(k in neg_slot for k in ["evening", "shaam", "sham", "शाम", "மாலை"]):
        slot = "evening"

    return day_offset, slot, explicit_date
