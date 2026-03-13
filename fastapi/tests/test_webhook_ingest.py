"""Tests for the generic /api/v1/webhooks/ingest endpoint and refactored Chatwoot endpoint."""
import hashlib
import hmac
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from main import app


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _valid_message_created_event(event_id: str = "evt-001") -> dict:
    """Valid GenericWebhookEvent payload for message_created."""
    return {
        "event_id": event_id,
        "platform": "chatwoot",
        "event_type": "message_created",
        "conversation_id": "789",
        "contact": {
            "id": "456",
            "name": "Jane",
            "email": "jane@example.com",
        },
        "channel": "Channel::Email",
        "content": "Hello, I need help",
        "attachments": [],
        "occurred_at": _now_iso(),
        "raw": {},
    }


def _valid_conversation_resolved_event(event_id: str = "evt-002") -> dict:
    """Valid GenericWebhookEvent payload for conversation_resolved."""
    return {
        "event_id": event_id,
        "platform": "chatwoot",
        "event_type": "conversation_resolved",
        "conversation_id": "789",
        "contact": {
            "id": "456",
            "name": "Jane",
            "email": "jane@example.com",
        },
        "channel": "Channel::Email",
        "occurred_at": _now_iso(),
        "raw": {},
    }


def _make_chatwoot_signature(secret: str, timestamp: str, body: bytes) -> str:
    message = f"{timestamp}.{body.decode()}"
    digest = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _chatwoot_headers(secret: str, body: bytes, timestamp: str = "1234567890") -> dict:
    return {
        "X-Chatwoot-Signature": _make_chatwoot_signature(secret, timestamp, body),
        "X-Chatwoot-Timestamp": timestamp,
        "Content-Type": "application/json",
    }


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


class TestGenericIngestEndpoint:
    """Tests for POST /api/v1/webhooks/ingest."""

    async def test_message_created_returns_200(self, client):
        """POST with valid message_created event returns 200."""
        payload = _valid_message_created_event()
        with patch("routers.webhooks.buffer_message_task") as mock_buffer, \
             patch("routers.webhooks.generate_assist") as mock_assist, \
             patch("routers.webhooks.is_duplicate", return_value=False), \
             patch("routers.webhooks.get_redis_client") as mock_redis:
            mock_redis.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
            mock_redis.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_buffer.delay = MagicMock()
            mock_assist.delay = MagicMock()

            response = await client.post(
                "/api/v1/webhooks/ingest",
                content=json.dumps(payload),
                headers={"Content-Type": "application/json"},
            )

        assert response.status_code == 200

    async def test_message_created_calls_buffer_task(self, client):
        """POST with message_created dispatches buffer_message_task.delay with str args."""
        payload = _valid_message_created_event()
        with patch("routers.webhooks.buffer_message_task") as mock_buffer, \
             patch("routers.webhooks.generate_assist") as mock_assist, \
             patch("routers.webhooks.is_duplicate", return_value=False), \
             patch("routers.webhooks.get_redis_client") as mock_redis:
            mock_redis.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
            mock_redis.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_buffer.delay = MagicMock()
            mock_assist.delay = MagicMock()

            await client.post(
                "/api/v1/webhooks/ingest",
                content=json.dumps(payload),
                headers={"Content-Type": "application/json"},
            )

        mock_buffer.delay.assert_called_once_with(
            "789",        # conversation_id
            "Hello, I need help",  # content
            "456",        # contact_id
            "Channel::Email",  # channel
            "jane@example.com",  # email
            "Jane",       # name
        )

    async def test_message_created_calls_generate_assist(self, client):
        """POST with message_created also dispatches generate_assist.delay."""
        payload = _valid_message_created_event()
        with patch("routers.webhooks.buffer_message_task") as mock_buffer, \
             patch("routers.webhooks.generate_assist") as mock_assist, \
             patch("routers.webhooks.is_duplicate", return_value=False), \
             patch("routers.webhooks.get_redis_client") as mock_redis:
            mock_redis.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
            mock_redis.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_buffer.delay = MagicMock()
            mock_assist.delay = MagicMock()

            await client.post(
                "/api/v1/webhooks/ingest",
                content=json.dumps(payload),
                headers={"Content-Type": "application/json"},
            )

        mock_assist.delay.assert_called_once_with("789", "456")

    async def test_conversation_resolved_calls_trigger_task(self, client):
        """POST with conversation_resolved dispatches trigger_extraction_task.delay."""
        payload = _valid_conversation_resolved_event()
        with patch("routers.webhooks.trigger_extraction_task") as mock_trigger, \
             patch("routers.webhooks.is_duplicate", return_value=False), \
             patch("routers.webhooks.get_redis_client") as mock_redis:
            mock_redis.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
            mock_redis.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_trigger.delay = MagicMock()
            redis_mock = AsyncMock()
            mock_redis.return_value.__aenter__.return_value = redis_mock

            response = await client.post(
                "/api/v1/webhooks/ingest",
                content=json.dumps(payload),
                headers={"Content-Type": "application/json"},
            )

        assert response.status_code == 200
        mock_trigger.delay.assert_called_once_with("789", "456")

    async def test_duplicate_event_id_returns_200_no_task(self, client):
        """POST with duplicate event_id returns 200 and does NOT call any Celery task."""
        payload = _valid_message_created_event()
        with patch("routers.webhooks.buffer_message_task") as mock_buffer, \
             patch("routers.webhooks.trigger_extraction_task") as mock_trigger, \
             patch("routers.webhooks.is_duplicate", return_value=True), \
             patch("routers.webhooks.get_redis_client") as mock_redis:
            mock_redis.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
            mock_redis.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_buffer.delay = MagicMock()
            mock_trigger.delay = MagicMock()

            response = await client.post(
                "/api/v1/webhooks/ingest",
                content=json.dumps(payload),
                headers={"Content-Type": "application/json"},
            )

        assert response.status_code == 200
        mock_buffer.delay.assert_not_called()
        mock_trigger.delay.assert_not_called()

    async def test_invalid_json_returns_422(self, client):
        """POST with invalid JSON returns 422."""
        response = await client.post(
            "/api/v1/webhooks/ingest",
            content=b"not json at all",
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 422

    async def test_missing_required_field_returns_422(self, client):
        """POST with missing required field (platform) returns 422."""
        payload = _valid_message_created_event()
        del payload["platform"]
        response = await client.post(
            "/api/v1/webhooks/ingest",
            content=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 422


class TestChatwootEndpointRefactored:
    """Tests confirming the refactored Chatwoot endpoint routes through adapter + shared dispatch."""

    async def test_chatwoot_message_created_still_works(self, client, monkeypatch):
        """Existing /api/v1/webhooks/chatwoot endpoint dispatches buffer task for message_created."""
        secret = "test_webhook_secret_for_fixtures"
        monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", secret)
        payload = {
            "event": "message_created",
            "id": 123,
            "content": "Hello, I need help",
            "message_type": "incoming",
            "created_at": 1700000000,
            "conversation": {
                "id": 789,
                "meta": {"sender": {"id": 456, "name": "Jane", "email": "jane@example.com"}},
            },
            "inbox": {"channel_type": "Channel::Email"},
        }
        body = json.dumps(payload).encode()
        headers = _chatwoot_headers(secret, body)

        with patch("routers.webhooks.buffer_message_task") as mock_buffer, \
             patch("routers.webhooks.generate_assist") as mock_assist, \
             patch("routers.webhooks.is_duplicate", return_value=False), \
             patch("routers.webhooks.get_redis_client") as mock_redis:
            mock_redis.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
            mock_redis.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_buffer.delay = MagicMock()
            mock_assist.delay = MagicMock()

            response = await client.post(
                "/api/v1/webhooks/chatwoot", content=body, headers=headers
            )

        assert response.status_code == 200
        mock_buffer.delay.assert_called_once()

    async def test_chatwoot_resolution_still_works(self, client, monkeypatch):
        """Existing /api/v1/webhooks/chatwoot endpoint triggers extraction for resolved event."""
        secret = "test_webhook_secret_for_fixtures"
        monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", secret)
        payload = {
            "event": "conversation_status_changed",
            "id": 789,
            "status": "resolved",
            "conversation": {"id": 789},
            "meta": {"sender": {"id": 456}},
        }
        body = json.dumps(payload).encode()
        headers = _chatwoot_headers(secret, body)

        with patch("routers.webhooks.trigger_extraction_task") as mock_trigger, \
             patch("routers.webhooks.is_duplicate", return_value=False), \
             patch("routers.webhooks.get_redis_client") as mock_redis:
            mock_redis.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
            mock_redis.return_value.__aexit__ = AsyncMock(return_value=None)
            mock_trigger.delay = MagicMock()
            redis_mock = AsyncMock()
            mock_redis.return_value.__aenter__.return_value = redis_mock

            response = await client.post(
                "/api/v1/webhooks/chatwoot", content=body, headers=headers
            )

        assert response.status_code == 200
        mock_trigger.delay.assert_called_once()

    async def test_chatwoot_ignored_event_returns_ignored(self, client, monkeypatch):
        """Chatwoot endpoint returns ignored status for unknown events."""
        secret = "test_webhook_secret_for_fixtures"
        monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", secret)
        payload = {"event": "conversation_created", "id": 790}
        body = json.dumps(payload).encode()
        headers = _chatwoot_headers(secret, body)

        with patch("routers.webhooks.get_redis_client") as mock_redis:
            mock_redis.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
            mock_redis.return_value.__aexit__ = AsyncMock(return_value=None)
            with patch("routers.webhooks.is_duplicate", return_value=False):
                response = await client.post(
                    "/api/v1/webhooks/chatwoot", content=body, headers=headers
                )

        assert response.status_code == 200
        assert response.json()["status"] == "ignored"
