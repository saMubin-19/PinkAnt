"""Typed public catalog and seller product request/response schemas."""

import json
import re
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Currency = Literal["BDT", "USD"]
ProductStatus = Literal["draft", "active", "archived"]
ProductSort = Literal["relevance", "price_asc", "price_desc", "rating", "newest"]
MAX_STOCK_ON_HAND = 2_147_483_647

_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SKU_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_MAX_ATTRIBUTES_BYTES = 10_000


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


def normalize_sku(value: str) -> str:
    normalized = value.strip().lower()
    if not _SKU_PATTERN.fullmatch(normalized):
        raise ValueError("SKU may contain lowercase letters, digits, dots, underscores, and hyphens.")
    return normalized


def normalize_slug(value: str) -> str:
    normalized = value.strip().lower()
    if not _SLUG_PATTERN.fullmatch(normalized):
        raise ValueError("Slug must contain lowercase letters, digits, and single hyphen separators.")
    return normalized


def validate_attributes(value: dict[str, Any]) -> dict[str, Any]:
    if len(value) > 50:
        raise ValueError("Attributes may contain at most 50 top-level entries.")
    try:
        serialized = json.dumps(value, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError, RecursionError):
        raise ValueError("Attributes must contain finite JSON values.") from None
    if len(serialized.encode("utf-8")) > _MAX_ATTRIBUTES_BYTES:
        raise ValueError("Attributes exceed the 10 KB API limit.")
    return value


class CategoryRead(BaseModel):
    id: UUID
    parent_id: UUID | None
    name: str
    slug: str
    description: str | None
    sort_order: int


class CategorySummary(BaseModel):
    id: UUID
    name: str
    slug: str


class ProductImageRead(BaseModel):
    id: UUID
    image_url: str | None
    alt_text: str
    sort_order: int
    is_primary: bool


class SellerProductImageRead(ProductImageRead):
    storage_key: str


class CatalogProductRead(BaseModel):
    id: UUID
    name: str
    description: str
    attributes: dict[str, Any]
    unit_price: Decimal
    currency: Currency
    rating_average: Decimal
    rating_count: int
    available_quantity: int
    in_stock: bool
    category: CategorySummary
    seller_public_name: str
    created_at: datetime
    images: list[ProductImageRead]


class CatalogProductPage(BaseModel):
    items: list[CatalogProductRead]
    total: int
    page: int
    page_size: int


class SellerProductRead(BaseModel):
    id: UUID
    category: CategorySummary
    sku: str
    slug: str
    name: str
    description: str
    attributes: dict[str, Any]
    unit_price: Decimal
    currency: Currency
    status: ProductStatus
    rating_average: Decimal
    rating_count: int
    stock_on_hand: int
    reserved_quantity: int
    available_quantity: int
    created_at: datetime
    updated_at: datetime
    images: list[SellerProductImageRead]


class SellerProductPage(BaseModel):
    items: list[SellerProductRead]
    total: int
    page: int
    page_size: int


class ProductCreateRequest(StrictRequest):
    category_id: UUID
    sku: str = Field(min_length=1, max_length=80)
    slug: str = Field(min_length=1, max_length=160)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=20_000)
    attributes: dict[str, Any] = Field(default_factory=dict)
    unit_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: Currency
    stock_on_hand: int = Field(ge=0, le=MAX_STOCK_ON_HAND)

    @field_validator("sku")
    @classmethod
    def validate_sku(cls, value: str) -> str:
        return normalize_sku(value)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str) -> str:
        return normalize_slug(value)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Product name cannot be blank.")
        return normalized

    @field_validator("attributes")
    @classmethod
    def validate_attributes_field(cls, value: dict[str, Any]) -> dict[str, Any]:
        return validate_attributes(value)


class ProductUpdateRequest(StrictRequest):
    category_id: UUID | None = None
    sku: str | None = Field(default=None, min_length=1, max_length=80)
    slug: str | None = Field(default=None, min_length=1, max_length=160)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=20_000)
    attributes: dict[str, Any] | None = None
    unit_price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)

    @field_validator("sku")
    @classmethod
    def validate_sku(cls, value: str | None) -> str | None:
        return normalize_sku(value) if value is not None else None

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str | None) -> str | None:
        return normalize_slug(value) if value is not None else None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Product name cannot be blank.")
        return normalized

    @field_validator("attributes")
    @classmethod
    def validate_attributes_field(
        cls,
        value: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        return validate_attributes(value) if value is not None else None

    @model_validator(mode="after")
    def require_changes(self) -> "ProductUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Provide at least one product field to update.")
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Product update fields cannot be null.")
        return self


class ProductStatusUpdateRequest(StrictRequest):
    status: ProductStatus


class InventoryUpdateRequest(StrictRequest):
    stock_on_hand: int = Field(ge=0, le=MAX_STOCK_ON_HAND)


class ProductImageCreateRequest(StrictRequest):
    storage_key: str = Field(min_length=1, max_length=500)
    alt_text: str = Field(min_length=1, max_length=240)
    sort_order: int | None = Field(default=None, ge=0, le=32_767)
    is_primary: bool = False

    @field_validator("storage_key")
    @classmethod
    def validate_storage_key(cls, value: str) -> str:
        normalized = value.strip()
        parsed = urlsplit(normalized)
        if (
            not normalized
            or normalized.startswith(("/", "\\"))
            or "\\" in normalized
            or parsed.scheme
            or any(part in {"", ".", ".."} for part in normalized.split("/"))
            or any(ord(character) < 32 for character in normalized)
        ):
            raise ValueError("Storage key must be a relative opaque object key.")
        return normalized

    @field_validator("alt_text")
    @classmethod
    def validate_alt_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Image alternative text cannot be blank.")
        return normalized


class ProductImageUpdateRequest(StrictRequest):
    alt_text: str | None = Field(default=None, min_length=1, max_length=240)
    sort_order: int | None = Field(default=None, ge=0, le=32_767)
    is_primary: bool | None = None

    @field_validator("alt_text")
    @classmethod
    def validate_alt_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Image alternative text cannot be blank.")
        return normalized

    @model_validator(mode="after")
    def require_changes(self) -> "ProductImageUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("Provide at least one image field to update.")
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("Image update fields cannot be null.")
        return self


class InventoryRead(BaseModel):
    product_id: UUID
    stock_on_hand: int
    reserved_quantity: int
    available_quantity: int
