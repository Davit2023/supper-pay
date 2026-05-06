"""
02_create_qr.py — Generate a KHQR payment QR code.

Set environment variables before running:
    export API_KEY=your_api_key_here
    export BASE_URL=http://127.0.0.1:5000/api/v1   # optional, defaults to localhost
    python 02_create_qr.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from bakong_client import BakongClient, BakongAPIError  # noqa: E402

API_KEY  = os.getenv("API_KEY", "")
BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:5000/api/v1")

if not API_KEY:
    print("ERROR: set the API_KEY environment variable.")
    sys.exit(1)

client = BakongClient(api_key=API_KEY, base_url=BASE_URL)

try:
    result = client.create_qr(
        bank_account="000123456789",
        merchant_name="Python Demo Shop",
        merchant_city="Phnom Penh",
        amount=1.50,
        currency="USD",
        bill_number="PY-INV-001",
        store_label="Online Store",
        expiration=2,
        save_image=True,
    )
except BakongAPIError as exc:
    print(f"✗ API error ({exc.status_code}): {exc}")
    sys.exit(1)

print("✓ QR created successfully")
print(f"  qr         : {result['qr'][:40]}…")
print(f"  md5        : {result['md5']}")
print(f"  deeplink   : {result.get('deeplink', 'N/A')}")
print(f"  image_path : {result.get('image_path', 'N/A')}")
print()
print(f"→ Use md5 '{result['md5']}' in the poll scripts.")
