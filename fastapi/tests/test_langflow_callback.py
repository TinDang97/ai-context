"""Tests for Langflow callback endpoint — PostgreSQL-backed correlation lookup.

# RBAC-06: langflow callback exempt from JWT -- uses static Bearer token.
# Auth for this endpoint uses LANGFLOW_CALLBACK_SECRET (static pre-shared key),
# NOT a Supabase JWT Bearer token. All tests use the static secret directly.
"""
import asyncio
from datetime import datetime, timezone, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from db.models import Base, LangflowCorrelation, LangflowResult
from main import app


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TEST_SECRET = "test-callback-secret-abc123"
TEST_CORRELATION_ID = "corr-test-001"
TEST_CONV_ID = "conv-555"
TEST_CONTACT_ID = "contact-888"


@pytest.fixture
async def db_engine():
    """In-memory SQLite engine with all tables."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine):
    """Session tied to the in-memory engine."""
    session_factory = sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session


@pytest.fixture
async def db_session_factory(db_engine):
    """Session factory for dependency override."""
    session_factory = sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    yield session_factory


def _make_client(monkeypatch, db_session_factory) -> TestClient:
    """Override DB dependency, set env vars, return sync TestClient."""
    from routers import langflow_callback

    monkeypatch.setenv("LANGFLOW_CALLBACK_SECRET", TEST_SECRET)

    async def _override():
        async with db_session_factory() as session:
            yield session

    app.dependency_overrides[langflow_callback.get_db_session] = _override
    return TestClient(app, raise_server_exceptions=False)


def _teardown():
    app.dependency_overrides.clear()


async def _seed_correlation(session: AsyncSession, correlation_id: str = TEST_CORRELATION_ID) -> None:
    """Insert a LangflowCorrelation row."""
    row = LangflowCorrelation(
        correlation_id=correlation_id,
        conversation_id=TEST_CONV_ID,
        contact_id=TEST_CONTACT_ID,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    session.add(row)
    await session.commit()


# ---------------------------------------------------------------------------
# Auth tests
# ---------------------------------------------------------------------------


def test_callback_missing_auth_header_returns_401(monkeypatch, db_session_factory):
    """POST /callback without Authorization header returns 401."""
    client = _make_client(monkeypatch, db_session_factory)
    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {}},
    )
    assert resp.status_code == 401
    _teardown()


def test_callback_wrong_token_returns_401(monkeypatch, db_session_factory):
    """POST /callback with wrong Bearer token returns 401."""
    client = _make_client(monkeypatch, db_session_factory)
    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {}},
        headers={"Authorization": "Bearer wrong-secret"},
    )
    assert resp.status_code == 401
    _teardown()


def test_callback_secret_not_configured_returns_500(monkeypatch, db_session_factory):
    """POST /callback with valid Bearer token but no LANGFLOW_CALLBACK_SECRET returns 500."""
    from routers import langflow_callback

    monkeypatch.delenv("LANGFLOW_CALLBACK_SECRET", raising=False)

    async def _override():
        async with db_session_factory() as session:
            yield session

    app.dependency_overrides[langflow_callback.get_db_session] = _override
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {}},
        headers={"Authorization": "Bearer some-token"},
    )
    assert resp.status_code == 500
    _teardown()


# ---------------------------------------------------------------------------
# Correlation ID lookup tests
# ---------------------------------------------------------------------------


def test_callback_unknown_correlation_id_returns_404(monkeypatch, db_session_factory):
    """POST /callback with valid token but unknown correlation_id returns 404."""
    client = _make_client(monkeypatch, db_session_factory)
    # No correlation row seeded — correlation_id is unknown
    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": "unknown-corr-id", "result": {}},
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp.status_code == 404
    _teardown()


def test_callback_valid_token_and_known_correlation_returns_200(monkeypatch, db_session_factory):
    """POST /callback with valid token and known correlation_id returns 200."""

    async def run():
        async with db_session_factory() as session:
            await _seed_correlation(session)

    asyncio.run(run())
    client = _make_client(monkeypatch, db_session_factory)

    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {"output": "some-value"}},
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    _teardown()


def test_callback_deletes_correlation_key_after_success(monkeypatch, db_session_factory, db_engine):
    """After a valid callback, the LangflowCorrelation row is deleted (one-time use)."""

    async def run():
        async with db_session_factory() as session:
            await _seed_correlation(session)

    asyncio.run(run())

    client = _make_client(monkeypatch, db_session_factory)
    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {}},
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp.status_code == 200

    # Row must be gone
    async def check():
        async with db_session_factory() as session:
            result = await session.execute(
                select(LangflowCorrelation).where(
                    LangflowCorrelation.correlation_id == TEST_CORRELATION_ID
                )
            )
            return result.scalar_one_or_none()

    remaining = asyncio.run(check())
    assert remaining is None, "LangflowCorrelation row must be deleted after callback"
    _teardown()


def test_callback_replayed_correlation_returns_404(monkeypatch, db_session_factory):
    """Second POST with same correlation_id returns 404 (one-time use)."""

    async def run():
        async with db_session_factory() as session:
            await _seed_correlation(session)

    asyncio.run(run())

    client = _make_client(monkeypatch, db_session_factory)

    # First call succeeds
    resp1 = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {}},
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp1.status_code == 200

    # Second call (replay) should 404
    resp2 = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": {}},
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp2.status_code == 404
    _teardown()


def test_callback_stores_result_in_db(monkeypatch, db_session_factory):
    """Callback stores raw result in langflow_result table with correct fields."""

    async def run():
        async with db_session_factory() as session:
            await _seed_correlation(session)

    asyncio.run(run())

    result_payload = {"output": "processed-data", "score": 0.95}
    client = _make_client(monkeypatch, db_session_factory)
    resp = client.post(
        "/api/v1/langflow/callback",
        json={"correlation_id": TEST_CORRELATION_ID, "result": result_payload},
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp.status_code == 200

    # Verify result row in DB
    async def check():
        async with db_session_factory() as session:
            result = await session.execute(
                select(LangflowResult).where(
                    LangflowResult.correlation_id == TEST_CORRELATION_ID
                )
            )
            return result.scalar_one_or_none()

    row = asyncio.run(check())
    assert row is not None, "LangflowResult row must exist after callback"
    assert row.conversation_id == TEST_CONV_ID
    assert row.contact_id == TEST_CONTACT_ID
    assert row.result == result_payload
    _teardown()


# ---------------------------------------------------------------------------
# Extra fields tolerance
# ---------------------------------------------------------------------------


def test_callback_accepts_extra_fields_in_payload(monkeypatch, db_session_factory):
    """Callback payload with unknown extra fields is accepted (extra='allow')."""

    async def run():
        async with db_session_factory() as session:
            await _seed_correlation(session)

    asyncio.run(run())

    client = _make_client(monkeypatch, db_session_factory)
    resp = client.post(
        "/api/v1/langflow/callback",
        json={
            "correlation_id": TEST_CORRELATION_ID,
            "result": {"output": "value"},
            "unknown_langflow_field": "some-langflow-specific-output",
            "another_extra": 42,
        },
        headers={"Authorization": f"Bearer {TEST_SECRET}"},
    )
    assert resp.status_code == 200
    _teardown()
