"""Authority-ready formal report generation service."""

from typing import Any

from pydantic import BaseModel

from app.services.ai.fallback_rules import fallback_authority_report
from app.services.ai.gemini_client import generate_structured_json
from app.services.ai.prompts import AUTHORITY_REPORT_SYSTEM_PROMPT
from app.services.privacy.pii_masker import mask_pii


class _AuthorityReportSchema(BaseModel):
    report: str
    summary: str
    recommendedAction: str


def generate_authority_report(grievance_data: dict[str, Any], context: str = "") -> dict[str, Any]:
    """Generate a formal authority-ready summary for sharing with the relevant department."""
    masked_title = mask_pii(grievance_data.get("title", "")).masked_text
    masked_desc = mask_pii(grievance_data.get("description", "")).masked_text
    masked_loc = mask_pii(grievance_data.get("locationText", "")).masked_text
    masked_ctx = mask_pii(context).masked_text if context else "None"

    user_prompt = (
        f"Tracking ID: {grievance_data.get('trackingId')}\n"
        f"Category: {grievance_data.get('category')}\n"
        f"Department: {grievance_data.get('department')}\n"
        f"Priority: {grievance_data.get('priority')}\n"
        f"Status: {grievance_data.get('status')}\n"
        f"Location: {masked_loc or 'Not specified'}\n"
        f"Title: {masked_title}\n"
        f"Description: {masked_desc}\n"
        f"Officer Context: {masked_ctx}"
    )

    ai_data = generate_structured_json(
        system_prompt=AUTHORITY_REPORT_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_schema=_AuthorityReportSchema,
    )

    if not ai_data:
        return fallback_authority_report(grievance_data, context)

    return {
        "report": ai_data["report"],
        "summary": ai_data["summary"],
        "recommendedAction": ai_data["recommendedAction"],
        "aiPath": "ai",
    }
