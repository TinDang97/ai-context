"""Tests for Celery assist task: generate_assist.

Tests verify:
- Task calls run_assist_pipeline with correct args
- Task publishes result to Redis pub/sub channel assist:{id}
- Task caches last response at assist:last:{id}
- Task publishes error event after max retries exhausted
"""
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis
import fakeredis.aioredis
import pytest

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


# ---------------------------------------------------------------------------
# test_generate_assist_calls_pipeline
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_calls_pipeline():
    """Task calls run_assist_pipeline with correct conversation_id and contact_id."""
    redis = fakeredis.aioredis.FakeRedis()
    response = _make_assist_response()

    with patch("tasks.assist.aioredis") as mock_aioredis:
        mock_aioredis.from_url = MagicMock(return_value=redis)

        with patch("tasks.assist.run_assist_pipeline", new=AsyncMock(return_value=response)) as mock_pipeline:
            # Import here to ensure patches are applied
            from tasks.assist import _run_assist

            # Create a minimal mock task
            mock_task = MagicMock()
            mock_task.request.retries = 0
            mock_task.max_retries = 1

            await _run_assist(mock_task, conversation_id=5, contact_id=10)

            mock_pipeline.assert_called_once()
            call_args = mock_pipeline.call_args
            # Signature: run_assist_pipeline(redis_client, session, conversation_id, contact_id)
            positional = call_args.args
            kw = call_args.kwargs
            conv_id = positional[2] if len(positional) > 2 else kw.get("conversation_id")
            cont_id = positional[3] if len(positional) > 3 else kw.get("contact_id")
            assert conv_id == 5
            assert cont_id == 10

    await redis.aclose()


# ---------------------------------------------------------------------------
# test_generate_assist_publishes_to_redis
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_publishes_to_redis():
    """Task publishes result JSON to assist:{conversation_id} pub/sub channel."""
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
async def test_generate_assist_caches_last_response():
    """Task stores result at assist:last:{conversation_id} with 300s TTL."""
    redis = fakeredis.aioredis.FakeRedis()
    response = _make_assist_response()

    with patch("tasks.assist.aioredis") as mock_aioredis:
        mock_aioredis.from_url = MagicMock(return_value=redis)

        with patch("tasks.assist.run_assist_pipeline", new=AsyncMock(return_value=response)):
            from tasks.assist import _run_assist
            mock_task = MagicMock()
            mock_task.request.retries = 0
            mock_task.max_retries = 1

            await _run_assist(mock_task, conversation_id=7, contact_id=20)

    cached = await redis.get("assist:last:7")
    assert cached is not None
    data = json.loads(cached)
    assert data["sentiment"]["label"] == "positive"

    # Verify TTL is set (fakeredis supports TTL inspection)
    ttl = await redis.ttl("assist:last:7")
    assert 290 <= ttl <= 300, f"Expected TTL ~300s, got {ttl}"

    await redis.aclose()


# ---------------------------------------------------------------------------
# test_generate_assist_publishes_error_on_max_retries
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_publishes_error_on_max_retries():
    """After max retries exhausted, task publishes error event to assist:{id} channel."""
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
async def test_generate_assist_accepts_string_id():
    """_run_assist callable with conversation_id="twilio-abc123" without TypeError."""
    redis = fakeredis.aioredis.FakeRedis()
    response = _make_assist_response()

    with patch("tasks.assist.aioredis") as mock_aioredis:
        mock_aioredis.from_url = MagicMock(return_value=redis)

        with patch("tasks.assist.run_assist_pipeline", new=AsyncMock(return_value=response)) as mock_pipeline:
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
            conv_id = positional[2] if len(positional) > 2 else kw.get("conversation_id")
            assert conv_id == "twilio-abc123"

    await redis.aclose()
