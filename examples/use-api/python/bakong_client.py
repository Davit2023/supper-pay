"""
bakong_client.py — Reusable Python client for the Bakong Pay REST API.

Usage:
    from bakong_client import BakongClient

    client = BakongClient(api_key="your_key", base_url="http://127.0.0.1:5000/api/v1")
    qr = client.create_qr(bank_account="000123456789", merchant_name="My Shop", amount=1.50)
    print(qr["md5"])
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import requests


class BakongAPIError(Exception):
    """Raised when the API returns a non-2xx response or an 'error' field."""

    def __init__(self, message: str, status_code: int = 0) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass
class BakongClient:
    """Thin wrapper around the Bakong Pay `/api/v1` endpoints."""

    api_key: str
    base_url: str = "http://127.0.0.1:5000/api/v1"
    timeout: int = 30
    _session: requests.Session = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._session = requests.Session()
        self._session.headers.update(
            {
                "X-API-Key": self.api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        )

    # ── Low-level helpers ─────────────────────────────────────────────────

    def _url(self, path: str) -> str:
        return f"{self.base_url.rstrip('/')}/{path.lstrip('/')}"

    def _raise_for_error(self, resp: requests.Response) -> dict[str, Any]:
        try:
            data = resp.json()
        except Exception:
            resp.raise_for_status()
            return {}

        if not resp.ok:
            msg = data.get("error") or resp.reason
            raise BakongAPIError(msg, status_code=resp.status_code)

        if "error" in data:
            raise BakongAPIError(data["error"], status_code=resp.status_code)

        return data

    # ── Public API ────────────────────────────────────────────────────────

    def health(self) -> dict[str, Any]:
        """GET /health — returns {"status": "ok"} if the service is running."""
        resp = self._session.get(self._url("/health"), timeout=self.timeout)
        return self._raise_for_error(resp)

    def create_qr(
        self,
        *,
        bank_account: str = "",
        merchant_name: str = "",
        merchant_city: str = "Phnom Penh",
        amount: float = 0,
        currency: str = "USD",
        bill_number: str = "",
        store_label: str = "",
        phone_number: str = "",
        terminal_label: str = "",
        static: bool = False,
        expiration: int = 2,
        save_image: bool = True,
    ) -> dict[str, Any]:
        """
        POST /qr — Generate a KHQR payment QR code.

        Returns a dict with keys: qr, md5, deeplink, image_path.
        `amount=0` produces a static (open-amount) QR.
        """
        payload: dict[str, Any] = {
            "bank_account":  bank_account,
            "merchant_name": merchant_name,
            "merchant_city": merchant_city,
            "amount":        amount,
            "currency":      currency,
            "static":        static,
            "expiration":    expiration,
            "save_image":    save_image,
        }
        if bill_number:
            payload["bill_number"] = bill_number
        if store_label:
            payload["store_label"] = store_label
        if phone_number:
            payload["phone_number"] = phone_number
        if terminal_label:
            payload["terminal_label"] = terminal_label

        resp = self._session.post(self._url("/qr"), json=payload, timeout=self.timeout)
        return self._raise_for_error(resp)

    def get_payment_status(self, md5: str) -> str:
        """
        GET /payments/{md5}/status — returns "PAID" or "UNPAID".
        Raises BakongAPIError on network/API failure.
        """
        resp = self._session.get(self._url(f"/payments/{md5}/status"), timeout=self.timeout)
        data = self._raise_for_error(resp)
        return data.get("status", "UNPAID")

    def get_payment(self, md5: str) -> dict[str, Any] | None:
        """
        GET /payments/{md5} — returns the full Bakong payment object or None.
        """
        resp = self._session.get(self._url(f"/payments/{md5}"), timeout=self.timeout)
        data = self._raise_for_error(resp)
        return data.get("payment")

    def poll_until_paid(
        self,
        md5: str,
        *,
        interval: float = 5.0,
        max_attempts: int = 12,
        on_attempt: Any = None,
    ) -> bool:
        """
        Poll GET /payments/{md5}/status every `interval` seconds.

        Returns True when status == "PAID", False after `max_attempts`.
        Optional `on_attempt(attempt, status)` callback for progress reporting.
        """
        for attempt in range(1, max_attempts + 1):
            status = self.get_payment_status(md5)
            if on_attempt:
                on_attempt(attempt, status)
            if status == "PAID":
                return True
            if attempt < max_attempts:
                time.sleep(interval)
        return False
