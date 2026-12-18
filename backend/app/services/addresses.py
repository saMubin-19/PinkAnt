"""Ownership-scoped customer shipping address operations."""

from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.identity import CustomerAddress, User
from app.schemas.addresses import CustomerAddressCreateRequest, CustomerAddressRead


class AddressResourceNotFoundError(LookupError):
    """Raised when the caller's customer address cannot be found."""


def list_customer_addresses(session: Session, user_id: UUID) -> list[CustomerAddressRead]:
    rows = session.scalars(
        select(CustomerAddress)
        .where(CustomerAddress.user_id == user_id)
        .order_by(CustomerAddress.is_default.desc(), CustomerAddress.created_at.desc())
    ).all()
    return [CustomerAddressRead.model_validate(row, from_attributes=True) for row in rows]


def create_customer_address(
    session: Session,
    user_id: UUID,
    request: CustomerAddressCreateRequest,
) -> CustomerAddressRead:
    """Create an address for the authenticated user; serialize default changes by user."""
    user = session.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None or user.account_status != "active":
        raise AddressResourceNotFoundError("Customer account was not found.")
    if request.is_default:
        session.execute(
            update(CustomerAddress)
            .where(CustomerAddress.user_id == user_id, CustomerAddress.is_default.is_(True))
            .values(is_default=False)
            .execution_options(synchronize_session="fetch")
        )
    address = CustomerAddress(
        id=uuid4(),
        user_id=user_id,
        label=request.label,
        recipient_name=request.recipient_name,
        recipient_phone=request.recipient_phone,
        country_code=request.country_code,
        region=request.region,
        city=request.city,
        postal_code=request.postal_code,
        address_line1=request.address_line1,
        address_line2=request.address_line2,
        is_default=request.is_default,
    )
    session.add(address)
    session.flush()
    return CustomerAddressRead.model_validate(address, from_attributes=True)
