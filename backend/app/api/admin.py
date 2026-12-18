"""Administrator-only seller review and category management APIs."""

from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.db.session import get_db_session
from app.models.catalog import Category
from app.models.identity import SellerProfile, User
from app.schemas.admin import (
    CategoryAdminCreateRequest,
    CategoryAdminRead,
    CategoryAdminUpdateRequest,
    SellerApplicationAdminRead,
    SellerApplicationDecisionRequest,
)
from app.services.admin import (
    AdminConflictError,
    AdminResourceNotFoundError,
    AdminValidationError,
    create_category,
    decide_seller_application,
    list_admin_categories,
    list_seller_applications,
    update_category,
)
from app.services.auth import RegistrationConflictError

router = APIRouter(prefix="/admin", tags=["administration"])


def _raise_admin_error(exc: Exception) -> NoReturn:
    if isinstance(exc, AdminResourceNotFoundError):
        code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, AdminValidationError):
        code = status.HTTP_422_UNPROCESSABLE_CONTENT
    elif isinstance(exc, (AdminConflictError, RegistrationConflictError)):
        code = status.HTTP_409_CONFLICT
    else:
        code = status.HTTP_500_INTERNAL_SERVER_ERROR
    raise HTTPException(status_code=code, detail=str(exc)) from None


def _application_read(
    profile: SellerProfile,
    user: User,
) -> SellerApplicationAdminRead:
    return SellerApplicationAdminRead(
        id=profile.id,
        user_id=user.id,
        applicant_email=user.email,
        applicant_name=user.display_name,
        business_name=profile.business_name,
        public_name=profile.public_name,
        application_status=profile.application_status,
        application_note=profile.application_note,
        applied_at=profile.applied_at,
        reviewed_at=profile.reviewed_at,
        decision_note=profile.decision_note,
    )


@router.get("/seller-applications", response_model=list[SellerApplicationAdminRead])
def get_seller_applications(
    application_status: Annotated[
        str,
        Query(pattern="^(pending|approved|rejected|suspended)$"),
    ] = "pending",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
    administrator: User = Depends(require_roles("admin")),
    session: Session = Depends(get_db_session),
) -> list[SellerApplicationAdminRead]:
    try:
        rows = list_seller_applications(
            session,
            application_status=application_status,
            page=page,
            page_size=page_size,
        )
    except AdminValidationError as exc:
        _raise_admin_error(exc)
    return [_application_read(profile, user) for profile, user in rows]


@router.post(
    "/seller-applications/{application_id}/decision",
    response_model=SellerApplicationAdminRead,
)
def post_seller_application_decision(
    application_id: UUID,
    request: SellerApplicationDecisionRequest,
    administrator: User = Depends(require_roles("admin")),
    session: Session = Depends(get_db_session),
) -> SellerApplicationAdminRead:
    try:
        profile = decide_seller_application(
            session,
            administrator,
            application_id,
            decision=request.decision,
            reason=request.reason,
        )
    except (
        AdminResourceNotFoundError,
        AdminConflictError,
        AdminValidationError,
        RegistrationConflictError,
    ) as exc:
        _raise_admin_error(exc)
    user = session.get(User, profile.user_id)
    if user is None:
        _raise_admin_error(AdminResourceNotFoundError("Applicant account was not found."))
    return _application_read(profile, user)


@router.get("/categories", response_model=list[CategoryAdminRead])
def get_admin_categories(
    administrator: User = Depends(require_roles("admin")),
    session: Session = Depends(get_db_session),
) -> list[Category]:
    return list_admin_categories(session)


@router.post(
    "/categories",
    response_model=CategoryAdminRead,
    status_code=status.HTTP_201_CREATED,
)
def post_category(
    request: CategoryAdminCreateRequest,
    administrator: User = Depends(require_roles("admin")),
    session: Session = Depends(get_db_session),
) -> Category:
    try:
        return create_category(session, administrator, request)
    except (AdminConflictError, AdminResourceNotFoundError, AdminValidationError) as exc:
        _raise_admin_error(exc)


@router.patch("/categories/{category_id}", response_model=CategoryAdminRead)
def patch_category(
    category_id: UUID,
    request: CategoryAdminUpdateRequest,
    administrator: User = Depends(require_roles("admin")),
    session: Session = Depends(get_db_session),
) -> Category:
    try:
        return update_category(
            session,
            administrator,
            category_id,
            request.model_dump(exclude_unset=True),
        )
    except (AdminConflictError, AdminResourceNotFoundError, AdminValidationError) as exc:
        _raise_admin_error(exc)
