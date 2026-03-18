"""Alembic environment configuration.

Uses a synchronous SQLAlchemy engine built from the DATABASE_URL env var.
Converts async-driver URLs (postgresql+asyncpg://, sqlite+aiosqlite://) to
their synchronous equivalents since Alembic requires sync connections.
"""
import os
from logging.config import fileConfig

from sqlalchemy import create_engine, pool

from alembic import context

# Alembic Config object — provides access to .ini values.
config = context.config

# Set up loggers from alembic.ini [loggers] section.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Import models so autogenerate can detect schema changes.
from db.models import Base  # noqa: E402

target_metadata = Base.metadata


def _include_name(name, type_, parent_names):
    """Filter Alembic reflection to public schema only.

    Prevents autogenerate from detecting and dropping auth.* tables managed by GoTrue.
    Called by Alembic context.configure(include_name=...) during autogenerate.

    Args:
        name: Schema or object name being evaluated.
        type_: Object type string ("schema", "table", "column", etc.).
        parent_names: Dict of parent names (e.g., {"schema_name": "public"}).

    Returns:
        True if the object should be included in autogenerate reflection.
        False to exclude (e.g., auth schema owned by GoTrue).
    """
    if type_ == "schema":
        return name in (None, "public")  # None = default schema
    return True


def _get_sync_url() -> str:
    """Build a synchronous database URL from the DATABASE_URL env var.

    Strips async drivers (asyncpg, aiosqlite) so Alembic can use psycopg2/sqlite3.
    """
    url = os.environ.get("DATABASE_URL", "sqlite:///./test.db")
    url = url.replace("postgresql+asyncpg://", "postgresql://")
    url = url.replace("sqlite+aiosqlite://", "sqlite://")
    return url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (no live DB connection required)."""
    url = _get_sync_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=_include_name,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode (connects to a live database)."""
    connectable = create_engine(_get_sync_url(), poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            include_name=_include_name,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
