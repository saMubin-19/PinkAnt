"""Customer-managed shipping address request and response schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CustomerAddressCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, max_length=40)
    recipient_name: str = Field(min_length=1, max_length=120)
    recipient_phone: str = Field(min_length=1, max_length=32)
    country_code: str = Field(min_length=2, max_length=8)
    region: str | None = Field(default=None, max_length=100)
    city: str = Field(min_length=1, max_length=100)
    postal_code: str | None = Field(default=None, max_length=24)
    address_line1: str = Field(min_length=1, max_length=240)
    address_line2: str | None = Field(default=None, max_length=240)
    is_default: bool = False

    @field_validator(
        "label", "region", "postal_code", "address_line2",
    )
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if len(normalized) != 2 or not normalized.isascii() or not normalized.isalpha():
            raise ValueError("Country code must contain two letters.")
        return normalized

    @field_validator("recipient_name", "recipient_phone", "city", "address_line1")
    @classmethod
    def require_nonblank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This address field cannot be blank.")
        return normalized


class CustomerAddressRead(BaseModel):
    id: UUID
    label: str | None
    recipient_name: str
    recipient_phone: str
    country_code: str
    region: str | None
    city: str
    postal_code: str | None
    address_line1: str
    address_line2: str | None
    is_default: bool
    created_at: datetime
