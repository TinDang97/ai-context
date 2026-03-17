"""Tests for SSE hub: PostgresListener pub/sub to SSE generator.

Tests verify:
- Generator yields assist_update events from PostgresListener queue
- Cleanup (unsubscribe) on client disconnect (CancelledError)
- Replay of last cached response on initial connection (reads from kv_cache)
- Replay also works on reconnect with Last-Event-ID
- No replay when no cached data exists
- Generator exits cleanly on close event from queue
- String conversation_id is accepted (channel is assist_{string_id})
"""
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from services.sse_hub import assist_event_generator


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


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


def _make_mock_listener(queue: asyncio.Queue) -> MagicMock:
    """Build a mock PostgresListener with subscribe/unsubscribe as AsyncMocks."""
    listener = MagicMock()
    listener.subscribe = AsyncMock(return_value=queue)
    listener.unsubscribe = AsyncMock()
    return listener


# ---------------------------------------------------------------------------
# test_sse_yields_on_notify
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sse_yields_on_notify(sse_db):
    """Queue receives row_id string; generator fetches AssistNotification row; yields SSE."""
    from db.models import AssistNotification

    payload = json.dumps({
        "sentiment": {"label": "positive", "intensity": 0.3, "trend": "stable"},
        "suggested_responses": [],
        "next_best_actions": [],
        "conversation_summary": ["Customer asked about billing."],
    })

    # INSERT a real AssistNotification row
    notif = AssistNotification(conversation_id="1", payload=payload)
    sse_db.add(notif)
    await sse_db.commit()
    await sse_db.refresh(notif)

    queue: asyncio.Queue = asyncio.Queue()
    mock_listener = _make_mock_listener(queue)

    # Pre-populate queue with the row_id
    await queue.put(str(notif.id))

    gen = assist_event_generator("1", mock_listener, sse_db)
    events = await _drain_generator(gen, max_events=1, timeout=2.0)

    assert len(events) == 1
    assert events[0].event == "assist_update"
    parsed = json.loads(events[0].data)
    assert parsed["sentiment"]["label"] == "positive"


# ---------------------------------------------------------------------------
# test_sse_cleanup_on_disconnect
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sse_cleanup_on_disconnect(sse_db):
    """Cancel the generator — verify cleanup (unsubscribe) occurs."""
    queue: asyncio.Queue = asyncio.Queue()
    mock_listener = _make_mock_listener(queue)

    gen = assist_event_generator("1", mock_listener, sse_db)

    async def run_gen():
        async for _ in gen:
            break  # will block waiting for queue messages

    task = asyncio.create_task(run_gen())
    await asyncio.sleep(0.1)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

    # Verify unsubscribe was called in the finally block
    mock_listener.unsubscribe.assert_awaited_once()


# ---------------------------------------------------------------------------
# test_sse_replays_on_initial_connect (from kv_cache)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sse_replays_on_initial_connect(sse_db):
    """kv_cache has assist:last:{id} — initial connection (no Last-Event-ID) yields replay event."""
    from db.models import KvCache

    cached_payload = json.dumps({
        "sentiment": {"label": "positive", "intensity": 0.8, "trend": "stable"},
        "suggested_responses": [],
        "next_best_actions": [],
        "conversation_summary": ["Happy customer."],
    })

    sse_db.add(KvCache(
        key="assist:last:37",
        value=cached_payload,
        expires_at=None,
    ))
    await sse_db.commit()

    queue: asyncio.Queue = asyncio.Queue()
    mock_listener = _make_mock_listener(queue)

    # No last_event_id — initial connection
    gen = assist_event_generator("37", mock_listener, sse_db)
    events = await _drain_generator(gen, max_events=1)

    assert len(events) == 1
    assert events[0].event == "assist_update"
    parsed = json.loads(events[0].data)
    assert parsed["sentiment"]["label"] == "positive"


# ---------------------------------------------------------------------------
# test_sse_replays_on_reconnect (from kv_cache)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sse_replays_on_reconnect(sse_db):
    """kv_cache has assist:last:{id} — reconnect with last_event_id yields replay event first."""
    from db.models import KvCache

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

    queue: asyncio.Queue = asyncio.Queue()
    mock_listener = _make_mock_listener(queue)

    gen = assist_event_generator("42", mock_listener, sse_db, last_event_id="some-event-id")
    # Get just the first event (the replay)
    events = await _drain_generator(gen, max_events=1)

    assert len(events) == 1
    assert events[0].event == "assist_update"
    parsed = json.loads(events[0].data)
    assert parsed["sentiment"]["label"] == "neutral"


# ---------------------------------------------------------------------------
# test_sse_no_replay_without_cache
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sse_no_replay_without_cache(sse_db):
    """No cached data — no replay event, generator waits for queue."""
    # No data set at assist:last:99 in kv_cache

    queue: asyncio.Queue = asyncio.Queue()
    mock_listener = _make_mock_listener(queue)

    gen = assist_event_generator("99", mock_listener, sse_db)

    # Drain with tiny timeout — should get no events since no cache and no queue entries
    events = await _drain_generator(gen, max_events=1, timeout=0.15)

    assert len(events) == 0


# ---------------------------------------------------------------------------
# test_sse_exits_on_close_event
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sse_exits_on_close_event(sse_db):
    """Queue receives row_id for close payload — generator yields close event and returns."""
    from db.models import AssistNotification

    close_payload = json.dumps({"type": "close", "reason": "conversation_resolved"})
    notif = AssistNotification(conversation_id="1", payload=close_payload)
    sse_db.add(notif)
    await sse_db.commit()
    await sse_db.refresh(notif)

    queue: asyncio.Queue = asyncio.Queue()
    mock_listener = _make_mock_listener(queue)
    await queue.put(str(notif.id))

    gen = assist_event_generator("1", mock_listener, sse_db)

    events = []
    async with asyncio.timeout(2.0):
        async for event in gen:
            events.append(event)

    assert len(events) == 1
    assert events[0].event == "close"
    parsed = json.loads(events[0].data)
    assert parsed["type"] == "close"
    assert parsed["reason"] == "conversation_resolved"


# ---------------------------------------------------------------------------
# test_sse_accepts_string_id
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sse_accepts_string_id(sse_db):
    """String conversation_id works; channel is assist_{string_id}."""
    from db.models import AssistNotification

    payload = json.dumps({
        "sentiment": {"label": "positive", "intensity": 0.3, "trend": "stable"},
        "suggested_responses": [],
        "next_best_actions": [],
        "conversation_summary": ["Customer asked about billing."],
    })

    notif = AssistNotification(conversation_id="twilio-abc123", payload=payload)
    sse_db.add(notif)
    await sse_db.commit()
    await sse_db.refresh(notif)

    queue: asyncio.Queue = asyncio.Queue()
    mock_listener = _make_mock_listener(queue)
    await queue.put(str(notif.id))

    gen = assist_event_generator("twilio-abc123", mock_listener, sse_db)
    events = await _drain_generator(gen, max_events=1)

    assert len(events) == 1
    assert events[0].event == "assist_update"

    # Verify channel uses underscore
    mock_listener.subscribe.assert_awaited_once_with("assist_twilio-abc123")


# ---------------------------------------------------------------------------
# test_sse_yields_error_event
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sse_yields_error_event(sse_db):
    """Queue receives row_id for error payload — generator yields assist_error (not assist_update) and terminates."""
    from db.models import AssistNotification

    error_payload = json.dumps({"type": "error", "message": "Assist temporarily unavailable"})
    notif = AssistNotification(conversation_id="1", payload=error_payload)
    sse_db.add(notif)
    await sse_db.commit()
    await sse_db.refresh(notif)

    queue: asyncio.Queue = asyncio.Queue()
    mock_listener = _make_mock_listener(queue)
    await queue.put(str(notif.id))

    gen = assist_event_generator("1", mock_listener, sse_db)

    # Collect all events — generator should terminate after the error event
    events = []
    async with asyncio.timeout(2.0):
        async for event in gen:
            events.append(event)

    assert len(events) == 1
    # Must be assist_error — NOT assist_update
    assert events[0].event == "assist_error"
    parsed = json.loads(events[0].data)
    assert parsed["type"] == "error"
    assert parsed["message"] == "Assist temporarily unavailable"
