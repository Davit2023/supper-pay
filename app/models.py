from datetime import datetime, timezone

from app.extensions import db

DEV_APPROVAL_PENDING = "pending"
DEV_APPROVAL_APPROVED = "approved"
DEV_APPROVAL_REJECTED = "rejected"


def _utcnow():
    return datetime.now(timezone.utc)


class AdminUser(db.Model):
    __tablename__ = "admin_users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(32), nullable=False, default="admin", index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)


class RegisteredUser(db.Model):
    """Developer / integrator account (not admin). Used to own client app registrations."""

    __tablename__ = "registered_users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(255), unique=True, nullable=True, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    account_approval_status = db.Column(
        db.String(16),
        nullable=False,
        default=DEV_APPROVAL_PENDING,
        index=True,
    )
    account_reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    account_review_note = db.Column(db.Text, nullable=True)
    account_reviewed_by_id = db.Column(
        db.Integer, db.ForeignKey("admin_users.id"), nullable=True
    )

    account_reviewed_by = db.relationship(
        "AdminUser", foreign_keys=[account_reviewed_by_id]
    )

    def has_full_developer_access(self) -> bool:
        return self.account_approval_status == DEV_APPROVAL_APPROVED


class ClientApp(db.Model):
    """Third-party integration: registered site + metadata; API keys are issued after approval."""

    __tablename__ = "client_apps"

    id = db.Column(db.Integer, primary_key=True)
    site_origin = db.Column(db.String(512), nullable=False, index=True)
    app_name = db.Column(db.String(128), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")

    status = db.Column(db.String(32), nullable=False, default="pending", index=True)
    review_note = db.Column(db.Text, nullable=True)

    # Developer self-service: hides project from normal use; API keys rejected; keys revoked on archive
    archived_by_developer = db.Column(db.Boolean, nullable=False, default=False, index=True)
    archived_at = db.Column(db.DateTime(timezone=True), nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey("admin_users.id"), nullable=True)
    owner_user_id = db.Column(
        db.Integer, db.ForeignKey("registered_users.id"), nullable=True, index=True
    )

    default_bank_account = db.Column(db.String(255), nullable=True)
    default_merchant_name = db.Column(db.String(255), nullable=True)
    default_merchant_city = db.Column(db.String(255), nullable=True)
    bakong_token_override = db.Column(db.Text, nullable=True)

    # Public id for docs / gateway config (not secret); stable per project
    integration_public_id = db.Column(db.String(36), unique=True, nullable=True, index=True)
    # Bakong / NBC payment setup (developer portal)
    merchant_email = db.Column(db.String(255), nullable=True)
    bakong_merchant_id = db.Column(db.String(255), nullable=True)

    owner_user = db.relationship("RegisteredUser", backref="owned_apps", foreign_keys=[owner_user_id])

    api_keys = db.relationship(
        "ClientApiKey", back_populates="client_app", lazy="dynamic"
    )


class ClientApiKey(db.Model):
    __tablename__ = "client_api_keys"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False)
    key_prefix = db.Column(db.String(24), nullable=False)
    key_hash = db.Column(db.String(64), nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    revoked_at = db.Column(db.DateTime(timezone=True), nullable=True)
    last_used_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("admin_users.id"), nullable=True)
    app_id = db.Column(db.Integer, db.ForeignKey("client_apps.id"), nullable=True, index=True)

    client_app = db.relationship("ClientApp", back_populates="api_keys")


class CorsAllowedOrigin(db.Model):
    __tablename__ = "cors_allowed_origins"

    id = db.Column(db.Integer, primary_key=True)
    origin = db.Column(db.String(512), unique=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)


class BlockedIp(db.Model):
    __tablename__ = "blocked_ips"

    id = db.Column(db.Integer, primary_key=True)
    cidr = db.Column(db.String(64), unique=True, nullable=False)
    note = db.Column(db.String(256), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)


class Setting(db.Model):
    __tablename__ = "settings"

    key = db.Column(db.String(64), primary_key=True)
    value = db.Column(db.Text, nullable=False)


class RequestLog(db.Model):
    __tablename__ = "request_logs"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    ip = db.Column(db.String(64), nullable=False)
    method = db.Column(db.String(16), nullable=False)
    path = db.Column(db.String(1024), nullable=False)
    status_code = db.Column(db.Integer, nullable=False)
    duration_ms = db.Column(db.Integer, nullable=False)
    origin = db.Column(db.String(512), nullable=True)
    user_agent = db.Column(db.String(512), nullable=True)
    api_key_id = db.Column(db.Integer, nullable=True)


class KhqrPayment(db.Model):
    __tablename__ = "khqr_payments"

    id = db.Column(db.Integer, primary_key=True)
    md5 = db.Column(db.String(64), nullable=False, index=True)
    qr_payload = db.Column(db.Text, nullable=False)
    deeplink = db.Column(db.Text, nullable=False)
    image_filename = db.Column(db.String(512), nullable=True)

    bank_account = db.Column(db.String(255), nullable=False)
    merchant_name = db.Column(db.String(255), nullable=False)
    merchant_city = db.Column(db.String(255), nullable=False)
    amount = db.Column(db.Numeric(18, 4), nullable=False)
    currency = db.Column(db.String(16), nullable=False)

    source = db.Column(db.String(16), nullable=False, default="web")

    last_status = db.Column(db.JSON, nullable=True)
    last_payment = db.Column(db.JSON, nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
    )
