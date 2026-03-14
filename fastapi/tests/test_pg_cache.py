"""Unit tests for pg_cache service — cache_get, cache_set, cache_delete.

All tests use the db_session fixture (aiosqlite in-memory) from conftest.py.
No live PostgreSQL connection is needed.
"""
import pytest
from datetime import datetime, timedelta, timezone


class TestCacheSet:
    """cache_set stores a key-value pair in kv_cache."""

    @pytest.mark.asyncio
    async def test_cache_set_and_get_basic(self, db_session):
        """cache_set stores a value; cache_get retrieves it."""
        from services.pg_cache import cache_get, cache_set

        await cache_set(db_session, "mykey", "myvalue")
        result = await cache_get(db_session, "mykey")
        assert result == "myvalue"

    @pytest.mark.asyncio
    async def test_cache_set_overwrites_existing_key(self, db_session):
        """cache_set performs upsert — subsequent call overwrites previous value."""
        from services.pg_cache import cache_get, cache_set

        await cache_set(db_session, "dupkey", "first")
        await cache_set(db_session, "dupkey", "second")
        result = await cache_get(db_session, "dupkey")
        assert result == "second"

    @pytest.mark.asyncio
    async def test_cache_set_with_ttl_sets_expires_at(self, db_session):
        """cache_set with ttl_seconds stores a non-null expires_at."""
        from services.pg_cache import cache_set
        from db.models import KvCache
        from sqlalchemy import select

        await cache_set(db_session, "ttlkey", "ttlval", ttl_seconds=300)
        row = await db_session.execute(
            select(KvCache).where(KvCache.key == "ttlkey")
        )
        record = row.scalar_one()
        assert record.expires_at is not None

    @pytest.mark.asyncio
    async def test_cache_set_without_ttl_leaves_expires_at_null(self, db_session):
        """cache_set without ttl_seconds stores expires_at as None (never expires)."""
        from services.pg_cache import cache_set
        from db.models import KvCache
        from sqlalchemy import select

        await cache_set(db_session, "notimkey", "notimval")
        row = await db_session.execute(
            select(KvCache).where(KvCache.key == "notimkey")
        )
        record = row.scalar_one()
        assert record.expires_at is None


class TestCacheGet:
    """cache_get retrieves values respecting TTL."""

    @pytest.mark.asyncio
    async def test_cache_get_returns_none_for_missing_key(self, db_session):
        """cache_get returns None when the key does not exist."""
        from services.pg_cache import cache_get

        result = await cache_get(db_session, "nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_cache_get_returns_none_after_expiry(self, db_session):
        """cache_get returns None when expires_at is in the past."""
        from services.pg_cache import cache_get
        from db.models import KvCache
        from sqlalchemy import insert

        past = datetime.now(timezone.utc) - timedelta(seconds=1)
        await db_session.execute(
            insert(KvCache).values(key="expiredkey", value="expiredval", expires_at=past)
        )
        await db_session.commit()

        result = await cache_get(db_session, "expiredkey")
        assert result is None

    @pytest.mark.asyncio
    async def test_cache_get_returns_value_before_expiry(self, db_session):
        """cache_get returns value when expires_at is in the future."""
        from services.pg_cache import cache_set, cache_get

        await cache_set(db_session, "futurekey", "futureval", ttl_seconds=3600)
        result = await cache_get(db_session, "futurekey")
        assert result == "futureval"

    @pytest.mark.asyncio
    async def test_cache_get_returns_value_when_no_expiry(self, db_session):
        """cache_get returns value when expires_at is NULL (never expires)."""
        from services.pg_cache import cache_set, cache_get

        await cache_set(db_session, "permkey", "permval")
        result = await cache_get(db_session, "permkey")
        assert result == "permval"


class TestCacheDelete:
    """cache_delete removes a key from kv_cache."""

    @pytest.mark.asyncio
    async def test_cache_delete_removes_key(self, db_session):
        """cache_delete removes the key; subsequent cache_get returns None."""
        from services.pg_cache import cache_set, cache_get, cache_delete

        await cache_set(db_session, "delkey", "delval")
        await cache_delete(db_session, "delkey")
        result = await cache_get(db_session, "delkey")
        assert result is None

    @pytest.mark.asyncio
    async def test_cache_delete_nonexistent_key_is_noop(self, db_session):
        """cache_delete on a missing key raises no exception."""
        from services.pg_cache import cache_delete

        # Should not raise
        await cache_delete(db_session, "missingkey")

    @pytest.mark.asyncio
    async def test_cache_delete_does_not_affect_other_keys(self, db_session):
        """cache_delete only removes the targeted key, not others."""
        from services.pg_cache import cache_set, cache_get, cache_delete

        await cache_set(db_session, "keepkey", "keepval")
        await cache_set(db_session, "removekey", "removeval")
        await cache_delete(db_session, "removekey")
        assert await cache_get(db_session, "keepkey") == "keepval"
        assert await cache_get(db_session, "removekey") is None
