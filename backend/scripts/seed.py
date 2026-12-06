"""Seed admin, department staff, and sample civic issues from environment variables.

Usage:
    python scripts/seed.py
"""

from datetime import datetime, timedelta, timezone
import os
import sys

from dotenv import load_dotenv

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

load_dotenv()

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models.grievance import (  # noqa: E402
    Grievance,
    GrievanceAuditLog,
    GrievanceStatusHistory,
    generate_tracking_id,
)
from app.models.user import User  # noqa: E402
from app.utils.security import hash_password  # noqa: E402

DEPARTMENT_ACCOUNTS = [
    ("Public Works Officer", "publicworks@nagriksetu.gov.in", "Public Works"),
    ("Sanitation Officer", "sanitation@nagriksetu.gov.in", "Sanitation"),
    ("Water Authority Officer", "water@nagriksetu.gov.in", "Water Authority"),
    ("Electricity Board Officer", "electricity@nagriksetu.gov.in", "Electricity Board"),
    ("Municipal Safety Officer", "safety@nagriksetu.gov.in", "Municipal Safety"),
]

SAMPLE_ISSUES = [
    {
        "title": "Deep pothole cluster near Main Market crossing",
        "description": "Multiple deep potholes have formed along the main market approach road after heavy rain, causing two-wheeler skids and traffic congestion.",
        "category": "Public Infrastructure",
        "department": "Public Works",
        "priority": "high",
        "status": "in-progress",
        "location_text": "Main Market Crossing, Sector 4",
        "lat": 28.6139,
        "lng": 77.2090,
        "confidence": 94,
        "reason": "Road surface damage and commuter hazard clearly indicate Public Works.",
        "summary": "Severe pothole cluster at Main Market Crossing causing traffic and safety risks.",
        "key_details": [
            "Main Market Crossing, Sector 4",
            "Post-rain road damage",
            "Two-wheeler hazard",
        ],
        "days_ago": 3,
    },
    {
        "title": "Overflowing garbage bins outside Ward 7 school",
        "description": "Community dustbins outside the Ward 7 primary school have not been cleared for four days, causing foul odor and stray animals scattering waste.",
        "category": "Sanitation & Waste",
        "department": "Sanitation",
        "priority": "medium",
        "status": "in-review",
        "location_text": "Ward 7 Primary School Road",
        "lat": 28.6215,
        "lng": 77.2142,
        "confidence": 96,
        "reason": "Uncollected municipal waste and sanitation hazard near a school.",
        "summary": "Uncollected garbage overflow outside Ward 7 Primary School for four days.",
        "key_details": ["Ward 7 Primary School", "4 days uncollected", "Hygiene & odor concern"],
        "days_ago": 2,
    },
    {
        "title": "Main water pipeline leakage flooding Oak Street",
        "description": "Pressurized clean water is leaking from an underground main joint at Oak Street, reducing household supply pressure and flooding the sidewalk.",
        "category": "Water Supply",
        "department": "Water Authority",
        "priority": "high",
        "status": "escalated",
        "location_text": "Oak Street & 4th Avenue",
        "lat": 28.6280,
        "lng": 77.2185,
        "confidence": 93,
        "reason": "Active pipeline burst causing water loss and residential pressure drop.",
        "summary": "Pressurized water main leak on Oak Street causing flooding and low pressure.",
        "key_details": [
            "Oak Street & 4th Avenue",
            "Underground pipe joint",
            "Low residential pressure",
        ],
        "days_ago": 1,
    },
    {
        "title": "Broken streetlights along Ring Road stretch",
        "description": "Six consecutive streetlights on the Ring Road pedestrian stretch between Sector 10 and Sector 12 have been dark for a week.",
        "category": "Electricity",
        "department": "Electricity Board",
        "priority": "medium",
        "status": "submitted",
        "location_text": "Ring Road, Sector 10-12",
        "lat": 28.6340,
        "lng": 77.2230,
        "confidence": 91,
        "reason": "Non-functional public street lighting requires Electricity Board maintenance.",
        "summary": "Six streetlights out on Ring Road between Sector 10 and Sector 12 for one week.",
        "key_details": ["Ring Road Sector 10-12", "6 streetlights out", "Night visibility hazard"],
        "days_ago": 1,
    },
    {
        "title": "Missing manhole cover on residential lane",
        "description": "An open storm-water manhole without a cover is exposed in the middle of Street 3 residential lane, posing a serious fall risk for children.",
        "category": "Public Safety",
        "department": "Municipal Safety",
        "priority": "high",
        "status": "resolved",
        "location_text": "Street 3, Sector 8 Residential Block",
        "lat": 28.6190,
        "lng": 77.2045,
        "confidence": 95,
        "reason": "Open manhole in a residential lane is an immediate public safety hazard.",
        "summary": "Open manhole reported on Street 3, Sector 8; cover replaced and secured.",
        "key_details": ["Street 3, Sector 8", "Missing manhole cover", "Immediate safety risk"],
        "days_ago": 5,
    },
]


def _require_seed_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required seed environment variable: {name}")
    return value


def run_seed() -> None:
    """Create admin, department, sample citizen, and sample civic issues idempotently."""
    admin_email = _require_seed_env("SEED_ADMIN_EMAIL").lower()
    admin_password = _require_seed_env("SEED_ADMIN_PASSWORD")
    dept_password = os.environ.get("SEED_DEPT_PASSWORD", "").strip() or admin_password
    citizen_password = os.environ.get("SEED_CITIZEN_PASSWORD", "").strip() or dept_password

    app = create_app()
    with app.app_context():
        created_users = 0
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
            created_users += 1

        for name, email, department in DEPARTMENT_ACCOUNTS:
            if not User.query.filter_by(email=email).first():
                db.session.add(
                    User(
                        name=name,
                        email=email,
                        password_hash=hash_password(dept_password),
                        role="department",
                        department=department,
                    )
                )
                created_users += 1

        sample_citizen = User.query.filter_by(email="citizen@nagriksetu.in").first()
        if not sample_citizen:
            sample_citizen = User(
                name="Aarav Sharma",
                email="citizen@nagriksetu.in",
                password_hash=hash_password(citizen_password),
                phone="9876543210",
                role="citizen",
                department=None,
            )
            db.session.add(sample_citizen)
            created_users += 1

        db.session.flush()

        created_issues = 0
        if Grievance.query.count() == 0:
            now = datetime.now(timezone.utc)
            for item in SAMPLE_ISSUES:
                created_at = now - timedelta(days=item["days_ago"])
                g = Grievance(
                    tracking_id=generate_tracking_id(db.session),
                    title=item["title"],
                    description=item["description"],
                    category=item["category"],
                    department=item["department"],
                    priority=item["priority"],
                    status=item["status"],
                    user_id=sample_citizen.id,
                    citizen_name=sample_citizen.name,
                    citizen_email=sample_citizen.email,
                    citizen_phone=sample_citizen.phone,
                    location_text=item["location_text"],
                    latitude=item["lat"],
                    longitude=item["lng"],
                    location_data={
                        "address": item["location_text"],
                        "lat": item["lat"],
                        "lng": item["lng"],
                        "coordinates": {"lat": item["lat"], "lng": item["lng"]},
                        "source": "GPS",
                    },
                    ai_classification={
                        "category": item["category"],
                        "suggestedDepartment": item["department"],
                        "priority": item["priority"],
                        "confidence": item["confidence"],
                        "confidenceBand": "High",
                        "requiresHumanReview": False,
                        "detectedLanguage": "English",
                        "reason": item["reason"],
                        "summary": item["summary"],
                        "keyDetails": item["key_details"],
                        "aiPath": "ai",
                    },
                    ai_summary=item["summary"],
                    ai_key_details=item["key_details"],
                    ai_path="ai",
                    privacy_consent=True,
                    created_at=created_at,
                    updated_at=created_at,
                )
                db.session.add(g)
                db.session.flush()

                db.session.add(
                    GrievanceStatusHistory(
                        grievance_id=g.id,
                        status="submitted",
                        note="Grievance submitted by citizen.",
                        actor_name=sample_citizen.name,
                        actor_role="citizen",
                        actor_id=sample_citizen.id,
                        visibility="citizen",
                        created_at=created_at,
                    )
                )
                if item["status"] != "submitted":
                    db.session.add(
                        GrievanceStatusHistory(
                            grievance_id=g.id,
                            status=item["status"],
                            note=f"Status updated to {item['status']} by {item['department']}.",
                            actor_name=f"{item['department']} Officer",
                            actor_role="department",
                            visibility="citizen",
                            created_at=created_at + timedelta(hours=2),
                        )
                    )
                db.session.add(
                    GrievanceAuditLog(
                        grievance_id=g.id,
                        action="GRIEVANCE_SEEDED",
                        performed_by={"name": "Seed Script", "role": "system"},
                        new_value={"status": item["status"], "department": item["department"]},
                        reason="Initial sample civic issue",
                        system_generated=True,
                        created_at=created_at,
                    )
                )
                created_issues += 1

        db.session.commit()
        print(
            f"Seed complete: {created_users} account(s), {created_issues} sample issue(s) created."
        )


if __name__ == "__main__":
    run_seed()
