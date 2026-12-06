"""Authentication blueprint: register, login, and current user."""

from flask import Blueprint, current_app, g, jsonify, request

from app.extensions import db, limiter
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest
from app.utils.decorators import auth_required
from app.utils.errors import APIError
from app.utils.security import create_access_token, hash_password, verify_password

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _auth_rate_limit() -> str:
    return current_app.config.get("RATE_LIMIT_AUTH", "10 per minute")


@auth_bp.post("/register")
@limiter.limit(_auth_rate_limit)
def register():
    """Register a new citizen account (never accepts role from request)."""
    payload = RegisterRequest.model_validate(request.get_json(silent=True) or {})
    normalized_email = payload.email.lower().strip()

    if User.query.filter_by(email=normalized_email).first():
        raise APIError("Email already registered", "EMAIL_EXISTS", 409)

    user = User(
        name=payload.name,
        email=normalized_email,
        password_hash=hash_password(payload.password),
        phone=payload.phone,
        role="citizen",
        department=None,
    )
    db.session.add(user)
    db.session.commit()

    token = create_access_token(user.id, user.role)
    return jsonify({"token": token, "user": user.to_dict()}), 201


@auth_bp.post("/login")
@limiter.limit(_auth_rate_limit)
def login():
    """Authenticate an existing user and return a JWT."""
    payload = LoginRequest.model_validate(request.get_json(silent=True) or {})
    normalized_email = payload.email.lower().strip()

    user = User.query.filter_by(email=normalized_email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise APIError("Invalid credentials", "INVALID_CREDENTIALS", 401)

    token = create_access_token(user.id, user.role)
    return jsonify({"token": token, "user": user.to_dict()}), 200


@auth_bp.get("/me")
@auth_required
def get_me():
    """Return the authenticated user's profile."""
    return jsonify({"user": g.current_user.to_dict()}), 200
