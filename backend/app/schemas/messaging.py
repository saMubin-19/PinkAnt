"""Strict REST messaging request and response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_MESSAGE_LENGTH = 4_000


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConversationStartRequest(StrictRequest):
    seller_profile_id: UUID
    subject: str = Field(min_length=1, max_length=200)

    @field_validator("subject")
    @classmethod
    def normalize_subject(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Conversation subject cannot be blank.")
        return normalized


class MessageCreateRequest(StrictRequest):
    body: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)

    @field_validator("body")
    @classmethod
    def normalize_body(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Message body cannot be blank.")
        if len(normalized) > MAX_MESSAGE_LENGTH:
            raise ValueError("Message exceeds the maximum length.")
        return normalized


class ConversationRead(BaseModel):
    id: UUID
    subject: str
    status: str
    created_at: datetime
    updated_at: datetime
    last_read_at: datetime | None
    unread_count: int


class ConversationStartRead(ConversationRead):
    created: bool


class ConversationPage(BaseModel):
    items: list[ConversationRead]
    total: int
    limit: int
    offset: int


class MessageRead(BaseModel):
    id: UUID
    conversation_id: UUID
    sender_user_id: UUID
    body: str
    created_at: datetime
    edited_at: datetime | None
    redacted_at: datetime | None


class MessagePage(BaseModel):
    items: list[MessageRead]
    total: int
    limit: int
    offset: int


class MarkReadResponse(BaseModel):
    conversation_id: UUID
    last_read_at: datetime
