"""Customer order history and approved seller fulfillment endpoints."""

from typing import NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_approved_seller, require_roles
from app.db.session import get_db_session
from app.models.identity import SellerProfile, User
from app.schemas.orders import (
    CustomerOrderPage,
    FulfillmentUpdateRequest,
    OrderRead,
    SellerOrderPage,
    SellerOrderRead,
)
from app.services.checkout import (
    CheckoutConflictError,
    OrderResourceNotFoundError,
    OrderTransitionError,
    cancel_customer_order,
    get_customer_order,
    get_seller_order,
    list_customer_orders,
    list_seller_orders,
    update_seller_fulfillment,
)

router = APIRouter(tags=["orders"])


def _raise_order_error(exc: Exception) -> NoReturn:
    if isinstance(exc, OrderResourceNotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, (CheckoutConflictError, OrderTransitionError)):
        code = status.HTTP_409_CONFLICT
    else:
        code = status.HTTP_500_INTERNAL_SERVER_ERROR
    raise HTTPException(status_code=code, detail=str(exc)) from None


@router.get("/orders", response_model=CustomerOrderPage)
def get_my_orders(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> CustomerOrderPage:
    items, total = list_customer_orders(session, current_user.id, limit=limit, offset=offset)
    return CustomerOrderPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/orders/{order_id}", response_model=OrderRead)
def get_my_order(
    order_id: UUID,
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> OrderRead:
    try:
        return get_customer_order(session, current_user.id, order_id)
    except OrderResourceNotFoundError as exc:
        _raise_order_error(exc)


@router.post("/orders/{order_id}/cancel", response_model=OrderRead)
def post_cancel_order(
    order_id: UUID,
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> OrderRead:
    try:
        return cancel_customer_order(session, current_user.id, order_id)
    except (OrderResourceNotFoundError, CheckoutConflictError, OrderTransitionError) as exc:
        _raise_order_error(exc)


@router.get("/seller/orders", response_model=SellerOrderPage)
def get_my_seller_orders(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> SellerOrderPage:
    items, total = list_seller_orders(session, seller.id, limit=limit, offset=offset)
    return SellerOrderPage(items=items, total=total, limit=limit, offset=offset)


@router.get("/seller/orders/{seller_order_id}", response_model=SellerOrderRead)
def get_my_seller_order(
    seller_order_id: UUID,
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> SellerOrderRead:
    try:
        return get_seller_order(session, seller.id, seller_order_id)
    except OrderResourceNotFoundError as exc:
        _raise_order_error(exc)


@router.patch("/seller/orders/{seller_order_id}/fulfillment", response_model=SellerOrderRead)
def patch_seller_fulfillment(
    seller_order_id: UUID,
    request: FulfillmentUpdateRequest,
    current_user: User = Depends(require_roles("seller")),
    seller: SellerProfile = Depends(require_approved_seller),
    session: Session = Depends(get_db_session),
) -> SellerOrderRead:
    try:
        return update_seller_fulfillment(
            session,
            seller.id,
            seller_order_id,
            current_user.id,
            new_status=request.status,
            carrier=request.carrier,
            tracking_number=request.tracking_number,
        )
    except (OrderResourceNotFoundError, CheckoutConflictError, OrderTransitionError) as exc:
        _raise_order_error(exc)
