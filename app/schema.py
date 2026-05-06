"""Lightweight schema fixes for SQLite (add columns when missing)."""

import logging
from uuid import uuid4

from sqlalchemy import inspect, text

from app.extensions import db
from app.models import AdminUser, ClientApp
from app.rbac import ROLE_SUPERADMIN, normalize_role

log = logging.getLogger(__name__)


def ensure_admin_user_role_column():
    """Add admin_users.role if migrating from an older DB."""
    try:
        insp = inspect(db.engine)
        cols = {c["name"] for c in insp.get_columns("admin_users")}
    except Exception as e:
        log.debug("Schema inspect skipped: %s", e)
        return

    if "role" in cols:
        return

    with db.engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE admin_users ADD COLUMN role VARCHAR(32) NOT NULL DEFAULT 'admin'"
            )
        )
    log.info("Added column admin_users.role")

    # Guarantee at least one superadmin
    users = AdminUser.query.order_by(AdminUser.id.asc()).all()
    if not users:
        return
    if not any(normalize_role(u.role) == ROLE_SUPERADMIN for u in users):
        users[0].role = ROLE_SUPERADMIN
        db.session.commit()
        log.warning("Promoted user id=%s to superadmin (first account).", users[0].id)


def ensure_client_api_key_app_id():
    """Add client_api_keys.app_id when migrating (links keys to client_apps)."""
    try:
        insp = inspect(db.engine)
        tables = insp.get_table_names()
    except Exception as e:
        log.debug("Schema inspect skipped: %s", e)
        return

    if "client_api_keys" not in tables:
        return
    cols = {c["name"] for c in insp.get_columns("client_api_keys")}
    if "app_id" in cols:
        return

    with db.engine.begin() as conn:
        conn.execute(
            text("ALTER TABLE client_api_keys ADD COLUMN app_id INTEGER")
        )
    log.info("Added column client_api_keys.app_id")


def ensure_client_app_owner_user_id():
    """Add client_apps.owner_user_id when migrating."""
    try:
        insp = inspect(db.engine)
        tables = insp.get_table_names()
    except Exception as e:
        log.debug("Schema inspect skipped: %s", e)
        return

    if "client_apps" not in tables:
        return
    cols = {c["name"] for c in insp.get_columns("client_apps")}
    if "owner_user_id" in cols:
        return

    with db.engine.begin() as conn:
        conn.execute(text("ALTER TABLE client_apps ADD COLUMN owner_user_id INTEGER"))
    log.info("Added column client_apps.owner_user_id")


def ensure_registered_user_approval_columns():
    """Add developer account approval columns when migrating (existing rows default to approved)."""
    try:
        insp = inspect(db.engine)
        tables = insp.get_table_names()
    except Exception as e:
        log.debug("Schema inspect skipped: %s", e)
        return

    if "registered_users" not in tables:
        return
    cols = {c["name"] for c in insp.get_columns("registered_users")}

    dialect = db.engine.dialect.name
    if dialect == "postgresql":
        reviewed_at_sql_type = "TIMESTAMP WITH TIME ZONE"
    else:
        reviewed_at_sql_type = "DATETIME"

    with db.engine.begin() as conn:
        if "account_approval_status" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE registered_users ADD COLUMN account_approval_status "
                    "VARCHAR(16) NOT NULL DEFAULT 'approved'"
                )
            )
            log.info("Added column registered_users.account_approval_status")
        if "account_reviewed_at" not in cols:
            conn.execute(
                text(
                    f"ALTER TABLE registered_users ADD COLUMN account_reviewed_at {reviewed_at_sql_type}"
                )
            )
            log.info("Added column registered_users.account_reviewed_at")
        if "account_review_note" not in cols:
            conn.execute(
                text("ALTER TABLE registered_users ADD COLUMN account_review_note TEXT")
            )
            log.info("Added column registered_users.account_review_note")
        if "account_reviewed_by_id" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE registered_users ADD COLUMN account_reviewed_by_id INTEGER"
                )
            )
            log.info("Added column registered_users.account_reviewed_by_id")


def ensure_client_app_portal_columns():
    """Add developer portal integration fields on client_apps."""
    try:
        insp = inspect(db.engine)
        tables = insp.get_table_names()
    except Exception as e:
        log.debug("Schema inspect skipped: %s", e)
        return

    if "client_apps" not in tables:
        return
    cols = {c["name"] for c in insp.get_columns("client_apps")}

    with db.engine.begin() as conn:
        if "default_bank_account" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE client_apps ADD COLUMN default_bank_account VARCHAR(255)"
                )
            )
            log.info("Added column client_apps.default_bank_account")
        if "default_merchant_name" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE client_apps ADD COLUMN default_merchant_name VARCHAR(255)"
                )
            )
            log.info("Added column client_apps.default_merchant_name")
        if "default_merchant_city" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE client_apps ADD COLUMN default_merchant_city VARCHAR(255)"
                )
            )
            log.info("Added column client_apps.default_merchant_city")
        if "bakong_token_override" not in cols:
            conn.execute(
                text("ALTER TABLE client_apps ADD COLUMN bakong_token_override TEXT")
            )
            log.info("Added column client_apps.bakong_token_override")


def ensure_client_app_gateway_columns():
    """integration_public_id, merchant_email, bakong_merchant_id for developer gateway UI."""
    try:
        insp = inspect(db.engine)
        tables = insp.get_table_names()
    except Exception as e:
        log.debug("Schema inspect skipped: %s", e)
        return

    if "client_apps" not in tables:
        return
    cols = {c["name"] for c in insp.get_columns("client_apps")}

    with db.engine.begin() as conn:
        if "integration_public_id" not in cols:
            conn.execute(
                text("ALTER TABLE client_apps ADD COLUMN integration_public_id VARCHAR(36)")
            )
            log.info("Added column client_apps.integration_public_id")
        if "merchant_email" not in cols:
            conn.execute(
                text("ALTER TABLE client_apps ADD COLUMN merchant_email VARCHAR(255)")
            )
            log.info("Added column client_apps.merchant_email")
        if "bakong_merchant_id" not in cols:
            conn.execute(
                text("ALTER TABLE client_apps ADD COLUMN bakong_merchant_id VARCHAR(255)")
            )
            log.info("Added column client_apps.bakong_merchant_id")

    # Backfill UUIDs where missing
    try:
        for row in ClientApp.query.filter(
            (ClientApp.integration_public_id.is_(None))
            | (ClientApp.integration_public_id == "")
        ).all():
            row.integration_public_id = str(uuid4())
        db.session.commit()
    except Exception as e:
        log.debug("integration_public_id backfill: %s", e)
        db.session.rollback()


def ensure_client_app_archive_columns():
    """archived_by_developer, archived_at for developer disable project."""
    try:
        insp = inspect(db.engine)
        tables = insp.get_table_names()
    except Exception as e:
        log.debug("Schema inspect skipped: %s", e)
        return

    if "client_apps" not in tables:
        return
    cols = {c["name"] for c in insp.get_columns("client_apps")}
    dialect = db.engine.dialect.name

    with db.engine.begin() as conn:
        if "archived_by_developer" not in cols:
            if dialect == "postgresql":
                conn.execute(
                    text(
                        "ALTER TABLE client_apps ADD COLUMN archived_by_developer "
                        "BOOLEAN NOT NULL DEFAULT false"
                    )
                )
            else:
                conn.execute(
                    text(
                        "ALTER TABLE client_apps ADD COLUMN archived_by_developer "
                        "BOOLEAN NOT NULL DEFAULT 0"
                    )
                )
            log.info("Added column client_apps.archived_by_developer")
        if "archived_at" not in cols:
            if dialect == "postgresql":
                conn.execute(
                    text(
                        "ALTER TABLE client_apps ADD COLUMN archived_at "
                        "TIMESTAMP WITH TIME ZONE"
                    )
                )
            else:
                conn.execute(
                    text("ALTER TABLE client_apps ADD COLUMN archived_at DATETIME")
                )
            log.info("Added column client_apps.archived_at")
