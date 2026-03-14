"""Tests for the generic /api/v1/webhooks/ingest endpoint and refactored Chatwoot endpoint."""
import hashlib
import hmac
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from main import app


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


def _make_pg_listener_mock() -> MagicMock:
    """Return a mock PostgresListener with notify as AsyncMock."""
    listener = MagicMock()
    listener.notify = AsyncMock()
    return listener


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
             patch("routers.webhooks.is_duplicate", return_value=False):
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
             patch("routers.webhooks.is_duplicate", return_value=False):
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
             patch("routers.webhooks.is_duplicate", return_value=False):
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

        pg_listener_mock = _make_pg_listener_mock()
        from routers.webhooks import _get_db_session
        app.dependency_overrides[_get_db_session] = _override_get_db_session
        app.state.pg_listener = pg_listener_mock
        try:
            with patch("routers.webhooks.trigger_extraction_task") as mock_trigger, \
                 patch("routers.webhooks.is_duplicate", return_value=False):
                mock_trigger.delay = MagicMock()

                response = await client.post(
                    "/api/v1/webhooks/ingest",
                    content=json.dumps(payload),
                    headers={"Content-Type": "application/json"},
                )
        finally:
            app.dependency_overrides.pop(_get_db_session, None)

        assert response.status_code == 200
        mock_trigger.delay.assert_called_once_with("789", "456")

    async def test_duplicate_event_id_returns_200_no_task(self, client):
        """POST with duplicate event_id returns 200 and does NOT call any Celery task."""
        payload = _valid_message_created_event()
        with patch("routers.webhooks.buffer_message_task") as mock_buffer, \
             patch("routers.webhooks.trigger_extraction_task") as mock_trigger, \
             patch("routers.webhooks.is_duplicate", return_value=True):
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
             patch("routers.webhooks.is_duplicate", return_value=False):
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

        pg_listener_mock = _make_pg_listener_mock()
        from routers.webhooks import _get_db_session
        app.dependency_overrides[_get_db_session] = _override_get_db_session
        app.state.pg_listener = pg_listener_mock
        try:
            with patch("routers.webhooks.trigger_extraction_task") as mock_trigger, \
                 patch("routers.webhooks.is_duplicate", return_value=False):
                mock_trigger.delay = MagicMock()

                response = await client.post(
                    "/api/v1/webhooks/chatwoot", content=body, headers=headers
                )
        finally:
            app.dependency_overrides.pop(_get_db_session, None)

        assert response.status_code == 200
        mock_trigger.delay.assert_called_once()

    async def test_chatwoot_ignored_event_returns_ignored(self, client, monkeypatch):
        """Chatwoot endpoint returns ignored status for unknown events."""
        secret = "test_webhook_secret_for_fixtures"
        monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", secret)
        payload = {"event": "conversation_created", "id": 790}
        body = json.dumps(payload).encode()
        headers = _chatwoot_headers(secret, body)

        with patch("routers.webhooks.is_duplicate", return_value=False):
            response = await client.post(
                "/api/v1/webhooks/chatwoot", content=body, headers=headers
            )

        assert response.status_code == 200
        assert response.json()["status"] == "ignored"


# ---------------------------------------------------------------------------
# Tests for ingest.py task internals (Task 2 specific)
# ---------------------------------------------------------------------------


class TestIngestTasksNoDependencyOnRedis:
    """Tests that ingest.py uses AsyncSession for buffer and kv_cache for timer."""

    def test_ingest_has_zero_redis_imports(self):
        """tasks/ingest.py must contain zero 'import redis' statements."""
        import ast

        with open("/Users/tindang/workspaces/tts/ai-context/fastapi/tasks/ingest.py") as f:
            tree = ast.parse(f.read())

        redis_imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "redis" in alias.name:
                        redis_imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module and "redis" in node.module:
                    redis_imports.append(node.module)

        assert redis_imports == [], f"redis still imported: {redis_imports}"

    def test_ingest_imports_pg_cache(self):
        """tasks/ingest.py must import from services.pg_cache."""
        with open("/Users/tindang/workspaces/tts/ai-context/fastapi/tasks/ingest.py") as f:
            source = f.read()

        assert "pg_cache" in source, "ingest.py must import from services.pg_cache"

    def test_ingest_imports_async_session(self):
        """tasks/ingest.py must import async_session from db.engine."""
        with open("/Users/tindang/workspaces/tts/ai-context/fastapi/tasks/ingest.py") as f:
            source = f.read()

        assert "async_session" in source, "ingest.py must import async_session from db.engine"

    async def test_buffer_message_task_stores_timer_in_kv_cache(self, db_session):
        """buffer_message_task stores timer ID in kv_cache via cache_set."""
        from tasks.ingest import _run_buffer
        from sqlalchemy import select
        from db.models import KvCache

        mock_task = MagicMock()
        mock_task.id = "celery-task-id-abc123"

        with patch("tasks.ingest.trigger_extraction_task") as mock_trigger, \
             patch("tasks.ingest.celery") as mock_celery:
            mock_trigger.apply_async.return_value = mock_task
            mock_celery.control.revoke = MagicMock()

            await _run_buffer(
                db_session,
                conversation_id="conv-999",
                content="Test message",
                contact_id="contact-1",
                channel="Channel::Email",
                email="test@example.com",
                name="Test User",
            )

        # Timer should be stored in kv_cache
        result = await db_session.execute(
            select(KvCache).where(KvCache.key == "conv:timer:conv-999")
        )
        kv_row = result.scalar_one_or_none()
        assert kv_row is not None
        assert kv_row.value == "celery-task-id-abc123"

    async def test_buffer_message_task_cancels_previous_timer(self, db_session):
        """buffer_message_task revokes previous timer if one exists in kv_cache."""
        from tasks.ingest import _run_buffer
        from services.pg_cache import cache_set

        # Pre-seed an existing timer
        await cache_set(db_session, "conv:timer:conv-999", "old-task-id-xyz", ttl_seconds=300)

        mock_new_task = MagicMock()
        mock_new_task.id = "new-task-id-abc"

        with patch("tasks.ingest.trigger_extraction_task") as mock_trigger, \
             patch("tasks.ingest.celery") as mock_celery:
            mock_trigger.apply_async.return_value = mock_new_task
            mock_celery.control.revoke = MagicMock()

            await _run_buffer(
                db_session,
                conversation_id="conv-999",
                content="New message",
                contact_id="contact-1",
                channel="Channel::Email",
            )

        # Old task should have been revoked
        mock_celery.control.revoke.assert_called_once_with("old-task-id-xyz", terminate=False)

    async def test_trigger_extraction_task_deletes_timer_from_kv_cache(self, db_session):
        """trigger_extraction_task deletes timer key from kv_cache after drain."""
        from tasks.ingest import _run_trigger
        from services.pg_cache import cache_set
        from services.conversation_buffer import buffer_message
        from sqlalchemy import select
        from db.models import KvCache

        # Seed buffer and timer
        await buffer_message(db_session, "conv-999", "Hello", "contact-1", "Channel::Email")
        await cache_set(db_session, "conv:timer:conv-999", "timer-task-id", ttl_seconds=300)

        with patch("tasks.ingest.celery") as mock_celery:
            mock_celery.send_task = MagicMock()
            await _run_trigger(db_session, conversation_id="conv-999")

        # Timer key should be deleted
        result = await db_session.execute(
            select(KvCache).where(KvCache.key == "conv:timer:conv-999")
        )
        assert result.scalar_one_or_none() is None

    async def test_trigger_extraction_task_empty_buffer_skips_dispatch(self, db_session):
        """trigger_extraction_task with empty buffer does not dispatch extraction."""
        from tasks.ingest import _run_trigger

        with patch("tasks.ingest.celery") as mock_celery:
            mock_celery.send_task = MagicMock()
            await _run_trigger(db_session, conversation_id="conv-empty")

        mock_celery.send_task.assert_not_called()

    async def test_trigger_extraction_task_dispatches_with_messages(self, db_session):
        """trigger_extraction_task with messages dispatches extraction task."""
        from tasks.ingest import _run_trigger
        from services.conversation_buffer import buffer_message

        await buffer_message(
            db_session, "conv-999", "Test msg", "contact-1", "Channel::Email",
            "test@example.com", "Test"
        )

        with patch("tasks.ingest.celery") as mock_celery:
            mock_celery.send_task = MagicMock()
            await _run_trigger(db_session, conversation_id="conv-999")

        mock_celery.send_task.assert_called_once()
        call_args = mock_celery.send_task.call_args
        assert call_args[0][0] == "tasks.extraction.extract_conversation"
        args = call_args[1]["args"] if "args" in call_args[1] else call_args[0][1]
        assert args[0] == "conv-999"  # conversation_id
        assert len(args[1]) == 1      # 1 message
