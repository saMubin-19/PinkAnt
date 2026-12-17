"""Payment attempts and deduplicated provider notification records."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID as PythonUUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CHAR, UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin


class PaymentAttempt(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "payment_attempts"
    __table_args__ = (
        CheckConstraint("provider = 'sslcommerz'", name="provider"),
        CheckConstraint(
            "status IN "
            "('initiated', 'pending', 'succeeded', 'failed', 'cancelled', 'verification_failed')",
            name="status",
        ),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(
            "status <> 'succeeded' OR "
            "(verified_at IS NOT NULL AND provider_transaction_id IS NOT NULL)",
            name="succeeded_verified",
        ),
        UniqueConstraint("merchant_transaction_id", name="merchant_transaction"),
        UniqueConstraint("provider_transaction_id", name="provider_transaction"),
        UniqueConstraint("idempotency_key", name="idempotency_key"),
        ForeignKeyConstraint(
            ["customer_order_id", "currency"],
            ["customer_orders.id", "customer_orders.currency"],
            ondelete="RESTRICT",
            name="customer_order_currency",
        ),
        Index(
            "uq_payment_attempts_one_success_per_order",
            "customer_order_id",
            unique=True,
            postgresql_where=text("status = 'succeeded'"),
        ),
        Index(
            "ix_payment_attempts_order_initiated",
            "customer_order_id",
            text("initiated_at DESC"),
        ),
    )

    customer_order_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False)
    provider: Mapped[str] = mapped_column(
        String(24), nullable=False, server_default=text("'sslcommerz'")
    )
    merchant_transaction_id: Mapped[str] = mapped_column(String(80), nullable=False)
    provider_transaction_id: Mapped[str | None] = mapped_column(String(120))
    idempotency_key: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, server_default=text("'initiated'")
    )
    initiated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class PaymentNotification(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "payment_notifications"
    __table_args__ = (
        CheckConstraint(
            "source IN ('ipn', 'return', 'server_query')",
            name="source",
        ),
        CheckConstraint(
            "verification_result IN ('received', 'verified', 'rejected', 'error')",
            name="verification_result",
        ),
        CheckConstraint(
            "(verification_result = 'received' AND processed_at IS NULL) OR "
            "(verification_result IN ('verified', 'rejected', 'error') "
            "AND processed_at IS NOT NULL)",
            name="processed_state",
        ),
        ForeignKeyConstraint(
            ["payment_attempt_id"],
            ["payment_attempts.id"],
            ondelete="RESTRICT",
            name="payment_attempt",
        ),
        UniqueConstraint(
            "payment_attempt_id", "payload_fingerprint", name="attempt_fingerprint"
        ),
        Index(
            "ix_payment_notifications_attempt_received",
            "payment_attempt_id",
            text("received_at DESC"),
        ),
    )

    payment_attempt_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    payload_fingerprint: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    provider_transaction_id: Mapped[str | None] = mapped_column(String(120))
    verification_result: Mapped[str] = mapped_column(String(20), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    safe_error_code: Mapped[str | None] = mapped_column(String(80))
