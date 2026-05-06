"""
04_get_payment.py — Retrieve the full payment object from Bakong.

Usage:
    export API_KEY=your_api_key_here
    python 04_get_payment.py <md5>
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from bakong_client import BakongClient, BakongAPIError  # noqa: E402

API_KEY  = os.getenv("API_KEY", "")
BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:5000/api/v1")

if not API_KEY:
    print("ERROR: set the API_KEY environment variable.")
    sys.exit(1)

if len(sys.argv) < 2:
    print("Usage: python 04_get_payment.py <md5>")
    sys.exit(1)

md5 = sys.argv[1]
client = BakongClient(api_key=API_KEY, base_url=BASE_URL)

try:
    payment = client.get_payment(md5)
except BakongAPIError as exc:
    print(f"✗ API error ({exc.status_code}): {exc}")
    sys.exit(1)

if payment is None:
    print("→ No payment data available yet (transaction not found in Bakong).")
else:
    print("✓ Payment object:")
    print(json.dumps(payment, indent=2, ensure_ascii=False))
