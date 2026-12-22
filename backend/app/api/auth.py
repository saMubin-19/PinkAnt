"""Authentication and account-profile API routes."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_current_role_codes,
    get_current_user,
    require_roles,
)
from app.core.config import get_settings
from app.core.rate_limit import LoginRateLimiter
from app.core.security import JWTConfigurationError, create_access_token
from app.db.session import get_db_session
from app.models.identity import User
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    ProfileUpdateRequest,
    RegistrationRequest,
    SellerApplicationRequest,
    SellerApplicationResponse,
    UserResponse,
)
from app.services.auth import (
    DuplicateEmailError,
    DuplicateSellerApplicationError,
    InvalidCredentialsError,
    RegistrationConflictError,
    authenticate_user,
    create_seller_application,
    get_user_role_codes,
    register_customer,
    update_user_profile,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
_login_rate_limiter = LoginRateLimiter()


def _user_response(session: Session, user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        phone=user.phone,
        account_status=user.account_status,
        roles=get_user_role_codes(session, user.id),
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    request: RegistrationRequest,
    session: Session = Depends(get_db_session),
) -> UserResponse:
    """Create a customer account; privilege fields are rejected by the schema."""
    try:
        user = register_customer(session, request)
    except DuplicateEmailError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from None
    except RegistrationConflictError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Registration could not be completed.",
        ) from None
    return _user_response(session, user)


@router.post(
    "/login",
    response_model=LoginResponse,
    responses={429: {"description": "Too many login attempts."}},
)
def login(
    request: LoginRequest,
    http_request: Request,
    session: Session = Depends(get_db_session),
) -> LoginResponse:
    """Authenticate a user and issue a short-lived signed access token."""
    client_ip = http_request.client.host if http_request.client is not None else "unknown"
    if not _login_rate_limiter.check_and_record(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Try again later.",
        )
    try:
        user = authenticate_user(session, request.email, request.password)
    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    settings = get_settings()
    try:
        token = create_access_token(user.id, settings=settings)
    except JWTConfigurationError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured.",
        ) from None

    return LoginResponse(
        access_token=token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=_user_response(session, user),
    )


@router.get("/me", response_model=UserResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user),
    role_codes: list[str] = Depends(get_current_role_codes),
) -> UserResponse:
    """Return only the authenticated user's safe profile fields."""
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        display_name=current_user.display_name,
        phone=current_user.phone,
        account_status=current_user.account_status,
        roles=role_codes,
    )


@router.patch("/me", response_model=UserResponse)
def patch_my_profile(
    request: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    role_codes: list[str] = Depends(get_current_role_codes),
    session: Session = Depends(get_db_session),
) -> UserResponse:
    """Change only the caller's display name or phone number."""
    updated_user = update_user_profile(
        session,
        current_user,
        request.model_dump(exclude_unset=True),
    )
    return UserResponse(
        id=updated_user.id,
        email=updated_user.email,
        display_name=updated_user.display_name,
        phone=updated_user.phone,
        account_status=updated_user.account_status,
        roles=role_codes,
    )


@router.post(
    "/register-seller",
    response_model=SellerApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
def apply_for_seller(
    request: SellerApplicationRequest,
    current_user: User = Depends(require_roles("customer")),
    session: Session = Depends(get_db_session),
) -> SellerApplicationResponse:
    """Create a pending application for an authenticated customer."""
    try:
        profile = create_seller_application(session, current_user, request)
    except DuplicateSellerApplicationError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A seller profile or application already exists for this account.",
        ) from None
    except RegistrationConflictError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Seller application could not be completed.",
        ) from None
    return SellerApplicationResponse(
        id=profile.id,
        business_name=profile.business_name,
        public_name=profile.public_name,
        application_status="pending",
    )
