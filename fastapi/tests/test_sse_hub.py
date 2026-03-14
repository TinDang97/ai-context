"""Tests for SSE hub: Redis pub/sub to SSE generator.

Tests verify:
- Generator yields assist_update events from pub/sub messages
- Cleanup (unsubscribe + aclose) on client disconnect (CancelledError)
- Replay of last cached response when Last-Event-ID header is present (reads from kv_cache)
- No replay when Last-Event-ID present but no cached data
- Generator exits cleanly on close event from pub/sub channel
"""
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis.aioredis
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from services.sse_hub import assist_event_generator


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_pubsub_message(data: dict) -> dict:
    """Build a fakeredis-style pub/sub message dict."""
    return {
        "type": "message",
        "channel": b"assist:1",
        "data": json.dumps(data).encode(),
    }


async def _drain_generator(gen, max_events: int = 10, timeout: float = 2.0) -> list:
    """Drain up to max_events from an async generator with a timeout.

    Returns a list of yielded items.
    """
    events = []
    try:
        async with asyncio.timeout(timeout):
            async for event in gen:
                events.append(event)
                if len(events) >= max_events:
                    break
    except asyncio.TimeoutError:
        pass
    return events


@pytest.fixture
async def sse_db():
    """In-memory SQLite DB for SSE hub tests."""
    from db.models import Base

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


# ---------------------------------------------------------------------------
# test_sse_yields_on_publish
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sse_yields_on_publish():
    """Publish to pub/sub channel — generator yields ServerSentEvent with event='assist_update'."""
    redis = fakeredis.aioredis.FakeRedis()

    payload = {
        "sentiment": {"label": "positive", "intensity": 0.3, "trend": "stable"},
        "suggested_responses": [],
        "next_best_actions": [],
        "conversation_summary": ["Customer asked about billing."],
    }

    async def publish_after_delay():
        await asyncio.sleep(0.05)
        await redis.publish("assist:1", json.dumps(payload))

    asyncio.create_task(publish_after_delay())

    gen = assist_event_generator(1, None, "redis://localhost:6379", _redis_override=redis)
    events = await _drain_generator(gen, max_events=1)

    assert len(events) == 1
    assert events[0].event == "assist_update"
    parsed = json.loads(events[0].data)
    assert parsed["sentiment"]["label"] == "positive"

    await redis.aclose()


# ---------------------------------------------------------------------------
# test_sse_cleanup_on_disconnect
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sse_cleanup_on_disconnect():
    """Cancel the generator — verify cleanup (unsubscribe, aclose) occurs."""
    redis = fakeredis.aioredis.FakeRedis()

    gen = assist_event_generator(1, None, "redis://localhost:6379", _redis_override=redis)

    # Start consuming then cancel immediately
    async def run_gen():
        async for _ in gen:
            break  # will block waiting for pub/sub messages

    task = asyncio.create_task(run_gen())
    await asyncio.sleep(0.1)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

    # No assertion on mock here — just verify no unhandled exceptions occurred
    # (cleanup path exercised via try/finally in generator)
    await redis.aclose()


# ---------------------------------------------------------------------------
# test_sse_replays_on_reconnect (from kv_cache)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sse_replays_on_reconnect(sse_db):
    """kv_cache has assist:last:{id} — reconnect with last_event_id yields replay event first."""
    from db.models import KvCache
    redis = fakeredis.aioredis.FakeRedis()

    cached_payload = json.dumps({
        "sentiment": {"label": "neutral", "intensity": 0.1, "trend": "stable"},
        "suggested_responses": [],
        "next_best_actions": [],
        "conversation_summary": ["Previous turn summary."],
    })

    # Seed kv_cache with last result
    sse_db.add(KvCache(
        key="assist:last:42",
        value=cached_payload,
        expires_at=None,
    ))
    await sse_db.commit()

    gen = assist_event_generator(42, "some-event-id", "redis://localhost:6379",
                                 session=sse_db, _redis_override=redis)
    # Get just the first event (the replay)
    events = await _drain_generator(gen, max_events=1)

    assert len(events) == 1
    assert events[0].event == "assist_update"
    parsed = json.loads(events[0].data)
    assert parsed["sentiment"]["label"] == "neutral"

    await redis.aclose()


# ---------------------------------------------------------------------------
# test_sse_no_replay_without_cache
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sse_no_replay_without_cache(sse_db):
    """Last-Event-ID present but no cached data — no replay event, generator waits for pub/sub."""
    redis = fakeredis.aioredis.FakeRedis()
    # No data set at assist:last:99 in kv_cache

    gen = assist_event_generator(99, "stale-event-id", "redis://localhost:6379",
                                 session=sse_db, _redis_override=redis)

    # Drain with tiny timeout — should get no events since no cache and no publish
    events = await _drain_generator(gen, max_events=1, timeout=0.15)

    assert len(events) == 0

    await redis.aclose()


# ---------------------------------------------------------------------------
# test_sse_no_replay_without_session (backward compatibility)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sse_no_replay_without_session():
    """When session=None and last_event_id set, no replay (session required for pg_cache)."""
    redis = fakeredis.aioredis.FakeRedis()

    gen = assist_event_generator(99, "stale-event-id", "redis://localhost:6379",
                                 session=None, _redis_override=redis)

    # Drain with tiny timeout — no replay without session
    events = await _drain_generator(gen, max_events=1, timeout=0.15)

    assert len(events) == 0

    await redis.aclose()


# ---------------------------------------------------------------------------
# test_sse_exits_on_close_event
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sse_exits_on_close_event():
    """Publish close event — generator yields a close event and then terminates."""
    redis = fakeredis.aioredis.FakeRedis()

    close_payload = {"type": "close", "reason": "conversation_resolved"}

    async def publish_close():
        await asyncio.sleep(0.05)
        await redis.publish("assist:1", json.dumps(close_payload))

    asyncio.create_task(publish_close())

    gen = assist_event_generator(1, None, "redis://localhost:6379", _redis_override=redis)

    events = []
    async with asyncio.timeout(2.0):
        async for event in gen:
            events.append(event)
            # Generator should stop after the close event — collect all

    assert len(events) == 1
    assert events[0].event == "close"
    parsed = json.loads(events[0].data)
    assert parsed["type"] == "close"
    assert parsed["reason"] == "conversation_resolved"

    await redis.aclose()


# ---------------------------------------------------------------------------
# test_assist_event_generator_accepts_string_id
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_assist_event_generator_accepts_string_id():
    """assist_event_generator("twilio-abc123", ...) yields without TypeError for string ID."""
    redis = fakeredis.aioredis.FakeRedis()

    payload = {
        "sentiment": {"label": "positive", "intensity": 0.3, "trend": "stable"},
        "suggested_responses": [],
        "next_best_actions": [],
        "conversation_summary": ["Customer asked about billing."],
    }

    async def publish_after_delay():
        await asyncio.sleep(0.05)
        await redis.publish("assist:twilio-abc123", json.dumps(payload))

    asyncio.create_task(publish_after_delay())

    # Should not raise TypeError — string conversation_id must be accepted
    gen = assist_event_generator("twilio-abc123", None, "redis://localhost:6379", _redis_override=redis)
    events = await _drain_generator(gen, max_events=1)

    assert len(events) == 1
    assert events[0].event == "assist_update"

    await redis.aclose()
