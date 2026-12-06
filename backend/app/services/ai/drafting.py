"""Complaint drafting helper and scoped assistant chat services."""

from typing import Any

from pydantic import BaseModel

from app.services.ai.fallback_rules import fallback_chat_reply, fallback_draft_complaint
from app.services.ai.gemini_client import generate_structured_json
from app.services.ai.prompts import ASSISTANT_CHAT_SYSTEM_PROMPT, DRAFTING_SYSTEM_PROMPT
from app.services.privacy.pii_masker import mask_pii


class _DraftSchema(BaseModel):
    formalTitle: str
    formalDescription: str
    suggestedCategory: str
    suggestedDepartment: str
    languageDetected: str


class _ChatActionSchema(BaseModel):
    label: str
    path: str


class _ChatSchema(BaseModel):
    reply: str
    outOfScope: bool
    suggestedAction: _ChatActionSchema | None = None


def draft_formal_complaint(text: str, tone: str = "Formal") -> dict[str, Any]:
    """Convert rough Hindi/Hinglish/English text into a clear formal complaint."""
    masked = mask_pii(text).masked_text
    user_prompt = f"Requested tone: {tone}\nCitizen rough note:\n{masked}"

    ai_data = generate_structured_json(
        system_prompt=DRAFTING_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_schema=_DraftSchema,
    )

    if not ai_data:
        return fallback_draft_complaint(text)

    return {
        **ai_data,
        "aiPath": "ai",
    }


def chat_with_assistant(
    message: str, history: list[dict[str, str]] | None = None
) -> dict[str, Any]:
    """Respond to civic reporting/tracking questions while refusing unrelated topics."""
    masked_msg = mask_pii(message).masked_text
    history_lines = []
    for turn in (history or [])[-6:]:
        role = turn.get("role", "user")
        content = mask_pii(turn.get("text", "")).masked_text
        if content:
            history_lines.append(f"{role}: {content}")

    history_block = "\n".join(history_lines)
    user_prompt = (
        f"Recent conversation:\n{history_block}\n\nUser message: {masked_msg}"
        if history_block
        else f"User message: {masked_msg}"
    )

    ai_data = generate_structured_json(
        system_prompt=ASSISTANT_CHAT_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_schema=_ChatSchema,
    )

    if not ai_data:
        return fallback_chat_reply(message)

    return {
        "reply": ai_data["reply"],
        "outOfScope": bool(ai_data["outOfScope"]),
        "suggestedAction": ai_data.get("suggestedAction"),
        "aiPath": "ai",
    }
