"""Flask application factory for Nagrik Setu."""

import os

from flask import Flask, send_from_directory

from app.api.ai import ai_bp
from app.api.auth import auth_bp
from app.api.grievances import grievances_bp
from app.api.health import health_bp
from app.config import get_config
from app.extensions import cors, db, limiter, migrate
from app.utils.errors import register_error_handlers
from app.utils.logging import configure_logging


def create_app(config_name: str | None = None, config_override: dict | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)

    cfg = get_config(config_name)
    app.config.from_object(cfg)
    if config_override:
        app.config.update(config_override)

    configure_logging(app)

    # Extensions
    db.init_app(app)
    migrate.init_app(app, db)
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": app.config.get("CLIENT_ORIGINS", [])}},
        supports_credentials=False,
    )
    limiter.init_app(app)

    # Import models so Flask-Migrate discovers all tables and sequences
    from app import models  # noqa: F401

    # Blueprints
    app.register_blueprint(health_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(grievances_bp)
    app.register_blueprint(ai_bp)

    # Serve uploaded local evidence safely
    upload_root = os.path.abspath(app.config["UPLOAD_FOLDER"])
    os.makedirs(upload_root, exist_ok=True)

    @app.get("/uploads/<path:filename>")
    def serve_upload(filename: str):
        return send_from_directory(upload_root, filename)

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    register_error_handlers(app)
    return app
