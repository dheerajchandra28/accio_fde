# Dellivery NDR Rescue — Discovery & Pack Profile

## 1. Problem & Operational Context
- **Baseline:** ~18% of Dellivery COD shipments fail on first attempt (NDR). The 40-person Gurugram desk reaches ~35% via manual spreadsheet calling, often after couriers have already marked shipments for RTO (INR 150–200 two-way freight loss per RTO).
- **Pilot Targets (4 weeks):** Reach every NDR customer within 30 minutes in their language (`en`, `hinglish`, `hi`, `ta`); cut RTO rate from 31% to <24%; re-attempt success >70%; median resolution <2h; total cost <₹10 per rescued shipment.
- **Hard Guardrails:** Never double-book re-attempts; never promise refunds, discounts, or free delivery; never send customer phone numbers or addresses to third-party LLM logs; honor `STOP` opt-outs permanently.

## 2. Dataset Profile (`Pack/`)
- **`ndr_events.jsonl` (2,000 events, 2,000 unique `ndr_id` & `awb`):**
  - Reason codes: `CUSTOMER_NOT_REACHABLE` (757), `ADDRESS_ISSUE` (462), `FUTURE_DELIVERY_REQUESTED` (270), `CUSTOMER_REFUSED` (266), `COD_NOT_READY` (245).
  - `attempt_no`: 1 (985), 2 (1,015). `payment_mode`: 100% `COD` (₹199–₹1,649, avg ₹926.20).
  - `preferred_language`: `hi` (675), `null` (613), `en` (452), `ta` (260). Notably, `hinglish` never appears in `preferred_language` despite representing ~29% of actual replies.
  - 790 unique 6-digit pincodes across 10 cities; 10 D2C brands.
- **`sample_conversations.jsonl` (300 conversations):**
  - Languages: `en` (94), `hinglish` (88), `hi` (69), `ta` (49).
  - Gold actions: `reattempt` (97), `address_update` (55, including 11 with a 5-digit `must_reject_pincode`), `prepaid` (31), `rto` (26), `no_reply` (21), `close_politely` (20), `redirect` (18), `no_promise` (17), `opt_out` (15).

## 3. TMS Quirks & Gaps (`docs/tms-notes.md`)
- Rate limit is 30 req/min **per key** (`429` + `Retry-After`), with random `5xx` errors and a webhook that drops events. Polling (`GET /v1/ndr`) is primary; chat/eval requests use `?awb=` directly.
- `POST /v1/shipments/{awb}/reattempt` requires `Idempotency-Key` to prevent duplicate courier bookings on retries.
- **Assumptions made:** IST slot cutoffs (`morning` 09–12, `afternoon` 12–16, `evening` 16–20); `no_reply` defaults (`60 min` → 1 reminder → `+60 min` → ops handoff); `address` `city` defaults to `ndr_event.orig_city` when omitted by the customer.
