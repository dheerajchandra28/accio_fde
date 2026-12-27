import logging
import re
from contextvars import ContextVar

_sensitive_terms: ContextVar[tuple[str, ...]] = ContextVar("sensitive_terms", default=())

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_APIKEY_RE = re.compile(r"((?:api_key|tms_api_key|key)=)[^\s&\"']+", re.IGNORECASE)
_PHONE_RE = re.compile(r"(?:\+91[\s\-]?)?[6-9]\d{9}\b")
_PIN_CONTEXT_RE = re.compile(r"((?:pin(?:code)?|पिनकोड|பின்கோடு)\s*[:\-]?\s*)\d{5,6}", re.IGNORECASE)


def set_sensitive_terms(terms: list[str]) -> None:
    cleaned = tuple(t.strip() for t in terms if t and len(t.strip()) >= 3)
    _sensitive_terms.set(cleaned)


def redact_log_text(text: str) -> str:
    if not text:
        return text
    out = _BEARER_RE.sub(r"\1<REDACTED_KEY>", text)
    out = _APIKEY_RE.sub(r"\1<REDACTED_KEY>", out)
    out = _PHONE_RE.sub("<PHONE>", out)
    out = _PIN_CONTEXT_RE.sub(r"\1<PINCODE>", out)
    for term in _sensitive_terms.get():
        if term in out:
            out = out.replace(term, "<PII>")
    return out


class RedactingLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_log_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_log_text(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_log_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def install_redacting_log_filter() -> None:
    root = logging.getLogger()
    if not any(isinstance(f, RedactingLogFilter) for f in root.filters):
        root.addFilter(RedactingLogFilter())
