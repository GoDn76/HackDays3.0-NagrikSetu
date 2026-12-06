"""AI API blueprint powered by Gemini with PII masking and fallback rules."""

from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request

from app.extensions import db, limiter
from app.models.grievance import Grievance
from app.schemas.ai import (
    AssistantChatRequest,
    AuthorityReportRequest,
    ClassifyRequest,
    DraftComplaintRequest,
    DuplicateCheckRequest,
)
from app.services.ai.classifier import classify_grievance
from app.services.ai.drafting import chat_with_assistant, draft_formal_complaint
from app.services.ai.duplicates import check_duplicate_grievance
from app.services.ai.summarizer import generate_authority_report
from app.utils.decorators import auth_required, roles_required
from app.utils.errors import APIError

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")


def _ai_rate_limit() -> str:
    return current_app.config.get("RATE_LIMIT_AI", "20 per minute")


@ai_bp.post("/classify")
@auth_required
@limiter.limit(_ai_rate_limit)
def classify():
    """Classify grievance text (and optional image) and extract key details."""
    images: list[tuple[bytes, str]] = []
    if request.content_type and "multipart/form-data" in request.content_type:
        payload = ClassifyRequest.model_validate(
            {
                "title": request.form.get("title", ""),
                "description": request.form.get("description", ""),
                "location": request.form.get("location") or None,
            }
        )
        for file in request.files.getlist("images"):
            if file and file.mimetype and file.mimetype.startswith("image/"):
                images.append((file.read(), file.mimetype))
    else:
        payload = ClassifyRequest.model_validate(request.get_json(silent=True) or {})

    if not payload.title.strip() and not payload.description.strip():
        raise APIError("Please provide title or description", "VALIDATION_ERROR", 400)

    result = classify_grievance(
        title=payload.title,
        description=payload.description,
        location_text=payload.location,
        images=images,
    )
    result["timestamp"] = datetime.now(timezone.utc).isoformat()
    return jsonify(result), 200


@ai_bp.post("/check-duplicate")
@auth_required
@limiter.limit(_ai_rate_limit)
def check_duplicate():
    """Check if a new report matches recent open grievances."""
    payload = DuplicateCheckRequest.model_validate(request.get_json(silent=True) or {})
    if not payload.title.strip() and not payload.description.strip():
        return jsonify({"isDuplicate": False, "similarity": 0, "aiPath": "fallback"}), 200

    query = Grievance.query.filter(Grievance.status.notin_(["resolved", "closed"]))
    if payload.category:
        query = query.filter(Grievance.category == payload.category)
    recent = query.order_by(Grievance.created_at.desc()).limit(50).all()

    candidates = [
        {
            "trackingId": item.tracking_id,
            "title": item.title,
            "description": item.description,
            "status": item.status,
            "category": item.category,
            "locationText": item.location_text or "",
        }
        for item in recent
    ]
    result = check_duplicate_grievance(
        title=payload.title,
        description=payload.description,
        candidates=candidates,
        location_text=payload.location,
    )
    return jsonify(result), 200


@ai_bp.post("/draft-complaint")
@auth_required
@limiter.limit(_ai_rate_limit)
def draft_complaint():
    """Convert rough Hindi/Hinglish/English text into a clear formal complaint."""
    payload = DraftComplaintRequest.model_validate(request.get_json(silent=True) or {})
    result = draft_formal_complaint(text=payload.text, tone=payload.tone)
    return jsonify(result), 200


@ai_bp.post("/authority-report")
@auth_required
@roles_required("admin", "department")
@limiter.limit(_ai_rate_limit)
def authority_report():
    """Generate a formal authority-ready briefing report for a grievance."""
    payload = AuthorityReportRequest.model_validate(request.get_json(silent=True) or {})
    grievance = db.session.get(Grievance, payload.grievanceId)
    if not grievance:
        raise APIError("Grievance not found", "NOT_FOUND", 404)

    result = generate_authority_report(
        {
            "trackingId": grievance.tracking_id,
            "title": grievance.title,
            "description": grievance.description,
            "category": grievance.category,
            "department": grievance.department,
            "priority": grievance.priority,
            "status": grievance.status,
            "locationText": grievance.location_text,
            "aiSummary": grievance.ai_summary,
        },
        context=payload.context,
    )
    grievance.authority_report = result["report"]
    db.session.commit()
    return jsonify(result), 200


@ai_bp.post("/chat")
@limiter.limit(_ai_rate_limit)
def chat():
    """Scoped civic assistant chat endpoint (refuses unrelated topics)."""
    payload = AssistantChatRequest.model_validate(request.get_json(silent=True) or {})
    history = [turn.model_dump() for turn in payload.history]
    result = chat_with_assistant(message=payload.message, history=history)
    return jsonify(result), 200
