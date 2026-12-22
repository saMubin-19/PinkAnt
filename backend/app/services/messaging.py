"""Participant-scoped REST messaging operations over the approved ORM tables."""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.models.identity import SellerProfile, User, UserRole
from app.models.messaging import Conversation, ConversationParticipant, Message
from app.schemas.messaging import (
    ConversationPage,
    ConversationRead,
    MessagePage,
    MessageRead,
    MAX_MESSAGE_LENGTH,
)


class ConversationNotFoundError(LookupError):
    """Raised when a conversation is absent or outside the caller's membership."""


class MessagingAuthorizationError(PermissionError):
    """Raised when an account role is not permitted to use a messaging operation."""


class MessagingConflictError(RuntimeError):
    """Raised when a conversation cannot accept another message."""


class MessagingValidationError(ValueError):
    """Raised for invalid message content or unsupported participant state."""


ALLOWED_PARTICIPANT_TYPES = frozenset({"customer", "seller", "support"})


def _allowed_types(values: set[str] | frozenset[str]) -> tuple[str, ...]:
    allowed = tuple(sorted(set(values) & ALLOWED_PARTICIPANT_TYPES))
    if not allowed:
        raise MessagingAuthorizationError("A messaging role is required.")
    return allowed


def _participant(
    session: Session,
    conversation_id: UUID,
    user_id: UUID,
    allowed_types: set[str] | frozenset[str],
    *,
    lock: bool = False,
) -> ConversationParticipant:
    statement = select(ConversationParticipant).where(
        ConversationParticipant.conversation_id == conversation_id,
        ConversationParticipant.user_id == user_id,
        ConversationParticipant.participant_type.in_(_allowed_types(allowed_types)),
    )
    if lock:
        statement = statement.with_for_update()
    participant = session.scalar(statement)
    if participant is None:
        raise ConversationNotFoundError("Conversation was not found.")
    return participant


def _conversation_read(
    conversation: Conversation,
    participant: ConversationParticipant,
    unread_count: int,
) -> ConversationRead:
    return ConversationRead(
        id=conversation.id,
        subject=conversation.subject,
        status=conversation.status,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        last_read_at=participant.last_read_at,
        unread_count=unread_count,
    )


def _unread_count(
    session: Session,
    conversation_id: UUID,
    user_id: UUID,
    last_read_at: datetime | None,
) -> int:
    statement = select(func.count(Message.id)).where(
        Message.conversation_id == conversation_id,
        Message.sender_user_id != user_id,
    )
    if last_read_at is not None:
        statement = statement.where(Message.created_at > last_read_at)
    return int(session.scalar(statement) or 0)


def start_customer_conversation(
    session: Session,
    customer_user_id: UUID,
    seller_profile_id: UUID,
    subject: str,
) -> tuple[Conversation, bool]:
    """Create or reuse the one open customer/seller relationship conversation."""
    normalized_subject = subject.strip()
    if not normalized_subject or len(normalized_subject) > 200:
        raise MessagingValidationError("Conversation subject must be between 1 and 200 characters.")

    customer = session.scalar(
        select(User).where(User.id == customer_user_id).with_for_update()
    )
    if customer is None or customer.account_status != "active":
        raise MessagingAuthorizationError("An active customer account is required.")
    has_customer_role = session.scalar(
        select(UserRole.user_id).where(
            UserRole.user_id == customer_user_id,
            UserRole.role_code == "customer",
        )
    )
    if has_customer_role is None:
        raise MessagingAuthorizationError("A customer account is required.")

    seller = session.scalar(
        select(SellerProfile).where(
            SellerProfile.id == seller_profile_id,
            SellerProfile.application_status == "approved",
        )
    )
    if seller is None or seller.user_id == customer_user_id:
        raise ConversationNotFoundError("Approved seller was not found.")
    seller_user = session.scalar(
        select(User).where(
            User.id == seller.user_id,
            User.account_status == "active",
        )
    )
    seller_role = session.scalar(
        select(UserRole.user_id).where(
            UserRole.user_id == seller.user_id,
            UserRole.role_code == "seller",
        )
    )
    if seller_user is None or seller_role is None:
        raise ConversationNotFoundError("Approved seller was not found.")

    customer_participant = aliased(ConversationParticipant)
    seller_participant = aliased(ConversationParticipant)
    existing = session.scalar(
        select(Conversation)
        .join(
            customer_participant,
            customer_participant.conversation_id == Conversation.id,
        )
        .join(
            seller_participant,
            seller_participant.conversation_id == Conversation.id,
        )
        .where(
            Conversation.status == "open",
            customer_participant.user_id == customer_user_id,
            customer_participant.participant_type == "customer",
            seller_participant.user_id == seller.user_id,
            seller_participant.participant_type == "seller",
        )
        .order_by(Conversation.created_at.desc(), Conversation.id.desc())
        .limit(1)
    )
    if existing is not None:
        return existing, False

    conversation = Conversation(
        id=uuid4(),
        created_by_user_id=customer_user_id,
        subject=normalized_subject,
        status="open",
    )
    session.add(conversation)
    session.add_all(
        [
            ConversationParticipant(
                id=uuid4(),
                conversation_id=conversation.id,
                user_id=customer_user_id,
                participant_type="customer",
            ),
            ConversationParticipant(
                id=uuid4(),
                conversation_id=conversation.id,
                user_id=seller.user_id,
                participant_type="seller",
            ),
        ]
    )
    session.flush()
    return conversation, True


def get_conversation(
    session: Session,
    user_id: UUID,
    conversation_id: UUID,
    *,
    allowed_types: set[str] | frozenset[str],
) -> ConversationRead:
    participant = _participant(session, conversation_id, user_id, allowed_types)
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        raise ConversationNotFoundError("Conversation was not found.")
    unread = _unread_count(session, conversation_id, user_id, participant.last_read_at)
    return _conversation_read(conversation, participant, unread)


def list_conversations(
    session: Session,
    user_id: UUID,
    *,
    allowed_types: set[str] | frozenset[str],
    limit: int = 20,
    offset: int = 0,
) -> ConversationPage:
    participant_types = _allowed_types(allowed_types)
    participant = ConversationParticipant
    unread_join = and_(
        Message.conversation_id == Conversation.id,
        Message.sender_user_id != user_id,
        or_(participant.last_read_at.is_(None), Message.created_at > participant.last_read_at),
    )
    scope = and_(
        participant.user_id == user_id,
        participant.participant_type.in_(participant_types),
    )
    total = int(
        session.scalar(
            select(func.count(Conversation.id))
            .join(participant, participant.conversation_id == Conversation.id)
            .where(scope)
        )
        or 0
    )
    rows = session.execute(
        select(Conversation, participant, func.count(Message.id))
        .join(participant, participant.conversation_id == Conversation.id)
        .outerjoin(Message, unread_join)
        .where(scope)
        .group_by(Conversation.id, participant.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return ConversationPage(
        items=[_conversation_read(conversation, row_participant, int(unread or 0))
               for conversation, row_participant, unread in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def list_messages(
    session: Session,
    user_id: UUID,
    conversation_id: UUID,
    *,
    allowed_types: set[str] | frozenset[str],
    limit: int = 50,
    offset: int = 0,
) -> MessagePage:
    _participant(session, conversation_id, user_id, allowed_types)
    total = int(
        session.scalar(
            select(func.count(Message.id)).where(Message.conversation_id == conversation_id)
        )
        or 0
    )
    rows = list(
        session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.asc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    rows.reverse()
    return MessagePage(
        items=[
            MessageRead(
                id=message.id,
                conversation_id=message.conversation_id,
                sender_user_id=message.sender_user_id,
                body="[message removed]" if message.redacted_at is not None else message.body,
                created_at=message.created_at,
                edited_at=message.edited_at,
                redacted_at=message.redacted_at,
            )
            for message in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


def send_message(
    session: Session,
    conversation_id: UUID,
    sender_user_id: UUID,
    body: str,
    *,
    allowed_types: set[str] | frozenset[str],
) -> MessageRead:
    """Persist a message only while the authenticated participant's conversation is open."""
    normalized_body = body.strip()
    if not normalized_body or len(normalized_body) > MAX_MESSAGE_LENGTH:
        raise MessagingValidationError("Message must contain 1 to 4000 characters.")
    conversation = session.scalar(
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .with_for_update()
    )
    if conversation is None:
        raise ConversationNotFoundError("Conversation was not found.")
    participant = _participant(
        session, conversation_id, sender_user_id, allowed_types, lock=True
    )
    if conversation.status != "open":
        raise MessagingConflictError("Closed conversations cannot accept messages.")
    now = datetime.now(timezone.utc)
    message = Message(
        id=uuid4(),
        conversation_id=conversation_id,
        sender_user_id=sender_user_id,
        body=normalized_body,
    )
    conversation.updated_at = now
    participant.last_read_at = now
    session.add(message)
    session.flush()
    return MessageRead(
        id=message.id,
        conversation_id=message.conversation_id,
        sender_user_id=message.sender_user_id,
        body=message.body,
        created_at=message.created_at,
        edited_at=message.edited_at,
        redacted_at=message.redacted_at,
    )


def mark_conversation_read(
    session: Session,
    user_id: UUID,
    conversation_id: UUID,
    *,
    allowed_types: set[str] | frozenset[str],
) -> datetime:
    """Advance the authenticated participant's last-read timestamp."""
    conversation = session.scalar(
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .with_for_update()
    )
    if conversation is None:
        raise ConversationNotFoundError("Conversation was not found.")
    participant = _participant(
        session, conversation_id, user_id, allowed_types, lock=True
    )
    timestamp = datetime.now(timezone.utc)
    participant.last_read_at = timestamp
    session.flush()
    return timestamp
