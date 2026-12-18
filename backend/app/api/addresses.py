"""Authenticated customer shipping address endpoints used by checkout."""

from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.db.session import get_db_session
from app.models.identity import User
from app.schemas.addresses import CustomerAddressCreateRequest, CustomerAddressRead
from app.services.addresses import AddressResourceNotFoundError, create_customer_address, list_customer_addresses

router = APIRouter(prefix="/addresses", tags=["customer addresses"])


def _raise_address_error(exc: Exception) -> NoReturn:
    if isinstance(exc, AddressResourceNotFoundError):
        code = status.HTTP_404_NOT_FOUND
    else:
        code = status.HTTP_500_INTERNAL_SERVER_ERROR
    raise HTTPException(status_code=code, detail=str(exc)) from None


@router.get("", response_model=list[CustomerAddressRead])
def get_my_addresses(
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> list[CustomerAddressRead]:
    return list_customer_addresses(session, current_user.id)


@router.post("", response_model=CustomerAddressRead, status_code=status.HTTP_201_CREATED)
def post_my_address(
    request: CustomerAddressCreateRequest,
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> CustomerAddressRead:
    try:
        return create_customer_address(session, current_user.id, request)
    except AddressResourceNotFoundError as exc:
        _raise_address_error(exc)
