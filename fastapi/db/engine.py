"""Async SQLAlchemy engine and session factory."""
import os

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

_DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "sqlite+aiosqlite:///./test.db",
)

# Convert standard postgresql:// URL to async-compatible postgresql+asyncpg://
if _DATABASE_URL.startswith("postgresql://"):
    _DATABASE_URL = _DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://", 1)

async_engine = create_async_engine(
    _DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
)

async_session: sessionmaker = sessionmaker(  # type: ignore[assignment]
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)
