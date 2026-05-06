from functools import wraps

from flask import flash, g, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash

from app.extensions import db
from app.models import (
    DEV_APPROVAL_APPROVED,
    DEV_APPROVAL_REJECTED,
    AdminUser,
    RegisteredUser,
)
from app.rbac import has_permission
from app.security_policy import touch_api_key_use, validate_client_api_key


def verify_admin_login(username: str, password: str):
    if not username or not password:
        return None
    user = AdminUser.query.filter_by(
        username=username.strip(), is_active=True
    ).first()
    if not user:
        return None
    if check_password_hash(user.password_hash, password):
        return user
    return None


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            if request.blueprint == "api" or request.path.startswith("/api/"):
                return jsonify(error="Unauthorized"), 401
            return redirect(url_for("web.admin_login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def get_current_admin() -> AdminUser | None:
    uid = session.get("admin_id")
    if not uid:
        return None
    user = db.session.get(AdminUser, uid)
    if user is None or not user.is_active:
        session.pop("admin_id", None)
        session.pop("user", None)
        return None
    return user


def verify_registered_user_login(username: str, password: str) -> RegisteredUser | None:
    if not username or not password:
        return None
    user = RegisteredUser.query.filter_by(
        username=username.strip(), is_active=True
    ).first()
    if not user:
        return None
    if check_password_hash(user.password_hash, password):
        return user
    return None


def get_current_developer() -> RegisteredUser | None:
    uid = session.get("registered_user_id")
    if not uid:
        return None
    user = db.session.get(RegisteredUser, uid)
    if user is None or not user.is_active:
        session.pop("registered_user_id", None)
        session.pop("registered_username", None)
        return None
    return user


def developer_login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not get_current_developer():
            return redirect(url_for("web.developer_login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def developer_approved_required(view):
    """Require a signed-in developer whose account has been approved by an admin."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        dev = get_current_developer()
        if not dev:
            return redirect(url_for("web.developer_login", next=request.path))
        if dev.account_approval_status == DEV_APPROVAL_REJECTED:
            flash("This developer account was not approved.", "danger")
            return redirect(url_for("web.developer_home"))
        if dev.account_approval_status != DEV_APPROVAL_APPROVED:
            flash(
                "Your account is pending operator approval. You can create app projects after approval.",
                "warning",
            )
            return redirect(url_for("web.developer_home"))
        return view(*args, **kwargs)

    return wrapped


def permission_required(*permissions: str):
    """Require an authenticated admin with any of the given permissions."""

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("admin_id"):
                if request.blueprint == "api" or request.path.startswith("/api/"):
                    return jsonify(error="Unauthorized"), 401
                return redirect(url_for("web.admin_login", next=request.path))
            user = get_current_admin()
            if user is None:
                return redirect(url_for("web.admin_login", next=request.path))
            if not any(has_permission(user, p) for p in permissions):
                flash("You do not have access to that area.", "danger")
                return redirect(url_for("web.dashboard"))
            g.admin_user = user
            return view(*args, **kwargs)

        return wrapped

    return decorator


def api_key_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        raw = request.headers.get("X-API-Key", "").strip()
        if not raw and request.authorization:
            raw = (request.authorization.username or "").strip()

        row = validate_client_api_key(raw)
        if not row:
            return jsonify(error="Invalid or missing API key"), 401

        g.api_key_id = row.id
        try:
            touch_api_key_use(row)
        except Exception:
            db.session.rollback()

        return view(*args, **kwargs)

    return wrapped
