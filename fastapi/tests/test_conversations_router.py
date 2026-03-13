"""Tests for conversations router: GET /api/v1/conversations endpoint."""
import json

import fakeredis.aioredis
import pytest
from httpx import AsyncClient, ASGITransport

from main import app


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _seed_redis(fake_redis, conversations: list[dict]) -> None:
    """Pre-populate Redis with conversation data (async helper).

    Each conversation dict may have:
        - id: str — conversation_id
        - name: str — contact name in meta hash
        - channel: str — channel in meta hash
        - messages: list[dict] — buffer messages with content, timestamp
        - sentiment: str | None — sentiment label for assist:card
    """
    for conv in conversations:
        conv_id = conv["id"]
        meta_key = f"conv:meta:{conv_id}"
        buffer_key = f"conv:buffer:{conv_id}"
        card_key = f"assist:card:{conv_id}"

        # Store meta hash
        await fake_redis.hset(meta_key, mapping={
            "contact_id": conv.get("contact_id", "contact-1"),
            "channel": conv.get("channel", "Channel::Email"),
            "name": conv.get("name", "Unknown"),
            "email": conv.get("email", ""),
        })

        # Store buffer messages
        for msg in conv.get("messages", []):
            await fake_redis.rpush(buffer_key, json.dumps(msg))

        # Store assist:card if sentiment provided
        if conv.get("sentiment"):
            card = {"sentiment": {"label": conv["sentiment"]}}
            await fake_redis.set(card_key, json.dumps(card))


# ---------------------------------------------------------------------------
# Tests: empty Redis
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_empty_redis_returns_200_with_empty_list():
    """GET /api/v1/conversations with no conv:meta keys returns 200 with empty list."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    try:
        from routers import conversations
        app.dependency_overrides[conversations.get_redis] = lambda: fake_redis
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations")
    finally:
        app.dependency_overrides.clear()
        await fake_redis.aclose()

    assert response.status_code == 200
    assert response.json() == []


# ---------------------------------------------------------------------------
# Tests: two conversations with buffer data
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_two_conversations_returns_list_with_correct_fields():
    """Two conv:meta keys with buffer data returns 200 with 2 items with correct fields."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    await _seed_redis(fake_redis, [
        {
            "id": "conv-100",
            "name": "Alice Smith",
            "channel": "Channel::Email",
            "contact_id": "contact-1",
            "messages": [
                {"content": "Hello I need help", "timestamp": "2024-01-01T10:00:00Z"},
            ],
        },
        {
            "id": "conv-200",
            "name": "Bob Jones",
            "channel": "Channel::Api",
            "contact_id": "contact-2",
            "messages": [
                {"content": "My order is late", "timestamp": "2024-01-01T11:00:00Z"},
            ],
        },
    ])

    try:
        from routers import conversations
        app.dependency_overrides[conversations.get_redis] = lambda: fake_redis
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations")
    finally:
        app.dependency_overrides.clear()
        await fake_redis.aclose()

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2

    # Check required fields are present in both items
    for item in data:
        assert "conversation_id" in item
        assert "contact_name" in item
        assert "channel" in item
        assert "sentiment_label" in item
        assert "last_message_preview" in item
        assert "last_activity" in item

    # Find specific conversations
    by_id = {item["conversation_id"]: item for item in data}

    assert by_id["conv-100"]["contact_name"] == "Alice Smith"
    assert by_id["conv-100"]["channel"] == "Channel::Email"
    assert by_id["conv-100"]["last_message_preview"] == "Hello I need help"
    assert by_id["conv-100"]["last_activity"] == "2024-01-01T10:00:00Z"

    assert by_id["conv-200"]["contact_name"] == "Bob Jones"
    assert by_id["conv-200"]["channel"] == "Channel::Api"
    assert by_id["conv-200"]["last_message_preview"] == "My order is late"
    assert by_id["conv-200"]["last_activity"] == "2024-01-01T11:00:00Z"


# ---------------------------------------------------------------------------
# Tests: meta key without buffer data
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_meta_without_buffer_returns_empty_preview():
    """conv:meta key without buffer data returns item with empty last_message_preview."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    await _seed_redis(fake_redis, [
        {
            "id": "conv-300",
            "name": "Carol White",
            "channel": "Channel::Email",
            "messages": [],  # no messages
        },
    ])

    try:
        from routers import conversations
        app.dependency_overrides[conversations.get_redis] = lambda: fake_redis
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations")
    finally:
        app.dependency_overrides.clear()
        await fake_redis.aclose()

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["last_message_preview"] == ""
    assert data[0]["last_activity"] == ""


# ---------------------------------------------------------------------------
# Tests: sentiment_label from assist:card
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sentiment_label_from_assist_card():
    """Response items include sentiment_label from assist:card when cached."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    await _seed_redis(fake_redis, [
        {
            "id": "conv-400",
            "name": "Dave Brown",
            "channel": "Channel::Email",
            "messages": [
                {"content": "I'm furious!", "timestamp": "2024-01-02T09:00:00Z"},
            ],
            "sentiment": "negative",
        },
    ])

    try:
        from routers import conversations
        app.dependency_overrides[conversations.get_redis] = lambda: fake_redis
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations")
    finally:
        app.dependency_overrides.clear()
        await fake_redis.aclose()

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["sentiment_label"] == "negative"


@pytest.mark.asyncio
async def test_sentiment_label_null_when_no_assist_card():
    """sentiment_label is null when no assist:card is cached."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    await _seed_redis(fake_redis, [
        {
            "id": "conv-500",
            "name": "Eve Davis",
            "channel": "Channel::Email",
            "messages": [
                {"content": "Quick question", "timestamp": "2024-01-02T10:00:00Z"},
            ],
            # no sentiment — no assist:card stored
        },
    ])

    try:
        from routers import conversations
        app.dependency_overrides[conversations.get_redis] = lambda: fake_redis
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations")
    finally:
        app.dependency_overrides.clear()
        await fake_redis.aclose()

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["sentiment_label"] is None


# ---------------------------------------------------------------------------
# Tests: sort by last_activity descending
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_results_sorted_by_last_activity_descending():
    """Results are sorted by last_activity descending (most recent first)."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    await _seed_redis(fake_redis, [
        {
            "id": "conv-older",
            "name": "Older Conv",
            "channel": "Channel::Email",
            "messages": [
                {"content": "Early message", "timestamp": "2024-01-01T08:00:00Z"},
            ],
        },
        {
            "id": "conv-newest",
            "name": "Newest Conv",
            "channel": "Channel::Email",
            "messages": [
                {"content": "Latest message", "timestamp": "2024-01-03T12:00:00Z"},
            ],
        },
        {
            "id": "conv-middle",
            "name": "Middle Conv",
            "channel": "Channel::Email",
            "messages": [
                {"content": "Middle message", "timestamp": "2024-01-02T10:00:00Z"},
            ],
        },
    ])

    try:
        from routers import conversations
        app.dependency_overrides[conversations.get_redis] = lambda: fake_redis
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations")
    finally:
        app.dependency_overrides.clear()
        await fake_redis.aclose()

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 3

    # Most recent first
    assert data[0]["conversation_id"] == "conv-newest"
    assert data[1]["conversation_id"] == "conv-middle"
    assert data[2]["conversation_id"] == "conv-older"


# ---------------------------------------------------------------------------
# Tests: long message preview truncation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_long_message_preview_truncated_to_100_chars():
    """last_message_preview is truncated to 100 characters."""
    long_content = "A" * 200  # 200 chars — should be truncated to 100
    fake_redis = fakeredis.aioredis.FakeRedis()
    await _seed_redis(fake_redis, [
        {
            "id": "conv-trunc",
            "name": "Truncation Test",
            "channel": "Channel::Email",
            "messages": [
                {"content": long_content, "timestamp": "2024-01-01T10:00:00Z"},
            ],
        },
    ])

    try:
        from routers import conversations
        app.dependency_overrides[conversations.get_redis] = lambda: fake_redis
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/conversations")
    finally:
        app.dependency_overrides.clear()
        await fake_redis.aclose()

    assert response.status_code == 200
    data = response.json()
    assert len(data[0]["last_message_preview"]) == 100
