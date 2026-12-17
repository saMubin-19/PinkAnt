"""Currency-specific shopping carts and seller shipping methods."""

from decimal import Decimal
from uuid import UUID as PythonUUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import CHAR, UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Cart(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "carts"
    __table_args__ = (
        CheckConstraint("currency IN ('BDT', 'USD')", name="currency"),
        CheckConstraint(
            "status IN ('active', 'converted', 'abandoned')",
            name="status",
        ),
        UniqueConstraint("id", "currency", name="uq_carts_id_currency"),
        Index(
            "uq_carts_active_user_currency",
            "user_id",
            "currency",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("ix_carts_user_status_updated", "user_id", "status", text("updated_at DESC")),
    )

    user_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE", name="user"),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'active'")
    )


class CartItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "product_id", name="cart_product"),
        ForeignKeyConstraint(
            ["cart_id", "currency"],
            ["carts.id", "carts.currency"],
            ondelete="CASCADE",
            name="cart_currency",
        ),
        ForeignKeyConstraint(
            ["product_id", "currency"],
            ["products.id", "products.currency"],
            ondelete="RESTRICT",
            name="product_currency",
        ),
        CheckConstraint("quantity > 0", name="quantity_positive"),
    )

    cart_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    product_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)


class SellerShippingMethod(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "seller_shipping_methods"
    __table_args__ = (
        CheckConstraint("currency IN ('BDT', 'USD')", name="currency"),
        CheckConstraint("base_fee >= 0", name="base_fee_nonnegative"),
        CheckConstraint("per_item_fee >= 0", name="per_item_fee_nonnegative"),
        CheckConstraint("estimated_min_days >= 0", name="min_days_nonnegative"),
        CheckConstraint(
            "estimated_max_days >= estimated_min_days",
            name="days_ordered",
        ),
        UniqueConstraint(
            "seller_id", "method_name", "currency", name="seller_method_currency"
        ),
        UniqueConstraint(
            "id", "seller_id", "currency", name="uq_seller_shipping_methods_id_seller_currency"
        ),
        Index("ix_shipping_methods_seller_currency_active", "seller_id", "currency", "is_active"),
    )

    seller_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="RESTRICT", name="seller"),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    method_name: Mapped[str] = mapped_column(String(100), nullable=False)
    base_fee: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default=text("0")
    )
    per_item_fee: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default=text("0")
    )
    estimated_min_days: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    estimated_max_days: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
