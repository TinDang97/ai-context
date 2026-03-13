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
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
