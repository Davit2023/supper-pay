import ipaddress
import time
from typing import Optional

from flask import Response, abort, current_app, g, jsonify, request

from app.extensions import db
from app.client_app_service import APP_STATUS_APPROVED
from app.models import BlockedIp, ClientApiKey, ClientApp, CorsAllowedOrigin, RequestLog, Setting


def get_client_ip() -> str:
    if current_app.config.get("TRUST_PROXY_HEADERS"):
        h = request.headers.get("X-Forwarded-For") or request.headers.get(
            "X-Real-IP"
        )
        if h:
            return h.split(",")[0].strip()
    return request.remote_addr or "0.0.0.0"


def _ip_blocked_for(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False

    for row in BlockedIp.query.all():
        rule = (row.cidr or "").strip()
        if not rule:
            continue
        try:
            if "/" in rule:
                net = ipaddress.ip_network(rule, strict=False)
                if addr in net:
                    return True
            else:
                if addr == ipaddress.ip_address(rule):
                    return True
        except ValueError:
            continue
    return False


def is_request_ip_blocked() -> bool:
    path = request.path
    for prefix in current_app.config.get("IP_BLOCK_EXEMPT_PREFIXES", ()):
        if path.startswith(prefix):
            return False
    return _ip_blocked_for(get_client_ip())


def origin_is_allowed(origin: str) -> bool:
    if not origin:
        return False
    row = CorsAllowedOrigin.query.filter_by(origin=origin.strip()).first()
    return row is not None


def get_cors_methods() -> str:
    row = Setting.query.filter_by(key="cors_methods").first()
    if row and row.value:
        return row.value.strip()
    return "GET,POST,HEAD,OPTIONS"


def cors_preflight_response() -> Response:
    origin = (request.headers.get("Origin") or "").strip()
    headers = {}
    if origin and origin_is_allowed(origin):
        headers["Access-Control-Allow-Origin"] = origin
        headers["Vary"] = "Origin"
        headers["Access-Control-Allow-Credentials"] = "true"
        req_headers = request.headers.get("Access-Control-Request-Headers")
        if req_headers:
            headers["Access-Control-Allow-Headers"] = req_headers
        headers["Access-Control-Allow-Methods"] = get_cors_methods()
        headers["Access-Control-Max-Age"] = "600"
    return Response(status=204, headers=headers)


def apply_cors_headers(response):
    if not request.path.startswith("/api"):
        return response
    origin = (request.headers.get("Origin") or "").strip()
    if origin and origin_is_allowed(origin):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Methods"] = get_cors_methods()
    return response


def validate_client_api_key(raw: Optional[str]) -> Optional[ClientApiKey]:
    if not raw:
        return None
    import hashlib

    h = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    row = (
        ClientApiKey.query.filter_by(key_hash=h)
        .filter(ClientApiKey.revoked_at.is_(None))
        .first()
    )
    if row is None:
        return None
    if row.app_id is not None:
        app_row = db.session.get(ClientApp, row.app_id)
        if app_row is None or app_row.status != APP_STATUS_APPROVED:
            return None
        if getattr(app_row, "archived_by_developer", False):
            return None
    return row


def touch_api_key_use(row: ClientApiKey) -> None:
    from datetime import datetime, timezone

    row.last_used_at = datetime.now(timezone.utc)
    db.session.commit()


def append_request_log(status_code: int, duration_ms: int) -> None:
    if request.path.startswith("/static"):
        return

    origin = (request.headers.get("Origin") or "").strip() or None
    ua = (request.headers.get("User-Agent") or "").strip()
    if len(ua) > 500:
        ua = ua[:500]

    path = request.path
    if request.query_string:
        path = path + "?" + request.query_string.decode("utf-8", errors="replace")
    if len(path) > 1000:
        path = path[:1000]

    api_key_id = getattr(g, "api_key_id", None)

    db.session.add(
        RequestLog(
            ip=get_client_ip(),
            method=request.method,
            path=path,
            status_code=status_code,
            duration_ms=duration_ms,
            origin=origin,
            user_agent=ua,
            api_key_id=api_key_id,
        )
    )
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()


def register_security_hooks(app):
    @app.before_request
    def _security_before():
        if request.path.startswith("/static"):
            return
        g._req_t0 = time.perf_counter()

        if is_request_ip_blocked():
            if request.method == "OPTIONS" and request.path.startswith("/api"):
                return jsonify(error="Forbidden"), 403
            if request.path.startswith("/api"):
                return jsonify(error="Forbidden"), 403
            abort(403)

        if request.method == "OPTIONS" and request.path.startswith("/api"):
            return cors_preflight_response()

    @app.after_request
    def _security_after(response):
        if request.path.startswith("/static"):
            return response
        response = apply_cors_headers(response)

        t0 = getattr(g, "_req_t0", None)
        if t0 is not None:
            duration_ms = int((time.perf_counter() - t0) * 1000)
            try:
                append_request_log(response.status_code, duration_ms)
            except Exception:
                pass
        return response
