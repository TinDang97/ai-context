"""Integration tests for the Chatwoot webhook receiver endpoint."""
import hashlib
import hmac
import json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker


def _make_signature(secret: str, timestamp: str, body: bytes) -> str:
    """Generate a valid X-Chatwoot-Signature for test payloads."""
    message = f"{timestamp}.{body.decode()}"
    digest = hmac.new(
        secret.encode(),
        message.encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"


def _make_headers(secret: str, body: bytes, timestamp: str = "1234567890") -> dict:
    """Generate required Chatwoot webhook headers."""
    return {
        "X-Chatwoot-Signature": _make_signature(secret, timestamp, body),
        "X-Chatwoot-Timestamp": timestamp,
        "Content-Type": "application/json",
    }


@pytest.fixture
def incoming_message_payload():
    return {
        "event": "message_created",
        "id": 123,
        "content": "Hello, I need help",
        "message_type": "incoming",
        "conversation": {
            "id": 789,
            "meta": {"sender": {"id": 456, "name": "Jane", "email": "jane@example.com"}},
        },
        "inbox": {"channel_type": "Channel::Email"},
    }


@pytest.fixture
def outgoing_message_payload():
    return {
        "event": "message_created",
        "id": 124,
        "content": "Hello, how can I help?",
        "message_type": "outgoing",
        "conversation": {
            "id": 789,
            "meta": {"sender": {"id": 456, "name": "Agent", "email": "agent@example.com"}},
        },
        "inbox": {"channel_type": "Channel::Email"},
    }


@pytest.fixture
def resolution_payload():
    return {
        "event": "conversation_status_changed",
        "id": 789,
        "status": "resolved",
        "meta": {"sender": {"id": 456}},
    }


@pytest.fixture
def conversation_created_payload():
    return {
        "event": "conversation_created",
        "id": 790,
        "meta": {"sender": {"id": 456}},
    }


def _make_pg_listener_mock() -> MagicMock:
    """Return a mock PostgresListener with notify as AsyncMock."""
    listener = MagicMock()
    listener.notify = AsyncMock()
    return listener


@asynccontextmanager
async def _make_test_session_ctx():
    """Yield an in-memory SQLite session with all tables created."""
    from db.models import Base
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


async def _override_get_db_session():
    """FastAPI dependency override: in-memory SQLite session."""
    async with _make_test_session_ctx() as session:
        yield session


class TestWebhookEndpoint:
    """Tests for POST /api/v1/webhooks/chatwoot.

    # RBAC-06: webhooks exempt from JWT -- no auth header needed.
    # Webhook auth uses HMAC signature (X-Chatwoot-Signature), not JWT Bearer tokens.
    # All tests in this class intentionally omit the Authorization header.
    """

    async def test_valid_incoming_message_returns_200_and_enqueues_task(
        self, client, webhook_secret, incoming_message_payload
    ):
        """POST with valid HMAC + incoming message_created returns 200 and enqueues buffer task."""
        body = json.dumps(incoming_message_payload).encode()
        headers = _make_headers(webhook_secret, body)

        with patch("routers.webhooks.buffer_message_task") as mock_task, \
             patch("routers.webhooks.generate_assist") as mock_assist:
            mock_task.defer_async = AsyncMock()
            mock_assist.defer_async = AsyncMock()

            # Patch is_duplicate to return False (not a duplicate)
            with patch("routers.webhooks.is_duplicate", return_value=False):
                response = await client.post(
                    "/api/v1/webhooks/chatwoot", content=body, headers=headers
                )

        assert response.status_code == 200
        mock_task.defer_async.assert_called_once()

    async def test_invalid_hmac_returns_401(
        self, client, webhook_secret, incoming_message_payload
    ):
        """POST with invalid HMAC returns 401."""
        body = json.dumps(incoming_message_payload).encode()
        headers = {
            "X-Chatwoot-Signature": "sha256=invalid_signature",
            "X-Chatwoot-Timestamp": "1234567890",
            "Content-Type": "application/json",
        }

        response = await client.post(
            "/api/v1/webhooks/chatwoot", content=body, headers=headers
        )

        assert response.status_code == 401

    async def test_duplicate_event_returns_200_no_task(
        self, client, webhook_secret, incoming_message_payload
    ):
        """POST with duplicate event_id returns 200 but no task enqueued."""
        body = json.dumps(incoming_message_payload).encode()
        headers = _make_headers(webhook_secret, body)

        with patch("routers.webhooks.buffer_message_task") as mock_task:
            mock_task.defer_async = AsyncMock()

            # Patch is_duplicate to return True (this IS a duplicate)
            with patch("routers.webhooks.is_duplicate", return_value=True):
                response = await client.post(
                    "/api/v1/webhooks/chatwoot", content=body, headers=headers
                )

        assert response.status_code == 200
        mock_task.defer_async.assert_not_called()

    async def test_outgoing_message_returns_200_no_task(
        self, client, webhook_secret, outgoing_message_payload
    ):
        """POST with outgoing message_type returns 200 but no task enqueued."""
        body = json.dumps(outgoing_message_payload).encode()
        headers = _make_headers(webhook_secret, body)

        with patch("routers.webhooks.buffer_message_task") as mock_task:
            mock_task.defer_async = AsyncMock()

            with patch("routers.webhooks.is_duplicate", return_value=False):
                response = await client.post(
                    "/api/v1/webhooks/chatwoot", content=body, headers=headers
                )

        assert response.status_code == 200
        mock_task.defer_async.assert_not_called()

    async def test_resolution_event_triggers_extraction(
        self, client, webhook_secret, resolution_payload
    ):
        """POST with conversation_status_changed 'resolved' triggers extraction task."""
        body = json.dumps(resolution_payload).encode()
        headers = _make_headers(webhook_secret, body)

        pg_listener_mock = _make_pg_listener_mock()

        from main import app
        from routers.webhooks import _get_db_session
        app.dependency_overrides[_get_db_session] = _override_get_db_session
        app.state.pg_listener = pg_listener_mock
        try:
            with patch("routers.webhooks.trigger_extraction_task") as mock_trigger, \
                 patch("routers.webhooks.is_duplicate", return_value=False):
                mock_trigger.defer_async = AsyncMock()
                response = await client.post(
                    "/api/v1/webhooks/chatwoot", content=body, headers=headers
                )
        finally:
            app.dependency_overrides.pop(_get_db_session, None)

        assert response.status_code == 200
        mock_trigger.defer_async.assert_called_once()

    async def test_conversation_created_event_returns_200_ignored(
        self, client, webhook_secret, conversation_created_payload
    ):
        """POST with conversation_created event returns 200 with ignored status."""
        body = json.dumps(conversation_created_payload).encode()
        headers = _make_headers(webhook_secret, body)

        with patch("routers.webhooks.buffer_message_task") as mock_buffer, \
             patch("routers.webhooks.trigger_extraction_task") as mock_trigger:
            mock_buffer.defer_async = AsyncMock()
            mock_trigger.defer_async = AsyncMock()

            with patch("routers.webhooks.is_duplicate", return_value=False):
                response = await client.post(
                    "/api/v1/webhooks/chatwoot", content=body, headers=headers
                )

        assert response.status_code == 200
        assert response.json()["status"] == "ignored"
        mock_buffer.defer_async.assert_not_called()
        mock_trigger.defer_async.assert_not_called()

    async def test_message_type_zero_treated_as_incoming(
        self, client, webhook_secret
    ):
        """message_type=0 (integer) is treated as incoming and triggers buffer task."""
        payload = {
            "event": "message_created",
            "id": 125,
            "content": "Message with integer type",
            "message_type": 0,
            "conversation": {
                "id": 789,
                "meta": {"sender": {"id": 456, "name": "Jane", "email": "jane@example.com"}},
            },
            "inbox": {"channel_type": "Channel::Email"},
        }
        body = json.dumps(payload).encode()
        headers = _make_headers(webhook_secret, body)

        with patch("routers.webhooks.buffer_message_task") as mock_task, \
             patch("routers.webhooks.generate_assist") as mock_assist:
            mock_task.defer_async = AsyncMock()
            mock_assist.defer_async = AsyncMock()

            with patch("routers.webhooks.is_duplicate", return_value=False):
                response = await client.post(
                    "/api/v1/webhooks/chatwoot", content=body, headers=headers
                )

        assert response.status_code == 200
        mock_task.defer_async.assert_called_once()

    async def test_non_resolved_status_change_is_ignored(
        self, client, webhook_secret
    ):
        """conversation_status_changed with status != 'resolved' is ignored."""
        payload = {
            "event": "conversation_status_changed",
            "id": 789,
            "status": "open",
            "meta": {"sender": {"id": 456}},
        }
        body = json.dumps(payload).encode()
        headers = _make_headers(webhook_secret, body)

        with patch("routers.webhooks.trigger_extraction_task") as mock_trigger:
            mock_trigger.defer_async = AsyncMock()

            with patch("routers.webhooks.is_duplicate", return_value=False):
                response = await client.post(
                    "/api/v1/webhooks/chatwoot", content=body, headers=headers
                )

        assert response.status_code == 200
        mock_trigger.defer_async.assert_not_called()

    async def test_webhook_uses_db_session_for_dedup(
        self, client, webhook_secret, incoming_message_payload
    ):
        """Webhook calls is_duplicate with a db_session argument (not redis_client)."""
        body = json.dumps(incoming_message_payload).encode()
        headers = _make_headers(webhook_secret, body)

        dedup_calls = []

        async def capture_is_duplicate(session, event_id, **kwargs):
            dedup_calls.append({"session": session, "event_id": event_id})
            return False  # not a duplicate

        with patch("routers.webhooks.buffer_message_task") as mock_task, \
             patch("routers.webhooks.generate_assist") as mock_assist, \
             patch("routers.webhooks.is_duplicate", side_effect=capture_is_duplicate):
            mock_task.defer_async = AsyncMock()
            mock_assist.defer_async = AsyncMock()

            response = await client.post(
                "/api/v1/webhooks/chatwoot", content=body, headers=headers
            )

        assert response.status_code == 200
        assert len(dedup_calls) == 1
        # is_duplicate must be called with a session as first argument (not redis)
        from sqlalchemy.ext.asyncio import AsyncSession
        assert isinstance(dedup_calls[0]["session"], AsyncSession)

    # ---------------------------------------------------------------------------
    # New tests: verify pg_notify behavior for conversation_resolved
    # ---------------------------------------------------------------------------

    async def test_webhook_resolved_inserts_notification(
        self, client, webhook_secret, resolution_payload
    ):
        """conversation_resolved creates AssistNotification row — confirmed by pg_notify call."""
        body = json.dumps(resolution_payload).encode()
        headers = _make_headers(webhook_secret, body)

        pg_listener_mock = _make_pg_listener_mock()

        from main import app
        from routers.webhooks import _get_db_session
        app.dependency_overrides[_get_db_session] = _override_get_db_session
        app.state.pg_listener = pg_listener_mock
        try:
            with patch("routers.webhooks.trigger_extraction_task") as mock_trigger, \
                 patch("routers.webhooks.is_duplicate", return_value=False):
                mock_trigger.defer_async = AsyncMock()
                response = await client.post(
                    "/api/v1/webhooks/chatwoot", content=body, headers=headers
                )
        finally:
            app.dependency_overrides.pop(_get_db_session, None)

        assert response.status_code == 200
        # pg_listener.notify called confirms the INSERT + NOTIFY path ran
        pg_listener_mock.notify.assert_awaited_once()

    async def test_webhook_resolved_calls_pg_notify(
        self, client, webhook_secret
    ):
        """conversation_resolved calls pg_listener.notify with correct channel."""
        payload = {
            "event": "conversation_status_changed",
            "id": "conv-pg-notify-1",
            "status": "resolved",
            "conversation": {"id": 99},
            "meta": {"sender": {"id": 50}},
        }
        body = json.dumps(payload).encode()
        headers = _make_headers(webhook_secret, body)

        pg_listener_mock = _make_pg_listener_mock()

        from main import app
        from routers.webhooks import _get_db_session
        app.dependency_overrides[_get_db_session] = _override_get_db_session
        app.state.pg_listener = pg_listener_mock
        try:
            with patch("routers.webhooks.trigger_extraction_task") as mock_trigger, \
                 patch("routers.webhooks.is_duplicate", return_value=False):
                mock_trigger.defer_async = AsyncMock()
                response = await client.post(
                    "/api/v1/webhooks/chatwoot", content=body, headers=headers
                )
        finally:
            app.dependency_overrides.pop(_get_db_session, None)

        assert response.status_code == 200
        pg_listener_mock.notify.assert_awaited_once()
        call_args = pg_listener_mock.notify.call_args
        channel = call_args.args[0]
        assert channel == "assist_99"
        # payload is a string (the row_id)
        assert isinstance(call_args.args[1], str)

    async def test_webhook_no_redis_imports(self, client, webhook_secret):
        """webhooks.py contains zero Redis imports."""
        import pathlib

        src = pathlib.Path("routers/webhooks.py").read_text()
        assert "redis" not in src.lower(), "webhooks.py must not contain Redis imports"
