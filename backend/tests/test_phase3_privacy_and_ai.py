"""Phase 3 tests: PII masking, Gemini integration (mocked), and deterministic fallbacks."""

from unittest.mock import MagicMock

from app.extensions import db
from app.models.user import User
from app.services.privacy.pii_masker import mask_pii
from app.utils.security import hash_password


def _register_and_login(client, email="c@example.com"):
    res = client.post(
        "/api/auth/register",
        json={"name": "Citizen", "email": email, "password": "Password123!"},
    )
    return res.get_json()["token"]


def _create_admin_token(app, client):
    with app.app_context():
        admin = User(
            name="Admin",
            email="admin@nagriksetu.gov.in",
            password_hash=hash_password("AdminPass123!"),
            role="admin",
        )
        db.session.add(admin)
        db.session.commit()
    return client.post(
        "/api/auth/login",
        json={"email": "admin@nagriksetu.gov.in", "password": "AdminPass123!"},
    ).get_json()["token"]


def test_pii_masker_masks_sensitive_fields():
    raw = (
        "Contact Rahul at 9876543210 or rahul.sharma@example.com, "
        "Aadhaar 1234 5678 9012, House No. 42B, PIN 110001."
    )
    res = mask_pii(raw)
    assert res.masking_applied is True
    assert res.detected_pii["phone"] is True
    assert res.detected_pii["email"] is True
    assert res.detected_pii["idNumber"] is True
    assert res.detected_pii["pinCode"] is True
    assert res.detected_pii["houseNumber"] is True
    assert "9876543210" not in res.masked_text
    assert "rahul.sharma@example.com" not in res.masked_text
    assert "1234 5678 9012" not in res.masked_text
    assert "110001" not in res.masked_text
    assert "[PHONE_MASKED]" in res.masked_text
    assert "[EMAIL_MASKED]" in res.masked_text
    assert "[ID_MASKED]" in res.masked_text
    assert "[PIN_MASKED]" in res.masked_text


def test_ai_endpoints_fallback_when_gemini_missing_or_fails(app, client, monkeypatch):
    # Ensure Gemini key is missing
    app.config["GEMINI_API_KEY"] = ""
    token = _register_and_login(client)
    admin_token = _create_admin_token(app, client)

    # 1. Classify fallback
    cls_res = client.post(
        "/api/ai/classify",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Exposed electric wire sparking near school",
            "description": "Live wire is sparking on main pole outside school gate, urgent danger.",
            "location": "Sector 5",
        },
    )
    assert cls_res.status_code == 200
    cls_data = cls_res.get_json()
    assert cls_data["aiPath"] == "fallback"
    assert cls_data["suggestedDepartment"] == "Electricity Board"
    assert cls_data["priority"] == "high"

    # 2. Draft complaint fallback
    draft_res = client.post(
        "/api/ai/draft-complaint",
        headers={"Authorization": f"Bearer {token}"},
        json={"text": "mere ghar ke paas kachra bahut jama hai 5 din se", "tone": "Formal"},
    )
    assert draft_res.status_code == 200
    assert draft_res.get_json()["aiPath"] == "fallback"
    assert "Respected Sir/Madam" in draft_res.get_json()["formalDescription"]

    # 3. Chat fallback (civic + out-of-scope)
    oos = client.post("/api/ai/chat", json={"message": "Solve this python homework equation"})
    assert oos.status_code == 200
    assert oos.get_json()["outOfScope"] is True
    assert oos.get_json()["aiPath"] == "fallback"

    # 4. Create grievance -> check duplicate -> authority report
    g_res = client.post(
        "/api/grievances",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Garbage overflow in Sector 7",
            "description": "Garbage bins have been overflowing for 4 days near Sector 7 market.",
            "location": "Sector 7 Market",
        },
    )
    assert g_res.status_code == 201
    gid = g_res.get_json()["grievance"]["id"]

    dup_res = client.post(
        "/api/ai/check-duplicate",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Garbage overflow in Sector 7",
            "description": "Garbage bins overflowing near Sector 7 market for days.",
        },
    )
    assert dup_res.status_code == 200
    assert dup_res.get_json()["isDuplicate"] is True
    assert dup_res.get_json()["aiPath"] == "fallback"

    # Citizen forbidden from authority-report
    forbidden = client.post(
        "/api/ai/authority-report",
        headers={"Authorization": f"Bearer {token}"},
        json={"grievanceId": gid},
    )
    assert forbidden.status_code == 403

    # Admin generates authority report
    rep = client.post(
        "/api/ai/authority-report",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"grievanceId": gid, "context": "Dispatch sanitation truck"},
    )
    assert rep.status_code == 200
    assert rep.get_json()["aiPath"] == "fallback"
    assert "AUTHORITY ACTION BRIEF" in rep.get_json()["report"]

    # 5. Mock Gemini returning garbage JSON -> still falls back cleanly
    app.config["GEMINI_API_KEY"] = "fake-key-for-test"
    app.config["GEMINI_MODEL"] = "gemini-2.5-flash"
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = MagicMock(text="{not valid json")
    monkeypatch.setattr("app.services.ai.gemini_client.genai.Client", lambda **kwargs: mock_client)

    garbage_res = client.post(
        "/api/ai/classify",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Water pipeline leaking",
            "description": "Main water pipe has a leak on Oak Road.",
        },
    )
    assert garbage_res.status_code == 200
    assert garbage_res.get_json()["aiPath"] == "fallback"


def test_ai_classify_uses_gemini_and_masks_pii(app, client, monkeypatch):
    app.config["GEMINI_API_KEY"] = "fake-key-for-test"
    app.config["GEMINI_MODEL"] = "gemini-2.5-flash"
    token = _register_and_login(client)

    captured_prompts = []

    def fake_generate_content(*, model, contents, config):
        captured_prompts.append(contents[0])
        return MagicMock(
            text=(
                '{"category": "Water Supply", "suggestedDepartment": "Water Authority", '
                '"priority": "high", "confidence": 92, "detectedLanguage": "English", '
                '"reason": "Active water main burst reported.", '
                '"summary": "Burst water pipe flooding the street.", '
                '"keyDetails": ["Burst pipe", "Street flooding"]}'
            )
        )

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = fake_generate_content
    monkeypatch.setattr("app.services.ai.gemini_client.genai.Client", lambda **kwargs: mock_client)

    res = client.post(
        "/api/ai/classify",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Water pipe burst",
            "description": "Call me at 9876543210 or test@example.com, pipe burst near Sector 9.",
        },
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["aiPath"] == "ai"
    assert data["category"] == "Water Supply"
    assert data["confidence"] == 92
    assert len(captured_prompts) == 1
    assert "9876543210" not in captured_prompts[0]
    assert "test@example.com" not in captured_prompts[0]
    assert "[PHONE_MASKED]" in captured_prompts[0]
    assert "[EMAIL_MASKED]" in captured_prompts[0]
