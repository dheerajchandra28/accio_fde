# Architecture — Dellivery NDR Rescue

## System Overview

```mermaid
flowchart LR
    C[Customer / Eval Harness] --> API[FastAPI + React Static]
    OPS[Ops Console] -->|Password Auth| API
    API --> DET[Deterministic Pre-Checks<br/>Indic digits, STOP, abuse, IST dates, local addr parser]
    DET --> PII[PII Masking & Redacting Log Filter]
    PII -->|Masked Only| LLM[Gemini Flash Adapter]
    DET --> SM[Explicit State Machine]
    LLM --> SM
    SM --> TPL[Reviewed Templates: en / hinglish / hi / ta]
    SM --> DB[(Postgres / SQLite)]
    SM --> TMS[Rate-Limited Idempotent TMS Client + GET Reconciler]
    TMS --> EXT[Dellivery TMS API]
```

## Key Components
- **API & Eval Hooks (`backend/app/routes/`):**
  - `eval.py`: `/api/eval/conversations` and `/api/eval/conversations/{id}/messages` (gated by `ENABLE_EVAL_HOOKS=true`), sharing the exact same engine as live chat.
  - `ops.py`: Password-protected Ops Console API (`/api/ops/login`, `/metrics`, `/conversations`, `/takeover`, `/reply`, `/poll`).
  - `chat.py`: WhatsApp-style customer chat simulator endpoints (`/api/chat/*`).
  - `webhooks.py`: `/api/webhooks/tms` bonus NDR ingestion deduped by `ndr_id`.
- **Core Engine (`backend/app/engine/`):**
  - `normalize.py`, `dates.py`, `address_parser.py`, `rules.py`: Deterministic pre-checks (Indic digit normalization, IST `0..+3` day & non-Sunday slot validation, `"kal nahi, parso"` negation handling, local address/pincode extraction, `STOP` vs mid-sentence `"stop"` distinction).
  - `pii.py` & `logging_filter.py`: Masks names, phones, addresses, pincodes, and API keys before any LLM call or log line.
  - `llm.py`: Schema-validated `gemini-3.5-flash` JSON classifier with timeout and rules fallback.
  - `state_machine.py` & `templates.py`: Code-driven transitions and reviewed templates in `en`, `hinglish`, `hi`, and `ta` (zero free-generated text, zero refund/discount promises).
- **TMS Client (`backend/app/tms/`):**
  - `limiter.py`: Per-key sliding-window rate limiter (≤28 req/min) where customer-facing `P0` calls outrank `P2` background polling.
  - `client.py`: Persist-before-write `tms_write_intents` with deterministic `Idempotency-Key`, exponential backoff + `Retry-After`, and `GET /v1/shipments/{awb}` reconciliation on lost responses.
  - `models.py`: Partial unique index `uq_active_reattempt_per_ndr` preventing duplicate reattempt bookings across retries or concurrent conversations.
- **Frontend (`frontend/src/App.tsx`):** React + Vite + Tailwind Ops Console (metrics including `₹`/rescued shipment, filters, transcript + TMS write timeline, takeover) and WhatsApp-style customer chat.
- **Vercel Deployment (`vercel.json`, `api/index.py`):** Serves `frontend/dist` as static assets and routes `/api/*` and `/health` to FastAPI via `VercelPathMiddleware`.
