"""Tests for Redis atomic idempotency / deduplication service."""
import pytest
import fakeredis.aioredis

from services.deduplication import is_duplicate


@pytest.fixture
async def redis_client():
    """Fake async Redis client — no real Redis needed."""
    client = fakeredis.aioredis.FakeRedis()
    yield client
    await client.aclose()


class TestIsNewEvent:
    """First call with an event_id must return False (new event)."""

    @pytest.mark.asyncio
    async def test_new_event_returns_false(self, redis_client):
        result = await is_duplicate(redis_client, "evt_001")
        assert result is False

    @pytest.mark.asyncio
    async def test_different_event_returns_false(self, redis_client):
        await is_duplicate(redis_client, "evt_001")
        result = await is_duplicate(redis_client, "evt_002")
        assert result is False


class TestDuplicateDetection:
    """Second call with the same event_id must return True."""

    @pytest.mark.asyncio
    async def test_duplicate_event_returns_true(self, redis_client):
        await is_duplicate(redis_client, "evt_dup")
        result = await is_duplicate(redis_client, "evt_dup")
        assert result is True

    @pytest.mark.asyncio
    async def test_multiple_duplicates_all_return_true(self, redis_client):
        event_id = "evt_multi"
        await is_duplicate(redis_client, event_id)
        assert await is_duplicate(redis_client, event_id) is True
        assert await is_duplicate(redis_client, event_id) is True


class TestKeyFormat:
    """Redis key must use the correct prefix pattern."""

    @pytest.mark.asyncio
    async def test_key_uses_correct_prefix(self, redis_client):
        """After calling is_duplicate, the key must be webhook:dedup:{event_id}."""
        event_id = "evt_key_check"
        await is_duplicate(redis_client, event_id)

        expected_key = f"webhook:dedup:{event_id}"
        value = await redis_client.get(expected_key)
        assert value is not None, f"Key '{expected_key}' not found in Redis"

    @pytest.mark.asyncio
    async def test_key_has_ttl_set(self, redis_client):
        """Redis key must have a TTL (24h = 86400s)."""
        event_id = "evt_ttl_check"
        await is_duplicate(redis_client, event_id)

        key = f"webhook:dedup:{event_id}"
        ttl = await redis_client.ttl(key)
        # TTL should be positive and close to 86400
        assert ttl > 0, "Key must have an expiration set"
        assert ttl <= 86400, "TTL must not exceed 24 hours"
