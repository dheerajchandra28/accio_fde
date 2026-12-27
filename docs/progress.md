# Build Progress

## Done
- Step 1: Skeleton (`FastAPI`, `/health`, DB schema, `Dockerfile`, `docker-compose.yml`, `.env.example`, `.gitignore`).
- Step 2: TMS client (`docs/tms-notes.md`, rate limiter, retries, idempotency + reconciliation, poller, 4 chaos tests).
- Step 3: Agent (state machine, PII masking, Gemini + rules fallback, 4-lang templates, eval hooks).
- Step 4: Evaluation (`300/300` sample conversations, `40/40` hard cases, `0` PII/secret leaks in LLM payloads & logs).
- Step 5: Console & Customer Chat (`frontend/src/App.tsx` built with Vite + Tailwind, password-protected Ops Console, live filters, chat view + TMS write timeline, takeover, ₹ cost per rescued shipment, WhatsApp-style customer chat).
- Step 6: Docs (`docs/discovery.md`, `README.md`, `docs/walkthrough.md`).
- Step 7: Verified running app (`GET /health`, `GET /`, `/api/eval/conversations`, `/api/eval/conversations/{id}/messages`) against live TMS sandbox with a fresh tenant key (`DLVS17CF8D3E` -> `REATTEMPT_SCHEDULED`, `DLVSC90AE195` -> `PREPAID_PENDING`).

## Left
- Optional polish (only after core): per-brand config (tone, allowed actions, languages), Tamil/Hindi/pincode polish.
- Docker Compose verification on a host with Docker Desktop running.

## Next Step
- Start Docker Desktop and run `docker compose up --build -d` if deploying via container, or proceed with per-brand config polish.
