"""Tests for PostgreSQL-backed webhook event deduplication service."""
import pytest
from datetime import datetime, timezone, timedelta

from db.models import WebhookDedup
from services.deduplication import is_duplicate


class TestIsNewEvent:
    """First call with an event_id must return False (new event)."""

    @pytest.mark.asyncio
    async def test_new_event_returns_false(self, db_session):
        result = await is_duplicate(db_session, "evt_001")
        assert result is False

    @pytest.mark.asyncio
    async def test_different_event_returns_false(self, db_session):
        await is_duplicate(db_session, "evt_001")
        result = await is_duplicate(db_session, "evt_002")
        assert result is False


class TestDuplicateDetection:
    """Second call with the same event_id must return True."""

    @pytest.mark.asyncio
    async def test_duplicate_event_returns_true(self, db_session):
        await is_duplicate(db_session, "evt_dup")
        result = await is_duplicate(db_session, "evt_dup")
        assert result is True

    @pytest.mark.asyncio
    async def test_multiple_duplicates_all_return_true(self, db_session):
        event_id = "evt_multi"
        await is_duplicate(db_session, event_id)
        assert await is_duplicate(db_session, event_id) is True
        assert await is_duplicate(db_session, event_id) is True


class TestDatabaseRow:
    """The WebhookDedup row must be written correctly."""

    @pytest.mark.asyncio
    async def test_row_inserted_with_correct_expires_at(self, db_session):
        """After first call, a row exists with expires_at approximately 24h from now."""
        event_id = "evt_row_check"
        before = datetime.now(timezone.utc)
        await is_duplicate(db_session, event_id)

        from sqlalchemy import select
        result = await db_session.execute(
            select(WebhookDedup).where(WebhookDedup.event_id == event_id)
        )
        row = result.scalar_one_or_none()
        assert row is not None, "WebhookDedup row must exist after is_duplicate call"

        # expires_at should be ~24h from now
        expected_expiry = before + timedelta(hours=24)
        # SQLite returns naive datetimes; strip tzinfo from expected_expiry for comparison
        row_expiry = row.expires_at.replace(tzinfo=None) if row.expires_at.tzinfo is None else row.expires_at
        expected_naive = expected_expiry.replace(tzinfo=None)
        # Allow 5 second tolerance
        assert abs((row_expiry - expected_naive).total_seconds()) < 5

    @pytest.mark.asyncio
    async def test_custom_ttl_hours(self, db_session):
        """ttl_hours parameter controls the expires_at value."""
        event_id = "evt_ttl_custom"
        before = datetime.now(timezone.utc)
        await is_duplicate(db_session, event_id, ttl_hours=48)

        from sqlalchemy import select
        result = await db_session.execute(
            select(WebhookDedup).where(WebhookDedup.event_id == event_id)
        )
        row = result.scalar_one_or_none()
        assert row is not None
        expected_expiry = before + timedelta(hours=48)
        # SQLite returns naive datetimes; strip tzinfo from expected_expiry for comparison
        row_expiry = row.expires_at.replace(tzinfo=None) if row.expires_at.tzinfo is None else row.expires_at
        expected_naive = expected_expiry.replace(tzinfo=None)
        assert abs((row_expiry - expected_naive).total_seconds()) < 5

    @pytest.mark.asyncio
    async def test_pre_seeded_row_detected_as_duplicate(self, db_session):
        """Pre-seeding a WebhookDedup row causes is_duplicate to return True."""
        event_id = "evt_pre_seeded"
        db_session.add(WebhookDedup(
            event_id=event_id,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        ))
        await db_session.commit()

        result = await is_duplicate(db_session, event_id)
        assert result is True
