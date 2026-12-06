"""Seed admin and department staff accounts from environment variables.

Usage:
    python scripts/seed.py
"""

import os
import sys

from dotenv import load_dotenv

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

load_dotenv()

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models.user import User  # noqa: E402
from app.utils.security import hash_password  # noqa: E402

DEPARTMENT_ACCOUNTS = [
    ("Public Works Officer", "publicworks@nagriksetu.gov.in", "Public Works"),
    ("Sanitation Officer", "sanitation@nagriksetu.gov.in", "Sanitation"),
    ("Water Authority Officer", "water@nagriksetu.gov.in", "Water Authority"),
    ("Electricity Board Officer", "electricity@nagriksetu.gov.in", "Electricity Board"),
    ("Municipal Safety Officer", "safety@nagriksetu.gov.in", "Municipal Safety"),
]


def _require_seed_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required seed environment variable: {name}")
    return value


def run_seed() -> None:
    """Create admin and department users idempotently without printing secrets."""
    admin_email = _require_seed_env("SEED_ADMIN_EMAIL").lower()
    admin_password = _require_seed_env("SEED_ADMIN_PASSWORD")
    dept_password = os.environ.get("SEED_DEPT_PASSWORD", "").strip() or admin_password

    app = create_app()
    with app.app_context():
        created = 0
        admin = User.query.filter_by(email=admin_email).first()
        if not admin:
            admin = User(
                name="System Administrator",
                email=admin_email,
                password_hash=hash_password(admin_password),
                role="admin",
                department=None,
            )
            db.session.add(admin)
            created += 1

        for name, email, department in DEPARTMENT_ACCOUNTS:
            existing = User.query.filter_by(email=email).first()
            if not existing:
                db.session.add(
                    User(
                        name=name,
                        email=email,
                        password_hash=hash_password(dept_password),
                        role="department",
                        department=department,
                    )
                )
                created += 1

        db.session.commit()
        print(f"Seed complete: {created} account(s) created.")


if __name__ == "__main__":
    run_seed()
