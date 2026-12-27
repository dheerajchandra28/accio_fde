# Dellivery NDR Rescue — Walkthrough & Engineering Notes

## 1. Preventing Wrong / Duplicate Reschedules
Last quarter a vendor retried a failed reschedule and double-booked a courier run. Our architecture prevents this at three layers:
1. **Persist-Before-Write + Deterministic `Idempotency-Key`:** Before any `POST`, we insert a `tms_write_intents` row with `sha256(tenant_id | ndr_id | action | canonical_payload)`. Every retry reuses this exact key.
2. **Database Partial Unique Constraint:** `uq_active_reattempt_per_ndr` enforces at most one active `reattempt` (`pending`, `inflight`, `confirmed`, `uncertain`) per `(tenant_id, ndr_id)` — even across concurrent or duplicate conversations.
3. **Lost-Response Reconciliation:** If a `POST` times out or exhausts retries, we call `GET /v1/shipments/{awb}` to check if the shipment already reflects `REATTEMPT_SCHEDULED` with the matching date/slot before marking `confirmed` vs `uncertain`. We only tell the customer *"Done"* when confirmed.

## 2. Scope Trade-offs
- **Rules-first + Gemini Flash fallback:** Deterministic regex/normalizers handle Indic digits, `STOP`, abuse, pincodes, IST date rules (`"kal nahi, parso"`, Sundays, passed slots), and standard confirmations in <5ms at ₹0 LLM cost. Gemini Flash is called only when rules cannot classify, keeping cost well under ₹10/rescue and surviving LLM rate limits.
- **Template-only replies:** Customers never see free-generated LLM text, eliminating hallucinated promises of discounts or refunds.
- **Local address parsing + fail-closed PII masking:** Addresses and pincodes are parsed locally and replaced with `<ADDRESS>` / `<PINCODE>` before any LLM call or log line.

## 3. Week-1 Metrics to Track
- **Rescue Rate:** `%` of contacted NDRs confirmed as `reattempt`, `address`, or `prepaid`.
- **RTO Reduction:** Pilot brands vs 31% baseline (target <24%).
- **Cost per Rescued Shipment:** `(LLM token cost + WhatsApp utility msg cost) / rescued_count` (target <₹10).
- **TMS Write Reliability:** `confirmed` on first try vs reconciled via `GET` vs `uncertain` queued.
- **Ops Handoff & Opt-out Rate:** `%` escalated via 2× unclear, no-reply, or human takeover.
