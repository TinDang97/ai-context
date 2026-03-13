"""Tests for assist router SSE stream endpoint and webhook assist dispatch.

Tests verify:
- GET /api/v1/assist/{conversation_id}/stream returns 200 with text/event-stream
- X-Accel-Buffering: no header is present on SSE endpoint
- Webhook dispatches generate_assist.delay on incoming messages alongside buffer_message_task
- Webhook publishes close event to assist:{conversation_id} when conversation resolved
- Webhook does NOT publish close event for non-resolved status changes
"""
import hashlib
import hmac
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient, ASGITransport

from main import app


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_TEST_TIMESTAMP = "1234567890"


def _make_hmac_header(body: bytes, secret: str, timestamp: str = _TEST_TIMESTAMP) -> str:
    """Generate X-Chatwoot-Signature as: sha256=HMAC(secret, '{timestamp}.{body}')."""
    message = f"{timestamp}.{body.decode()}"
    digest = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()
    return f"sha256={digest}"


# ---------------------------------------------------------------------------
# test_stream_endpoint_returns_sse
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_stream_endpoint_returns_sse():
    """GET /api/v1/assist/{conversation_id}/stream returns 200 with text/event-stream."""
    async def _mock_generator(*args, **kwargs):
        yield {"data": '{"test": 1}', "event": "assist_update"}

    with patch("routers.assist.assist_event_generator", side_effect=_mock_generator):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            async with ac.stream("GET", "/api/v1/assist/1/stream") as response:
                assert response.status_code == 200
                assert "text/event-stream" in response.headers.get("content-type", "")


# ---------------------------------------------------------------------------
# test_stream_endpoint_has_no_buffer_header
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_stream_endpoint_has_no_buffer_header():
    """SSE endpoint includes X-Accel-Buffering: no header to prevent Nginx buffering."""
    async def _mock_generator(*args, **kwargs):
        yield {"data": '{"test": 1}', "event": "assist_update"}

    with patch("routers.assist.assist_event_generator", side_effect=_mock_generator):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            async with ac.stream("GET", "/api/v1/assist/1/stream") as response:
                assert response.headers.get("x-accel-buffering") == "no"


# ---------------------------------------------------------------------------
# test_webhook_dispatches_assist
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_webhook_dispatches_assist(webhook_secret):
    """Incoming message webhook dispatches generate_assist.delay alongside buffer_message_task.delay."""
    payload = {
        "id": "wh-assist-dispatch-1",
        "event": "message_created",
        "message_type": 0,
        "content": "I need help with my order",
        "content_type": "text",
        "attachments": [],
        "conversation": {
            "id": 10,
            "meta": {
                "sender": {"id": 20, "email": "customer@example.com", "name": "Jane"},
            },
        },
        "inbox": {"channel_type": "Channel::Api"},
    }
    body = json.dumps(payload).encode()
    sig = _make_hmac_header(body, webhook_secret)
    headers = {"X-Chatwoot-Signature": sig, "X-Chatwoot-Timestamp": _TEST_TIMESTAMP}

    with patch("routers.webhooks.is_duplicate", return_value=False):
        with patch("routers.webhooks.get_redis_client") as mock_redis_ctx:
            fake_redis = AsyncMock()
            mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_redis)
            mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            with patch("routers.webhooks.buffer_message_task") as mock_buffer:
                mock_buffer.delay = MagicMock()
                with patch("routers.webhooks.generate_assist") as mock_assist:
                    mock_assist.delay = MagicMock()
                    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                        response = await ac.post(
                            "/api/v1/webhooks/chatwoot",
                            content=body,
                            headers=headers,
                        )

    assert response.status_code == 200
    mock_assist.delay.assert_called_once_with("10", "20")


# ---------------------------------------------------------------------------
# test_webhook_conversation_resolved_publishes_close
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_webhook_conversation_resolved_publishes_close(webhook_secret):
    """conversation_status_changed with status=resolved publishes close event to pub/sub."""
    payload = {
        "id": "conv-resolved-1",
        "event": "conversation_status_changed",
        "status": "resolved",
        "conversation": {"id": 99},
        "meta": {"sender": {"id": 50}},
    }
    body = json.dumps(payload).encode()
    sig = _make_hmac_header(body, webhook_secret)
    headers = {"X-Chatwoot-Signature": sig, "X-Chatwoot-Timestamp": _TEST_TIMESTAMP}

    with patch("routers.webhooks.is_duplicate", return_value=False):
        with patch("routers.webhooks.get_redis_client") as mock_redis_ctx:
            fake_redis = AsyncMock()
            mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_redis)
            mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            with patch("routers.webhooks.trigger_extraction_task") as mock_extraction:
                mock_extraction.delay = MagicMock()
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                    response = await ac.post(
                        "/api/v1/webhooks/chatwoot",
                        content=body,
                        headers=headers,
                    )

    assert response.status_code == 200
    fake_redis.publish.assert_called_once()
    call_args = fake_redis.publish.call_args
    channel = call_args.args[0]
    message = json.loads(call_args.args[1])
    assert channel == "assist:99"
    assert message["type"] == "close"
    assert message["reason"] == "conversation_resolved"


# ---------------------------------------------------------------------------
# test_webhook_conversation_status_non_resolved_ignored
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_webhook_conversation_status_non_resolved_ignored(webhook_secret):
    """conversation_status_changed with status!=resolved does NOT publish close event."""
    for status in ("open", "pending"):
        payload = {
            "id": f"conv-{status}-1",
            "event": "conversation_status_changed",
            "status": status,
            "conversation": {"id": 77},
            "meta": {"sender": {"id": 30}},
        }
        body = json.dumps(payload).encode()
        sig = _make_hmac_header(body, webhook_secret)
        headers = {"X-Chatwoot-Signature": sig, "X-Chatwoot-Timestamp": _TEST_TIMESTAMP}

        with patch("routers.webhooks.is_duplicate", return_value=False):
            with patch("routers.webhooks.get_redis_client") as mock_redis_ctx:
                fake_redis = AsyncMock()
                mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_redis)
                mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                    response = await ac.post(
                        "/api/v1/webhooks/chatwoot",
                        content=body,
                        headers=headers,
                    )

        assert response.status_code == 200
        fake_redis.publish.assert_not_called()
