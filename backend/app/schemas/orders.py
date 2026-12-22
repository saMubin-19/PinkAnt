"""Strict checkout and order response schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.cart import Currency


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ShippingSelection(StrictRequest):
    seller_id: UUID
    shipping_method_id: UUID


class CheckoutPreviewRequest(StrictRequest):
    cart_id: UUID
    shipping_address_id: UUID
    shipping_methods: list[ShippingSelection] = Field(min_length=1, max_length=50)


class CheckoutSubmitRequest(CheckoutPreviewRequest):
    idempotency_key: UUID


class FulfillmentUpdateRequest(StrictRequest):
    status: Literal["processing", "shipped", "delivered"]
    carrier: str | None = Field(default=None, min_length=1, max_length=100)
    tracking_number: str | None = Field(default=None, min_length=1, max_length=160)


class CheckoutItemRead(BaseModel):
    product_id: UUID
    product_name: str
    sku: str
    seller_id: UUID
    quantity: int
    unit_price: Decimal
    line_total: Decimal
    currency: Currency


class SellerCheckoutQuoteRead(BaseModel):
    seller_id: UUID
    shipping_method_id: UUID
    shipping_method_name: str
    item_subtotal: Decimal
    item_quantity: int
    shipping_amount: Decimal
    total_amount: Decimal
    estimated_min_days: int
    estimated_max_days: int


class CheckoutPreviewRead(BaseModel):
    cart_id: UUID
    currency: Currency
    items: list[CheckoutItemRead]
    seller_orders: list[SellerCheckoutQuoteRead]
    item_subtotal: Decimal
    shipping_total: Decimal
    total_amount: Decimal


class SellerShippingMethodOptionRead(BaseModel):
    id: UUID
    method_name: str
    base_fee: Decimal
    per_item_fee: Decimal
    estimated_min_days: int
    estimated_max_days: int


class SellerShippingOptionsRead(BaseModel):
    seller_id: UUID
    methods: list[SellerShippingMethodOptionRead]


class CheckoutShippingOptionsRead(BaseModel):
    cart_id: UUID
    currency: Currency
    sellers: list[SellerShippingOptionsRead]


class ShippingAddressSnapshotRead(BaseModel):
    recipient_name: str
    recipient_phone: str
    country_code: str
    region: str | None
    city: str
    postal_code: str | None
    address_line1: str
    address_line2: str | None


class OrderItemRead(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    sku: str
    attributes: dict[str, object]
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class SellerOrderRead(BaseModel):
    id: UUID
    seller_id: UUID
    currency: Currency
    fulfillment_status: str
    shipping_method_name: str
    item_subtotal: Decimal
    shipping_amount: Decimal
    total_amount: Decimal
    carrier: str | None
    tracking_number: str | None
    shipped_at: datetime | None
    delivered_at: datetime | None
    items: list[OrderItemRead]
    shipping_address: ShippingAddressSnapshotRead | None = None


class SellerOrderPage(BaseModel):
    items: list[SellerOrderRead]
    total: int
    limit: int
    offset: int


class OrderRead(BaseModel):
    id: UUID
    currency: Currency
    payment_status: str
    fulfillment_status: str
    item_subtotal: Decimal
    shipping_total: Decimal
    total_amount: Decimal
    created_at: datetime
    shipping_address: ShippingAddressSnapshotRead
    seller_orders: list[SellerOrderRead]
    payment_attempt_id: UUID | None = None
    payment_attempt_status: str | None = None


class CustomerOrderPage(BaseModel):
    items: list[OrderRead]
    total: int
    limit: int
    offset: int
