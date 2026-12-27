import re

_INDIC_DIGIT_MAP = str.maketrans(
    "०१२३४५६७८९௦௧௨௩௪௫௬௭௮௯",
    "01234567890123456789",
)

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
_HINGLISH_MARKERS = re.compile(
    r"\b(haan|ha|nahi|nhi|kal|parso|aaj|subah|shaam|dopahar|ghar|paas|ke\s+paas|"
    r"theek|thik|sahi|galat|bhejo|bhejna|band|karo|kijiye|mera|main|mujhe|aap|"
    r"kya|kyun|paisa|paise|cash|nahi\s+tha|online\s+kar|chahiye|chhahiye|le\s+lunga|"
    r"dimaag|bekaar|pagal|batao|jeeta|kaun|pata|jagah|dukaan)\b",
    re.IGNORECASE,
)

_TRIVIAL_TOKENS = {
    "ok", "okay", "k", "yes", "yeah", "yep", "no", "nope", "haan", "ha", "han",
    "nahi", "nhi", "stop", "thanks", "thank you", "ty", "correct", "sahi", "theek",
    "हाँ", "हां", "नहीं", "जी", "ठीक", "सही", "ஆம்", "சரி", "இல்லை", "நிறுத்துங்கள்",
}


def normalize_digits(text: str) -> str:
    return (text or "").translate(_INDIC_DIGIT_MAP)


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", normalize_digits(text)).strip()


def is_trivial_message(text: str) -> bool:
    cleaned = re.sub(r"[^\w\s\u0900-\u097F\u0B80-\u0BFF]", "", normalize_text(text)).strip().lower()
    if not cleaned:
        return True
    if cleaned in _TRIVIAL_TOKENS:
        return True
    # Bare pincode or bare 1-2 word confirmation
    if re.fullmatch(r"\d{4,6}", cleaned):
        return True
    return False


def detect_language(text: str, current_lang: str) -> str:
    """Detect language from substantive customer message; trivial messages keep current_lang."""
    if is_trivial_message(text):
        return current_lang if current_lang != "bilingual" else "en"
    if _TAMIL_RE.search(text):
        return "ta"
    if _DEVANAGARI_RE.search(text):
        return "hi"
    if _HINGLISH_MARKERS.search(text):
        return "hinglish"
    # Pure ASCII without Hinglish markers -> English
    if re.search(r"[A-Za-z]{2,}", text):
        return "en"
    return current_lang if current_lang != "bilingual" else "en"
