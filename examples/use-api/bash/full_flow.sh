#!/usr/bin/env bash
# full_flow.sh — End-to-end: create QR → open deeplink → poll until PAID.
#
# Usage:
#   export API_KEY=your_key_here
#   bash full_flow.sh
set -euo pipefail

BASE="${BASE_URL:-http://127.0.0.1:5000/api/v1}"
KEY="${API_KEY:-}"

if [[ -z "$KEY" ]]; then
  echo "ERROR: set API_KEY environment variable first." >&2
  exit 1
fi

# ── Step 1: Create QR ──────────────────────────────────────────────────────
echo "══ Step 1 — Create KHQR ══════════════════════════════════════════════"
RESPONSE=$(curl -sS -X POST "$BASE/qr" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $KEY" \
  -d '{
    "bank_account":  "000123456789",
    "merchant_name": "Full Flow Demo",
    "merchant_city": "Phnom Penh",
    "amount":        0.01,
    "currency":      "USD",
    "bill_number":   "DEMO-'"$(date +%s)"'",
    "expiration":    1
  }')

echo "$RESPONSE" | python3 -m json.tool

MD5=$(echo "$RESPONSE"     | python3 -c "import sys,json; print(json.load(sys.stdin)['md5'])")
DEEPLINK=$(echo "$RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('deeplink',''))" 2>/dev/null || echo "")

echo ""
echo "✓ QR md5: $MD5"
if [[ -n "$DEEPLINK" && "$DEEPLINK" != "None" ]]; then
  echo "  Deeplink: $DEEPLINK"
fi

# ── Step 2: Poll status ────────────────────────────────────────────────────
echo ""
echo "══ Step 2 — Poll payment status ═══════════════════════════════════════"
echo "  Waiting for customer to scan and pay (max 60s)…"
echo "  (In production, use a webhook or server-side background job instead)"
echo ""

PAID=false
for i in $(seq 1 12); do
  STATUS=$(curl -sS "$BASE/payments/$MD5/status" -H "X-API-Key: $KEY" \
    | python3 -c "import sys,json; print(json.load(sys.stdin).get('status',''))" 2>/dev/null)
  printf "  [%2d/12] %s\n" "$i" "$STATUS"

  if [[ "$STATUS" == "PAID" ]]; then
    PAID=true
    break
  fi
  sleep 5
done

# ── Step 3: Fetch full payment object ──────────────────────────────────────
if $PAID; then
  echo ""
  echo "══ Step 3 — Retrieve payment details ══════════════════════════════════"
  curl -sS "$BASE/payments/$MD5" -H "X-API-Key: $KEY" | python3 -m json.tool
  echo ""
  echo "✓ Full flow complete."
else
  echo ""
  echo "✗ Payment not confirmed within timeout."
  exit 1
fi
