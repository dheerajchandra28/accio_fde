# Dellivery NDR Rescue

AI-assisted WhatsApp-style COD NDR rescue agent, resilient TMS write-back client, and password-protected Ops Console.

## Live / Local URLs
- **Live Vercel URL:** https://acciofde.vercel.app
- **Local / Docker App:** `http://localhost:8000` (Ops Console + WhatsApp Chat UI)
- **Health Check:** `GET https://acciofde.vercel.app/health`
- **Eval Hooks (when `ENABLE_EVAL_HOOKS=true`):**
  - `POST /api/eval/conversations`
  - `POST /api/eval/conversations/{id}/messages`

## Architecture
```mermaid
flowchart LR
    C[Customer / Eval Harness] --> API[FastAPI + React Static]
    OPS[Ops Console] -->|Password Auth| API
    API --> DET[Deterministic Rules + Indic Digits + IST Dates + Local Addr Parser]
    DET -->|Masked PII Only| LLM[Gemini Flash Adapter]
    DET --> SM[Explicit State Machine]
    LLM --> SM
    SM --> TPL[Reviewed Templates: en / hinglish / hi / ta]
    SM --> DB[(Postgres / SQLite)]
    SM --> TMS[Rate-Limited Idempotent TMS Client + Reconciler]
    TMS --> EXT[Dellivery TMS]
```

## Setup & Deployment

### Option A: Docker Compose (Recommended)
1. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`, `OPS_PASSWORD`, `OPT_OUT_PEPPER`, and `TMS_API_KEY`.
2. Start Postgres + App:
   ```bash
   docker compose up --build -d
   ```
3. Verify: `curl http://localhost:8000/health` -> `{"status":"ok","db":true}`.

### Option B: Local Dev
```bash
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd frontend && npm ci && npm run build && cd ..
cd backend && ..\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000
```

## Evaluation Results (Observed)
- **Unit, TMS Chaos, PII Leak & Ops Tests:** `12 passed` (`pytest backend/tests/ -v`).
- **300 Sample Conversations (`Pack/sample_conversations.jsonl`):** `300 / 300` passed through `/api/eval/*` against flaky FakeTMS.
- **40 Hard Cases:** `40 / 40` passed (negations `"kal nahi, parso"`, Sunday/out-of-range rejection, 5-digit & unserviceable pincode, Devanagari/Tamil digits, STOP vs `"didn't stop here"`, prompt injection, 2× unclear handoff, post-close no-write).
- **PII & Secret Leak Test:** `0` leaks across all outbound Gemini payloads and captured logs.

## Known Limits
- Reminder sweeps (`process_no_reply_reminders`) and background polling (`poll_open_ndrs`) are exposed as functions/endpoints (`POST /api/ops/poll`) rather than an external cron worker.
- Per-brand tone/action overrides and live Postgres container verification (Docker Desktop daemon was stopped locally) are pending post-core polish.
