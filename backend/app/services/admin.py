"""Transactional administrator operations for seller approval and categories."""

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.audit import AuditEvent
from app.models.catalog import Category
from app.models.identity import SellerProfile, SellerStatusHistory, User, UserRole
from app.schemas.admin import CategoryAdminCreateRequest
from app.services.auth import ensure_role


class AdminResourceNotFoundError(LookupError):
    """Raised when an administrator target does not exist."""


class AdminConflictError(RuntimeError):
    """Raised when an administrative state transition conflicts with current state."""


class AdminValidationError(ValueError):
    """Raised when an administrative operation violates a business rule."""


def list_seller_applications(
    session: Session,
    *,
    application_status: str = "pending",
    page: int = 1,
    page_size: int = 50,
) -> list[tuple[SellerProfile, User]]:
    if application_status not in {"pending", "approved", "rejected", "suspended"}:
        raise AdminValidationError("Unsupported seller application status.")
    if page < 1 or not 1 <= page_size <= 100:
        raise AdminValidationError("Page must be positive and page_size must be between 1 and 100.")
    statement = (
        select(SellerProfile, User)
        .join(User, User.id == SellerProfile.user_id)
        .where(SellerProfile.application_status == application_status)
        .order_by(SellerProfile.applied_at.asc(), SellerProfile.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(session.execute(statement).all())


def decide_seller_application(
    session: Session,
    administrator: User,
    application_id: UUID,
    *,
    decision: Literal["approve", "reject"],
    reason: str | None = None,
) -> SellerProfile:
    statement = (
        select(SellerProfile)
        .where(SellerProfile.id == application_id)
        .with_for_update()
    )
    profile = session.scalar(statement)
    if profile is None:
        raise AdminResourceNotFoundError("Seller application was not found.")
    if profile.user_id == administrator.id:
        raise AdminValidationError("Administrators cannot decide their own seller application.")
    if profile.application_status != "pending":
        raise AdminConflictError("Only pending seller applications can be decided.")

    old_status = profile.application_status
    new_status = "approved" if decision == "approve" else "rejected"
    reviewed_at = datetime.now(timezone.utc)
    profile.application_status = new_status
    profile.reviewed_by_user_id = administrator.id
    profile.reviewed_at = reviewed_at
    profile.decision_note = reason

    if decision == "approve":
        seller_role = ensure_role(session, "seller")
        session.execute(
            postgresql_insert(UserRole)
            .values(
                user_id=profile.user_id,
                role_code=seller_role.role_code,
                granted_by_user_id=administrator.id,
            )
            .on_conflict_do_update(
                index_elements=[UserRole.user_id, UserRole.role_code],
                set_={"granted_by_user_id": administrator.id},
            )
        )
    else:
        # A pending application should not have this membership. Remove any stale grant
        # defensively so a rejected profile cannot retain seller privileges.
        session.execute(
            delete(UserRole).where(
                UserRole.user_id == profile.user_id,
                UserRole.role_code == "seller",
            )
        )

    session.add(
        SellerStatusHistory(
            id=uuid4(),
            seller_profile_id=profile.id,
            from_status=old_status,
            to_status=new_status,
            changed_by_user_id=administrator.id,
            reason=reason or f"Seller application {new_status} by administrator.",
        )
    )
    session.add(
        AuditEvent(
            id=uuid4(),
            actor_user_id=administrator.id,
            action=f"seller.application.{new_status}",
            entity_type="seller_profiles",
            entity_id=profile.id,
            metadata_={"from_status": old_status, "to_status": new_status},
        )
    )
    session.flush()
    return profile


def list_admin_categories(session: Session) -> list[Category]:
    statement = select(Category).order_by(
        Category.sort_order.asc(), Category.name.asc(), Category.id.asc()
    )
    return list(session.scalars(statement).all())


def _validate_parent_chain(
    session: Session,
    parent_id: UUID | None,
    *,
    category_id: UUID | None,
    require_active: bool,
) -> None:
    seen: set[UUID] = set()
    current_id = parent_id
    while current_id is not None:
        if category_id is not None and current_id == category_id:
            raise AdminValidationError("A category cannot be its own ancestor.")
        if current_id in seen:
            raise AdminConflictError("The existing category hierarchy contains a cycle.")
        seen.add(current_id)
        parent = session.scalar(
            select(Category).where(Category.id == current_id).with_for_update()
        )
        if parent is None:
            raise AdminResourceNotFoundError("Parent category was not found.")
        if require_active and not parent.is_active:
            raise AdminValidationError("An active category must have active ancestors.")
        current_id = parent.parent_id


def create_category(
    session: Session,
    administrator: User,
    request: CategoryAdminCreateRequest,
) -> Category:
    if request.parent_id is not None:
        _validate_parent_chain(
            session,
            request.parent_id,
            category_id=None,
            require_active=request.is_active,
        )
    category = Category(
        id=uuid4(),
        parent_id=request.parent_id,
        name=request.name,
        slug=request.slug,
        description=request.description,
        is_active=request.is_active,
        sort_order=request.sort_order,
    )
    session.add(category)
    session.add(
        AuditEvent(
            id=uuid4(),
            actor_user_id=administrator.id,
            action="catalog.category.created",
            entity_type="categories",
            entity_id=category.id,
            metadata_={"slug": category.slug, "is_active": category.is_active},
        )
    )
    try:
        session.flush()
    except IntegrityError:
        raise AdminConflictError("Category conflicts with an existing category constraint.") from None
    return category


def update_category(
    session: Session,
    administrator: User,
    category_id: UUID,
    changes: dict[str, object],
) -> Category:
    category = session.scalar(
        select(Category).where(Category.id == category_id).with_for_update()
    )
    if category is None:
        raise AdminResourceNotFoundError("Category was not found.")
    allowed_fields = {"name", "slug", "description", "parent_id", "is_active", "sort_order"}
    if not changes or not set(changes).issubset(allowed_fields):
        raise AdminValidationError("The category update contains no fields or a protected field.")

    next_parent_id = changes.get("parent_id", category.parent_id)
    next_active = changes.get("is_active", category.is_active)
    if next_parent_id is not None:
        if not isinstance(next_parent_id, UUID):
            raise AdminValidationError("Parent category ID must be a UUID.")
        _validate_parent_chain(
            session,
            next_parent_id,
            category_id=category.id,
            require_active=bool(next_active),
        )

    before = {field: getattr(category, field) for field in changes}
    for field_name, value in changes.items():
        setattr(category, field_name, value)
    session.add(
        AuditEvent(
            id=uuid4(),
            actor_user_id=administrator.id,
            action="catalog.category.updated",
            entity_type="categories",
            entity_id=category.id,
            metadata_={
                "changed_fields": sorted(changes),
                "previous": {
                    key: str(value) if value is not None else None
                    for key, value in before.items()
                },
            },
        )
    )
    try:
        session.flush()
    except IntegrityError:
        raise AdminConflictError("Category conflicts with an existing category constraint.") from None
    return category
