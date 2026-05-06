#!/usr/bin/env bash
# 02_create_qr.sh — Generate a KHQR payment QR code.
#
# Usage:
#   export API_KEY=your_key_here
#   bash 02_create_qr.sh
#
# The md5 printed at the end is used in the poll scripts.
set -euo pipefail

BASE="${BASE_URL:-http://127.0.0.1:5000/api/v1}"
KEY="${API_KEY:-}"

if [[ -z "$KEY" ]]; then
  echo "ERROR: set API_KEY environment variable first." >&2
  exit 1
fi

PAYLOAD=$(cat <<'JSON'
{
  "bank_account":  "000123456789",
  "merchant_name": "Bakong Demo Shop",
  "merchant_city": "Phnom Penh",
  "amount":        1.50,
  "currency":      "USD",
  "bill_number":   "INV-001",
  "store_label":   "Online Store",
  "expiration":    2,
  "save_image":    true
}
JSON
)

echo "→ POST $BASE/qr"
RESPONSE=$(curl -sS -X POST "$BASE/qr" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $KEY" \
  -d "$PAYLOAD")

echo "$RESPONSE" | python3 -m json.tool

# Extract md5 for convenience
MD5=$(echo "$RESPONSE" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('md5',''))" 2>/dev/null || true)
if [[ -n "$MD5" ]]; then
  echo ""
  echo "✓ md5: $MD5"
  echo "  Use this md5 in 03_poll_status.sh and 04_get_payment.sh"
fi
