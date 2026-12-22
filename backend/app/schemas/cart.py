"""Strict request and response schemas for customer shopping carts."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.catalog import ProductImageRead

Currency = Literal["BDT", "USD"]
MAX_CART_QUANTITY = 2_147_483_647


class CartItemAddRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    quantity: int = Field(ge=1, le=MAX_CART_QUANTITY)


class CartItemQuantityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(ge=1, le=MAX_CART_QUANTITY)


class CartItemRead(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    sku: str
    seller_public_name: str
    images: list[ProductImageRead]
    currency: Currency
    quantity: int
    unit_price: Decimal
    line_total: Decimal
    available_quantity: int
    is_available: bool


class CartRead(BaseModel):
    id: UUID
    currency: Currency
    items: list[CartItemRead]
    subtotal: Decimal
    total: Decimal
    updated_at: datetime


class CartCollectionRead(BaseModel):
    """One separately priced cart per currency; never an aggregate across currencies."""

    carts: list[CartRead]
