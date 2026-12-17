"""Alembic environment; URL is read at invocation time, never hard-coded."""

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.db.migration_safety import MIGRATION_SCHEMA, validate_migration_database_url
from app.models import Base


config = context.config
target_metadata = Base.metadata


def _configured_database_url() -> str:
    configured = get_settings().database_url
    if configured is None:
        raise RuntimeError(
            "PINKANT_DATABASE_URL must be set in the ignored root .env or process environment "
            "before running an Alembic command."
        )
    return validate_migration_database_url(configured.get_secret_value())


def run_migrations_offline() -> None:
    """Configure Alembic SQL rendering without opening a database connection."""
    url = _configured_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
        version_table_schema=MIGRATION_SCHEMA,
    )

    with context.begin_transaction():
        context.execute(f"SET LOCAL search_path TO {MIGRATION_SCHEMA}")
        context.run_migrations()


def run_migrations_online() -> None:
    """Create a connection only when an explicitly invoked Alembic command requests it."""
    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = _configured_database_url()
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
            version_table_schema=MIGRATION_SCHEMA,
        )

        with context.begin_transaction():
            connection.exec_driver_sql(f"SET LOCAL search_path TO {MIGRATION_SCHEMA}")
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
