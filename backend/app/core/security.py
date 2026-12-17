"""Password hashing and short-lived JWT access-token helpers."""

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from pydantic import SecretStr

from app.core.config import Settings, get_settings

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "pinkant-api"
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 256
MIN_JWT_SECRET_BYTES = 32


class JWTConfigurationError(RuntimeError):
    """Raised when the API has no safe JWT signing key configured."""


@lru_cache(maxsize=1)
def _password_hasher() -> PasswordHasher:
    """Use Argon2id with argon2-cffi's current recommended work parameters."""
    return PasswordHasher(type=Type.ID)


def validate_password_length(password: str) -> None:
    """Reject passwords outside the supported length before hashing."""
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must contain between {MIN_PASSWORD_LENGTH} and "
            f"{MAX_PASSWORD_LENGTH} characters."
        )


def hash_password(password: str) -> str:
    """Return an Argon2id hash; plaintext is never retained or logged."""
    validate_password_length(password)
    return _password_hasher().hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a submitted password without propagating malformed-hash errors."""
    try:
        return _password_hasher().verify(password_hash, password)
    except (InvalidHashError, VerificationError, VerifyMismatchError):
        return False


@lru_cache(maxsize=1)
def dummy_password_hash() -> str:
    """Provide a non-account hash so unknown-email login attempts also verify."""
    return _password_hasher().hash("PinkAnt timing-equalization placeholder password")


def _signing_key(settings: Settings | None = None) -> str:
    selected_settings = settings or get_settings()
    configured: SecretStr | None = selected_settings.jwt_secret_key
    if configured is None:
        raise JWTConfigurationError(
            "PINKANT_JWT_SECRET_KEY must be configured before authentication tokens can be issued."
        )

    key = configured.get_secret_value()
    if len(key.encode("utf-8")) < MIN_JWT_SECRET_BYTES:
        raise JWTConfigurationError(
            "PINKANT_JWT_SECRET_KEY must contain at least 32 UTF-8 bytes."
        )
    return key


def create_access_token(
    subject: UUID | str,
    *,
    settings: Settings | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed bearer token with required identity and expiry claims."""
    selected_settings = settings or get_settings()
    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=selected_settings.access_token_expire_minutes)
    )
    claims = {
        "sub": str(subject),
        "iss": JWT_ISSUER,
        "iat": issued_at,
        "exp": expires_at,
        "jti": str(uuid4()),
        "token_type": "access",
    }
    return jwt.encode(claims, _signing_key(selected_settings), algorithm=JWT_ALGORITHM)


def decode_access_token(
    token: str,
    *,
    settings: Settings | None = None,
) -> UUID:
    """Verify signature, algorithm, issuer, required claims, and UUID subject."""
    claims = jwt.decode(
        token,
        _signing_key(settings),
        algorithms=[JWT_ALGORITHM],
        issuer=JWT_ISSUER,
        options={"require": ["exp", "iat", "iss", "jti", "sub", "token_type"]},
    )
    if claims.get("token_type") != "access":
        raise jwt.InvalidTokenError("Unexpected token type.")
    try:
        return UUID(claims["sub"])
    except (KeyError, TypeError, ValueError):
        raise jwt.InvalidTokenError("Invalid token subject.") from None
