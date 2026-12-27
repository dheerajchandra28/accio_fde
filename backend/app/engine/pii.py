import re
from app.engine.normalize import normalize_digits

_PHONE_RE = re.compile(r"(?:\+?91[\s\-]?)?[6-9]\d{9}\b")
_PIN_RE = re.compile(r"\b\d{5,6}\b")
_ADDRESS_MARKERS_RE = re.compile(
    r"\b(?:flat|house|h\.?\s*no|plot|sector|lane|street|road|rd|cross|nagar|colony|apartments?|apts?|"
    r"phase|stage|block|floor|tower|enclave|extension|extn|vihar|marg|near|opp(?:osite)?|behind|landmark|"
    r"pincode|pin|ke\s+paas|paas|bagal)\b|के\s*पास|पता|पिनकोड|அருகில்|முகவரி|பின்கோடு",
    re.IGNORECASE,
)


def mask_pii(
    text: str,
    *,
    customer_name: str | None = None,
    phone: str | None = None,
    orig_line1: str | None = None,
    orig_city: str | None = None,
    orig_pincode: str | None = None,
    in_address_context: bool = False,
) -> str:
    """Mask customer names, phones, addresses, and pincodes before any LLM call or log."""
    if not text:
        return text

    out = normalize_digits(text)

    if phone:
        out = out.replace(phone, "<PHONE>")
    if customer_name and len(customer_name.strip()) >= 2:
        out = re.sub(re.escape(customer_name.strip()), "<CUSTOMER_NAME>", out, flags=re.IGNORECASE)
    if orig_line1 and len(orig_line1.strip()) >= 4:
        out = re.sub(re.escape(orig_line1.strip()), "<ADDRESS>", out, flags=re.IGNORECASE)
    if orig_pincode:
        out = out.replace(orig_pincode, "<PINCODE>")

    # Mask phones
    out = _PHONE_RE.sub("<PHONE>", out)

    # Mask 5-6 digit pincodes
    out = _PIN_RE.sub("<PINCODE>", out)

    # Fail-closed address masking: if in address collection or address markers appear, mask address-like span
    if in_address_context or _ADDRESS_MARKERS_RE.search(out):
        # Preserve high-level intent words if needed, but mask comma-separated / street segments
        if orig_city and len(orig_city) >= 3:
            out = re.sub(rf"\b{re.escape(orig_city)}\b", "<CITY>", out, flags=re.IGNORECASE)
        # Replace detailed address clauses while keeping basic framing
        if "," in out or _ADDRESS_MARKERS_RE.search(out):
            # Keep short prefix before colon or replace whole address body
            out = re.sub(
                r"(?:flat|house|h\.?\s*no|plot|b-\d+|\d+[,/]\s*[A-Za-z]).*?(?=(?:<PINCODE>|$))",
                "<ADDRESS> ",
                out,
                flags=re.IGNORECASE,
            )
            if in_address_context and "<ADDRESS>" not in out and len(out.split()) >= 2:
                out = "<ADDRESS>"

    return re.sub(r"\s+", " ", out).strip()
