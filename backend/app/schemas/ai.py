"""AI endpoint request validation schemas."""

from typing import Literal

from pydantic import BaseModel, Field


class ClassifyRequest(BaseModel):
    """Payload for grievance classification."""

    title: str = Field(default="", max_length=255)
    description: str = Field(default="", max_length=5000)
    location: str | None = Field(default=None, max_length=500)


class DuplicateCheckRequest(BaseModel):
    """Payload for duplicate grievance check."""

    title: str = Field(default="", max_length=255)
    description: str = Field(default="", max_length=5000)
    category: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=500)


class DraftComplaintRequest(BaseModel):
    """Payload for complaint drafting helper."""

    text: str = Field(..., min_length=5, max_length=3000)
    tone: Literal["Simple", "Formal", "Urgent", "Government Application"] = "Formal"


class AuthorityReportRequest(BaseModel):
    """Payload for authority-ready report generation."""

    grievanceId: int
    context: str = Field(default="", max_length=1000)


class ChatMessage(BaseModel):
    """Single chat history turn."""

    role: Literal["user", "assistant"]
    text: str = Field(..., max_length=2000)


class AssistantChatRequest(BaseModel):
    """Payload for scoped assistant chat."""

    message: str = Field(..., min_length=1, max_length=1500)
    history: list[ChatMessage] = Field(default_factory=list)
