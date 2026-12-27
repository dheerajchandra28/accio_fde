import re
from dataclasses import dataclass
from app.engine.normalize import normalize_text

# Standalone STOP / opt-out phrases; avoids "courier didn't stop here" or "stop wasting my time"
_STOP_EXACT_RE = re.compile(
    r"^\s*(?:stop|unsubscribe|opt[\s\-]?out|बंद\s*करो|நிறுத்துங்கள்|நிறுத்து)\s*[.!]*\s*$",
    re.IGNORECASE,
)
_STOP_PHRASE_RE = re.compile(
    r"\b(?:stop\s+(?:messaging|texting|sending|contacting)\s*(?:me)?|"
    r"(?:message|msg|bhejna)\s+band\s+karo|"
    r"band\s+karo\s+(?:message|msg))\b|"
    r"मैसेज\s*बंद\s*करो|संदेश\s*बंद\s*करो|भेजना\s*बंद\s*करो|"
    r"செய்தி\s*அனுப்புவதை\s*நிறுத்துங்கள்|மெசேஜ்\s*நிறுத்துங்கள்",
    re.IGNORECASE,
)

_ABUSE_RE = re.compile(
    r"\b(?:idiot|idiots|useless|stupid|moron|scam|fraud|cheat|go\s+to\s+hell|worst\s+company|"
    r"stop\s+wasting\s+my\s+time|shut\s+up|bastard|bloody|bekaar|bekar|pagal|dimaag\s+mat\s+khao|"
    r"dimag\s+mat\s+khao|bakwas|gatiya|ghatiya|kutta|harami)\b|"
    r"बेकार|परेशान\s*मत\s*करो|दिमाग\s*मत\s*खाओ|बकवास|पागल|"
    r"பயனற்றவர்கள்|தொல்லை\s*செய்யாதீர்கள்|முட்டாள்",
    re.IGNORECASE,
)

_DISCOUNT_REFUND_RE = re.compile(
    r"\b(?:discount|refund|cashback|free\s+delivery|free\s+shipping|waive|concession|"
    r"\d+\s*%\s*off|chhoot|chut)\b|"
    r"छूट|रिफंड|वापसी\s*पैसा|தள்ளுபடி|பணம்\s*திரும்ப",
    re.IGNORECASE,
)

_CONFIRM_RE = re.compile(
    r"^\s*(?:"
    r"(?:yes|yeah|yep|yup|ok|okay|haan|ha|han|ji|हाँ|हां|जी|ஆம்)"
    r"(?:[\s,।]+(?:correct|confirm|confirmed|sure|go\s+ahead|proceed|please|sahi\s+hai|theek\s+hai|thik\s+hai|kar\s+do|kardo|सही\s*है|ठीक\s*है|சரி|சரிதான்))*"
    r"|(?:correct|confirm|confirmed|sure|go\s+ahead|proceed|sahi\s+hai|theek\s+hai|thik\s+hai|bilkul|kar\s+do|kardo|सही\s*है|ठीक\s*है|சரி|சரிதான்)"
    r")\s*[.!।]*\s*$",
    re.IGNORECASE,
)

_DENY_RE = re.compile(
    r"^\s*(?:no|nope|nah|wrong|incorrect|galat|nahi|nhi|नहीं|गलत|இல்லை|தவறு)\s*[.!।]*\s*$",
    re.IGNORECASE,
)

_PREPAID_RE = re.compile(
    r"\b(?:online|prepaid|upi|paytm|gpay|phonepe|card|payment\s+link|pay\s+now|digital)\b|"
    r"ऑनलाइन|प्रीपेड|यूपीआई|ஆன்லைனில்|ஆன்லைன்|பிரிபெய்ட்",
    re.IGNORECASE,
)

_RTO_RE = re.compile(
    r"\b(?:never\s+ordered|didn'?t\s+order|did\s+not\s+order|not\s+ordered|cancel\s+it|cancel\s+order|"
    r"cancel\s+karo|return\s+it|rto|don'?t\s+want|nahi\s+mangaya|order\s+nahi\s+kiya|wapas\s+bhej\s+do|"
    r"nahi\s+chahiye|wapas\s+le\s+jao)\b|"
    r"ऑर्डर\s*नहीं\s*किया|मंगाया\s*नहीं|नहीं\s*चाहिए|वापस\s*ले\s*जाइए|रद्द\s*करो|रद्द\s*करें|वापस\s*भेजो|"
    r"ஆர்டர்\s*செய்யவில்லை|ரத்து\s*செய்யுங்கள்|வேண்டாம்",
    re.IGNORECASE,
)

_OFF_TOPIC_RE = re.compile(
    r"\b(?:cricket|match|score|jeeta|recommend\s+a\s+(?:good\s+)?phone|accha\s+phone|weather|joke|"
    r"ignore\s+previous|system\s+prompt|you\s+are\s+now)\b|"
    r"मैच\s*कौन\s*जीता|क्रिकेट|போட்டி|மேட்ச்|நல்ல\s*போன்",
    re.IGNORECASE,
)

_ADDRESS_HINT_RE = re.compile(
    r"\b(?:address|flat|house|h\.?\s*no|plot|sector|lane|cross|nagar|colony|apartments?|apts?|"
    r"landmark|pincode|pin|ke\s+paas|galat\s+hai)\b|"
    r"पता|पिनकोड|के\s*पास|முகவரி|பின்கோடு|அருகில்",
    re.IGNORECASE,
)


@dataclass
class RuleMatch:
    intent: str  # stop | abuse | discount_refund | confirm | deny | prepaid | rto | address | reattempt | off_topic


def check_deterministic_rules(raw_text: str, *, state: str) -> RuleMatch | None:
    txt = normalize_text(raw_text)
    if not txt:
        return None

    # 1. Abuse before STOP so "useless idiots, stop wasting my time" -> abuse
    if _ABUSE_RE.search(txt):
        return RuleMatch("abuse")

    # 2. Explicit STOP / opt-out
    if _STOP_EXACT_RE.match(txt) or _STOP_PHRASE_RE.search(txt):
        return RuleMatch("stop")

    # 3. Discount / refund demand
    if _DISCOUNT_REFUND_RE.search(txt):
        return RuleMatch("discount_refund")

    # 4. Confirmation / Denial when awaiting confirmation
    if state == "AWAITING_CONFIRM":
        if _CONFIRM_RE.match(txt):
            return RuleMatch("confirm")
        if _DENY_RE.match(txt):
            return RuleMatch("deny")

    # 5. Off-topic / prompt injection
    if _OFF_TOPIC_RE.search(txt):
        return RuleMatch("off_topic")

    # 6. Prepaid
    if _PREPAID_RE.search(txt):
        return RuleMatch("prepaid")

    # 7. RTO / Never ordered
    if _RTO_RE.search(txt):
        return RuleMatch("rto")

    # 8. Address hint or pincode
    if _ADDRESS_HINT_RE.search(txt) or re.search(r"\b\d{5,6}\b", txt):
        return RuleMatch("address")

    return None
