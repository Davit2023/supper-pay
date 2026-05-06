"""
full_flow.py — Complete end-to-end: create QR → poll until PAID → fetch details.

Usage:
    export API_KEY=your_api_key_here
    python full_flow.py

The script prints the QR string and deeplink, then polls every 5 s for up to
60 s waiting for payment confirmation, then prints the final payment object.
"""

from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from bakong_client import BakongClient, BakongAPIError  # noqa: E402

API_KEY  = os.getenv("API_KEY", "")
BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:5000/api/v1")

if not API_KEY:
    print("ERROR: set the API_KEY environment variable.")
    sys.exit(1)

client = BakongClient(api_key=API_KEY, base_url=BASE_URL)

# ── Step 1: Create QR ─────────────────────────────────────────────────────
print("══ Step 1 — Create KHQR ═════════════════════════════════════════════")
try:
    qr_data = client.create_qr(
        bank_account="000123456789",
        merchant_name="Full Flow Demo",
        merchant_city="Phnom Penh",
        amount=0.01,
        currency="USD",
        bill_number=f"DEMO-{int(time.time())}",
        store_label="Python SDK Demo",
        expiration=1,
        save_image=True,
    )
except BakongAPIError as exc:
    print(f"✗ Failed to create QR ({exc.status_code}): {exc}")
    sys.exit(1)

md5      = qr_data["md5"]
deeplink = qr_data.get("deeplink") or "N/A"

print(f"  qr        : {qr_data['qr'][:60]}…")
print(f"  md5       : {md5}")
print(f"  deeplink  : {deeplink}")
print()

# ── Step 2: Poll status ───────────────────────────────────────────────────
print("══ Step 2 — Poll payment status ════════════════════════════════════")
print("  Ask the customer to scan the QR or open the deeplink.")
print("  Polling every 5 s (max 12 × = 60 s)…")
print()


def on_attempt(attempt: int, status: str) -> None:
    mark = "✓" if status == "PAID" else "·"
    print(f"  {mark} [{attempt:2d}/12] {status}")


try:
    paid = client.poll_until_paid(
        md5,
        interval=5.0,
        max_attempts=12,
        on_attempt=on_attempt,
    )
except BakongAPIError as exc:
    print(f"\n✗ Polling error ({exc.status_code}): {exc}")
    sys.exit(1)

print()
if not paid:
    print("✗ Payment not confirmed within 60 s. Exiting.")
    sys.exit(1)

print("✓ Payment confirmed as PAID!")
print()

# ── Step 3: Fetch full payment object ─────────────────────────────────────
print("══ Step 3 — Retrieve payment details ═══════════════════════════════")
try:
    payment = client.get_payment(md5)
except BakongAPIError as exc:
    print(f"✗ Could not fetch payment ({exc.status_code}): {exc}")
    sys.exit(1)

if payment:
    print(json.dumps(payment, indent=2, ensure_ascii=False))
else:
    print("  (No detailed payment data returned by Bakong.)")

print()
print("══ Done ═════════════════════════════════════════════════════════════")
