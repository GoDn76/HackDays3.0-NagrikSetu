"""Duplicate grievance detection service: simple prefilter + Gemini comparison."""

import re
from typing import Any

from pydantic import BaseModel, Field

from app.services.ai.fallback_rules import fallback_check_duplicate
from app.services.ai.gemini_client import generate_structured_json
from app.services.ai.prompts import DUPLICATE_SYSTEM_PROMPT
from app.services.privacy.pii_masker import mask_pii


class _DuplicateSchema(BaseModel):
    isDuplicate: bool
    similarity: int = Field(..., ge=0, le=100)
    matchedTrackingId: str | None = None
    reason: str


def _tokenize(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{4,}", text.lower())}


def _prefilter_candidates(
    title: str, description: str, candidates: list[dict[str, Any]], max_items: int = 8
) -> list[dict[str, Any]]:
    """Select only recent open reports that share meaningful keywords with the new report."""
    query_tokens = _tokenize(f"{title} {description}")
    if not query_tokens:
        return []

    scored: list[tuple[int, dict[str, Any]]] = []
    for item in candidates:
        cand_tokens = _tokenize(f"{item.get('title', '')} {item.get('description', '')}")
        overlap = len(query_tokens & cand_tokens)
        if overlap > 0:
            scored.append((overlap, item))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:max_items]]


def check_duplicate_grievance(
    title: str,
    description: str,
    candidates: list[dict[str, Any]],
    location_text: str | None = None,
) -> dict[str, Any]:
    """Prefilter candidates with simple matching, then ask Gemini only for those."""
    prefiltered = _prefilter_candidates(title, description, candidates)
    if not prefiltered:
        return {"isDuplicate": False, "similarity": 0, "aiPath": "fallback"}

    masked_title = mask_pii(title).masked_text
    masked_desc = mask_pii(description).masked_text
    masked_loc = mask_pii(location_text).masked_text if location_text else "Not provided"

    candidate_lines = []
    by_tracking: dict[str, dict[str, Any]] = {}
    for item in prefiltered:
        tid = item["trackingId"]
        by_tracking[tid] = item
        c_title = mask_pii(item.get("title", "")).masked_text
        c_desc = mask_pii(item.get("description", "")[:220]).masked_text
        c_loc = mask_pii(item.get("locationText", "")).masked_text
        candidate_lines.append(
            f"- {tid} [{item.get('category', 'Other')} | {item.get('status')} | {c_loc}]: {c_title} — {c_desc}"
        )

    user_prompt = (
        f"New Report:\nTitle: {masked_title}\nDescription: {masked_desc}\nLocation: {masked_loc}\n\n"
        "Prefiltered Open Reports:\n" + "\n".join(candidate_lines)
    )

    ai_data = generate_structured_json(
        system_prompt=DUPLICATE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_schema=_DuplicateSchema,
    )

    if not ai_data:
        return fallback_check_duplicate(title, description, prefiltered)

    matched_tid = ai_data.get("matchedTrackingId")
    matched_item = by_tracking.get(matched_tid) if matched_tid else None
    is_dup = bool(ai_data.get("isDuplicate")) and matched_item is not None

    result: dict[str, Any] = {
        "isDuplicate": is_dup,
        "similarity": int(ai_data.get("similarity", 0)),
        "reason": ai_data.get("reason", ""),
        "aiPath": "ai",
    }
    if is_dup and matched_item:
        result["existingGrievance"] = {
            "trackingId": matched_item["trackingId"],
            "title": matched_item["title"],
            "status": matched_item["status"],
            "category": matched_item.get("category"),
        }
    return result
