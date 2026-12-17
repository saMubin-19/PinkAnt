"""Transactional authentication and identity-domain operations."""

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import dummy_password_hash, hash_password, verify_password
from app.models.identity import Role, SellerProfile, SellerStatusHistory, User, UserRole
from app.schemas.auth import RegistrationRequest, SellerApplicationRequest

ROLE_DESCRIPTIONS = {
    "customer": "Marketplace customer",
    "seller": "Approved marketplace seller",
    "admin": "PinkAnt administrator",
    "support": "Customer support agent",
}


class DuplicateEmailError(ValueError):
    """Raised when a canonical email already belongs to an account."""


class RegistrationConflictError(RuntimeError):
    """Raised when a registration loses a uniqueness race or cannot be completed."""


class DuplicateSellerApplicationError(ValueError):
    """Raised when a user already has a seller profile/application."""


class InvalidCredentialsError(ValueError):
    """Raised for missing users, incorrect passwords, and inactive accounts."""


def ensure_role(session: Session, role_code: str) -> Role:
    """Ensure a designed system role exists without racing on its primary key."""
    if role_code not in ROLE_DESCRIPTIONS:
        raise ValueError("Unknown PinkAnt role.")

    session.execute(
        postgresql_insert(Role)
        .values(role_code=role_code, description=ROLE_DESCRIPTIONS[role_code])
        .on_conflict_do_nothing(index_elements=[Role.role_code])
    )
    role = session.get(Role, role_code)
    if role is None:
        raise RegistrationConflictError("Required role configuration is unavailable.")
    return role


def get_user_role_codes(session: Session, user_id: UUID) -> list[str]:
    """Resolve current role membership from the database, in stable order."""
    statement = (
        select(UserRole.role_code)
        .where(UserRole.user_id == user_id)
        .order_by(UserRole.role_code)
    )
    return list(session.scalars(statement).all())


def register_customer(session: Session, request: RegistrationRequest) -> User:
    """Create an active customer and membership in one request transaction."""
    existing_id = session.scalar(select(User.id).where(User.email == request.email))
    if existing_id is not None:
        raise DuplicateEmailError("An account with this email already exists.")

    role = ensure_role(session, "customer")
    user = User(
        id=uuid4(),
        email=request.email,
        password_hash=hash_password(request.password),
        display_name=request.display_name,
        phone=request.phone,
        account_status="active",
    )
    try:
        session.add(user)
        session.flush()
        session.add(UserRole(user_id=user.id, role_code=role.role_code))
        session.flush()
    except IntegrityError:
        session.rollback()
        duplicate_id = session.scalar(select(User.id).where(User.email == request.email))
        if duplicate_id is not None:
            raise DuplicateEmailError("An account with this email already exists.") from None
        raise RegistrationConflictError("Registration could not be completed.") from None
    return user


def authenticate_user(session: Session, email: str, password: str) -> User:
    """Authenticate without revealing whether an email exists or is disabled."""
    user = session.scalar(select(User).where(User.email == email))
    if user is None:
        verify_password(dummy_password_hash(), password)
        raise InvalidCredentialsError("Email or password is incorrect.")
    if user.account_status != "active":
        verify_password(user.password_hash, password)
        raise InvalidCredentialsError("Email or password is incorrect.")
    if not verify_password(user.password_hash, password):
        raise InvalidCredentialsError("Email or password is incorrect.")
    return user


def create_seller_application(
    session: Session,
    user: User,
    request: SellerApplicationRequest,
) -> SellerProfile:
    """Create a pending application and its required initial history event."""
    existing_id = session.scalar(
        select(SellerProfile.id).where(SellerProfile.user_id == user.id)
    )
    if existing_id is not None:
        raise DuplicateSellerApplicationError(
            "A seller profile or application already exists for this account."
        )

    profile = SellerProfile(
        id=uuid4(),
        user_id=user.id,
        business_name=request.business_name,
        public_name=request.public_name,
        application_status="pending",
        application_note=request.application_note,
        reviewed_by_user_id=None,
        reviewed_at=None,
    )
    try:
        session.add(profile)
        session.flush()
        session.add(
            SellerStatusHistory(
                id=uuid4(),
                seller_profile_id=profile.id,
                from_status=None,
                to_status="pending",
                changed_by_user_id=user.id,
                reason="Seller application submitted.",
            )
        )
        session.flush()
    except IntegrityError:
        session.rollback()
        duplicate_id = session.scalar(
            select(SellerProfile.id).where(SellerProfile.user_id == user.id)
        )
        if duplicate_id is not None:
            raise DuplicateSellerApplicationError(
                "A seller profile or application already exists for this account."
            ) from None
        raise RegistrationConflictError("Seller application could not be completed.") from None
    return profile


def update_user_profile(session: Session, user: User, changes: dict[str, object]) -> User:
    """Update only the caller's explicitly permitted profile attributes."""
    allowed_fields = {"display_name", "phone"}
    if not changes or not set(changes).issubset(allowed_fields):
        raise ValueError("Only display name and phone can be updated here.")
    for field_name, value in changes.items():
        setattr(user, field_name, value)
    session.add(user)
    session.flush()
    return user
