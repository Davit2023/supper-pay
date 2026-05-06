"""
03_poll_status.py — Poll payment status until PAID or timeout.

Usage:
    export API_KEY=your_api_key_here
    python 03_poll_status.py <md5>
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

if len(sys.argv) < 2:
    print("Usage: python 03_poll_status.py <md5>")
    sys.exit(1)

md5 = sys.argv[1]
client = BakongClient(api_key=API_KEY, base_url=BASE_URL)


def on_attempt(attempt: int, status: str) -> None:
    print(f"  [{attempt:2d}/12] status = {status}")


print(f"→ Polling status for md5: {md5}")
print("  (every 5 s, max 12 attempts = 60 s)")
print()

try:
    paid = client.poll_until_paid(
        md5,
        interval=5.0,
        max_attempts=12,
        on_attempt=on_attempt,
    )
except BakongAPIError as exc:
    print(f"\n✗ API error ({exc.status_code}): {exc}")
    sys.exit(1)

print()
if paid:
    print("✓ Payment confirmed as PAID.")
else:
    print("✗ Payment not confirmed within timeout.")
    sys.exit(1)
