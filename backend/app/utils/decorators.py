"""Authentication and role-based access control decorators."""

from functools import wraps

import jwt
from flask import g, request

from app.extensions import db
from app.models.user import User
from app.utils.errors import APIError
from app.utils.security import decode_access_token


def auth_required(fn):
    """Require a valid Bearer JWT and attach the authenticated user to flask.g."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            raise APIError("Authentication required", "UNAUTHORIZED", 401)

        token = auth_header.removeprefix("Bearer ").strip()
        if not token:
            raise APIError("Authentication required", "UNAUTHORIZED", 401)

        try:
            payload = decode_access_token(token)
            user_id = int(payload["sub"])
        except (jwt.PyJWTError, KeyError, ValueError) as exc:
            raise APIError("Invalid or expired token", "INVALID_TOKEN", 401) from exc

        user = db.session.get(User, user_id)
        if not user:
            raise APIError("User not found", "UNAUTHORIZED", 401)

        g.current_user = user
        return fn(*args, **kwargs)

    return wrapper


def roles_required(*allowed_roles: str):
    """Restrict endpoint access to users whose role is in allowed_roles."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = getattr(g, "current_user", None)
            if not user:
                raise APIError("Authentication required", "UNAUTHORIZED", 401)
            if user.role not in allowed_roles:
                raise APIError(
                    "Access denied. Insufficient permissions.",
                    "FORBIDDEN",
                    403,
                )
            return fn(*args, **kwargs)

        return wrapper

    return decorator
