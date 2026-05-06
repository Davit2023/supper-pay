import hashlib
import secrets
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
    current_app,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload
from werkzeug.security import check_password_hash, generate_password_hash

from app.auth import (
    developer_approved_required,
    developer_login_required,
    get_current_admin,
    get_current_developer,
    permission_required,
    verify_admin_login,
    verify_registered_user_login,
)
from app.client_app_service import (
    APP_STATUS_APPROVED,
    APP_STATUS_PENDING,
    APP_STATUS_REJECTED,
    is_site_origin_in_use,
    normalize_site_origin,
    try_register_client_app,
)
from app.dashboard_analytics import (
    admin_logs_monitoring,
    dashboard_charts,
    project_logs_monitoring,
    project_request_logs_by_day,
)
from app.extensions import db
from app.models import (
    DEV_APPROVAL_APPROVED,
    DEV_APPROVAL_PENDING,
    DEV_APPROVAL_REJECTED,
    AdminUser,
    BlockedIp,
    ClientApiKey,
    ClientApp,
    CorsAllowedOrigin,
    KhqrPayment,
    RegisteredUser,
    RequestLog,
    Setting,
)
from app.persistence import db_enabled, recent_payments, update_lookup
from app.rbac import (
    PERM_MANAGE_API_KEYS,
    PERM_MANAGE_SECURITY,
    PERM_MANAGE_USERS,
    PERM_REFRESH_PAYMENTS,
    PERM_VIEW_DASHBOARD,
    PERM_VIEW_LOGS,
    PERM_VIEW_PAYMENTS,
    assignable_roles,
    can_assign_role,
    can_manage_target,
    normalize_role,
    ROLE_ADMIN,
    ROLE_OPERATOR,
    ROLE_SUPERADMIN,
    ROLE_VIEWER,
    VALID_ROLES,
    _ROLE_PERMISSIONS,
)
from app.services import bakong_service

bp = Blueprint("web", __name__)


@bp.context_processor
def inject_rbac():
    dev = get_current_developer()
    developer_is_approved = bool(
        dev and dev.account_approval_status == DEV_APPROVAL_APPROVED
    )
    portal_ctx = {
        "current_developer": dev,
        "developer_is_approved": developer_is_approved,
        "developer_account_status": (
            dev.account_approval_status if dev else None
        ),
    }

    user = get_current_admin()
    if user is None:
        return {
            "current_admin": None,
            "can": lambda _p: False,
            "can_manage_user": lambda _t: False,
            "role_label": "",
            **portal_ctx,
        }

    from app.rbac import has_permission

    return {
        "current_admin": user,
        "can": lambda perm: has_permission(user, perm),
        "can_manage_user": lambda target: can_manage_target(user, target),
        "role_label": normalize_role(user.role).replace("_", " ").title(),
        **portal_ctx,
    }


def _new_client_key() -> tuple[str, str, str]:
    raw = f"bkpay_{secrets.token_urlsafe(32)}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    prefix = raw[:14]
    return raw, digest, prefix


def _append_app_key(app: ClientApp, admin_id: int | None, label: str) -> str:
    raw, digest, prefix = _new_client_key()
    db.session.add(
        ClientApiKey(
            name=label[:128],
            key_prefix=prefix,
            key_hash=digest,
            created_by_id=admin_id,
            app_id=app.id,
        )
    )
    return raw


def _pop_developer_reveal_key(app_id: int) -> str | None:
    return session.pop(f"developer_reveal_key_{app_id}", None)


def _ensure_app_integration_public_id(app: ClientApp) -> None:
    if app.integration_public_id:
        return
    app.integration_public_id = str(uuid4())
    db.session.commit()


def _active_superadmin_count() -> int:
    return sum(
        1
        for u in AdminUser.query.filter_by(is_active=True).all()
        if normalize_role(u.role) == ROLE_SUPERADMIN
    )


def _safe_admin_redirect_path(path: str) -> bool:
    if not path.startswith("/") or path.startswith("//"):
        return False
    return path == "/admin" or path.startswith("/admin/")


@bp.route("/")
def home():
    """Public product root: developers. Admins use /admin."""
    if get_current_developer():
        return redirect(url_for("web.developer_home"))
    return render_template("app/landing.html")


@bp.route("/login")
def login_redirect():
    """Legacy URL → admin sign-in."""
    nxt = request.args.get("next")
    if nxt and _safe_admin_redirect_path(nxt):
        return redirect(url_for("web.admin_login", next=nxt))
    return redirect(url_for("web.admin_login"))


@bp.route("/logout", methods=["POST"])
def logout_redirect():
    """Legacy URL: clear admin session only."""
    session.pop("admin_id", None)
    session.pop("user", None)
    return redirect(url_for("web.admin_login"))


@bp.route("/register-app", methods=["GET", "POST"])
@developer_approved_required
def register_app_public():
    """Approved developers register a project (site) before an admin issues an API key."""
    dev = get_current_developer()
    if request.method == "POST":
        site = request.form.get("site_url") or ""
        name = request.form.get("app_name") or ""
        desc = request.form.get("description") or ""
        payload, err = try_register_client_app(
            site, name, desc, owner_user_id=dev.id
        )
        if err:
            flash(err, "danger")
        else:
            flash(
                "Project submitted as pending (id=%s). An administrator will review it and issue an API key."
                % payload["id"],
                "success",
            )
            return redirect(url_for("web.developer_home"))
    return render_template("auth/register_integration.html")


@bp.route("/app/projects")
@developer_login_required
def developer_projects_list():
    """Dedicated projects grid — visible to all logged-in developers."""
    dev = get_current_developer()
    apps = (
        ClientApp.query.filter_by(owner_user_id=dev.id)
        .order_by(ClientApp.created_at.desc())
        .all()
    )
    dirty = False
    for app in apps:
        if not app.integration_public_id:
            app.integration_public_id = str(uuid4())
            dirty = True
    if dirty:
        db.session.commit()

    return render_template("app/projects.html", apps=apps)


@bp.route("/app/projects/new", methods=["POST"])
@developer_approved_required
def developer_project_create():
    """Create a new project via the projects page modal form."""
    dev = get_current_developer()
    site = request.form.get("site_url") or ""
    name = request.form.get("app_name") or ""
    desc = request.form.get("description") or ""
    payload, err = try_register_client_app(site, name, desc, owner_user_id=dev.id)
    if err:
        flash(err, "danger")
        return redirect(url_for("web.developer_projects_list"))
    flash(
        "Project created and submitted for review. An administrator must approve it before API keys are issued.",
        "success",
    )
    return redirect(url_for("web.developer_app_project", app_id=payload["id"]))


@bp.route("/auth/register", methods=["GET", "POST"])
def register_account():
    """Create a developer account (separate from admin users)."""
    if get_current_developer():
        return redirect(url_for("web.developer_home"))
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        email_raw = (request.form.get("email") or "").strip()
        email = email_raw or None
        password = request.form.get("password") or ""
        password2 = request.form.get("password_confirm") or ""
        if len(username) < 2 or len(username) > 64:
            flash("Username must be between 2 and 64 characters.", "danger")
        elif email and "@" not in email:
            flash("Please enter a valid email address.", "danger")
        elif len(password) < 8:
            flash("Password must be at least 8 characters.", "danger")
        elif password != password2:
            flash("Passwords do not match.", "danger")
        elif AdminUser.query.filter_by(username=username).first():
            flash("That username is reserved for an administrator account.", "danger")
        else:
            row = RegisteredUser(
                username=username,
                email=email,
                password_hash=generate_password_hash(password),
                is_active=True,
                account_approval_status=DEV_APPROVAL_PENDING,
            )
            db.session.add(row)
            try:
                db.session.commit()
                session["registered_user_id"] = row.id
                session["registered_username"] = row.username
                flash(
                    "Account created. An operator must approve your account before you can create app projects and receive API keys.",
                    "success",
                )
                return redirect(url_for("web.developer_home"))
            except IntegrityError:
                db.session.rollback()
                flash("That username or email is already registered.", "danger")
        return redirect(url_for("web.register_account"))
    return render_template("auth/developer_register.html")


@bp.route("/auth/developer/login", methods=["GET", "POST"])
def developer_login():
    if get_current_developer():
        return redirect(url_for("web.developer_home"))
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        user = verify_registered_user_login(username, password)
        if user:
            session["registered_user_id"] = user.id
            session["registered_username"] = user.username
            nxt = (
                (request.form.get("next") or "").strip()
                or (request.args.get("next") or "").strip()
                or url_for("web.developer_home")
            )
            if not nxt.startswith("/"):
                nxt = url_for("web.developer_home")
            return redirect(nxt)
        flash("Invalid username or password.", "danger")
    return render_template("auth/developer_signin.html")


@bp.route("/auth/developer/logout", methods=["POST"])
def developer_logout():
    session.pop("registered_user_id", None)
    session.pop("registered_username", None)
    return redirect(url_for("web.developer_login"))


@bp.route("/auth/developer")
@developer_login_required
def developer_home():
    dev = get_current_developer()
    apps = (
        ClientApp.query.filter_by(owner_user_id=dev.id)
        .order_by(ClientApp.created_at.desc())
        .all()
    )
    return render_template("app/dashboard.html", apps=apps)


def _developer_owned_app(app_id: int) -> ClientApp | None:
    dev = get_current_developer()
    if dev is None:
        return None
    app = db.session.get(ClientApp, app_id)
    if app is None or app.owner_user_id != dev.id:
        return None
    return app


def _revoke_all_app_api_keys(app: ClientApp) -> None:
    now = datetime.now(timezone.utc)
    for k in (
        ClientApiKey.query.filter_by(app_id=app.id)
        .filter(ClientApiKey.revoked_at.is_(None))
        .all()
    ):
        k.revoked_at = now


def _redirect_if_archived_project(app: ClientApp):
    if not getattr(app, "archived_by_developer", False):
        return None
    flash(
        "This project is disabled. Re-enable it from Config & security → Danger zone.",
        "warning",
    )
    return redirect(
        url_for("web.developer_app_settings", app_id=app.id, tab="danger")
    )


@bp.route("/auth/developer/settings", methods=["GET", "POST"])
@developer_login_required
def developer_account_settings():
    dev = get_current_developer()
    if request.method == "POST":
        raw_email = (request.form.get("email") or "").strip()
        cur = request.form.get("current_password") or ""
        new_pw = request.form.get("new_password") or ""
        new_pw2 = request.form.get("new_password_confirm") or ""

        pwd_change = bool(new_pw or new_pw2 or cur)
        ok = True
        if pwd_change:
            if not check_password_hash(dev.password_hash, cur):
                flash("Current password is incorrect.", "danger")
                ok = False
            elif len(new_pw) < 8:
                flash("New password must be at least 8 characters.", "danger")
                ok = False
            elif new_pw != new_pw2:
                flash("New passwords do not match.", "danger")
                ok = False

        if ok and raw_email:
            if len(raw_email) > 255 or "@" not in raw_email:
                flash("Enter a valid email address.", "danger")
                ok = False

        if ok:
            if pwd_change:
                dev.password_hash = generate_password_hash(new_pw)
            if raw_email:
                dev.email = raw_email
            if pwd_change or raw_email:
                try:
                    db.session.commit()
                except IntegrityError:
                    db.session.rollback()
                    flash("That email is already in use.", "danger")
                else:
                    flash("Account settings saved.", "success")
            else:
                flash("No changes to save.", "info")

    return render_template("app/setting.html", dev=dev)


@bp.route("/app/projects/<int:app_id>")
@developer_login_required
def developer_app_project(app_id):
    app = _developer_owned_app(app_id)
    if app is None:
        abort(404)
    redir = _redirect_if_archived_project(app)
    if redir is not None:
        return redir
    _ensure_app_integration_public_id(app)
    chart = project_request_logs_by_day(app.id, days=7)
    return render_template(
        "app/app_project.html",
        app=app,
        project_chart=chart,
    )


@bp.route("/app/projects/<int:app_id>/integrate")
@developer_login_required
def developer_app_integrate(app_id):
    app = _developer_owned_app(app_id)
    if app is None:
        abort(404)
    redir = _redirect_if_archived_project(app)
    if redir is not None:
        return redir
    _ensure_app_integration_public_id(app)
    revealed_api_key = _pop_developer_reveal_key(app.id)
    active_key_prefix = None
    if app.status == APP_STATUS_APPROVED:
        _k = (
            ClientApiKey.query.filter_by(app_id=app.id)
            .filter(ClientApiKey.revoked_at.is_(None))
            .order_by(ClientApiKey.created_at.desc())
            .first()
        )
        if _k is not None:
            active_key_prefix = _k.key_prefix
    return render_template(
        "app/intergrate.html",
        app=app,
        revealed_api_key=revealed_api_key,
        active_key_prefix=active_key_prefix,
    )


@bp.route("/app/projects/<int:app_id>/api-keys/create", methods=["POST"])
@developer_approved_required
def developer_app_create_api_key(app_id):
    app = _developer_owned_app(app_id)
    if app is None:
        abort(404)
    redir = _redirect_if_archived_project(app)
    if redir is not None:
        return redir
    if app.status != APP_STATUS_APPROVED:
        flash("Only approved projects can create API keys.", "danger")
        return redirect(url_for("web.developer_app_project", app_id=app_id))
    label = (request.form.get("key_label") or "").strip() or f"{app.app_name} — developer"
    _revoke_all_app_api_keys(app)
    raw = _append_app_key(app, None, label[:128])
    db.session.commit()
    session[f"developer_reveal_key_{app_id}"] = raw
    flash(
        "API key rotated. Previous keys no longer work. Copy the new key now — it will not be shown again.",
        "success",
    )
    nxt = (request.form.get("next") or "").strip()
    if nxt == "overview":
        return redirect(url_for("web.developer_app_project", app_id=app_id))
    return redirect(url_for("web.developer_app_integrate", app_id=app_id))


@bp.route("/app/projects/<int:app_id>/settings", methods=["GET", "POST"])
@developer_login_required
def developer_app_settings(app_id):
    app = _developer_owned_app(app_id)
    if app is None:
        abort(404)

    if request.method == "POST":
        name = (request.form.get("app_name") or "").strip()
        desc = (request.form.get("description") or "").strip()
        bank = (request.form.get("default_bank_account") or "").strip()[:255]
        mname = (request.form.get("default_merchant_name") or "").strip()[:255]
        mcity = (request.form.get("default_merchant_city") or "").strip()[:255]

        err = None
        if len(name) < 2 or len(name) > 128:
            err = "App name must be between 2 and 128 characters."
        elif len(desc) > 4000:
            err = "Description is too long."

        new_origin = None
        if err is None and app.status == APP_STATUS_PENDING:
            origin = normalize_site_origin(request.form.get("site_url") or "")
            if not origin:
                err = "Invalid site URL for this project."
            elif is_site_origin_in_use(
                origin,
                exclude_app_id=app.id,
                owner_user_id=app.owner_user_id,
            ):
                err = (
                    "You already have another project using this site URL "
                    "(pending or approved)."
                )
            else:
                new_origin = origin

        if err:
            flash(err, "danger")
        else:
            app.app_name = name
            app.description = desc or "—"
            app.default_bank_account = bank or None
            app.default_merchant_name = mname or None
            app.default_merchant_city = mcity or None
            if new_origin is not None:
                app.site_origin = new_origin

            db.session.commit()
            flash("Project settings saved.", "success")
            return redirect(
                url_for("web.developer_app_settings", app_id=app.id, tab="general")
            )

    tab = (request.args.get("tab") or "general").strip().lower()
    if tab not in ("general", "gateway", "security", "danger"):
        tab = "general"
    if tab == "gateway" and app.status != APP_STATUS_APPROVED:
        tab = "general"
    return render_template("app/project_setting.html", app=app, settings_tab=tab)


@bp.route("/app/projects/<int:app_id>/archive", methods=["POST"])
@developer_login_required
def developer_app_archive(app_id):
    app = _developer_owned_app(app_id)
    if app is None:
        abort(404)
    if app.archived_by_developer:
        flash("Project is already disabled.", "info")
        return redirect(url_for("web.developer_app_settings", app_id=app_id, tab="danger"))
    app.archived_by_developer = True
    app.archived_at = datetime.now(timezone.utc)
    _revoke_all_app_api_keys(app)
    db.session.commit()
    flash(
        "Project disabled. API keys for this project were revoked. "
        "Re-enable below to use the project again (you will need new API keys).",
        "success",
    )
    return redirect(url_for("web.developer_app_settings", app_id=app_id, tab="danger"))


@bp.route("/app/projects/<int:app_id>/unarchive", methods=["POST"])
@developer_login_required
def developer_app_unarchive(app_id):
    app = _developer_owned_app(app_id)
    if app is None:
        abort(404)
    if not app.archived_by_developer:
        flash("Project is not disabled.", "info")
        return redirect(url_for("web.developer_app_settings", app_id=app_id, tab="danger"))
    app.archived_by_developer = False
    app.archived_at = None
    db.session.commit()
    flash(
        "Project re-enabled. Rotate an API key under API & integrate — old keys stay revoked.",
        "success",
    )
    return redirect(url_for("web.developer_app_settings", app_id=app_id, tab="general"))


@bp.route("/app/projects/<int:app_id>/delete", methods=["POST"])
@developer_login_required
def developer_app_delete(app_id):
    app = _developer_owned_app(app_id)
    if app is None:
        abort(404)
    confirm = (request.form.get("confirm_delete") or "").strip()
    if confirm != app.app_name:
        flash("Type the project name exactly to confirm deletion.", "danger")
        return redirect(url_for("web.developer_app_settings", app_id=app_id, tab="danger"))
    for k in ClientApiKey.query.filter_by(app_id=app.id).all():
        db.session.delete(k)
    db.session.delete(app)
    db.session.commit()
    flash("Project and its API keys were permanently deleted.", "success")
    return redirect(url_for("web.developer_projects_list"))


@bp.route("/app/projects/<int:app_id>/gateway", methods=["POST"])
@developer_login_required
def developer_app_gateway(app_id):
    """Bakong payment gateway: merchant email, merchant ID, API token (approved projects)."""
    app = _developer_owned_app(app_id)
    if app is None:
        abort(404)
    redir = _redirect_if_archived_project(app)
    if redir is not None:
        return redir
    if app.status != APP_STATUS_APPROVED:
        flash("Gateway setup is available after your project is approved.", "danger")
        return redirect(
            url_for("web.developer_app_settings", app_id=app_id, tab="gateway")
        )

    email = (request.form.get("merchant_email") or "").strip()[:255]
    mid = (request.form.get("bakong_merchant_id") or "").strip()[:255]
    new_tok = (request.form.get("bakong_token_gateway") or "").strip()
    remove_tok = request.form.get("remove_bakong_token_gateway") == "1"

    if not email or "@" not in email:
        flash("Enter a valid merchant email (Gmail or business email).", "danger")
        return redirect(
            url_for("web.developer_app_settings", app_id=app_id, tab="gateway")
        )
    if not mid:
        flash("Bakong merchant ID is required.", "danger")
        return redirect(
            url_for("web.developer_app_settings", app_id=app_id, tab="gateway")
        )

    if remove_tok:
        app.merchant_email = email
        app.bakong_merchant_id = mid
        app.bakong_token_override = None
        db.session.commit()
        flash(
            "Gateway details saved. Bakong token removed — the platform default token "
            "will be used if the server has BAKONG_TOKEN set.",
            "success",
        )
        return redirect(
            url_for("web.developer_app_settings", app_id=app_id, tab="gateway")
        )

    has_stored_tok = bool((app.bakong_token_override or "").strip())
    if not new_tok and not has_stored_tok:
        flash(
            "Bakong API token is required (paste the token from NBC). "
            "If you already saved one, leave the field blank to keep it.",
            "danger",
        )
        return redirect(
            url_for("web.developer_app_settings", app_id=app_id, tab="gateway")
        )

    app.merchant_email = email
    app.bakong_merchant_id = mid
    if new_tok:
        app.bakong_token_override = new_tok
    db.session.commit()
    flash("Bakong payment gateway credentials saved.", "success")
    return redirect(
        url_for("web.developer_app_settings", app_id=app_id, tab="gateway")
    )


@bp.route("/app/projects/<int:app_id>/logs")
@developer_login_required
def developer_app_logs(app_id):
    app = _developer_owned_app(app_id)
    if app is None:
        abort(404)
    redir = _redirect_if_archived_project(app)
    if redir is not None:
        return redir
    key_ids = [
        r[0]
        for r in db.session.execute(
            select(ClientApiKey.id).where(ClientApiKey.app_id == app.id)
        ).all()
    ]
    logs = []
    logs_monitor = project_logs_monitoring(key_ids, hours=24)
    if key_ids:
        logs = (
            RequestLog.query.filter(RequestLog.api_key_id.in_(key_ids))
            .order_by(RequestLog.created_at.desc())
            .limit(200)
            .all()
        )
    return render_template(
        "app/project_logs.html",
        app=app,
        logs=logs,
        logs_monitor=logs_monitor,
    )


@bp.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("admin_id"):
        return redirect(url_for("web.dashboard"))

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        user = verify_admin_login(username, password)
        if user:
            session["admin_id"] = user.id
            session["user"] = user.username
            nxt = (
                (request.form.get("next") or "").strip()
                or (request.args.get("next") or "").strip()
                or url_for("web.dashboard")
            )
            if not _safe_admin_redirect_path(nxt):
                nxt = url_for("web.dashboard")
            return redirect(nxt)
        flash("Invalid username or password.", "danger")

    return render_template("auth/admin_signin.html")


@bp.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.pop("admin_id", None)
    session.pop("user", None)
    return redirect(url_for("web.admin_login"))


@bp.route("/admin/media/<path:name>")
@permission_required(PERM_VIEW_PAYMENTS)
def media(name):
    safe = Path(name).name
    if safe != name:
        abort(404)
    return send_from_directory(current_app.config["MEDIA_DIR"], safe)


@bp.route("/admin/config")
@permission_required(PERM_VIEW_DASHBOARD)
def site_config():
    import os  # noqa: PLC0415

    def _mask(val: str | None) -> str:
        if not val:
            return ""
        return val[:4] + "•" * max(4, len(val) - 4) if len(val) > 6 else "••••••"

    bakong_token_raw = os.environ.get("BAKONG_TOKEN") or os.environ.get("BAKONG_API_TOKEN")
    khqr_currency    = os.environ.get("KHQR_CURRENCY", "USD")
    khqr_country     = os.environ.get("KHQR_COUNTRY_CODE", "KH")
    bakong_env       = os.environ.get("BAKONG_ENV", "production")

    env_vars = [
        {"key": "BAKONG_TOKEN",      "label": "Bakong API token",      "value": _mask(bakong_token_raw), "set": bool(bakong_token_raw),  "secret": True},
        {"key": "KHQR_CURRENCY",     "label": "KHQR default currency", "value": khqr_currency,          "set": bool(khqr_currency),     "secret": False},
        {"key": "KHQR_COUNTRY_CODE", "label": "KHQR country code",     "value": khqr_country,           "set": bool(khqr_country),      "secret": False},
        {"key": "BAKONG_ENV",        "label": "Bakong environment",     "value": bakong_env,             "set": bool(bakong_env),        "secret": False},
    ]
    return render_template("admin/site_config.html", env_vars=env_vars)


@bp.route("/admin")
@bp.route("/admin/")
@bp.route("/admin/dashboard")
@permission_required(PERM_VIEW_DASHBOARD)
def dashboard():
    stats = {}
    charts = dashboard_charts()
    if db_enabled():
        stats = {
            "api_keys_active": ClientApiKey.query.filter(
                ClientApiKey.revoked_at.is_(None)
            ).count(),
            "api_keys_revoked": ClientApiKey.query.filter(
                ClientApiKey.revoked_at.isnot(None)
            ).count(),
            "khqr_count": KhqrPayment.query.count(),
            "cors_origins": CorsAllowedOrigin.query.count(),
            "blocked_ips": BlockedIp.query.count(),
            "request_logs": RequestLog.query.count(),
            "pending_apps": ClientApp.query.filter_by(status=APP_STATUS_PENDING).count(),
        }
    return render_template(
        "admin/dashboard.html",
        db_enabled=db_enabled(),
        stats=stats,
        charts=charts,
    )


@bp.route("/admin/payments")
@permission_required(PERM_VIEW_PAYMENTS)
def payments():
    return render_template(
        "admin/payments.html",
        db_enabled=db_enabled(),
        recent_payments=recent_payments(),
    )


@bp.route("/admin/payments/<md5>/refresh", methods=["POST"])
@permission_required(PERM_REFRESH_PAYMENTS)
def payment_refresh(md5):
    try:
        status = bakong_service.payment_status(md5)
        info = bakong_service.payment_info(md5)
        session["last_lookup"] = {"md5": md5, "status": status, "info": info}
        update_lookup(md5, status, info)
        flash("Payment data refreshed.", "success")
    except bakong_service.BakongServiceError as e:
        flash(str(e), "danger")
    except Exception as e:
        flash("Lookup failed: {}".format(e), "danger")

    return redirect(url_for("web.payments"))


@bp.route("/admin/api-keys")
@permission_required(PERM_MANAGE_API_KEYS)
def api_keys():
    return redirect(url_for("web.apps_list"))


def _client_app_list_metrics(
    app_ids: list[int],
) -> tuple[dict[int, int], dict[int, datetime]]:
    """Per-app request totals (via API keys) and last API key issuance time."""
    if not app_ids:
        return {}, {}
    counts_rows = db.session.execute(
        select(ClientApiKey.app_id, func.count(RequestLog.id))
        .join(RequestLog, RequestLog.api_key_id == ClientApiKey.id)
        .where(ClientApiKey.app_id.in_(app_ids))
        .group_by(ClientApiKey.app_id)
    ).all()
    request_counts = {int(aid): int(cnt) for aid, cnt in counts_rows}

    rot_rows = db.session.execute(
        select(ClientApiKey.app_id, func.max(ClientApiKey.created_at))
        .where(ClientApiKey.app_id.in_(app_ids))
        .group_by(ClientApiKey.app_id)
    ).all()
    last_key_created = {int(aid): dt for aid, dt in rot_rows}
    return request_counts, last_key_created


@bp.route("/admin/apps")
@permission_required(PERM_MANAGE_API_KEYS)
def apps_list():
    revealed = session.pop("reveal_api_key", None)
    status_filter = (request.args.get("status") or "").strip().lower()
    q = ClientApp.query.order_by(ClientApp.created_at.desc())
    if status_filter in (APP_STATUS_PENDING, APP_STATUS_APPROVED, APP_STATUS_REJECTED):
        q = q.filter(ClientApp.status == status_filter)
    apps = q.options(joinedload(ClientApp.owner_user)).all()
    app_ids = [a.id for a in apps]
    app_request_counts, app_last_key_created = _client_app_list_metrics(app_ids)
    legacy_keys = (
        ClientApiKey.query.filter(ClientApiKey.app_id.is_(None))
        .order_by(ClientApiKey.created_at.desc())
        .all()
    )
    return render_template(
        "admin/apps.html",
        apps=apps,
        legacy_keys=legacy_keys,
        revealed=revealed,
        status_filter=status_filter or None,
        app_request_counts=app_request_counts,
        app_last_key_created=app_last_key_created,
    )


@bp.route("/admin/apps/<int:app_id>")
@permission_required(PERM_MANAGE_API_KEYS)
def app_detail(app_id):
    revealed = session.pop("reveal_api_key", None)
    app = (
        ClientApp.query.filter_by(id=app_id)
        .options(joinedload(ClientApp.owner_user))
        .first()
    )
    if app is None:
        abort(404)
    key_ids = [
        r[0]
        for r in db.session.execute(
            select(ClientApiKey.id).where(ClientApiKey.app_id == app.id)
        ).all()
    ]
    app_log_monitoring = admin_logs_monitoring(hours=24, filter_key_ids=key_ids)
    logs = []
    if key_ids:
        logs = (
            RequestLog.query.filter(RequestLog.api_key_id.in_(key_ids))
            .order_by(RequestLog.created_at.desc())
            .limit(200)
            .all()
        )
    counts_map, _ = _client_app_list_metrics([app.id])
    total_requests = int(counts_map.get(app.id, 0))
    return render_template(
        "admin/app_detail.html",
        app=app,
        logs=logs,
        app_log_monitoring=app_log_monitoring,
        total_requests=total_requests,
        revealed=revealed,
    )


@bp.route("/admin/apps/<int:app_id>/approve", methods=["POST"])
@permission_required(PERM_MANAGE_API_KEYS)
def app_approve(app_id):
    app = db.session.get(ClientApp, app_id)
    if app is None:
        abort(404)
    if app.status != APP_STATUS_PENDING:
        flash("Only pending applications can be approved.", "danger")
        return redirect(url_for("web.app_detail", app_id=app_id))
    if not CorsAllowedOrigin.query.filter_by(origin=app.site_origin).first():
        db.session.add(CorsAllowedOrigin(origin=app.site_origin))
    app.status = APP_STATUS_APPROVED
    app.reviewed_at = datetime.now(timezone.utc)
    app.reviewed_by_id = session.get("admin_id")
    app.review_note = None
    has_active = (
        ClientApiKey.query.filter_by(app_id=app.id)
        .filter(ClientApiKey.revoked_at.is_(None))
        .first()
    )
    if not has_active:
        label = f"{app.app_name} — default"
        raw = _append_app_key(app, session.get("admin_id"), label)
        session["reveal_api_key"] = raw
        flash(
            "Application approved, CORS origin allowlisted, and an API key was generated. Copy it now.",
            "success",
        )
    else:
        flash("Application approved and CORS origin allowlisted.", "success")
    db.session.commit()
    return redirect(url_for("web.app_detail", app_id=app_id))


@bp.route("/admin/apps/<int:app_id>/reject", methods=["POST"])
@permission_required(PERM_MANAGE_API_KEYS)
def app_reject(app_id):
    app = db.session.get(ClientApp, app_id)
    if app is None:
        abort(404)
    if app.status != APP_STATUS_PENDING:
        flash("Only pending applications can be rejected.", "danger")
        return redirect(url_for("web.app_detail", app_id=app_id))
    note = (request.form.get("review_note") or "").strip() or None
    app.status = APP_STATUS_REJECTED
    app.review_note = note
    app.reviewed_at = datetime.now(timezone.utc)
    app.reviewed_by_id = session.get("admin_id")
    db.session.commit()
    flash("Application rejected.", "success")
    return redirect(url_for("web.app_detail", app_id=app_id))


@bp.route("/admin/apps/<int:app_id>/keys", methods=["POST"])
@permission_required(PERM_MANAGE_API_KEYS)
def app_issue_key(app_id):
    app = db.session.get(ClientApp, app_id)
    if app is None:
        abort(404)
    if app.status != APP_STATUS_APPROVED:
        flash("Only approved applications can receive API keys.", "danger")
        return redirect(url_for("web.app_detail", app_id=app_id))
    label = (request.form.get("key_label") or "").strip() or f"{app.app_name} — key"
    raw = _append_app_key(app, session.get("admin_id"), label)
    db.session.commit()
    session["reveal_api_key"] = raw
    flash("New API key created. Copy it now — it will not be shown again.", "success")
    return redirect(url_for("web.app_detail", app_id=app_id))


@bp.route("/admin/api-keys/<int:key_id>/revoke", methods=["POST"])
@permission_required(PERM_MANAGE_API_KEYS)
def api_key_revoke(key_id):
    row = db.session.get(ClientApiKey, key_id)
    if row is None:
        abort(404)
    redirect_app = row.app_id
    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        db.session.commit()
        flash("API key revoked.", "success")
    if redirect_app:
        return redirect(url_for("web.app_detail", app_id=redirect_app))
    return redirect(url_for("web.apps_list"))


@bp.route("/admin/security", methods=["GET", "POST"])
@permission_required(PERM_MANAGE_SECURITY)
def security():
    if request.method == "POST":
        action = (request.form.get("action") or "").strip()
        if action == "cors_methods":
            methods = (request.form.get("cors_methods") or "").strip()
            if not methods:
                flash("CORS methods cannot be empty.", "danger")
            else:
                row = Setting.query.filter_by(key="cors_methods").first()
                if row is None:
                    db.session.add(Setting(key="cors_methods", value=methods))
                else:
                    row.value = methods
                db.session.commit()
                flash("CORS allowed methods updated.", "success")
        elif action == "add_origin":
            origin = (request.form.get("origin") or "").strip().rstrip("/")
            if not origin:
                flash("Origin is required (e.g. https://app.example.com).", "danger")
            else:
                db.session.add(CorsAllowedOrigin(origin=origin))
                try:
                    db.session.commit()
                    flash("Origin allowlisted for CORS.", "success")
                except IntegrityError:
                    db.session.rollback()
                    flash("That origin is already allowlisted.", "danger")
        elif action == "add_block":
            cidr = (request.form.get("cidr") or "").strip()
            note = (request.form.get("note") or "").strip() or None
            if not cidr:
                flash("IP or CIDR is required.", "danger")
            else:
                db.session.add(BlockedIp(cidr=cidr, note=note))
                try:
                    db.session.commit()
                    flash("Block rule added.", "success")
                except IntegrityError:
                    db.session.rollback()
                    flash("That block rule already exists.", "danger")
        return redirect(url_for("web.security"))

    origins = CorsAllowedOrigin.query.order_by(CorsAllowedOrigin.created_at.desc()).all()
    blocks = BlockedIp.query.order_by(BlockedIp.created_at.desc()).all()
    cors_row = Setting.query.filter_by(key="cors_methods").first()
    cors_methods = cors_row.value if cors_row else "GET,POST,HEAD,OPTIONS"
    return render_template(
        "admin/security.html",
        origins=origins,
        blocks=blocks,
        cors_methods=cors_methods,
    )


@bp.route("/admin/security/origin/<int:origin_id>/delete", methods=["POST"])
@permission_required(PERM_MANAGE_SECURITY)
def security_origin_delete(origin_id):
    row = db.session.get(CorsAllowedOrigin, origin_id)
    if row is None:
        abort(404)
    db.session.delete(row)
    db.session.commit()
    flash("Origin removed.", "success")
    return redirect(url_for("web.security"))


@bp.route("/admin/security/block/<int:block_id>/delete", methods=["POST"])
@permission_required(PERM_MANAGE_SECURITY)
def security_block_delete(block_id):
    row = db.session.get(BlockedIp, block_id)
    if row is None:
        abort(404)
    db.session.delete(row)
    db.session.commit()
    flash("IP block removed.", "success")
    return redirect(url_for("web.security"))


@bp.route("/admin/logs")
@permission_required(PERM_VIEW_LOGS)
def logs():
    page = request.args.get("page", 1, type=int)
    q = RequestLog.query.order_by(RequestLog.created_at.desc())
    pagination = q.paginate(page=page, per_page=40, error_out=False)
    monitoring = admin_logs_monitoring(hours=24)
    return render_template("admin/logs.html", pagination=pagination, monitoring=monitoring)


@bp.route("/admin/developers")
@permission_required(PERM_MANAGE_USERS)
def developers_list():
    status_filter = (request.args.get("status") or "").strip().lower()
    q = RegisteredUser.query.order_by(RegisteredUser.created_at.desc())
    if status_filter in (
        DEV_APPROVAL_PENDING,
        DEV_APPROVAL_APPROVED,
        DEV_APPROVAL_REJECTED,
    ):
        q = q.filter(RegisteredUser.account_approval_status == status_filter)
    developers = q.all()
    return render_template(
        "admin/developers.html",
        developers=developers,
        status_filter=status_filter or None,
    )


@bp.route("/admin/developers/<int:user_id>/approve", methods=["POST"])
@permission_required(PERM_MANAGE_USERS)
def developers_approve(user_id):
    row = db.session.get(RegisteredUser, user_id)
    if row is None:
        abort(404)
    if row.account_approval_status == DEV_APPROVAL_APPROVED:
        flash("Account is already approved.", "info")
        return redirect(url_for("web.developers_list"))
    row.account_approval_status = DEV_APPROVAL_APPROVED
    row.account_reviewed_at = datetime.now(timezone.utc)
    row.account_reviewed_by_id = session.get("admin_id")
    row.account_review_note = None
    db.session.commit()
    flash("Developer account approved.", "success")
    return redirect(url_for("web.developers_list"))


@bp.route("/admin/developers/<int:user_id>/reject", methods=["POST"])
@permission_required(PERM_MANAGE_USERS)
def developers_reject(user_id):
    row = db.session.get(RegisteredUser, user_id)
    if row is None:
        abort(404)
    note = (request.form.get("review_note") or "").strip() or None
    row.account_approval_status = DEV_APPROVAL_REJECTED
    row.account_review_note = note
    row.account_reviewed_at = datetime.now(timezone.utc)
    row.account_reviewed_by_id = session.get("admin_id")
    db.session.commit()
    flash("Developer account rejected.", "success")
    return redirect(url_for("web.developers_list"))


@bp.route("/admin/users", methods=["GET", "POST"])
@permission_required(PERM_MANAGE_USERS)
def users_list():
    actor = get_current_admin()
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        role_in = (request.form.get("role") or "").strip().lower()
        if not username or len(username) < 2:
            flash("Username must be at least 2 characters.", "danger")
        elif len(password) < 8:
            flash("Password must be at least 8 characters.", "danger")
        elif role_in not in VALID_ROLES:
            flash("Invalid role.", "danger")
        elif not can_assign_role(actor, role_in):
            flash("You cannot assign that role.", "danger")
        else:
            row = AdminUser(
                username=username,
                password_hash=generate_password_hash(password),
                role=role_in,
                is_active=True,
            )
            db.session.add(row)
            try:
                db.session.commit()
                flash("User created.", "success")
            except IntegrityError:
                db.session.rollback()
                flash("That username is already taken.", "danger")
        return redirect(url_for("web.users_list"))

    users = AdminUser.query.order_by(AdminUser.created_at.desc()).all()
    roles_for_form = assignable_roles(actor.role)
    return render_template(
        "admin/users.html",
        users=users,
        roles_for_form=roles_for_form,
    )


@bp.route("/admin/users/<int:user_id>/role", methods=["POST"])
@permission_required(PERM_MANAGE_USERS)
def users_set_role(user_id):
    actor = get_current_admin()
    target = db.session.get(AdminUser, user_id)
    if target is None:
        abort(404)
    if not can_manage_target(actor, target):
        flash("You cannot edit this user.", "danger")
        return redirect(url_for("web.users_list"))
    new_role = (request.form.get("role") or "").strip().lower()
    if new_role not in VALID_ROLES:
        flash("Invalid role.", "danger")
        return redirect(url_for("web.users_list"))
    if not can_assign_role(actor, new_role):
        flash("You cannot assign that role.", "danger")
        return redirect(url_for("web.users_list"))
    old_super = normalize_role(target.role) == ROLE_SUPERADMIN
    new_super = new_role == ROLE_SUPERADMIN
    if old_super and not new_super and _active_superadmin_count() <= 1:
        flash("Cannot remove the last active superadmin.", "danger")
        return redirect(url_for("web.users_list"))
    target.role = new_role
    db.session.commit()
    flash("Role updated.", "success")
    return redirect(url_for("web.users_list"))


@bp.route("/admin/users/<int:user_id>/toggle-active", methods=["POST"])
@permission_required(PERM_MANAGE_USERS)
def users_toggle_active(user_id):
    actor = get_current_admin()
    target = db.session.get(AdminUser, user_id)
    if target is None:
        abort(404)
    if not can_manage_target(actor, target):
        flash("You cannot edit this user.", "danger")
        return redirect(url_for("web.users_list"))
    if target.id == actor.id:
        flash("You cannot deactivate your own account.", "danger")
        return redirect(url_for("web.users_list"))
    if (
        normalize_role(target.role) == ROLE_SUPERADMIN
        and target.is_active
        and _active_superadmin_count() <= 1
    ):
        flash("Cannot deactivate the last active superadmin.", "danger")
        return redirect(url_for("web.users_list"))
    target.is_active = not target.is_active
    db.session.commit()
    flash("User updated.", "success")
    return redirect(url_for("web.users_list"))


@bp.route("/admin/users/<int:user_id>/password", methods=["POST"])
@permission_required(PERM_MANAGE_USERS)
def users_set_password(user_id):
    actor = get_current_admin()
    target = db.session.get(AdminUser, user_id)
    if target is None:
        abort(404)
    if not can_manage_target(actor, target):
        flash("You cannot edit this user.", "danger")
        return redirect(url_for("web.users_list"))
    password = request.form.get("password") or ""
    if len(password) < 8:
        flash("Password must be at least 8 characters.", "danger")
        return redirect(url_for("web.users_list"))
    target.password_hash = generate_password_hash(password)
    db.session.commit()
    flash("Password updated.", "success")
    return redirect(url_for("web.users_list"))


@bp.route("/admin/roles")
@permission_required(PERM_MANAGE_USERS)
def roles_list():
    # All defined permissions in display order
    _ALL_PERMS_META = [
        {"key": PERM_VIEW_DASHBOARD,    "label": "View dashboard"},
        {"key": PERM_VIEW_PAYMENTS,     "label": "View payments"},
        {"key": PERM_REFRESH_PAYMENTS,  "label": "Refresh payments"},
        {"key": PERM_MANAGE_API_KEYS,   "label": "Manage API keys & apps"},
        {"key": PERM_MANAGE_SECURITY,   "label": "Manage CORS & IP policy"},
        {"key": PERM_VIEW_LOGS,         "label": "View audit logs"},
        {"key": PERM_MANAGE_USERS,      "label": "Manage operators & roles"},
    ]

    _ROLE_META = {
        ROLE_SUPERADMIN: {
            "label": "Superadmin",
            "desc":  "Full unrestricted access. Can manage all operators including other superadmins.",
            "icon":  "fa-solid fa-crown",
            "icon_bg":    "rgba(230, 57, 70, 0.12)",
            "icon_color": "#f87171",
        },
        ROLE_ADMIN: {
            "label": "Admin",
            "desc":  "Full platform access. Cannot manage superadmin accounts.",
            "icon":  "fa-solid fa-user-shield",
            "icon_bg":    "rgba(96, 165, 250, 0.12)",
            "icon_color": "#60a5fa",
        },
        ROLE_OPERATOR: {
            "label": "Operator",
            "desc":  "Day-to-day operations: dashboard, payments, API keys, and logs. No security or user management.",
            "icon":  "fa-solid fa-screwdriver-wrench",
            "icon_bg":    "rgba(240, 201, 106, 0.12)",
            "icon_color": "#f0c96a",
        },
        ROLE_VIEWER: {
            "label": "Viewer",
            "desc":  "Read-only access to dashboard, payments, and logs. Cannot make any changes.",
            "icon":  "fa-solid fa-eye",
            "icon_bg":    "rgba(139, 149, 168, 0.1)",
            "icon_color": "#8b95a8",
        },
    }

    # Count users per role
    role_counts: dict[str, int] = {
        r: int(c)
        for r, c in db.session.query(AdminUser.role, func.count(AdminUser.id))
        .group_by(AdminUser.role)
        .all()
    }

    roles = []
    for role_key in [ROLE_SUPERADMIN, ROLE_ADMIN, ROLE_OPERATOR, ROLE_VIEWER]:
        meta = _ROLE_META.get(role_key, {})
        roles.append({
            "key":         role_key,
            "label":       meta.get("label", role_key.title()),
            "desc":        meta.get("desc", ""),
            "icon":        meta.get("icon", "fa-solid fa-user"),
            "icon_bg":     meta.get("icon_bg", "rgba(139,149,168,.1)"),
            "icon_color":  meta.get("icon_color", "#8b95a8"),
            "permissions": sorted(list(_ROLE_PERMISSIONS.get(role_key, frozenset()))),
            "user_count":  role_counts.get(role_key, 0),
        })

    return render_template(
        "admin/roles.html",
        roles=roles,
        all_permissions=_ALL_PERMS_META,
    )
