"""Authenticated buyer/seller conversation and message endpoints."""

from dataclasses import dataclass
from typing import NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_role_codes, get_current_user, require_roles
from app.db.session import get_db_session
from app.models.identity import SellerProfile, User
from app.schemas.messaging import (
    ConversationPage,
    ConversationRead,
    ConversationStartRead,
    ConversationStartRequest,
    MarkReadResponse,
    MessageCreateRequest,
    MessagePage,
    MessageRead,
)
from app.services.messaging import (
    ConversationNotFoundError,
    MessagingAuthorizationError,
    MessagingConflictError,
    MessagingValidationError,
    get_conversation,
    list_conversations,
    list_messages,
    mark_conversation_read,
    send_message,
    start_customer_conversation,
)

router = APIRouter(prefix="/conversations", tags=["messaging"])


@dataclass(frozen=True)
class MessagingActor:
    user_id: UUID
    participant_types: frozenset[str]


def require_messaging_actor(
    current_user: User = Depends(get_current_user),
    role_codes: list[str] = Depends(get_current_role_codes),
    session: Session = Depends(get_db_session),
) -> MessagingActor:
    """Allow customer/support roles and only currently approved seller identities."""
    participant_types: set[str] = set()
    if "customer" in role_codes:
        participant_types.add("customer")
    if "support" in role_codes:
        participant_types.add("support")
    if "seller" in role_codes:
        approved_seller_id = session.scalar(
            select(SellerProfile.id).where(
                SellerProfile.user_id == current_user.id,
                SellerProfile.application_status == "approved",
            )
        )
        if approved_seller_id is not None:
            participant_types.add("seller")
    if not participant_types:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An eligible customer, approved seller, or support account is required.",
        )
    return MessagingActor(current_user.id, frozenset(participant_types))


def _raise_messaging_error(exc: Exception) -> NoReturn:
    if isinstance(exc, ConversationNotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, MessagingAuthorizationError):
        code = status.HTTP_403_FORBIDDEN
    elif isinstance(exc, MessagingValidationError):
        code = status.HTTP_422_UNPROCESSABLE_CONTENT
    elif isinstance(exc, MessagingConflictError):
        code = status.HTTP_409_CONFLICT
    else:
        code = status.HTTP_500_INTERNAL_SERVER_ERROR
    raise HTTPException(status_code=code, detail=str(exc)) from None


@router.post("", response_model=ConversationStartRead)
def post_conversation(
    request: ConversationStartRequest,
    response: Response,
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> ConversationStartRead:
    try:
        conversation, created = start_customer_conversation(
            session,
            current_user.id,
            request.seller_profile_id,
            request.subject,
        )
        result = get_conversation(
            session,
            current_user.id,
            conversation.id,
            allowed_types={"customer"},
        )
        response.status_code = (
            status.HTTP_201_CREATED if created else status.HTTP_200_OK
        )
        return ConversationStartRead(**result.model_dump(), created=created)
    except (
        ConversationNotFoundError,
        MessagingAuthorizationError,
        MessagingValidationError,
    ) as exc:
        _raise_messaging_error(exc)


@router.get("", response_model=ConversationPage)
def get_my_conversations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: MessagingActor = Depends(require_messaging_actor),
    session: Session = Depends(get_db_session),
) -> ConversationPage:
    try:
        return list_conversations(
            session,
            actor.user_id,
            allowed_types=actor.participant_types,
            limit=limit,
            offset=offset,
        )
    except (MessagingAuthorizationError, MessagingValidationError) as exc:
        _raise_messaging_error(exc)


@router.get("/{conversation_id}", response_model=ConversationRead)
def get_my_conversation(
    conversation_id: UUID,
    actor: MessagingActor = Depends(require_messaging_actor),
    session: Session = Depends(get_db_session),
) -> ConversationRead:
    try:
        return get_conversation(
            session,
            actor.user_id,
            conversation_id,
            allowed_types=actor.participant_types,
        )
    except (ConversationNotFoundError, MessagingAuthorizationError) as exc:
        _raise_messaging_error(exc)


@router.get("/{conversation_id}/messages", response_model=MessagePage)
def get_conversation_messages(
    conversation_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    actor: MessagingActor = Depends(require_messaging_actor),
    session: Session = Depends(get_db_session),
) -> MessagePage:
    try:
        return list_messages(
            session,
            actor.user_id,
            conversation_id,
            allowed_types=actor.participant_types,
            limit=limit,
            offset=offset,
        )
    except (ConversationNotFoundError, MessagingAuthorizationError) as exc:
        _raise_messaging_error(exc)


@router.post("/{conversation_id}/messages", response_model=MessageRead, status_code=status.HTTP_201_CREATED)
def post_conversation_message(
    conversation_id: UUID,
    request: MessageCreateRequest,
    actor: MessagingActor = Depends(require_messaging_actor),
    session: Session = Depends(get_db_session),
) -> MessageRead:
    try:
        return send_message(
            session,
            conversation_id,
            actor.user_id,
            request.body,
            allowed_types=actor.participant_types,
        )
    except (
        ConversationNotFoundError,
        MessagingAuthorizationError,
        MessagingConflictError,
        MessagingValidationError,
    ) as exc:
        _raise_messaging_error(exc)


@router.post("/{conversation_id}/read", response_model=MarkReadResponse)
def post_mark_conversation_read(
    conversation_id: UUID,
    actor: MessagingActor = Depends(require_messaging_actor),
    session: Session = Depends(get_db_session),
) -> MarkReadResponse:
    try:
        timestamp = mark_conversation_read(
            session,
            actor.user_id,
            conversation_id,
            allowed_types=actor.participant_types,
        )
    except (ConversationNotFoundError, MessagingAuthorizationError) as exc:
        _raise_messaging_error(exc)
    return MarkReadResponse(conversation_id=conversation_id, last_read_at=timestamp)
