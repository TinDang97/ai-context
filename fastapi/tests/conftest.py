import os

import fakeredis.aioredis
import pytest
from httpx import AsyncClient, ASGITransport
from main import app
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def redis_client():
    """Fake async Redis client — no real Redis needed for unit tests."""
    client = fakeredis.aioredis.FakeRedis()
    yield client
    await client.aclose()


@pytest.fixture
def webhook_secret(monkeypatch):
    """Set CHATWOOT_WEBHOOK_SECRET env var to a known test value."""
    secret = "test_webhook_secret_for_fixtures"
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", secret)
    return secret


@pytest.fixture
async def db_session():
    """Async SQLAlchemy session backed by an in-memory aiosqlite database.

    Creates all tables from Base.metadata on entry and disposes the engine
    on exit. No live PostgreSQL connection is required.

    The UNLOGGED prefix event listeners in db/models.py ensure that UNLOGGED
    table DDL is skipped silently for SQLite, making this fixture safe for all
    7 new Redis-replacement models.
    """
    from db.models import Base

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session_factory = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    async with async_session_factory() as session:
        yield session

    await engine.dispose()
