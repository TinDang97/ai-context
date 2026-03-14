"""Tests for Celery assist task: generate_assist (Phase 15 — PostgreSQL pub/sub).

Tests verify:
- Task inserts AssistNotification row with correct conversation_id and payload
- Task calls asyncpg conn.execute(pg_notify) with channel assist_{conversation_id} and row ID
- pg_notify is called AFTER session.commit() (INSERT must be visible before NOTIFY)
- Task caches last response in kv_cache at assist:last:{conversation_id} with 300s TTL
- After max retries exhausted, inserts error notification and calls pg_notify
- String conversation_id works without TypeError
"""
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, call, patch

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
# test_generate_assist_inserts_notification
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_inserts_notification(task_db):
    """_run_assist creates an AssistNotification row with correct conversation_id and payload."""
    from db.models import AssistNotification
    from sqlalchemy import select

    session_factory, _ = task_db
    response = _make_assist_response()
    mock_conn = AsyncMock()

    with patch("tasks.assist.asyncpg.connect", new=AsyncMock(return_value=mock_conn)):
        with patch("tasks.assist.run_assist_pipeline", new=AsyncMock(return_value=response)):
            with patch("tasks.assist.async_session", return_value=session_factory()):
                from tasks.assist import _run_assist

                mock_task = MagicMock()
                mock_task.request.retries = 0
                mock_task.max_retries = 1

                await _run_assist(mock_task, conversation_id="42", contact_id=10)

    # Verify AssistNotification row was inserted
    async with session_factory() as verify_session:
        result = await verify_session.execute(
            select(AssistNotification).where(AssistNotification.conversation_id == "42")
        )
        rows = result.scalars().all()

    assert len(rows) == 1
    assert rows[0].conversation_id == "42"
    data = json.loads(rows[0].payload)
    assert data["sentiment"]["label"] == "positive"


# ---------------------------------------------------------------------------
# test_generate_assist_calls_pg_notify
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_calls_pg_notify(task_db):
    """_run_assist calls conn.execute with pg_notify channel 'assist_{conversation_id}' and row ID."""
    session_factory, _ = task_db
    response = _make_assist_response()
    mock_conn = AsyncMock()

    with patch("tasks.assist.asyncpg.connect", new=AsyncMock(return_value=mock_conn)):
        with patch("tasks.assist.run_assist_pipeline", new=AsyncMock(return_value=response)):
            with patch("tasks.assist.async_session", return_value=session_factory()):
                from tasks.assist import _run_assist

                mock_task = MagicMock()
                mock_task.request.retries = 0
                mock_task.max_retries = 1

                await _run_assist(mock_task, conversation_id="5", contact_id=10)

    # conn.execute should have been called with pg_notify
    assert mock_conn.execute.called
    pg_notify_calls = [
        c for c in mock_conn.execute.call_args_list
        if c.args and "pg_notify" in str(c.args[0])
    ]
    assert len(pg_notify_calls) == 1
    pg_notify_call = pg_notify_calls[0]
    assert pg_notify_call.args[1] == "assist_5"
    # row ID is a string representation of an integer
    assert pg_notify_call.args[2].isdigit()


# ---------------------------------------------------------------------------
# test_generate_assist_notifies_after_commit
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_notifies_after_commit(task_db):
    """pg_notify is called AFTER session.commit() — INSERT must be visible before NOTIFY."""
    from db.models import AssistNotification
    from sqlalchemy import select

    session_factory, _ = task_db
    response = _make_assist_response()
    mock_conn = AsyncMock()
    call_order = []

    # Track the order of commit and pg_notify calls
    original_session_factory = session_factory

    class TrackingSession:
        def __init__(self):
            self._session = original_session_factory()
            self._committed = False

        async def __aenter__(self):
            await self._session.__aenter__()
            return self

        async def __aexit__(self, *args):
            return await self._session.__aexit__(*args)

        def add(self, obj):
            return self._session.add(obj)

        async def flush(self):
            return await self._session.flush()

        async def commit(self):
            call_order.append("commit")
            return await self._session.commit()

        async def execute(self, *args, **kwargs):
            return await self._session.execute(*args, **kwargs)

        async def close(self):
            return await self._session.close()

    original_execute = mock_conn.execute

    async def tracking_execute(*args, **kwargs):
        if args and "pg_notify" in str(args[0]):
            call_order.append("pg_notify")
        return await original_execute(*args, **kwargs)

    mock_conn.execute = tracking_execute

    tracking_session = TrackingSession()

    with patch("tasks.assist.asyncpg.connect", new=AsyncMock(return_value=mock_conn)):
        with patch("tasks.assist.run_assist_pipeline", new=AsyncMock(return_value=response)):
            with patch("tasks.assist.async_session", return_value=tracking_session):
                from tasks.assist import _run_assist

                mock_task = MagicMock()
                mock_task.request.retries = 0
                mock_task.max_retries = 1

                await _run_assist(mock_task, conversation_id="7", contact_id=10)

    assert "commit" in call_order
    assert "pg_notify" in call_order
    commit_idx = call_order.index("commit")
    notify_idx = call_order.index("pg_notify")
    assert commit_idx < notify_idx, f"commit must happen before pg_notify, got order: {call_order}"


# ---------------------------------------------------------------------------
# test_generate_assist_caches_last_response
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_caches_last_response(task_db):
    """Task stores result in kv_cache at assist:last:{conversation_id} with 300s TTL."""
    from db.models import KvCache
    from sqlalchemy import select

    session_factory, _ = task_db
    response = _make_assist_response()
    mock_conn = AsyncMock()

    with patch("tasks.assist.asyncpg.connect", new=AsyncMock(return_value=mock_conn)):
        with patch("tasks.assist.run_assist_pipeline", new=AsyncMock(return_value=response)):
            with patch("tasks.assist.async_session", return_value=session_factory()):
                from tasks.assist import _run_assist

                mock_task = MagicMock()
                mock_task.request.retries = 0
                mock_task.max_retries = 1

                await _run_assist(mock_task, conversation_id="7", contact_id=20)

    # Verify the result is cached in kv_cache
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


# ---------------------------------------------------------------------------
# test_generate_assist_publishes_error_on_max_retries
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_publishes_error_on_max_retries(task_db):
    """After max retries exhausted, task inserts error notification and calls pg_notify."""
    from db.models import AssistNotification
    from sqlalchemy import select

    session_factory, _ = task_db
    mock_conn = AsyncMock()

    with patch("tasks.assist.asyncpg.connect", new=AsyncMock(return_value=mock_conn)):
        with patch(
            "tasks.assist.run_assist_pipeline",
            new=AsyncMock(side_effect=RuntimeError("Claude unavailable")),
        ):
            with patch("tasks.assist.async_session", return_value=session_factory()):
                from tasks.assist import _run_assist

                mock_task = MagicMock()
                mock_task.request.retries = 1  # at max_retries — no more retries
                mock_task.max_retries = 1

                # Should NOT raise — must handle gracefully and notify error
                await _run_assist(mock_task, conversation_id="3", contact_id=15)

    # pg_notify should have been called with an error channel
    pg_notify_calls = [
        c for c in mock_conn.execute.call_args_list
        if c.args and "pg_notify" in str(c.args[0])
    ]
    assert len(pg_notify_calls) == 1
    assert pg_notify_calls[0].args[1] == "assist_3"

    # AssistNotification should have an error payload
    async with session_factory() as verify_session:
        result = await verify_session.execute(
            select(AssistNotification).where(AssistNotification.conversation_id == "3")
        )
        rows = result.scalars().all()

    assert len(rows) == 1
    data = json.loads(rows[0].payload)
    assert data["type"] == "error"
    assert "unavailable" in data["message"].lower() or "assist" in data["message"].lower()


# ---------------------------------------------------------------------------
# test_generate_assist_accepts_string_id
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_assist_accepts_string_id(task_db):
    """_run_assist callable with conversation_id='twilio-abc123' without TypeError."""
    session_factory, _ = task_db
    response = _make_assist_response()
    mock_conn = AsyncMock()

    with patch("tasks.assist.asyncpg.connect", new=AsyncMock(return_value=mock_conn)):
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
