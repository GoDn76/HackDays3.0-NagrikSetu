"""Urgency and priority normalization helpers."""

VALID_PRIORITIES = {"high", "medium", "low"}


def normalize_priority(raw_priority: str | None) -> str:
    """Normalize priority into one of high, medium, or low."""
    if not raw_priority:
        return "medium"
    cleaned = raw_priority.strip().lower()
    if cleaned in ("critical", "urgent", "high"):
        return "high"
    if cleaned in VALID_PRIORITIES:
        return cleaned
    return "medium"


def confidence_band(confidence: int) -> tuple[str, bool]:
    """Return (confidence_band, requires_human_review) from a 0-100 score."""
    if confidence < 40:
        return "Low", True
    if confidence < 65:
        return "Medium", True
    return "High", False
