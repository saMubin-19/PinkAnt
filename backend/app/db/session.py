"""Application SQLAlchemy engine, session factory, and request dependency."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.migration_safety import validate_application_database_url


class DatabaseConfigurationError(RuntimeError):
    """Raised when the configured database target is missing or invalid."""


class DatabaseConnectionError(RuntimeError):
    """Raised when a database health query returns an unexpected result."""


def _validated_database_url() -> str:
    configured = get_settings().database_url
    if configured is None:
        raise DatabaseConfigurationError(
            "PINKANT_DATABASE_URL is required for database-backed application requests."
        )

    try:
        return validate_application_database_url(configured.get_secret_value())
    except ValueError as exc:
        raise DatabaseConfigurationError(str(exc)) from None


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the process-wide pooled engine; creation does not connect."""
    database_url = _validated_database_url()
    try:
        return create_engine(
            database_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            pool_timeout=30,
            pool_recycle=1800,
            connect_args={
                "connect_timeout": 5,
                "options": "-c search_path=public",
            },
        )
    except Exception:
        raise DatabaseConfigurationError(
            "Could not configure the PostgreSQL/Psycopg 3 engine; "
            "check PINKANT_DATABASE_URL and the installed driver. Credentials were not displayed."
        ) from None


SessionLocal = sessionmaker(autoflush=False, expire_on_commit=False)


def get_db_session() -> Generator[Session, None, None]:
    """Yield a request-local session and commit, roll back, and close it safely."""
    session = SessionLocal(bind=get_engine())
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_connection() -> None:
    """Run a lightweight real query and raise without leaking connection details."""
    with get_engine().connect() as connection:
        result = connection.execute(text("SELECT 1")).scalar_one()
    if result != 1:
        raise DatabaseConnectionError("Database health query did not return the expected result.")


def dispose_engine() -> None:
    """Dispose the pooled engine at application shutdown if it was initialized."""
    if get_engine.cache_info().currsize:
        get_engine().dispose()
        get_engine.cache_clear()
