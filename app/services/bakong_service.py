from datetime import datetime
from pathlib import Path

from bakong_khqr import KHQR
from flask import current_app


class BakongServiceError(Exception):
    pass


def _client(bakong_token: str | None = None):
    token = (bakong_token or "").strip()
    if not token:
        token = (current_app.config.get("BAKONG_TOKEN") or "").strip()
    if not token:
        raise BakongServiceError("BAKONG_TOKEN is not configured")
    return KHQR(token)


def create_payment_qr(
    *,
    bank_account,
    merchant_name,
    merchant_city,
    amount,
    currency="USD",
    store_label="",
    phone_number="",
    bill_number="",
    terminal_label="",
    static=False,
    expiration=2,
    save_image=True,
    bakong_token: str | None = None,
):
    khqr = _client(bakong_token)
    qr = khqr.create_qr(
        bank_account=bank_account,
        merchant_name=merchant_name,
        merchant_city=merchant_city,
        amount=float(amount),
        currency=currency,
        store_label=store_label or "Store",
        phone_number=phone_number or "000000000",
        bill_number=bill_number or f"BILL{datetime.utcnow().strftime('%H%M%S')}",
        terminal_label=terminal_label or "WEB",
        static=static,
        expiration=int(expiration),
    )
    md5 = khqr.generate_md5(qr)
    deeplink = khqr.generate_deeplink(
        qr,
        callback="https://bakong.nbc.org.kh",
        appIconUrl="https://bakong.nbc.gov.kh/images/logo.svg",
        appName="PaymentService",
    )

    image_path = None
    if save_image:
        media_dir = Path(current_app.config["MEDIA_DIR"])
        media_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        out_path = media_dir / f"khqr_{stamp}.png"
        image_path = str(khqr.qr_image(qr, format="png", output_path=str(out_path)))

    return {
        "qr": qr,
        "md5": md5,
        "deeplink": deeplink,
        "image_path": image_path,
    }


def payment_status(md5, *, bakong_token: str | None = None):
    khqr = _client(bakong_token)
    return khqr.check_payment(md5)


def payment_info(md5, *, bakong_token: str | None = None):
    khqr = _client(bakong_token)
    return khqr.get_payment(md5)
