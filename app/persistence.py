import json
from pathlib import Path
from typing import Any, Optional

from flask import current_app

from app.extensions import db
from app.models import KhqrPayment


def db_enabled() -> bool:
    return current_app.config.get("SQLALCHEMY_DATABASE_URI") is not None


def _json_safe(value: Any):
    if value is None:
        return None
    try:
        json.dumps(value)
        return value
    except TypeError:
        return json.loads(json.dumps(value, default=str))


def record_khqr(
    *,
    result: dict,
    bank_account: str,
    merchant_name: str,
    merchant_city: str,
    amount,
    currency: str,
    source: str = "web",
) -> Optional[KhqrPayment]:
    if not db_enabled():
        return None

    img = result.get("image_path")
    row = KhqrPayment(
        md5=result["md5"],
        qr_payload=result["qr"],
        deeplink=result["deeplink"],
        image_filename=Path(img).name if img else None,
        bank_account=bank_account,
        merchant_name=merchant_name,
        merchant_city=merchant_city,
        amount=amount,
        currency=currency,
        source=source,
    )
    db.session.add(row)
    db.session.commit()
    return row


def update_lookup(md5: str, status: Any, payment: Any) -> None:
    if not db_enabled():
        return

    row = (
        KhqrPayment.query.filter_by(md5=md5).order_by(KhqrPayment.id.desc()).first()
    )
    if not row:
        return

    row.last_status = _json_safe(status)
    row.last_payment = _json_safe(payment)
    db.session.commit()


def recent_payments(limit: int = 25):
    if not db_enabled():
        return []
    return (
        KhqrPayment.query.order_by(KhqrPayment.created_at.desc()).limit(limit).all()
    )
