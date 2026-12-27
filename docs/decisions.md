# Architecture & Trade-off Decisions

- **SQLAlchemy 2.0 + Postgres (SQLite for fast unit tests):** Keeps schema portable while enforcing `at most one active reattempt per NDR` via a partial unique index (`uq_active_reattempt_per_ndr`) supported by both Postgres and SQLite.
- **Direct `httpx` client for Gemini & TMS:** Avoids SDK version churn on Python 3.14 and lets us inspect/test every outbound JSON payload for PII leaks.
- **Deterministic pre-checks before LLM:** Rules handle STOP, abuse, pincode format, Indic digits, and simple confirmations first so rate limits or LLM outages never break core safety.
