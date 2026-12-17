"""Catalog, product assets, stock, and purchase-linked reviews."""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID as PythonUUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import CHAR, JSONB, TSVECTOR, UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Category(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("slug", name="slug"),
        CheckConstraint("sort_order >= 0", name="sort_order_nonnegative"),
        CheckConstraint("lower(btrim(slug)) = slug", name="slug_lowercase"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_own_parent"),
        Index("ix_categories_parent", "parent_id"),
    )

    parent_id: Mapped[PythonUUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="RESTRICT", name="parent"),
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )


class Product(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("seller_id", "sku", name="seller_sku"),
        UniqueConstraint("seller_id", "slug", name="seller_slug"),
        UniqueConstraint("id", "seller_id", "currency", name="uq_products_id_seller_currency"),
        UniqueConstraint("id", "currency", name="uq_products_id_currency"),
        CheckConstraint("unit_price > 0", name="price_positive"),
        CheckConstraint("currency IN ('BDT', 'USD')", name="currency"),
        CheckConstraint("status IN ('draft', 'active', 'archived')", name="status"),
        CheckConstraint("rating_average >= 0 AND rating_average <= 5", name="rating_range"),
        CheckConstraint(
            "rating_count >= 0 AND (rating_count <> 0 OR rating_average = 0)",
            name="rating_count_average",
        ),
        CheckConstraint("jsonb_typeof(attributes) = 'object'", name="attributes_object"),
        CheckConstraint("lower(btrim(sku)) = sku", name="sku_lowercase"),
        CheckConstraint("lower(btrim(slug)) = slug", name="slug_lowercase"),
        Index(
            "ix_products_search_document_gin",
            "search_document",
            postgresql_using="gin",
        ),
        Index(
            "ix_products_active_category_currency_price",
            "category_id",
            "currency",
            "unit_price",
            postgresql_where=text("status = 'active'"),
        ),
        Index(
            "ix_products_active_currency_rating",
            "currency",
            text("rating_average DESC"),
            postgresql_where=text("status = 'active'"),
        ),
        Index("ix_products_seller_status", "seller_id", "status"),
        Index(
            "ix_products_active_attributes_gin",
            "attributes",
            postgresql_using="gin",
            postgresql_ops={"attributes": "jsonb_path_ops"},
            postgresql_where=text("status = 'active'"),
        ),
    )

    seller_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="RESTRICT", name="seller"),
        nullable=False,
    )
    category_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("categories.id", ondelete="RESTRICT", name="category"),
        nullable=False,
    )
    sku: Mapped[str] = mapped_column(String(80), nullable=False)
    slug: Mapped[str] = mapped_column(String(160), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("''")
    )
    attributes: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'draft'")
    )
    rating_average: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, server_default=text("0")
    )
    rating_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    search_document: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('simple'::regconfig, coalesce(name, '') || ' ' || coalesce(description, ''))",
            persisted=True,
        ),
        nullable=False,
    )


class ProductImage(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "product_images"
    __table_args__ = (
        UniqueConstraint("product_id", "sort_order", name="product_sort_order"),
        Index(
            "uq_product_images_one_primary",
            "product_id",
            unique=True,
            postgresql_where=text("is_primary IS TRUE"),
        ),
        CheckConstraint("sort_order >= 0", name="sort_order_nonnegative"),
    )

    product_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE", name="product"),
        nullable=False,
    )
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    alt_text: Mapped[str] = mapped_column(String(240), nullable=False)
    sort_order: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("0")
    )
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint("stock_on_hand >= 0", name="stock_nonnegative"),
        CheckConstraint(
            "reserved_quantity >= 0 AND reserved_quantity <= stock_on_hand",
            name="reserved_quantity_bounds",
        ),
    )

    product_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="CASCADE", name="product"),
        primary_key=True,
    )
    stock_on_hand: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    reserved_quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False, server_default=text("now()"), onupdate=text("now()")
    )


class ProductReview(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "product_reviews"
    __table_args__ = (
        UniqueConstraint("order_item_id", name="uq_product_reviews_order_item_id"),
        ForeignKeyConstraint(
            ["order_item_id", "product_id"],
            ["order_items.id", "order_items.product_id"],
            ondelete="RESTRICT",
            name="order_item_product",
        ),
        ForeignKeyConstraint(
            ["reviewer_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
            name="reviewer",
        ),
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
        CheckConstraint(
            "visibility IN ('pending', 'published', 'hidden')",
            name="visibility",
        ),
        Index("ix_product_reviews_product_visibility_created", "product_id", "visibility", text("created_at DESC")),
    )

    order_item_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    product_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    reviewer_user_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    title: Mapped[str | None] = mapped_column(String(160))
    body: Mapped[str | None] = mapped_column(Text)
    visibility: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'pending'")
    )
