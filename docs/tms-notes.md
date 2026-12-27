# Dellivery TMS Sandbox Notes (Probed 2026-12-27)

Base URL: `https://d2fx6o52qv8n2b.cloudfront.net`
Auth: `Authorization: Bearer <key>`
Rate limit: 30 req/min per key (`429` + `Retry-After`). Flaky `5xx` responses occur randomly.

## Probed Endpoints & Real Shapes

- **`POST /v1/sandbox/tenants`** `{"name": "..."}` -> `201`
  `{"tenant_id": "...", "api_key": "...", "ndr_events": [...]}`
- **`GET /v1/ndr?status=open&page=1&per_page=50`** -> `200`
  `{"data": [<NdrEvent>, ...], "page": 1, "per_page": 50, "next_page": 2 | null}`
  With `?awb=<awb>`, returns `{"data": [<NdrEvent>]}`.
- **`GET /v1/shipments/{awb}`** -> `200`
  ```json
  {
    "awb": "DLV...",
    "brand": "Wakefit",
    "status": "NDR | REATTEMPT_SCHEDULED | RTO_CONFIRMED",
    "payment_mode": "COD | PREPAID_PENDING",
    "cod_amount": 399,
    "address": {"line1": "...", "landmark": "...", "city": "...", "pincode": "..."},
    "next_attempt": {"date": "YYYY-MM-DD", "slot": "morning|afternoon|evening"} | null,
    "opted_out": false,
    "timeline": [{"at": "ISO8601", "event": "...", "detail": "..."}]
  }
  ```
- **`GET /v1/pincodes/{pincode}`** -> `200`
  Serviceable: `{"pincode": "400013", "valid": true, "serviceable": true}`
  Unserviceable: `{"pincode": "000000", "valid": true, "serviceable": false}`
- **`POST /v1/shipments/{awb}/reattempt`** `{"date", "slot", "note"}` (with `Idempotency-Key`) -> `200`
  Returns updated shipment summary (`status: "REATTEMPT_SCHEDULED"`, `next_attempt: {...}`). Re-sending with same `Idempotency-Key` returns the same `200` response without double-booking.
- **`POST /v1/shipments/{awb}/address`** `{"line1", "landmark", "city", "pincode"}` -> `200`
  Returns updated shipment with `address` updated (`status` remains `"NDR"` unless reattempt also scheduled).
- **`POST /v1/shipments/{awb}/payment-mode`** `{"mode": "prepaid"}` -> `200`
  Returns `payment_mode: "PREPAID_PENDING"` and `payment_link: "https://pay.dellivery.example/..."`.
- **`POST /v1/shipments/{awb}/rto`** `{"reason": "..."}` -> `200`
  Returns `status: "RTO_CONFIRMED"`.
- **`POST /v1/shipments/{awb}/opt-out`** `{}` -> `200`
  Returns `opted_out: true`.
