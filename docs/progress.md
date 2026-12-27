# Build Progress

## Done
- Step 1: Skeleton (`FastAPI`, `/health`, Postgres/SQLite schema with `uq_active_reattempt_per_ndr`, `Dockerfile`, `docker-compose.yml`, `.env.example`, `.gitignore`). `test_health.py` passed.
- Step 2: TMS client (`docs/tms-notes.md` probed from live sandbox, `KeyedRateLimiter` with customer priority > poller, `TmsClient` with exponential backoff/jitter, `Idempotency-Key` + DB intent persistence + `GET /v1/shipments/{awb}` reconciliation, `poll_open_ndrs` pagination + dedupe). `test_tms_client.py` (4 chaos tests) passed.

## Left
- Step 3: Agent (state machine, PII masking, Gemini + rules fallback, templates in en/hinglish/hi/ta, eval hooks)
- Step 4: Evaluation (300 samples + 40 hard cases, PII leak tests)
- Step 5: Console + WhatsApp-style customer chat UI
- Step 6: Docs (`docs/discovery.md`, `README.md`, `docs/walkthrough.md`)
- Step 7: Live deployed verification

## Next Step
- Build Step 3: normalization, PII masking + redacting log filter, IST date rules, local address parser, deterministic rules, Gemini Flash adapter, state machine, 4-language templates, and `/api/eval/*` hooks.
