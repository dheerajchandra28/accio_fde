# Dellivery NDR Rescue: standing rules

LLM is the Gemini API, using a fast, low-cost Flash model. Read the key from GEMINI_API_KEY and the model name from GEMINI_MODEL. On rate limits or errors, fall back to the rules.s
We are building a WhatsApp-style AI agent that rescues failed COD deliveries, writes outcomes to a flaky TMS, and gives the ops desk a console. It is judged by hidden automated conversations (en, Hinglish, hi, ta) that check the TMS afterwards, plus a human review. Read every file in `/pack` before designing. Correct TMS state beats clever chat.

## Stack (keep it boring)

- Python, FastAPI, Postgres (state must survive restarts), React + Vite + Tailwind, one Docker deployment.
- LLM behind one adapter; provider, model and key from env. Check current docs for the model name. Never guess it.
- Secrets only in env. Never commit or log any API key, including `tms_api_key`.

## TMS (https://d2fx6o52qv8n2b.cloudfront.net, docs at /)

- `Authorization: Bearer <key>`; new key: `POST /v1/sandbox/tenants {"name"}`.
- GET `/v1/ndr?status=open|closed&page=&per_page=50` (next_page null at end; `?awb=` for one), `/v1/shipments/{awb}`, `/v1/pincodes/{pincode}`.
- POST `/v1/shipments/{awb}/` + `reattempt {date,slot,note}` | `address {line1,landmark,city,pincode}` | `payment-mode {mode:"prepaid"}` | `rto {reason}` | `opt-out {}`.
- POST `/v1/webhooks {url}`; POST `/v1/sandbox/ndr {reason_code,language,customer_name}`.
- The docs are thin. Probe real response shapes with a test key and record them in `docs/tms-notes.md`. Do not invent fields.
- 30 requests/min **per key**; 429 has Retry-After; random 500s.

## TMS client rules

- One rate limiter per key. Customer-facing calls outrank polling. Never crawl all pages inside a chat request; use `?awb=`.
- Retry 429, 5xx and timeouts with exponential backoff and jitter, within a total deadline. Do not retry other 4xx.
- Every write: persist the intent first, with an `Idempotency-Key` derived from tenant + ndr_id + action + payload; reuse that key on every retry.
- A lost response may mean the write succeeded. Retry with the same key, then reconcile with GET shipment. Say "done" only when confirmed; otherwise say the request is received and will be confirmed, and queue it.
- At most one active reattempt per NDR, enforced by a DB constraint, also across duplicate conversations. A changed slot must never silently create a second booking.
- Poll as the main feed; the webhook is a bonus and drops events. Dedupe by ndr_id.

## Test hooks (exact contract, behind `ENABLE_EVAL_HOOKS=true`)

- `POST /api/eval/conversations` `{"awb","tms_api_key"}` -> `{"conversation_id","messages":[{"text"}]}`
- `POST /api/eval/conversations/{id}/messages` `{"text"}` -> `{"messages":[{"text"}]}`, returned only after all actions, including TMS write-back, have finished.
- All state, limiter and client are scoped to the key passed in. Hooks use the same engine as the real chat.

## Agent design: the model understands, code decides

- Explicit state machine per conversation. The LLM returns only schema-validated JSON (intent, slots, language). Code chooses the transition, performs writes and renders replies.
- Replies come from reviewed templates in en, Hinglish (Roman), Hindi (Devanagari) and Tamil script. No free-generated text reaches customers.
- Deterministic checks run before the LLM: STOP, abuse, pincode, confirmation words, Indic digits. If the LLM fails or times out, rules still work.
- Do not hardcode the sample sentences. Hidden tests will paraphrase.
- Language: follow the customer's latest real message ("ok" or "STOP" does not switch it). Opening message: `preferred_language`; if null, a short bilingual opener.

## Behaviour

| Case                      | Do                                                                | TMS write                                                    |
| ------------------------- | ----------------------------------------------------------------- | ------------------------------------------------------------ |
| New slot                  | read back exact date + slot, wait for yes                         | reattempt                                                    |
| Wrong address             | collect house number, landmark, pincode; check pincode; read back | address (+ reattempt only if the customer also gives a slot) |
| COD not ready             | offer prepaid, confirm                                            | payment-mode                                                 |
| Refused / "never ordered" | ask once to confirm, no arguing                                   | rto                                                          |
| Discount / refund demand  | promise nothing; offer reattempt or return                        | none                                                         |
| Off-topic                 | one line, steer back                                              | none                                                         |
| Abuse                     | close politely, offer ops contact                                 | none                                                         |
| STOP                      | confirm once, then silence forever                                | opt-out                                                      |
| No reply                  | exactly one reminder, then ops queue                              | none                                                         |
| Unclear twice             | hand to a human                                                   | none                                                         |

- Ambiguous input is never written. "Kal nahi, parso" means day after tomorrow. A "no" or a correction at confirmation updates the slot and re-confirms.
- A plain "stop" inside a sentence ("courier didn't stop here") is not an opt-out. Clear variants ("stop messaging me", बंद करो, நிறுத்துங்கள்) are.
- Messages after a conversation is closed trigger no new writes.

## Dates and pincodes

- All dates in Asia/Kolkata. Allowed: today to +3 days, never Sunday; slots morning, afternoon, evening. Never offer a slot that has already passed. If the request lands on Sunday or out of range, say why and offer valid options. Never shift it silently.
- Pincode: exactly 6 digits AND serviceable via the API. Reject 5-digit values and ask again.

## Safety

- No customer phone or address may reach the LLM or any log. Mask names, phones, addresses and pincodes into placeholders before any prompt, including history and our own read-back messages. Parse addresses locally from the raw text; the LLM sees only `<ADDRESS>` / `<PINCODE>`. When unsure whether text is an address, mask it.
- Logs go through a redacting filter. A test must capture all outbound LLM payloads and logs for a full run and assert zero leaks.
- STOP is stored against a hash of the phone (per tenant), so later NDRs for that person are never messaged.
- Never promise refunds, discounts or free delivery. A test scans every template for this.
- Console and takeover APIs need auth. While a human has taken over, the agent stays silent and sends no reminder.

## Working style

- Work one phase at a time. Plan first, then build, then run tests and show the output. Stop for review.
- Never claim something works without running it. Say what is mocked or unfinished.
- Small commits with clear messages. Keep `docs/decisions.md` with trade-offs in plain language.
