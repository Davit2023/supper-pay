from flask import Blueprint, g, jsonify, request

from app.auth import api_key_required
from app.extensions import db
from app.models import ClientApiKey, ClientApp
from app.persistence import db_enabled, record_khqr
from app.services import bakong_service

bp = Blueprint("api", __name__)


def _client_app_for_current_key() -> ClientApp | None:
    kid = getattr(g, "api_key_id", None)
    if not kid:
        return None
    key_row = db.session.get(ClientApiKey, kid)
    if key_row is None or key_row.app_id is None:
        return None
    return db.session.get(ClientApp, key_row.app_id)


def _bakong_token_for_app(app_row: ClientApp | None) -> str | None:
    if app_row is None:
        return None
    t = (app_row.bakong_token_override or "").strip()
    return t or None


@bp.route("/health")
def health():
    return jsonify(status="ok")


@bp.route("/apps/register", methods=["POST"])
def apps_register():
    """Disabled: app registration is only available in the developer portal (approved accounts)."""
    return (
        jsonify(
            error=(
                "Self-service app registration is only available in the developer portal "
                "after an operator approves your account. Sign up at /auth/register, then "
                "use /register-app when signed in."
            )
        ),
        403,
    )


@bp.route("/qr", methods=["POST"])
@api_key_required
def create_qr():
    data = request.get_json(silent=True) or {}
    app_row = _client_app_for_current_key()
    bt = _bakong_token_for_app(app_row)
    try:
        bank_account = str(data.get("bank_account", "")).strip()
        merchant_name = str(data.get("merchant_name", "")).strip()
        merchant_city = str(data.get("merchant_city", "")).strip()
        if app_row:
            if not bank_account:
                bank_account = (app_row.default_bank_account or "").strip()
            if not merchant_name:
                merchant_name = (app_row.default_merchant_name or "").strip()
            if not merchant_city:
                merchant_city = (app_row.default_merchant_city or "").strip()
        amount = data.get("amount", 0)
        currency = str(data.get("currency") or "USD").strip()

        result = bakong_service.create_payment_qr(
            bank_account=bank_account,
            merchant_name=merchant_name,
            merchant_city=merchant_city,
            amount=amount,
            currency=currency,
            store_label=str(data.get("store_label") or "").strip(),
            phone_number=str(data.get("phone_number") or "").strip(),
            bill_number=str(data.get("bill_number") or "").strip(),
            terminal_label=str(data.get("terminal_label") or "").strip(),
            static=bool(data.get("static", False)),
            expiration=int(data.get("expiration", 2)),
            save_image=bool(data.get("save_image", True)),
            bakong_token=bt,
        )
        record_khqr(
            result=result,
            bank_account=bank_account,
            merchant_name=merchant_name,
            merchant_city=merchant_city,
            amount=amount,
            currency=currency,
            source="api",
        )
        return jsonify(
            qr=result["qr"],
            md5=result["md5"],
            deeplink=result["deeplink"],
            image_path=result["image_path"],
        )
    except bakong_service.BakongServiceError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:
        return jsonify(error=str(e)), 500


@bp.route("/payments/<md5>/status", methods=["GET"])
@api_key_required
def get_status(md5):
    try:
        bt = _bakong_token_for_app(_client_app_for_current_key())
        status = bakong_service.payment_status(md5, bakong_token=bt)
        return jsonify(md5=md5, status=status)
    except bakong_service.BakongServiceError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:
        return jsonify(error=str(e)), 500


@bp.route("/payments/<md5>", methods=["GET"])
@api_key_required
def get_payment(md5):
    try:
        bt = _bakong_token_for_app(_client_app_for_current_key())
        info = bakong_service.payment_info(md5, bakong_token=bt)
        return jsonify(md5=md5, payment=info)
    except bakong_service.BakongServiceError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:
        return jsonify(error=str(e)), 500
