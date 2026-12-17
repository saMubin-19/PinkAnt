"""Durable conversations, participant membership, and messages."""

from datetime import datetime
from uuid import UUID as PythonUUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'closed')", name="status"),
        Index("ix_conversations_status_updated", "status", "updated_at"),
    )

    created_by_user_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT", name="created_by"),
        nullable=False,
    )
    product_id: Mapped[PythonUUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="SET NULL", name="product"),
    )
    customer_order_id: Mapped[PythonUUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("customer_orders.id", ondelete="SET NULL", name="customer_order"),
    )
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'open'")
    )


class ConversationParticipant(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "conversation_participants"
    __table_args__ = (
        CheckConstraint(
            "participant_type IN ('customer', 'seller', 'support')",
            name="participant_type",
        ),
        UniqueConstraint("conversation_id", "user_id", name="conversation_user"),
        Index("ix_conversation_participants_user_last_read", "user_id", "last_read_at"),
    )

    conversation_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="RESTRICT", name="conversation"),
        nullable=False,
    )
    user_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT", name="user"),
        nullable=False,
    )
    participant_type: Mapped[str] = mapped_column(String(16), nullable=False)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Message(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("length(btrim(body)) > 0", name="body_nonempty"),
        CheckConstraint(
            "edited_at IS NULL OR edited_at >= created_at",
            name="edited_after_created",
        ),
        CheckConstraint(
            "redacted_at IS NULL OR redacted_at >= created_at",
            name="redacted_after_created",
        ),
        ForeignKeyConstraint(
            ["conversation_id", "sender_user_id"],
            ["conversation_participants.conversation_id", "conversation_participants.user_id"],
            ondelete="RESTRICT",
            name="sender_participant",
        ),
        Index(
            "ix_messages_conversation_created",
            "conversation_id",
            text("created_at DESC"),
            "id",
        ),
        Index("ix_messages_sender_created", "sender_user_id", text("created_at DESC")),
    )

    conversation_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    sender_user_id: Mapped[PythonUUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT", name="sender"),
        nullable=False,
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    redacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
