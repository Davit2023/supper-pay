#!/usr/bin/env bash
# 03_poll_status.sh — Poll payment status until PAID or timeout.
#
# Usage:
#   export API_KEY=your_key_here
#   bash 03_poll_status.sh <md5>
set -euo pipefail

BASE="${BASE_URL:-http://127.0.0.1:5000/api/v1}"
KEY="${API_KEY:-}"
MD5="${1:-}"

if [[ -z "$KEY" ]]; then
  echo "ERROR: set API_KEY environment variable first." >&2
  exit 1
fi
if [[ -z "$MD5" ]]; then
  echo "ERROR: pass md5 as first argument: bash 03_poll_status.sh <md5>" >&2
  exit 1
fi

MAX_ATTEMPTS=12
SLEEP_SECS=5

echo "→ Polling $BASE/payments/$MD5/status (every ${SLEEP_SECS}s, max ${MAX_ATTEMPTS} attempts)"
echo ""

for i in $(seq 1 $MAX_ATTEMPTS); do
  RESPONSE=$(curl -sS "$BASE/payments/$MD5/status" -H "X-API-Key: $KEY")
  STATUS=$(echo "$RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('status',''))" 2>/dev/null || echo "ERROR")

  echo "  [attempt $i/$MAX_ATTEMPTS] status: $STATUS"

  if [[ "$STATUS" == "PAID" ]]; then
    echo ""
    echo "✓ Payment confirmed PAID."
    exit 0
  fi

  if [[ $i -lt $MAX_ATTEMPTS ]]; then
    sleep "$SLEEP_SECS"
  fi
done

echo ""
echo "✗ Payment not confirmed after $MAX_ATTEMPTS attempts."
exit 1
