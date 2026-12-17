"""Reusable authentication and role authorization dependencies."""

from collections.abc import Callable
from typing import Any
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import JWTConfigurationError, decode_access_token
from app.db.session import get_db_session
from app.models.identity import SellerProfile, User, UserRole

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: Session = Depends(get_db_session),
) -> User:
    """Verify the bearer token and resolve an active user from the database."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _authentication_required()
    try:
        user_id: UUID = decode_access_token(credentials.credentials)
    except JWTConfigurationError:
        raise
    except (jwt.InvalidTokenError, TypeError, ValueError):
        raise _authentication_required() from None

    user = session.get(User, user_id)
    if user is None or user.account_status != "active":
        raise _authentication_required()
    return user


def _authentication_required() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication is required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_role_codes(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[str]:
    """Fetch live role membership; token claims never grant roles."""
    statement = (
        select(UserRole.role_code)
        .where(UserRole.user_id == current_user.id)
        .order_by(UserRole.role_code)
    )
    return list(session.scalars(statement).all())


def require_roles(*required_roles: str) -> Callable[..., User]:
    """Return a dependency that permits only users with one required role."""
    required = frozenset(required_roles)
    if not required:
        raise ValueError("At least one role is required.")

    def dependency(
        current_user: User = Depends(get_current_user),
        role_codes: list[str] = Depends(get_current_role_codes),
    ) -> User:
        if required.isdisjoint(role_codes):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this operation.",
            )
        return current_user

    return dependency


def require_approved_seller(
    current_user: User = Depends(get_current_user),
    role_codes: list[str] = Depends(get_current_role_codes),
    session: Session = Depends(get_db_session),
) -> SellerProfile:
    """Require both the approved seller role and a currently approved profile."""
    if "seller" not in role_codes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An approved seller account is required.",
        )
    profile = session.scalar(
        select(SellerProfile).where(SellerProfile.user_id == current_user.id)
    )
    if profile is None or profile.application_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="An approved seller account is required.",
        )
    return profile
