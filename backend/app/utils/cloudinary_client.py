"""Optional Cloudinary upload helper (reads credentials from Flask config)."""

import io
import logging
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import cloudinary
import cloudinary.uploader
from flask import current_app

logger = logging.getLogger(__name__)


def _parse_cloudinary_url(url: str) -> tuple[str, str, str] | None:
    parsed = urlparse(url)
    if (
        parsed.scheme != "cloudinary"
        or not parsed.hostname
        or not parsed.username
        or not parsed.password
    ):
        return None
    return parsed.hostname, parsed.username, parsed.password


def is_cloudinary_configured() -> bool:
    """Return True when Cloudinary is configured via CLOUDINARY_URL or separate keys."""
    if _parse_cloudinary_url(current_app.config.get("CLOUDINARY_URL", "")):
        return True
    return bool(
        current_app.config.get("CLOUDINARY_CLOUD_NAME")
        and current_app.config.get("CLOUDINARY_API_KEY")
        and current_app.config.get("CLOUDINARY_API_SECRET")
    )


def upload_image_to_cloudinary(
    data: bytes, filename: str, folder: str, fmt: str
) -> dict[str, Any] | None:
    """Upload image bytes to Cloudinary, returning metadata dict or None on failure."""
    parsed_url = _parse_cloudinary_url(current_app.config.get("CLOUDINARY_URL", ""))
    if parsed_url:
        cloud_name, api_key, api_secret = parsed_url
    elif is_cloudinary_configured():
        cloud_name = current_app.config["CLOUDINARY_CLOUD_NAME"]
        api_key = current_app.config["CLOUDINARY_API_KEY"]
        api_secret = current_app.config["CLOUDINARY_API_SECRET"]
    else:
        return None

    cloudinary.config(
        cloud_name=cloud_name,
        api_key=api_key,
        api_secret=api_secret,
        secure=True,
    )

    try:
        result = cloudinary.uploader.upload(
            io.BytesIO(data),
            folder=folder,
            resource_type="image",
        )
        return {
            "url": result["secure_url"],
            "publicId": result["public_id"],
            "originalName": filename,
            "format": result.get("format") or fmt,
            "bytes": result.get("bytes") or len(data),
            "uploadedAt": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Cloudinary upload failed (%s); falling back to local storage",
            type(exc).__name__,
        )
        return None
