"""Thin wrapper around the official google-genai SDK with timeouts, retries, and safe fallbacks."""

import json
import logging
from typing import Any, Type

from flask import current_app
from google import genai
from google.genai import types
from pydantic import BaseModel

logger = logging.getLogger(__name__)


def is_gemini_configured() -> bool:
    """Return True when both GEMINI_API_KEY and GEMINI_MODEL are configured."""
    api_key = current_app.config.get("GEMINI_API_KEY", "").strip()
    model = current_app.config.get("GEMINI_MODEL", "").strip()
    return bool(api_key and model)


def generate_structured_json(
    system_prompt: str,
    user_prompt: str,
    response_schema: Type[BaseModel],
    images: list[tuple[bytes, str]] | None = None,
    max_retries: int = 2,
) -> dict[str, Any] | None:
    """Call Gemini and parse structured JSON output, returning None on any failure."""
    if not is_gemini_configured():
        return None

    api_key = current_app.config["GEMINI_API_KEY"]
    model_name = current_app.config["GEMINI_MODEL"]
    timeout_sec = int(current_app.config.get("GEMINI_TIMEOUT_SECONDS", 15))

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=timeout_sec * 1000),
    )

    contents: list[Any] = [user_prompt]
    for img_bytes, mime_type in images or []:
        if img_bytes and mime_type:
            contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime_type))

    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        response_mime_type="application/json",
        response_schema=response_schema,
        temperature=0.2,
    )

    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
            raw_text = (response.text or "").strip()
            if not raw_text:
                logger.warning("Gemini returned empty response (attempt %d)", attempt)
                continue

            cleaned = (
                raw_text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            )
            parsed = json.loads(cleaned)
            validated = response_schema.model_validate(parsed)
            return validated.model_dump()
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Gemini request failed (attempt %d/%d): %s",
                attempt,
                max_retries,
                type(exc).__name__,
            )

    return None
