import os

import pytest
from httpx import AsyncClient, ASGITransport
from main import app
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

# ---------------------------------------------------------------------------
# Phase 25: Global JWT secret fixture
# ---------------------------------------------------------------------------
# SUPABASE_JWT_SECRET is required by Settings (Phase 25 fail-fast enforcement).
# Set it before any test runs so get_settings() succeeds when auth dependencies
# are resolved during HTTP request handling.
TEST_JWT_SECRET = "test-jwt-secret-minimum-32-chars-xxxxxxxxxxxxxxxx"


@pytest.fixture(autouse=True)
def set_required_env_vars(monkeypatch):
    """Set required env vars and clear settings cache for every test.

    Phase 25 Settings validator rejects an empty SUPABASE_JWT_SECRET.
    All tests that exercise endpoints with get_required_user or require_manager
    need this secret present so _decode_jwt() can validate tokens.

    cache_clear() ensures each test gets a fresh Settings() from the current env.
    """
    from dependencies.settings import get_settings

    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "test-webhook-secret-fixture")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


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
