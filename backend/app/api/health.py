"""Health check blueprint."""

from flask import Blueprint, jsonify
from sqlalchemy import text

from app.extensions import db

health_bp = Blueprint("health", __name__, url_prefix="/api")


@health_bp.get("/health")
def health_check():
    """Return service and database health status."""
    try:
        db.session.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception:
        return (
            jsonify(
                {
                    "status": "degraded",
                    "service": "nagrik-setu-api",
                    "database": "disconnected",
                }
            ),
            503,
        )

    return jsonify(
        {
            "status": "ok",
            "service": "nagrik-setu-api",
            "database": db_status,
        }
    )
