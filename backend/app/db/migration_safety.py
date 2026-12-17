"""Guards for PinkAnt's PostgreSQL database target."""

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


MIGRATION_DATABASE_NAME = "eCommerce_UIU"
MIGRATION_SCHEMA = "public"


def _validate_database_url(database_url: str, *, purpose: str) -> str:
    """Validate the PostgreSQL/Psycopg target without exposing URL credentials."""
    try:
        parsed_url = make_url(database_url)
    except (ArgumentError, TypeError, ValueError):
        raise ValueError(
            "PINKANT_DATABASE_URL is not a valid SQLAlchemy database URL; "
            "credentials were not displayed."
        ) from None

    if parsed_url.get_backend_name() != "postgresql":
        raise ValueError(
            f"Refusing {purpose}: PINKANT_DATABASE_URL must use the PostgreSQL dialect."
        )
    if parsed_url.drivername != "postgresql+psycopg":
        raise ValueError(
            f"Refusing {purpose}: PINKANT_DATABASE_URL must use the Psycopg 3 driver."
        )

    database_name = parsed_url.database
    if database_name != MIGRATION_DATABASE_NAME:
        configured_name = database_name if database_name else "<missing>"
        raise ValueError(
            f"Refusing {purpose}: the target database must be exactly "
            f"'{MIGRATION_DATABASE_NAME}'; configured database is "
            f"'{configured_name}'."
        )

    return database_url


def validate_migration_database_url(database_url: str) -> str:
    """Reject Alembic URLs outside PinkAnt's approved database and driver."""
    return _validate_database_url(database_url, purpose="Alembic migration")


def validate_application_database_url(database_url: str) -> str:
    """Validate the application URL against the same migration target guard."""
    return _validate_database_url(database_url, purpose="application database connection")
