"""PII detection and masking before text is sent to external AI models."""

import re
from dataclasses import dataclass

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(
    r"(?:\+91[\s-]?)?(?:[6-9]\d{9}|[6-9]\d{4}[\s-]?\d{5}|[6-9]\d{2}[\s-]?\d{3}[\s-]?\d{4})\b"
)
AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
PIN_RE = re.compile(r"\b[1-9][0-9]{5}\b")
HOUSE_RE = re.compile(
    r"\b(House No\.?|H\.No\.?|H No\.?|Flat No\.?|Flat)\s*[0-9A-Za-z/-]+\b",
    re.IGNORECASE,
)


@dataclass
class MaskResult:
    """Result of PII masking."""

    masked_text: str
    detected_pii: dict[str, bool]
    masking_applied: bool


def mask_pii(text: str | None) -> MaskResult:
    """Detect and mask emails, phone numbers, ID numbers, PIN codes, and house numbers."""
    if not text:
        return MaskResult(
            masked_text="",
            detected_pii={
                "email": False,
                "phone": False,
                "idNumber": False,
                "pinCode": False,
                "houseNumber": False,
            },
            masking_applied=False,
        )

    masked = text
    detected = {
        "email": False,
        "phone": False,
        "idNumber": False,
        "pinCode": False,
        "houseNumber": False,
    }

    if EMAIL_RE.search(masked):
        detected["email"] = True
        masked = EMAIL_RE.sub("[EMAIL_MASKED]", masked)

    if AADHAAR_RE.search(masked):
        detected["idNumber"] = True
        masked = AADHAAR_RE.sub("[ID_MASKED]", masked)

    if PAN_RE.search(masked):
        detected["idNumber"] = True
        masked = PAN_RE.sub("[ID_MASKED]", masked)

    if PHONE_RE.search(masked):
        detected["phone"] = True
        masked = PHONE_RE.sub("[PHONE_MASKED]", masked)

    if PIN_RE.search(masked):
        detected["pinCode"] = True
        masked = PIN_RE.sub("[PIN_MASKED]", masked)

    if HOUSE_RE.search(masked):
        detected["houseNumber"] = True
        masked = HOUSE_RE.sub(lambda m: f"{m.group(1)} [HOUSE_MASKED]", masked)

    return MaskResult(
        masked_text=masked,
        detected_pii=detected,
        masking_applied=any(detected.values()),
    )
