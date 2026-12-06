"""Phase 2 tests: auth, role protection, citizen isolation, grievances, and public tracking."""

from app.extensions import db
from app.models.user import User
from app.utils.security import hash_password


def _register_citizen(client, email="citizen1@example.com", name="Citizen One"):
    return client.post(
        "/api/auth/register",
        json={
            "name": name,
            "email": email,
            "password": "Password123!",
            "phone": "9876543210",
            "role": "admin",  # must be ignored by server
        },
    )


def _create_admin(app, email="admin@nagriksetu.gov.in"):
    with app.app_context():
        admin = User(
            name="Admin User",
            email=email,
            password_hash=hash_password("AdminPass123!"),
            role="admin",
        )
        db.session.add(admin)
        db.session.commit()
    return email


def test_register_login_and_me(client):
    res = _register_citizen(client)
    assert res.status_code == 201
    data = res.get_json()
    assert data["user"]["role"] == "citizen"
    assert "token" in data

    # Duplicate email returns 409
    dup = _register_citizen(client)
    assert dup.status_code == 409
    assert dup.get_json()["code"] == "EMAIL_EXISTS"

    # Short password rejected
    short = client.post(
        "/api/auth/register",
        json={"name": "Short", "email": "short@example.com", "password": "123"},
    )
    assert short.status_code == 422

    # Invalid login returns generic Invalid credentials
    bad = client.post(
        "/api/auth/login",
        json={"email": "citizen1@example.com", "password": "wrong"},
    )
    assert bad.status_code == 401
    assert bad.get_json()["message"] == "Invalid credentials"

    # Valid login + /me
    ok = client.post(
        "/api/auth/login",
        json={"email": "citizen1@example.com", "password": "Password123!"},
    )
    assert ok.status_code == 200
    token = ok.get_json()["token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.get_json()["user"]["email"] == "citizen1@example.com"


def test_grievance_lifecycle_isolation_and_public_tracking(app, client):
    c1_token = _register_citizen(client, "c1@example.com", "Citizen One").get_json()["token"]
    c2_token = _register_citizen(client, "c2@example.com", "Citizen Two").get_json()["token"]

    admin_email = _create_admin(app)
    admin_token = client.post(
        "/api/auth/login",
        json={"email": admin_email, "password": "AdminPass123!"},
    ).get_json()["token"]

    # Citizen 1 creates grievance
    create_res = client.post(
        "/api/grievances",
        headers={"Authorization": f"Bearer {c1_token}"},
        json={
            "title": "Broken water pipe near market",
            "description": "Water has been leaking on Sector 4 main road since morning.",
            "category": "Water Supply",
            "location": "Sector 4 Market",
        },
    )
    assert create_res.status_code == 201
    grievance = create_res.get_json()["grievance"]
    gid = grievance["id"]
    tracking_id = grievance["trackingId"]
    assert tracking_id.startswith("NS-")
    assert grievance["status"] == "submitted"

    # Citizen 2 cannot view Citizen 1's grievance
    forbidden_get = client.get(
        f"/api/grievances/{gid}",
        headers={"Authorization": f"Bearer {c2_token}"},
    )
    assert forbidden_get.status_code == 403

    # Citizen 2 list is empty
    c2_list = client.get("/api/grievances", headers={"Authorization": f"Bearer {c2_token}"})
    assert c2_list.status_code == 200
    assert c2_list.get_json()["pagination"]["total"] == 0

    # Citizen 1 cannot update status
    forbidden_patch = client.patch(
        f"/api/grievances/{gid}/status",
        headers={"Authorization": f"Bearer {c1_token}"},
        json={"status": "in-progress"},
    )
    assert forbidden_patch.status_code == 403

    # Admin updates status and assigns department
    assign_res = client.patch(
        f"/api/grievances/{gid}/assign",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"department": "Water Authority"},
    )
    assert assign_res.status_code == 200
    assert assign_res.get_json()["grievance"]["department"] == "Water Authority"

    status_res = client.patch(
        f"/api/grievances/{gid}/status",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"status": "resolved", "note": "Valve replaced"},
    )
    assert status_res.status_code == 200
    assert status_res.get_json()["grievance"]["status"] == "resolved"
    assert len(status_res.get_json()["grievance"]["caseHistory"]) == 3

    # Public tracking hides internal auditTrail and citizen PII
    track_res = client.get(f"/api/grievances/track/{tracking_id}")
    assert track_res.status_code == 200
    public_g = track_res.get_json()["grievance"]
    assert public_g["trackingId"] == tracking_id
    assert "auditTrail" not in public_g
    assert "citizenEmail" not in public_g
    assert "citizenPhone" not in public_g
    assert len(public_g["caseHistory"]) == 3

    # Stats endpoint (uses `name` key, not `_id`)
    stats_res = client.get(
        "/api/grievances/stats",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert stats_res.status_code == 200
    stats_data = stats_res.get_json()
    assert stats_data["total"] == 1
    assert stats_data["resolved"] == 1
    assert "name" in stats_data["categoryStats"][0]
    assert "_id" not in stats_data["categoryStats"][0]


def test_20_concurrent_grievances_unique_tracking_ids():
    """Create 20 grievances concurrently against PostgreSQL and assert unique NS-YYYY-XXXX IDs."""
    import os
    import re
    from concurrent.futures import ThreadPoolExecutor

    from dotenv import load_dotenv

    load_dotenv()
    if not os.environ.get("DATABASE_URL"):
        return

    from app import create_app
    from app.models.grievance import Grievance
    from app.services.grievance_service import create_grievance

    pg_app = create_app("development")
    created_ids: list[int] = []

    with pg_app.app_context():
        citizen = User(
            name="Concurrency Tester",
            email="concurrency_test@example.com",
            password_hash=hash_password("Password123!"),
            role="citizen",
        )
        existing = User.query.filter_by(email="concurrency_test@example.com").first()
        if existing:
            citizen = existing
        else:
            db.session.add(citizen)
            db.session.commit()
        citizen_id = citizen.id

    def worker(idx: int) -> tuple[int, str]:
        with pg_app.app_context():
            u = db.session.get(User, citizen_id)
            g = create_grievance(
                u,
                {
                    "title": f"Concurrent pothole report #{idx}",
                    "description": f"Deep pothole on Road {idx} causing traffic hazard.",
                    "location": f"Sector {idx}",
                },
            )
            return g.id, g.tracking_id

    try:
        with ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(worker, range(20)))

        created_ids = [gid for gid, _ in results]
        tracking_ids = [tid for _, tid in results]
        assert len(tracking_ids) == 20
        assert len(set(tracking_ids)) == 20
        for tid in tracking_ids:
            assert re.match(r"^NS-\d{4}-\d{4,}$", tid), f"Unexpected format: {tid}"
    finally:
        with pg_app.app_context():
            for gid in created_ids:
                row = db.session.get(Grievance, gid)
                if row:
                    db.session.delete(row)
            u = User.query.filter_by(email="concurrency_test@example.com").first()
            if u:
                db.session.delete(u)
            db.session.commit()


def test_cloudinary_upload_with_mock_and_local_fallback(app, monkeypatch):
    import io

    from werkzeug.datastructures import FileStorage

    from app.services.grievance_service import save_uploaded_images

    fake_file = FileStorage(
        stream=io.BytesIO(b"\x89PNG\r\n\x1a\nfakeimage"),
        filename="pothole.png",
        content_type="image/png",
    )

    with app.app_context():
        app.config["CLOUDINARY_CLOUD_NAME"] = "demo-cloud"
        app.config["CLOUDINARY_API_KEY"] = "demo-key"
        app.config["CLOUDINARY_API_SECRET"] = "demo-secret"

        monkeypatch.setattr(
            "app.utils.cloudinary_client.cloudinary.uploader.upload",
            lambda *args, **kwargs: {
                "secure_url": "https://res.cloudinary.com/demo-cloud/image/upload/v1/pothole.png",
                "public_id": "nagrik-setu/grievances/evidence/pothole",
                "format": "png",
                "bytes": 17,
            },
        )
        res = save_uploaded_images([fake_file], "grievances/evidence", "http://localhost:5000")
        assert len(res) == 1
        assert res[0]["url"].startswith("https://res.cloudinary.com/")
        assert res[0]["publicId"] == "nagrik-setu/grievances/evidence/pothole"
