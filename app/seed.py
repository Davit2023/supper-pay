import logging
import os
import secrets

from werkzeug.security import generate_password_hash

from app.extensions import db
from app.models import AdminUser, Setting
from app.rbac import ROLE_SUPERADMIN

log = logging.getLogger(__name__)


def run_seed():
    """Create default admin and baseline settings when the database is empty."""
    if AdminUser.query.count() > 0:
        if Setting.query.filter_by(key="cors_methods").first() is None:
            db.session.add(
                Setting(key="cors_methods", value="GET,POST,HEAD,OPTIONS")
            )
            db.session.commit()
        return

    bootstrap = os.getenv("ADMIN_BOOTSTRAP_PASSWORD", "").strip()
    if not bootstrap:
        bootstrap = secrets.token_urlsafe(14)
        log.warning(
            "Seeded admin user 'admin' with random password (not stored): %s",
            bootstrap,
        )
    else:
        log.warning("Seeded admin user 'admin' using ADMIN_BOOTSTRAP_PASSWORD from environment")

    db.session.add(
        AdminUser(
            username="admin",
            password_hash=generate_password_hash(bootstrap),
            role=ROLE_SUPERADMIN,
            is_active=True,
        )
    )
    db.session.add(
        Setting(key="cors_methods", value="GET,POST,HEAD,OPTIONS")
    )
    db.session.commit()
