"""Authenticated customer shopping-cart endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.core.config import get_settings
from app.db.session import get_db_session
from app.models.identity import User
from app.schemas.cart import (
    CartCollectionRead,
    CartItemAddRequest,
    CartItemQuantityRequest,
    CartRead,
    Currency,
)
from app.services.carts import (
    CartProductUnavailableError,
    CartQuantityConflictError,
    CartResourceNotFoundError,
    add_cart_item,
    clear_customer_carts,
    get_customer_carts,
    remove_cart_item,
    update_cart_item_quantity,
)

router = APIRouter(prefix="/cart", tags=["shopping cart"])


def _raise_cart_error(exc: Exception) -> None:
    if isinstance(exc, CartResourceNotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, (CartProductUnavailableError, CartQuantityConflictError)):
        code = status.HTTP_409_CONFLICT
    else:
        code = status.HTTP_500_INTERNAL_SERVER_ERROR
    raise HTTPException(status_code=code, detail=str(exc)) from None


def _read_mutated_cart(
    session: Session,
    user_id: UUID,
    cart_id: UUID,
) -> CartRead:
    collection = get_customer_carts(
        session,
        user_id,
        asset_base_url=get_settings().product_asset_base_url,
    )
    for cart in collection.carts:
        if cart.id == cart_id:
            return cart
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="The active cart could not be retrieved after the update.",
    )


@router.get("", response_model=CartCollectionRead)
def get_my_carts(
    currency: Currency | None = Query(default=None),
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> CartCollectionRead:
    """Return this customer's existing active carts, separately by currency."""
    return get_customer_carts(
        session,
        current_user.id,
        currency=currency,
        asset_base_url=get_settings().product_asset_base_url,
    )


@router.post("/items", response_model=CartRead)
def post_cart_item(
    request: CartItemAddRequest,
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> CartRead:
    try:
        cart = add_cart_item(
            session,
            current_user.id,
            product_id=request.product_id,
            quantity=request.quantity,
        )
    except (CartResourceNotFoundError, CartProductUnavailableError, CartQuantityConflictError) as exc:
        _raise_cart_error(exc)
    return _read_mutated_cart(session, current_user.id, cart.id)


@router.patch("/items/{item_id}", response_model=CartRead)
def patch_cart_item(
    item_id: UUID,
    request: CartItemQuantityRequest,
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> CartRead:
    try:
        cart = update_cart_item_quantity(
            session,
            current_user.id,
            item_id,
            quantity=request.quantity,
        )
    except (CartResourceNotFoundError, CartProductUnavailableError, CartQuantityConflictError) as exc:
        _raise_cart_error(exc)
    return _read_mutated_cart(session, current_user.id, cart.id)


@router.delete("/items/{item_id}", response_model=CartRead)
def delete_cart_item(
    item_id: UUID,
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> CartRead:
    try:
        cart = remove_cart_item(session, current_user.id, item_id)
    except CartResourceNotFoundError as exc:
        _raise_cart_error(exc)
    return _read_mutated_cart(session, current_user.id, cart.id)


@router.delete("", response_model=CartCollectionRead)
def delete_my_cart(
    currency: Currency | None = Query(default=None),
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> CartCollectionRead:
    """Clear one currency cart, or both active carts when currency is omitted."""
    clear_customer_carts(session, current_user.id, currency=currency)
    return get_customer_carts(
        session,
        current_user.id,
        currency=currency,
        asset_base_url=get_settings().product_asset_base_url,
    )
