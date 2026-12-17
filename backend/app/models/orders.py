"""Multi-seller checkout, historical snapshots, reservations, and status events."""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID as PythonUUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CHAR, JSONB, UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class CustomerOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "customer_orders"
    __table_args__ = (
        CheckConstraint(
            "payment_status IN ('pending', 'paid', 'failed', 'cancelled')",
            name="payment_status",
        ),
        CheckConstraint(
            "fulfillment_status IN "
            "('not_started', 'in_progress', 'partially_completed', 'completed', "
            "'cancelled', 'returned', 'mixed_terminal')",
            name="fulfillment_status",
        ),
        CheckConstraint("currency IN ('BDT', 'USD')", name="currency"),
        CheckConstraint("item_subtotal > 0", name="subtotal_positive"),
        CheckConstraint("shipping_total >= 0", name="shipping_nonnegative"),
        CheckConstraint(
            "total_amount = item_subtotal + shipping_total AND total_amount > 0",
            name="total_matches_components",
        ),
        UniqueConstraint(
            "customer_user_id", "checkout_idempotency_key", name="customer_checkout_key"
        ),
        UniqueConstraint("id", "currency", name="uq_customer_orders_id_currency"),
        Index("ix_customer_orders_customer_created", "customer_user_id", text("created_at DESC")),
        Index("ix_customer_orders_payment_created", "payment_status", "created_at"),
        Index("ix_customer_orders_fulfillment_created", "fulfillment_status", "created_at"),
    )

    customer_user_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT", name="customer"),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    checkout_idempotency_key: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    payment_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'pending'")
    )
    fulfillment_status: Mapped[str] = mapped_column(
        String(24), nullable=False, server_default=text("'not_started'")
    )
    item_subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    shipping_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)


class OrderShippingAddress(Base):
    __tablename__ = "order_shipping_addresses"

    order_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("customer_orders.id", ondelete="RESTRICT", name="order"),
        primary_key=True,
    )
    source_address_id: Mapped[PythonUUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("customer_addresses.id", ondelete="SET NULL", name="source_address"),
    )
    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    recipient_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    country_code: Mapped[str] = mapped_column(CHAR(2), nullable=False)
    region: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    postal_code: Mapped[str | None] = mapped_column(String(24))
    address_line1: Mapped[str] = mapped_column(String(240), nullable=False)
    address_line2: Mapped[str | None] = mapped_column(String(240))
    snapshot_created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SellerOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "seller_orders"
    __table_args__ = (
        CheckConstraint(
            "fulfillment_status IN "
            "('unfulfilled', 'processing', 'shipped', 'delivered', 'cancelled', 'returned')",
            name="fulfillment_status",
        ),
        CheckConstraint("item_subtotal > 0", name="subtotal_positive"),
        CheckConstraint("shipping_amount >= 0", name="shipping_nonnegative"),
        CheckConstraint(
            "total_amount = item_subtotal + shipping_amount",
            name="total_matches_components",
        ),
        ForeignKeyConstraint(
            ["order_id", "currency"],
            ["customer_orders.id", "customer_orders.currency"],
            ondelete="RESTRICT",
            name="order_currency",
        ),
        ForeignKeyConstraint(
            ["shipping_method_id", "seller_id", "currency"],
            [
                "seller_shipping_methods.id",
                "seller_shipping_methods.seller_id",
                "seller_shipping_methods.currency",
            ],
            ondelete="RESTRICT",
            name="shipping_method_seller_currency",
        ),
        UniqueConstraint("order_id", "seller_id", name="order_seller"),
        UniqueConstraint(
            "id", "seller_id", "currency", name="uq_seller_orders_id_seller_currency"
        ),
        Index("ix_seller_orders_seller_fulfillment_created", "seller_id", "fulfillment_status", text("created_at DESC")),
        Index("ix_seller_orders_order", "order_id"),
    )

    order_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    seller_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="RESTRICT", name="seller"),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    shipping_method_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    shipping_method_name_snapshot: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    fulfillment_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'unfulfilled'")
    )
    item_subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    shipping_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    carrier: Mapped[str | None] = mapped_column(String(100))
    tracking_number: Mapped[str | None] = mapped_column(String(160))
    shipped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrderItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price_snapshot > 0", name="unit_price_positive"),
        CheckConstraint(
            "line_total = unit_price_snapshot * quantity",
            name="line_total_matches",
        ),
        CheckConstraint(
            "jsonb_typeof(product_attributes_snapshot) = 'object'",
            name="attributes_snapshot_object",
        ),
        ForeignKeyConstraint(
            ["seller_order_id", "seller_id", "currency"],
            ["seller_orders.id", "seller_orders.seller_id", "seller_orders.currency"],
            ondelete="RESTRICT",
            name="seller_order_seller_currency",
        ),
        ForeignKeyConstraint(
            ["product_id", "seller_id", "currency"],
            ["products.id", "products.seller_id", "products.currency"],
            ondelete="RESTRICT",
            name="product_seller_currency",
        ),
        UniqueConstraint("id", "product_id", name="id_product"),
        Index("ix_order_items_seller_order", "seller_order_id"),
        Index("ix_order_items_product_created", "product_id", text("created_at DESC")),
    )

    seller_order_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    seller_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    product_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    product_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    sku_snapshot: Mapped[str] = mapped_column(String(80), nullable=False)
    product_attributes_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_snapshot: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class InventoryReservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "inventory_reservations"
    __table_args__ = (
        UniqueConstraint("order_item_id", name="uq_inventory_reservations_order_item_id"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint(
            "status IN ('reserved', 'consumed', 'released', 'expired')",
            name="status",
        ),
        CheckConstraint(
            "status <> 'reserved' OR expires_at IS NOT NULL",
            name="reserved_has_expiry",
        ),
        CheckConstraint(
            "expires_at IS NULL OR expires_at > created_at",
            name="expiry_after_creation",
        ),
        ForeignKeyConstraint(
            ["order_item_id", "product_id"],
            ["order_items.id", "order_items.product_id"],
            ondelete="RESTRICT",
            name="order_item_product",
        ),
        ForeignKeyConstraint(
            ["product_id"],
            ["inventory.product_id"],
            ondelete="RESTRICT",
            name="inventory_product",
        ),
        Index(
            "ix_inventory_reservations_reserved_expiry",
            "status",
            "expires_at",
            postgresql_where=text("status = 'reserved'"),
        ),
    )

    order_item_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    product_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OrderStatusEvent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "order_status_events"
    __table_args__ = (
        CheckConstraint(
            "status_dimension IN ('payment', 'fulfillment')",
            name="status_dimension",
        ),
        CheckConstraint(
            "(customer_order_id IS NOT NULL AND seller_order_id IS NULL) "
            "OR (customer_order_id IS NULL AND seller_order_id IS NOT NULL)",
            name="exactly_one_order",
        ),
        CheckConstraint(
            "previous_status IS NULL OR previous_status <> new_status",
            name="different_status",
        ),
        CheckConstraint(
            "("
            "status_dimension = 'payment' "
            "AND customer_order_id IS NOT NULL AND seller_order_id IS NULL "
            "AND new_status IN ('pending', 'paid', 'failed', 'cancelled') "
            "AND (previous_status IS NULL OR previous_status IN "
            "('pending', 'paid', 'failed', 'cancelled'))"
            ") OR ("
            "status_dimension = 'fulfillment' "
            "AND customer_order_id IS NOT NULL AND seller_order_id IS NULL "
            "AND new_status IN "
            "('not_started', 'in_progress', 'partially_completed', 'completed', "
            "'cancelled', 'returned', 'mixed_terminal') "
            "AND (previous_status IS NULL OR previous_status IN "
            "('not_started', 'in_progress', 'partially_completed', 'completed', "
            "'cancelled', 'returned', 'mixed_terminal'))"
            ") OR ("
            "status_dimension = 'fulfillment' "
            "AND seller_order_id IS NOT NULL AND customer_order_id IS NULL "
            "AND new_status IN "
            "('unfulfilled', 'processing', 'shipped', 'delivered', 'cancelled', 'returned') "
            "AND (previous_status IS NULL OR previous_status IN "
            "('unfulfilled', 'processing', 'shipped', 'delivered', 'cancelled', 'returned'))"
            ")",
            name="status_domain_by_dimension",
        ),
        Index("ix_order_status_events_customer_created", "customer_order_id", "created_at"),
        Index("ix_order_status_events_seller_created", "seller_order_id", "created_at"),
    )

    status_dimension: Mapped[str] = mapped_column(String(16), nullable=False)
    customer_order_id: Mapped[PythonUUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("customer_orders.id", ondelete="RESTRICT", name="customer_order"),
    )
    seller_order_id: Mapped[PythonUUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("seller_orders.id", ondelete="RESTRICT", name="seller_order"),
    )
    changed_by_user_id: Mapped[PythonUUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL", name="changed_by"),
    )
    previous_status: Mapped[str | None] = mapped_column(String(24))
    new_status: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
