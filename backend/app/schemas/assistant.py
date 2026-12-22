"""Validation and response schemas for rule-based shopping assistance."""

from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.catalog import CatalogProductRead, CategorySummary, Currency


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RecommendationRequest(StrictRequest):
    budget: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    currency: Currency
    category_ids: list[UUID] = Field(default_factory=list, max_length=20)
    min_rating: Decimal | None = Field(default=None, ge=0, le=5, max_digits=3, decimal_places=2)
    sort_by: Literal["balanced", "price", "rating"] = "balanced"
    limit: int = Field(default=10, ge=1, le=20)

    @field_validator("category_ids")
    @classmethod
    def reject_duplicate_categories(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("Category preferences cannot contain duplicates.")
        return value


class ProductComparisonRequest(StrictRequest):
    product_ids: list[UUID] = Field(min_length=2, max_length=5)

    @field_validator("product_ids")
    @classmethod
    def reject_duplicate_products(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("Product IDs must be unique.")
        return value


class AlternativeRequest(StrictRequest):
    product_id: UUID
    price_tolerance_percent: int = Field(default=25, ge=0, le=100)
    min_rating: Decimal | None = Field(default=None, ge=0, le=5, max_digits=3, decimal_places=2)
    limit: int = Field(default=5, ge=1, le=20)


class RecommendedProductRead(BaseModel):
    product: CatalogProductRead
    reasons: list[str]


class RecommendedAlternativeRead(BaseModel):
    product: CatalogProductRead
    within_budget: bool
    reasons: list[str]


class RecommendationsRead(BaseModel):
    currency: Currency
    budget: Decimal
    items: list[RecommendedProductRead]
    alternatives: list[RecommendedAlternativeRead]


class ProductComparisonItemRead(BaseModel):
    id: UUID
    name: str
    unit_price: Decimal
    currency: Currency
    rating_average: Decimal
    rating_count: int
    available_quantity: int
    in_stock: bool
    category: CategorySummary
    seller_public_name: str
    attributes: dict[str, Any]


class ProductComparisonRead(BaseModel):
    currency: Currency
    items: list[ProductComparisonItemRead]


class AlternativesRead(BaseModel):
    source: CatalogProductRead
    price_tolerance_percent: int
    items: list[RecommendedProductRead]
