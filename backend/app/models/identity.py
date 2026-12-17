"""Identity, role assignment, seller approval, and customer address models."""

from datetime import datetime
from uuid import UUID as PythonUUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import CHAR, UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="email"),
        CheckConstraint("email = lower(btrim(email))", name="email_lowercase"),
        CheckConstraint(
            "account_status IN ('pending_verification', 'active', 'disabled')",
            name="account_status",
        ),
    )

    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    account_status: Mapped[str] = mapped_column(
        String(24), nullable=False, server_default=text("'active'")
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Role(Base):
    __tablename__ = "roles"

    role_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    description: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "role_code", name="user_role"),
        Index("ix_user_roles_role_user", "role_code", "user_id"),
    )

    user_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE", name="user"),
        nullable=False,
    )
    role_code: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("roles.role_code", ondelete="RESTRICT", name="role"),
        nullable=False,
    )
    granted_by_user_id: Mapped[PythonUUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL", name="granted_by"),
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class SellerProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "seller_profiles"
    __table_args__ = (
        UniqueConstraint("user_id", name="user"),
        CheckConstraint(
            "application_status IN ('pending', 'approved', 'rejected', 'suspended')",
            name="application_status",
        ),
        CheckConstraint(
            "(application_status = 'pending' AND reviewed_by_user_id IS NULL AND reviewed_at IS NULL) "
            "OR (application_status IN ('approved', 'rejected', 'suspended') "
            "AND reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="review_state",
        ),
    )

    user_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT", name="user"),
        nullable=False,
    )
    business_name: Mapped[str] = mapped_column(String(160), nullable=False)
    public_name: Mapped[str] = mapped_column(String(120), nullable=False)
    application_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'pending'")
    )
    application_note: Mapped[str | None] = mapped_column(Text)
    applied_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    reviewed_by_user_id: Mapped[PythonUUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT", name="reviewed_by"),
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)


class SellerStatusHistory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "seller_status_history"
    __table_args__ = (
        CheckConstraint(
            "to_status IN ('pending', 'approved', 'rejected', 'suspended')",
            name="to_status",
        ),
        CheckConstraint(
            "from_status IS NULL OR from_status IN "
            "('pending', 'approved', 'rejected', 'suspended')",
            name="from_status",
        ),
        CheckConstraint(
            "from_status IS NOT NULL OR to_status = 'pending'",
            name="initial_status_pending",
        ),
        CheckConstraint(
            "from_status IS NULL OR from_status <> to_status",
            name="different_status",
        ),
        Index("ix_seller_status_history_profile_created", "seller_profile_id", "created_at"),
    )

    seller_profile_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("seller_profiles.id", ondelete="RESTRICT", name="seller_profile"),
        nullable=False,
    )
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    changed_by_user_id: Mapped[PythonUUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL", name="changed_by"),
    )
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class CustomerAddress(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "customer_addresses"
    __table_args__ = (
        Index(
            "uq_customer_addresses_one_default",
            "user_id",
            unique=True,
            postgresql_where=text("is_default IS TRUE"),
        ),
        Index("ix_customer_addresses_user_created", "user_id", text("created_at DESC")),
    )

    user_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE", name="user"),
        nullable=False,
    )
    label: Mapped[str | None] = mapped_column(String(40))
    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    recipient_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    country_code: Mapped[str] = mapped_column(CHAR(2), nullable=False)
    region: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    postal_code: Mapped[str | None] = mapped_column(String(24))
    address_line1: Mapped[str] = mapped_column(String(240), nullable=False)
    address_line2: Mapped[str | None] = mapped_column(String(240))
    is_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
