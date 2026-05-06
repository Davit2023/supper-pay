#!/usr/bin/env bash
# 04_get_payment.sh — Retrieve the full payment object from Bakong.
#
# Usage:
#   export API_KEY=your_key_here
#   bash 04_get_payment.sh <md5>
set -euo pipefail

BASE="${BASE_URL:-http://127.0.0.1:5000/api/v1}"
KEY="${API_KEY:-}"
MD5="${1:-}"

if [[ -z "$KEY" ]]; then
  echo "ERROR: set API_KEY environment variable first." >&2
  exit 1
fi
if [[ -z "$MD5" ]]; then
  echo "ERROR: pass md5 as first argument: bash 04_get_payment.sh <md5>" >&2
  exit 1
fi

echo "→ GET $BASE/payments/$MD5"
curl -sS "$BASE/payments/$MD5" \
  -H "X-API-Key: $KEY" | python3 -m json.tool
