# Bakong Pay — API Usage Examples

Client samples for the **Bakong Pay** payment-gateway REST API (`/api/v1`).

---

## Base URL

```
http://127.0.0.1:5000/api/v1        # local dev
https://your-domain.com/api/v1      # production
```

---

## Authentication

Every protected endpoint requires an **API key** issued from the admin console.

| Method | Header / field | Example |
|--------|---------------|---------|
| Header | `X-API-Key: <key>` | preferred |
| HTTP Basic | username = key, password = (empty) | legacy fallback |

Keys are scoped to an **approved** `ClientApp`. A revoked or app-rejected key returns `401`.

---

## Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET`  | `/health` | — | Service liveness probe |
| `POST` | `/qr` | ✓ | Generate a KHQR payment QR code |
| `GET`  | `/payments/{md5}/status` | ✓ | Check payment status (`PAID` / `UNPAID`) |
| `GET`  | `/payments/{md5}` | ✓ | Get full payment object from Bakong |

---

## Quick start (curl)

```bash
BASE=http://127.0.0.1:5000/api/v1
KEY=your_api_key_here

# 1. Health check
curl "$BASE/health"

# 2. Create QR
curl -sS -X POST "$BASE/qr" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $KEY" \
  -d '{"bank_account":"000123456","merchant_name":"My Shop","amount":1.50,"currency":"USD"}'

# 3. Poll status (use md5 from step 2)
curl -sS "$BASE/payments/<md5>/status" -H "X-API-Key: $KEY"
```

---

## POST /qr — Request fields

| Field | Type | Default | Notes |
|-------|------|---------|-------|
| `bank_account` | string | app default | Bakong account ID |
| `merchant_name` | string | app default | Shown in Bakong app |
| `merchant_city` | string | app default | |
| `amount` | number | `0` | `0` → static QR (open amount) |
| `currency` | string | `"USD"` | `"USD"` or `"KHR"` |
| `store_label` | string | — | |
| `phone_number` | string | — | |
| `bill_number` | string | — | |
| `terminal_label` | string | — | |
| `static` | bool | `false` | Force static QR |
| `expiration` | int | `2` | Days until QR expires |
| `save_image` | bool | `true` | Persist QR image server-side |

### Successful response (`200`)

```json
{
  "qr":         "00020101021230...",
  "md5":        "a1b2c3d4e5f6...",
  "deeplink":   "https://bakong.nbc.gov.kh/...",
  "image_path": "/media/qr/a1b2c3d4e5f6.png"
}
```

### Error response

```json
{ "error": "human-readable message" }
```

---

## Examples by language

| Directory | Runtime |
|-----------|---------|
| [`bash/`](./bash/) | curl (Bash ≥ 3) |
| [`python/`](./python/) | Python ≥ 3.9 · `requests` |
| [`node/`](./node/) | Node.js ≥ 18 (built-in `fetch`) |
| [`php/`](./php/) | PHP ≥ 8.1 · `curl` extension |

Each directory contains:
- A reusable client helper
- Numbered step scripts (`01_`, `02_`, `03_`)
- A `full_flow` script showing the complete QR → poll loop
