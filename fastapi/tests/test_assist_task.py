"""Tests for Celery assist task: generate_assist.

Tests verify:
- Task calls run_assist_pipeline with correct args (no redis_client)
- Task publishes result to Redis pub/sub channel assist:{id}
- Task caches last response in kv_cache via pg_cache (not Redis SET)
- Task publishes error event after max retries exhausted
"""
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis
import fakeredis.aioredis
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from services.assist_schemas import (
    AssistResponse,
    NextBestAction,
    SentimentResult,
    SuggestedResponse,
)


def _make_assist_response() -> AssistResponse:
    return AssistResponse(
        sentiment=SentimentResult(label="positive", intensity=0.3, trend="stable"),
        suggested_responses=[
            SuggestedResponse(text="Response 1", tone="empathetic", confidence=0.9),
            SuggestedResponse(text="Response 2", tone="professional", confidence=0.8),
            SuggestedResponse(text="Response 3", tone="casual", confidence=0.7),
        ],
        next_best_actions=[
            NextBestAction(action="Offer refund", reason="Customer seems upset", priority="high"),
        ],
        conversation_summary=["Customer reported billing issue.", "Agent acknowledged.", "Resolution pending."],
    )


@pytest.fixture
async def task_db():
    """In-memory SQLite DB for task tests."""
    from db.models import Base

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    yield session_factory, engine
    await engine.dispose()


# ---------------------------------------------------------------------------
# test_generate_assist_calls_pipeline
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_calls_pipeline(task_db):
    """Task calls run_assist_pipeline with correct conversation_id and contact_id (no redis_client)."""
    session_factory, _ = task_db
    redis = fakeredis.aioredis.FakeRedis()
    response = _make_assist_response()

    with patch("tasks.assist.aioredis") as mock_aioredis:
        mock_aioredis.from_url = MagicMock(return_value=redis)

        with patch("tasks.assist.run_assist_pipeline", new=AsyncMock(return_value=response)) as mock_pipeline:
            with patch("tasks.assist.async_session", return_value=session_factory()):
                from tasks.assist import _run_assist

                mock_task = MagicMock()
                mock_task.request.retries = 0
                mock_task.max_retries = 1

                await _run_assist(mock_task, conversation_id=5, contact_id=10)

                mock_pipeline.assert_called_once()
                call_args = mock_pipeline.call_args
                # New signature: run_assist_pipeline(session, conversation_id, contact_id)
                # redis_client is NOT in the signature
                positional = call_args.args
                kw = call_args.kwargs
                # session is first arg, conversation_id second, contact_id third
                conv_id = positional[1] if len(positional) > 1 else kw.get("conversation_id")
                cont_id = positional[2] if len(positional) > 2 else kw.get("contact_id")
                assert conv_id == 5
                assert cont_id == 10

    await redis.aclose()


# ---------------------------------------------------------------------------
# test_generate_assist_publishes_to_redis
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_publishes_to_redis(task_db):
    """Task publishes result JSON to assist:{conversation_id} pub/sub channel."""
    session_factory, _ = task_db
    # Use a shared server so two clients can communicate
    server = fakeredis.FakeServer()
    redis_task = fakeredis.aioredis.FakeRedis(server=server)
    redis_sub = fakeredis.aioredis.FakeRedis(server=server)
    response = _make_assist_response()

    # Subscribe on a separate client so task's aclose() doesn't break the subscription
    pubsub = redis_sub.pubsub()
    await pubsub.subscribe("assist:5")
    # Consume the subscribe confirmation message before publishing
    await pubsub.get_message(timeout=0.2)

    with patch("tasks.assist.aioredis") as mock_aioredis:
        mock_aioredis.from_url = MagicMock(return_value=redis_task)

        with patch("tasks.assist.run_assist_pipeline", new=AsyncMock(return_value=response)):
            with patch("tasks.assist.async_session", return_value=session_factory()):
                from tasks.assist import _run_assist
                mock_task = MagicMock()
                mock_task.request.retries = 0
                mock_task.max_retries = 1

                await _run_assist(mock_task, conversation_id=5, contact_id=10)

    # Read the published message
    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
    assert msg is not None
    assert msg["channel"] == b"assist:5"
    data = json.loads(msg["data"])
    assert data["sentiment"]["label"] == "positive"

    await pubsub.unsubscribe("assist:5")
    await pubsub.aclose()
    await redis_sub.aclose()


# ---------------------------------------------------------------------------
# test_generate_assist_caches_last_response
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_caches_last_response(task_db):
    """Task stores result in kv_cache at assist:last:{conversation_id} with 300s TTL."""
    from db.models import KvCache
    from sqlalchemy import select

    session_factory, _ = task_db
    redis = fakeredis.aioredis.FakeRedis()
    response = _make_assist_response()

    with patch("tasks.assist.aioredis") as mock_aioredis:
        mock_aioredis.from_url = MagicMock(return_value=redis)

        with patch("tasks.assist.run_assist_pipeline", new=AsyncMock(return_value=response)):
            with patch("tasks.assist.async_session", return_value=session_factory()):
                from tasks.assist import _run_assist
                mock_task = MagicMock()
                mock_task.request.retries = 0
                mock_task.max_retries = 1

                await _run_assist(mock_task, conversation_id=7, contact_id=20)

    # Verify the result is cached in kv_cache (not Redis SET)
    async with session_factory() as verify_session:
        result = await verify_session.execute(
            select(KvCache).where(KvCache.key == "assist:last:7")
        )
        cached_row = result.scalar_one_or_none()

    assert cached_row is not None
    data = json.loads(cached_row.value)
    assert data["sentiment"]["label"] == "positive"

    # Verify TTL is set (~300s from now)
    from datetime import datetime, timezone
    assert cached_row.expires_at is not None
    expires_at = cached_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    delta = expires_at - now
    assert 290 <= delta.total_seconds() <= 310, f"Expected TTL ~300s, got {delta.total_seconds()}s"

    await redis.aclose()


# ---------------------------------------------------------------------------
# test_generate_assist_publishes_error_on_max_retries
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_publishes_error_on_max_retries(task_db):
    """After max retries exhausted, task publishes error event to assist:{id} channel."""
    session_factory, _ = task_db
    server = fakeredis.FakeServer()
    redis_task = fakeredis.aioredis.FakeRedis(server=server)
    redis_sub = fakeredis.aioredis.FakeRedis(server=server)

    pubsub = redis_sub.pubsub()
    await pubsub.subscribe("assist:3")
    # Consume subscribe confirmation before running task
    await pubsub.get_message(timeout=0.2)

    with patch("tasks.assist.aioredis") as mock_aioredis:
        mock_aioredis.from_url = MagicMock(return_value=redis_task)

        with patch(
            "tasks.assist.run_assist_pipeline",
            new=AsyncMock(side_effect=RuntimeError("Claude unavailable")),
        ):
            with patch("tasks.assist.async_session", return_value=session_factory()):
                from tasks.assist import _run_assist

                mock_task = MagicMock()
                mock_task.request.retries = 1  # already at max_retries (0-indexed), so no more retries
                mock_task.max_retries = 1

                # Should NOT raise — must handle gracefully and publish error
                await _run_assist(mock_task, conversation_id=3, contact_id=15)

    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
    assert msg is not None
    data = json.loads(msg["data"])
    assert data["type"] == "error"
    assert "unavailable" in data["message"].lower() or "assist" in data["message"].lower()

    await pubsub.unsubscribe("assist:3")
    await pubsub.aclose()
    await redis_sub.aclose()


# ---------------------------------------------------------------------------
# test_generate_assist_accepts_string_id
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_accepts_string_id(task_db):
    """_run_assist callable with conversation_id="twilio-abc123" without TypeError."""
    session_factory, _ = task_db
    redis = fakeredis.aioredis.FakeRedis()
    response = _make_assist_response()

    with patch("tasks.assist.aioredis") as mock_aioredis:
        mock_aioredis.from_url = MagicMock(return_value=redis)

        with patch("tasks.assist.run_assist_pipeline", new=AsyncMock(return_value=response)) as mock_pipeline:
            with patch("tasks.assist.async_session", return_value=session_factory()):
                from tasks.assist import _run_assist

                mock_task = MagicMock()
                mock_task.request.retries = 0
                mock_task.max_retries = 1

                # Should not raise TypeError — string conversation_id must be accepted
                await _run_assist(mock_task, conversation_id="twilio-abc123", contact_id=10)

                mock_pipeline.assert_called_once()
                call_args = mock_pipeline.call_args
                positional = call_args.args
                kw = call_args.kwargs
                conv_id = positional[1] if len(positional) > 1 else kw.get("conversation_id")
                assert conv_id == "twilio-abc123"

    await redis.aclose()
