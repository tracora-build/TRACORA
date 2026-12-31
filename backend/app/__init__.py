"""TRACORA application factory."""
from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from flask import Flask
from sqlalchemy import text
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import get_config
from .errors import register_error_handlers
from .extensions import cors, db, jwt, limiter, migrate
from .logging_config import configure_logging

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def create_app(config_name: str | None = None) -> Flask:
    load_dotenv(os.path.join(BACKEND_DIR, ".env"))
    config = get_config(config_name)
    app = Flask(__name__)
    app.config.from_object(config)
    configure_logging(app.config["LOG_LEVEL"], app.config["LOG_JSON"])
    log = logging.getLogger("tracora")
    for name in config.EPHEMERAL_SECRETS:
        log.warning("%s not configured: using an ephemeral value (development/testing only).", name)

    if app.config["TRUSTED_PROXY_COUNT"]:
        n = app.config["TRUSTED_PROXY_COUNT"]
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=n, x_proto=n, x_host=n)  # type: ignore[method-assign]

    db.init_app(app)
    migrate.init_app(app, db, directory=os.path.join(BACKEND_DIR, "migrations"))
    jwt.init_app(app)
    limiter.init_app(app)
    cors.init_app(
        app,
        resources={r"/api/*": {
            "origins": app.config["CORS_ORIGINS"],
            "methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            "allow_headers": ["Authorization", "Content-Type", "X-Request-ID"],
            "expose_headers": ["X-Request-ID", "Retry-After", "Content-Disposition", "X-Report-Id",
                               "X-Report-Content-SHA256", "X-Report-Signature", "X-Report-Signature-Key-Id"],
            "supports_credentials": False, "max_age": 600,
        }},
    )

    from . import models  # noqa: F401  (register metadata)
    from .db_security import register_session_events
    from .middleware import register_access_control, register_request_security
    from .routes import register_blueprints
    from .services import storage_service
    from .utils.auth import public, register_jwt_callbacks
    from .utils.mfa_encryption import MFAEncryptor
    from .utils.signing import SigningKeyRing

    app.extensions["tracora_mfa_encryptor"] = MFAEncryptor(app.config["MFA_ENCRYPTION_KEYS"])
    app.extensions["tracora_signing"] = SigningKeyRing(app.config["AUDIT_SIGNING_KEYS"])
    app.extensions["tracora_storage"] = storage_service.build_storage(app.config)

    register_error_handlers(app)
    register_request_security(app)
    register_access_control(app)
    register_jwt_callbacks()
    register_session_events()
    register_blueprints(app)

    @app.get("/api/health")
    @app.get("/api/v1/health")
    @public
    def health():
        from .utils.responses import success
        try:
            db.session.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001 - health must never raise
            log.exception("health_check_database_failure")
            from .errors import error_response
            return error_response(503, "service_unavailable", "Database unavailable.")
        return success({"service": "tracora-backend", "database": "ok"}, "Healthy.")

    from .cli import register_cli
    register_cli(app)
    return app
