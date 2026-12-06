"""Multimodal grievance classification, key-detail extraction, and summary service."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.services.ai.fallback_rules import fallback_classify
from app.services.ai.gemini_client import generate_structured_json
from app.services.ai.prompts import CLASSIFY_SYSTEM_PROMPT
from app.services.ai.urgency import confidence_band, normalize_priority
from app.services.privacy.pii_masker import mask_pii

CATEGORY_DEPT_MAP = {
    "Public Infrastructure": "Public Works",
    "Sanitation & Waste": "Sanitation",
    "Water Supply": "Water Authority",
    "Electricity": "Electricity Board",
    "Public Safety": "Municipal Safety",
    "Other": "Manual Review Desk",
}


class _ClassifySchema(BaseModel):
    category: Literal[
        "Public Infrastructure",
        "Sanitation & Waste",
        "Water Supply",
        "Electricity",
        "Public Safety",
        "Other",
    ]
    suggestedDepartment: str
    priority: Literal["high", "medium", "low"]
    confidence: int = Field(..., ge=0, le=100)
    detectedLanguage: str
    reason: str
    summary: str
    keyDetails: list[str] = Field(default_factory=list)


def classify_grievance(
    title: str,
    description: str,
    location_text: str | None = None,
    images: list[tuple[bytes, str]] | None = None,
) -> dict[str, Any]:
    """Classify a civic grievance via Gemini (with PII masking) or fallback rules."""
    masked_title = mask_pii(title).masked_text
    masked_desc = mask_pii(description).masked_text
    masked_loc = mask_pii(location_text).masked_text if location_text else "Not provided"

    user_prompt = (
        f"Title: {masked_title}\n"
        f"Description: {masked_desc}\n"
        f"Location: {masked_loc}\n"
        f"Images attached: {len(images or [])}"
    )

    ai_data = generate_structured_json(
        system_prompt=CLASSIFY_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_schema=_ClassifySchema,
        images=images,
    )

    if not ai_data:
        return fallback_classify(title, description, location_text)

    conf = max(0, min(int(ai_data["confidence"]), 100))
    band, needs_review = confidence_band(conf)
    category = ai_data["category"]
    suggested_dept = CATEGORY_DEPT_MAP.get(category, ai_data["suggestedDepartment"])

    if category == "Other" or conf < 40:
        suggested_dept = "Manual Review Desk"
        needs_review = True

    return {
        "category": category,
        "suggestedDepartment": suggested_dept,
        "priority": normalize_priority(ai_data.get("priority")),
        "confidence": conf,
        "confidenceBand": band,
        "requiresHumanReview": needs_review,
        "detectedLanguage": ai_data.get("detectedLanguage", "English"),
        "reason": ai_data.get("reason", ""),
        "summary": ai_data.get("summary", ""),
        "keyDetails": ai_data.get("keyDetails", [])[:5],
        "aiPath": "ai",
    }
