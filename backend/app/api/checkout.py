"""Authenticated customer checkout preview and submission endpoints."""

from typing import NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.core.config import get_settings
from app.db.session import get_db_session
from app.models.identity import User
from app.schemas.orders import (
    CheckoutPreviewRead,
    CheckoutPreviewRequest,
    CheckoutShippingOptionsRead,
    CheckoutSubmitRequest,
    OrderRead,
)
from app.services.checkout import (
    CheckoutConflictError,
    OrderResourceNotFoundError,
    preview_checkout,
    list_checkout_shipping_options,
    submit_checkout,
)

router = APIRouter(prefix="/checkout", tags=["checkout"])


def _raise_checkout_error(exc: Exception) -> NoReturn:
    if isinstance(exc, OrderResourceNotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, CheckoutConflictError):
        code = status.HTTP_409_CONFLICT
    else:
        code = status.HTTP_500_INTERNAL_SERVER_ERROR
    raise HTTPException(status_code=code, detail=str(exc)) from None


@router.get("/shipping-options", response_model=CheckoutShippingOptionsRead)
def get_checkout_shipping_options(
    cart_id: UUID = Query(),
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> CheckoutShippingOptionsRead:
    try:
        return list_checkout_shipping_options(session, current_user.id, cart_id)
    except (OrderResourceNotFoundError, CheckoutConflictError) as exc:
        _raise_checkout_error(exc)


@router.post("/preview", response_model=CheckoutPreviewRead)
def post_checkout_preview(
    request: CheckoutPreviewRequest,
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> CheckoutPreviewRead:
    try:
        return preview_checkout(session, current_user.id, request)
    except (OrderResourceNotFoundError, CheckoutConflictError) as exc:
        _raise_checkout_error(exc)


@router.post("", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
def post_checkout(
    request: CheckoutSubmitRequest,
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> OrderRead:
    try:
        return submit_checkout(
            session,
            current_user.id,
            request,
            idempotency_key=request.idempotency_key,
            reservation_ttl_minutes=get_settings().reservation_ttl_minutes,
        )
    except (OrderResourceNotFoundError, CheckoutConflictError) as exc:
        _raise_checkout_error(exc)
