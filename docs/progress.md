# Build Progress

## Done
- Step 1: Skeleton (`FastAPI`, `/health`, DB schema, `Dockerfile`, `docker-compose.yml`, `.env.example`, `.gitignore`).
- Step 2: TMS client (`docs/tms-notes.md`, rate limiter, retries, idempotency + reconciliation, poller, 4 chaos tests).
- Step 3: Agent (`normalize.py`, `dates.py`, `pii.py`, `address_parser.py`, `rules.py`, `llm.py` Gemini Flash adapter + fallback, `templates.py` in en/hinglish/hi/ta, `state_machine.py`, `service.py`, `logging_filter.py`, `/api/eval/*` + `/api/webhooks/tms`). 8/8 unit tests passed.

## Left
- Step 4: Evaluation (300 samples + 40 hard cases, PII leak tests)
- Step 5: Console + WhatsApp-style customer chat UI
- Step 6: Docs (`docs/discovery.md`, `README.md`, `docs/walkthrough.md`)
- Step 7: Live deployed verification

## Next Step
- Build and run Step 4 evaluation harness (`300` sample conversations + `40` new hard cases + PII leak assertions in prompts & logs), fix any root causes.
