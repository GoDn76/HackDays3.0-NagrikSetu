"""Phase 1 tests: config fail-fast, health endpoint, security headers, and models."""

import pytest

from app.config import get_config
from app.extensions import db
from app.models.grievance import Grievance, GrievanceStatusHistory, generate_tracking_id
from app.models.user import User
from app.utils.security import hash_password


def test_config_fails_fast_when_required_env_missing(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("CLIENT_ORIGIN", raising=False)

    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        get_config("development")


def test_health_endpoint_and_security_headers(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "ok"
    assert data["service"] == "nagrik-setu-api"
    assert data["database"] == "connected"
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"


def test_models_and_tracking_id_generation(app):
    user = User(
        name="Test Citizen",
        email="citizen@example.com",
        password_hash=hash_password("StrongPass123!"),
        role="citizen",
    )
    db.session.add(user)
    db.session.flush()

    tracking_id = generate_tracking_id(db.session)
    assert tracking_id.startswith("NS-")

    grievance = Grievance(
        tracking_id=tracking_id,
        title="Broken streetlight on Main Road",
        description="Streetlights have been out for 3 days near the market.",
        category="Electricity",
        department="Electricity Board",
        priority="medium",
        status="submitted",
        user_id=user.id,
        citizen_name=user.name,
        citizen_email=user.email,
    )
    db.session.add(grievance)
    db.session.flush()

    history = GrievanceStatusHistory(
        grievance_id=grievance.id,
        status="submitted",
        note="Submitted by citizen",
        actor_name=user.name,
        actor_role="citizen",
        actor_id=user.id,
        visibility="citizen",
    )
    db.session.add(history)
    db.session.commit()

    assert grievance.to_dict()["trackingId"] == tracking_id
    assert len(grievance.to_public_dict()["caseHistory"]) == 1
