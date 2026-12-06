"""Grievance request schemas."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

VALID_STATUSES = Literal[
    "submitted",
    "in-review",
    "in-progress",
    "resolved",
    "escalated",
    "reopened",
    "closed",
]


class GrievanceCreateRequest(BaseModel):
    """Payload for creating a civic grievance."""

    model_config = ConfigDict(extra="allow")

    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=5, max_length=5000)
    category: str | None = Field(default=None, max_length=100)
    location: str | dict[str, Any] | None = None
    locationDetected: dict[str, Any] | None = None
    coordinates: str | dict[str, Any] | None = None
    locationSource: str | None = Field(default=None, max_length=32)
    citizenPhone: str | None = Field(default=None, max_length=32)
    privacyConsent: bool = False
    dateOfIncident: str | None = None

    @field_validator("title", "description")
    @classmethod
    def strip_text(cls, v: str) -> str:
        return v.strip()


class StatusUpdateRequest(BaseModel):
    """Payload for updating grievance status."""

    status: VALID_STATUSES
    note: str | None = Field(default=None, max_length=1000)
    reason: str | None = Field(default=None, max_length=1000)


class AssignDepartmentRequest(BaseModel):
    """Payload for assigning a grievance to a department."""

    department: str = Field(..., min_length=2, max_length=100)


class FeedbackRequest(BaseModel):
    """Citizen feedback payload."""

    rating: int = Field(..., ge=1, le=5)
    satisfied: bool | None = None
    comment: str | None = Field(default=None, max_length=1000)


class NoteRequest(BaseModel):
    """Optional note payload for escalate/reopen."""

    note: str | None = Field(default=None, max_length=1000)
