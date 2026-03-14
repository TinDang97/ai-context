"""Tests for Procrastinate TTL cleanup task (tasks/ttl_cleanup.py).

Tests verify:
- Expired rows deleted from kv_cache, webhook_dedup, langflow_correlation, langflow_result
- assist_notification rows older than 1 hour are deleted
- Non-expired rows (future expiry, NULL expiry) are preserved
- Returns count of total deleted rows
"""
from datetime import datetime, timezone, timedelta
from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select

from db.models import (
    Base,
    KvCache,
    WebhookDedup,
    LangflowCorrelation,
    LangflowResult,
    AssistNotification,
)


# ---------------------------------------------------------------------------
# In-memory DB fixture
# ---------------------------------------------------------------------------


@pytest.fixture
async def db_session():
    """Async SQLite in-memory session with all tables created."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as s:
        yield s

    await engine.dispose()


@pytest.fixture
async def db_session_factory():
    """Async session factory for patching async_session in ttl_cleanup task."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    yield session_factory
    await engine.dispose()


# ---------------------------------------------------------------------------
# Helper: current UTC time and offsets
# ---------------------------------------------------------------------------

def _now() -> datetime:
    return datetime.now(timezone.utc)


def _past(seconds: int) -> datetime:
    return _now() - timedelta(seconds=seconds)


def _future(seconds: int) -> datetime:
    return _now() + timedelta(seconds=seconds)


# ---------------------------------------------------------------------------
# Test 1: deletes expired kv_cache rows
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cleanup_deletes_expired_kv_cache_rows(db_session_factory):
    """cleanup_expired_rows deletes kv_cache rows where expires_at < now()."""
    async with db_session_factory() as session:
        session.add(KvCache(key="expired-key", value="v", expires_at=_past(60)))
        await session.commit()

    from tasks.ttl_cleanup import cleanup_expired_rows

    with patch("tasks.ttl_cleanup.async_session", db_session_factory):
        deleted = await cleanup_expired_rows(timestamp=0)

    assert deleted >= 1

    async with db_session_factory() as session:
        result = await session.execute(select(KvCache))
        rows = result.scalars().all()
    assert len(rows) == 0


# ---------------------------------------------------------------------------
# Test 2: deletes expired webhook_dedup rows
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cleanup_deletes_expired_webhook_dedup_rows(db_session_factory):
    """cleanup_expired_rows deletes webhook_dedup rows where expires_at < now()."""
    async with db_session_factory() as session:
        session.add(WebhookDedup(event_id="evt-expired", expires_at=_past(60)))
        await session.commit()

    from tasks.ttl_cleanup import cleanup_expired_rows

    with patch("tasks.ttl_cleanup.async_session", db_session_factory):
        deleted = await cleanup_expired_rows(timestamp=0)

    assert deleted >= 1

    async with db_session_factory() as session:
        result = await session.execute(select(WebhookDedup))
        rows = result.scalars().all()
    assert len(rows) == 0


# ---------------------------------------------------------------------------
# Test 3: deletes expired langflow_correlation rows
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cleanup_deletes_expired_langflow_correlation_rows(db_session_factory):
    """cleanup_expired_rows deletes langflow_correlation rows where expires_at < now()."""
    async with db_session_factory() as session:
        session.add(
            LangflowCorrelation(
                correlation_id="corr-old",
                conversation_id="conv-1",
                contact_id="contact-1",
                expires_at=_past(60),
            )
        )
        await session.commit()

    from tasks.ttl_cleanup import cleanup_expired_rows

    with patch("tasks.ttl_cleanup.async_session", db_session_factory):
        deleted = await cleanup_expired_rows(timestamp=0)

    assert deleted >= 1

    async with db_session_factory() as session:
        result = await session.execute(select(LangflowCorrelation))
        rows = result.scalars().all()
    assert len(rows) == 0


# ---------------------------------------------------------------------------
# Test 4: deletes expired langflow_result rows
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cleanup_deletes_expired_langflow_result_rows(db_session_factory):
    """cleanup_expired_rows deletes langflow_result rows where expires_at < now()."""
    async with db_session_factory() as session:
        session.add(
            LangflowResult(
                correlation_id="res-old",
                expires_at=_past(60),
            )
        )
        await session.commit()

    from tasks.ttl_cleanup import cleanup_expired_rows

    with patch("tasks.ttl_cleanup.async_session", db_session_factory):
        deleted = await cleanup_expired_rows(timestamp=0)

    assert deleted >= 1

    async with db_session_factory() as session:
        result = await session.execute(select(LangflowResult))
        rows = result.scalars().all()
    assert len(rows) == 0


# ---------------------------------------------------------------------------
# Test 5: deletes assist_notification rows older than 1 hour
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cleanup_deletes_old_assist_notifications(db_session_factory):
    """cleanup_expired_rows deletes assist_notification rows where created_at < now() - 1 hour."""
    async with db_session_factory() as session:
        old = AssistNotification(
            conversation_id="conv-old",
            payload="{}",
        )
        session.add(old)
        await session.flush()
        # Override created_at to simulate old row
        from sqlalchemy import update
        await session.execute(
            update(AssistNotification)
            .where(AssistNotification.id == old.id)
            .values(created_at=_past(3700))
        )
        await session.commit()

    from tasks.ttl_cleanup import cleanup_expired_rows

    with patch("tasks.ttl_cleanup.async_session", db_session_factory):
        deleted = await cleanup_expired_rows(timestamp=0)

    assert deleted >= 1

    async with db_session_factory() as session:
        result = await session.execute(select(AssistNotification))
        rows = result.scalars().all()
    assert len(rows) == 0


# ---------------------------------------------------------------------------
# Test 6: non-expired and NULL-expiry rows are NOT deleted
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cleanup_preserves_non_expired_rows(db_session_factory):
    """Non-expired rows (future expiry, NULL expiry) are preserved."""
    async with db_session_factory() as session:
        # Future expiry — should NOT be deleted
        session.add(KvCache(key="future-key", value="v", expires_at=_future(3600)))
        # NULL expiry — should NOT be deleted
        session.add(KvCache(key="no-expiry-key", value="v", expires_at=None))
        # Non-expired webhook_dedup
        session.add(WebhookDedup(event_id="evt-future", expires_at=_future(3600)))
        # Recent notification (30 min ago) — should NOT be deleted
        session.add(
            AssistNotification(
                conversation_id="conv-recent",
                payload="{}",
            )
        )
        await session.commit()

    from tasks.ttl_cleanup import cleanup_expired_rows

    with patch("tasks.ttl_cleanup.async_session", db_session_factory):
        deleted = await cleanup_expired_rows(timestamp=0)

    assert deleted == 0

    async with db_session_factory() as session:
        kv = (await session.execute(select(KvCache))).scalars().all()
        wd = (await session.execute(select(WebhookDedup))).scalars().all()
        an = (await session.execute(select(AssistNotification))).scalars().all()

    assert len(kv) == 2, f"Expected 2 kv_cache rows, got {len(kv)}"
    assert len(wd) == 1, f"Expected 1 webhook_dedup row, got {len(wd)}"
    assert len(an) == 1, f"Expected 1 assist_notification row, got {len(an)}"


# ---------------------------------------------------------------------------
# Test 7: returns count of total deleted rows
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cleanup_returns_total_deleted_count(db_session_factory):
    """cleanup_expired_rows returns the total count of deleted rows across all tables."""
    async with db_session_factory() as session:
        # 2 expired kv_cache
        session.add(KvCache(key="exp-1", value="v", expires_at=_past(60)))
        session.add(KvCache(key="exp-2", value="v", expires_at=_past(120)))
        # 1 expired webhook_dedup
        session.add(WebhookDedup(event_id="evt-1", expires_at=_past(60)))
        await session.commit()

    from tasks.ttl_cleanup import cleanup_expired_rows

    with patch("tasks.ttl_cleanup.async_session", db_session_factory):
        deleted = await cleanup_expired_rows(timestamp=0)

    assert deleted == 3, f"Expected 3 total deleted rows, got {deleted}"
