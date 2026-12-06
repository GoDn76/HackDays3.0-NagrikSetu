"""Pytest fixtures for Nagrik Setu backend tests."""

import pytest

from app import create_app
from app.extensions import db


@pytest.fixture()
def app():
    """Create a fresh Flask app with an isolated in-memory database per test."""
    test_app = create_app(
        "testing",
        config_override={
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "TESTING": True,
        },
    )
    with test_app.app_context():
        db.create_all()
        yield test_app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Flask test client."""
    return app.test_client()
