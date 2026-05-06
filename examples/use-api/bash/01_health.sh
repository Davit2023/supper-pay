#!/usr/bin/env bash
# 01_health.sh — Check that the Bakong Pay service is running.
set -euo pipefail

BASE="${BASE_URL:-http://127.0.0.1:5000/api/v1}"

echo "→ GET $BASE/health"
curl -sS "$BASE/health" | python3 -m json.tool
