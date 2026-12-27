import re
from dataclasses import dataclass
from app.engine.normalize import normalize_text

_PIN_RE = re.compile(r"\b(\d{5,6})\b")
_LANDMARK_PATTERNS = [
    re.compile(r"(?:landmark|near|opp(?:osite)?|behind)\s+([^,\n]+?)(?=\s*(?:,|\bpin(?:code)?\b|\d{5,6}|$))", re.IGNORECASE),
    re.compile(r"([^,\n]+?)\s+(?:ke\s+paas|के\s*पास|அருகில்)(?=\s|,|$)", re.IGNORECASE),
]
_PREFIX_STRIP = re.compile(
    r"^(?:the\s+address\s+is\s+wrong\.?|address\s+galat\s+hai\.?|house\s+no\.?\s+is\s+missing\.?|"
    r"ghar\s+ka\s+number\s+missing\s+tha\.?|full\s+address\s*:?|new\s+address\s*:?|"
    r"sorry\s*,?\s*(?:it\s+is)?|maaf\s+kijiye\s*,?|माफ़\s*कीजिए\s*,?|மன்னிக்கவும்\s*,?|"
    r"पता\s+गलत\s+है[।.]?|मेरा\s+पता\s*:?|புதிய\s+முகவரி\s*:?|முகவரி\s+தவறு[.|]?)\s*",
    re.IGNORECASE,
)
_PIN_TRAIL = re.compile(r",?\s*(?:pin(?:code)?|पिनकोड|பின்கோடு)?\s*[:\-]?\s*\d{5,6}(?:\s+(?:hai|है))?\s*$", re.IGNORECASE)


@dataclass
class ParsedAddress:
    line1: str | None = None
    landmark: str | None = None
    pincode: str | None = None
    has_5digit_pin: bool = False


def parse_address_locally(raw_text: str) -> ParsedAddress:
    txt = normalize_text(raw_text)
    pins = _PIN_RE.findall(txt)
    pincode = None
    has_5digit = False
    for p in reversed(pins):
        if len(p) == 6:
            pincode = p
            break
    if pincode is None and pins:
        # 5-digit invalid pincode
        pincode = pins[-1]
        has_5digit = len(pincode) == 5

    landmark = None
    work = _PREFIX_STRIP.sub("", txt).strip()
    work = _PIN_TRAIL.sub("", work).strip().rstrip(",").strip()

    for pat in _LANDMARK_PATTERNS:
        m = pat.search(work)
        if m:
            lm = m.group(1).strip(" ,.-:")
            # If landmark matched from start of string (e.g. "Flat 302, SBI ATM ke paas"), take last comma chunk
            if "," in lm:
                parts = [p.strip() for p in lm.split(",") if p.strip()]
                lm = parts[-1]
                # Remove only the landmark chunk from work
                work = work.replace(m.group(0), ", ".join(parts[:-1])).strip(" ,")
            else:
                work = (work[: m.start()] + " " + work[m.end() :]).strip(" ,")
            landmark = re.sub(r"^(?:landmark|near|opp(?:osite)?|behind)\s+", "", lm, flags=re.IGNORECASE).strip()
            break

    # Clean trailing landmark/pin prefixes from line1
    line1 = re.sub(r",?\s*(?:landmark|pin(?:code)?|पिनकोड|பின்கோடு)\s*$", "", work, flags=re.IGNORECASE).strip(" ,.")
    if len(line1) < 3:
        line1 = None

    return ParsedAddress(line1=line1, landmark=landmark, pincode=pincode, has_5digit_pin=has_5digit)
