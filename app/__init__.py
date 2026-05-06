from flask import Flask

from app.config import Config
from app.extensions import db
from app.routes import api_bp, web_bp
from app.security_policy import register_security_hooks


def create_app(config_class=Config):
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )
    app.config.from_object(config_class)

    db.init_app(app)
    from app import models  # noqa: F401

    with app.app_context():
        db.create_all()
        from app.schema import (
            ensure_admin_user_role_column,
            ensure_client_api_key_app_id,
            ensure_client_app_archive_columns,
            ensure_client_app_gateway_columns,
            ensure_client_app_owner_user_id,
            ensure_client_app_portal_columns,
            ensure_registered_user_approval_columns,
        )

        ensure_admin_user_role_column()
        ensure_client_api_key_app_id()
        ensure_client_app_owner_user_id()
        ensure_client_app_portal_columns()
        ensure_client_app_gateway_columns()
        ensure_client_app_archive_columns()
        ensure_registered_user_approval_columns()
        from app.seed import run_seed

        run_seed()

    register_security_hooks(app)

    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp, url_prefix="/api/v1")

    return app
