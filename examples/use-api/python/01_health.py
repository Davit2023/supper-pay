"""01_health.py — Verify the Bakong Pay service is reachable."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from bakong_client import BakongClient, BakongAPIError  # noqa: E402

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:5000/api/v1")

# No API key needed for the health endpoint; pass empty string.
client = BakongClient(api_key="", base_url=BASE_URL)

try:
    result = client.health()
    print("✓ Service is healthy:", result)
except BakongAPIError as exc:
    print(f"✗ API error: {exc}")
    sys.exit(1)
except Exception as exc:
    print(f"✗ Could not reach service: {exc}")
    sys.exit(1)
