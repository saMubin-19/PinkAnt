"""Strict request and response schemas for administrator operations."""

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SellerApplicationStatus = Literal["pending", "approved", "rejected", "suspended"]
SellerDecision = Literal["approve", "reject"]

_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _normalize_name(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError("Name cannot be blank.")
    return normalized


def _normalize_slug(value: str) -> str:
    normalized = value.strip().lower()
    if not _SLUG_PATTERN.fullmatch(normalized):
        raise ValueError("Slug must contain lowercase letters, digits, and single hyphen separators.")
    return normalized


class SellerApplicationDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: SellerDecision
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class SellerApplicationAdminRead(BaseModel):
    id: UUID
    user_id: UUID
    applicant_email: str
    applicant_name: str
    business_name: str
    public_name: str
    application_status: SellerApplicationStatus
    application_note: str | None
    applied_at: datetime
    reviewed_at: datetime | None
    decision_note: str | None


class CategoryAdminCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=1, max_length=140)
    description: str | None = Field(default=None, max_length=10_000)
    parent_id: UUID | None = None
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0, le=2_147_483_647)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _normalize_name(value)

    @field_validator("slug")
    @classmethod
    def normalize_slug(cls, value: str) -> str:
        return _normalize_slug(value)

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class CategoryAdminUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, min_length=1, max_length=140)
    description: str | None = Field(default=None, max_length=10_000)
    parent_id: UUID | None = None
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=2_147_483_647)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return _normalize_name(value) if value is not None else None

    @field_validator("slug")
    @classmethod
    def normalize_slug(cls, value: str | None) -> str | None:
        return _normalize_slug(value) if value is not None else None

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def require_changes(self) -> "CategoryAdminUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Provide at least one category field to update.")
        for field_name in ("name", "slug", "is_active", "sort_order"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null.")
        return self


class CategoryAdminRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    parent_id: UUID | None
    name: str
    slug: str
    description: str | None
    is_active: bool
    sort_order: int
    created_at: datetime
    updated_at: datetime
