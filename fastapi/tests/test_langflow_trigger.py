"""Tests for Langflow webhook trigger service and Procrastinate task."""
import asyncio
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from db.models import Base, LangflowCorrelation
from services.langflow_trigger import post_to_langflow
from tasks.langflow import _do_trigger


# ---------------------------------------------------------------------------
# In-memory DB fixture for langflow correlation tests
# ---------------------------------------------------------------------------


@pytest.fixture
async def db_session():
    """Async SQLite in-memory session with tables created."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as s:
        yield s

    await engine.dispose()


@pytest.fixture
async def db_session_factory():
    """Provide an async session factory for tasks."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    yield session_factory
    await engine.dispose()


# ---------------------------------------------------------------------------
# post_to_langflow tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_post_to_langflow_posts_to_correct_url():
    """post_to_langflow POSTs to LANGFLOW_API_URL/api/v1/webhook/{flow_id}."""
    flow_id = "test-flow-abc"
    api_url = "http://langflow:7860"
    api_key = "test-key"
    payload = {"correlation_id": "abc123", "conversation_id": "1", "contact_id": "2"}

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    with patch("services.langflow_trigger.httpx.AsyncClient", return_value=mock_client):
        await post_to_langflow(flow_id, payload, api_url, api_key)

    mock_client.post.assert_called_once()
    call_args = mock_client.post.call_args
    assert call_args[0][0] == f"{api_url}/api/v1/webhook/{flow_id}"
    assert call_args[1]["json"] == payload


@pytest.mark.asyncio
async def test_post_to_langflow_sends_x_api_key_header():
    """post_to_langflow includes x-api-key header when api_key is set."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    with patch("services.langflow_trigger.httpx.AsyncClient", return_value=mock_client):
        await post_to_langflow("flow-1", {}, "http://langflow:7860", "my-api-key")

    call_args = mock_client.post.call_args
    assert call_args[1]["headers"] == {"x-api-key": "my-api-key"}


@pytest.mark.asyncio
async def test_post_to_langflow_no_header_when_no_api_key():
    """post_to_langflow omits x-api-key header when api_key is empty string."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    with patch("services.langflow_trigger.httpx.AsyncClient", return_value=mock_client):
        await post_to_langflow("flow-1", {}, "http://langflow:7860", "")

    call_args = mock_client.post.call_args
    assert call_args[1]["headers"] == {}


# ---------------------------------------------------------------------------
# _do_trigger (inner async function of trigger_langflow_flow task) tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_trigger_stores_correlation_id_in_db_before_post(db_session_factory):
    """Correlation ID is stored in langflow_correlation table BEFORE the HTTP POST fires."""
    db_insert_called_order = []
    post_called_order = []

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    async def tracking_post(url, *args, **kwargs):
        post_called_order.append("post")
        return mock_response

    mock_client.post = tracking_post

    # Intercept async_session to track when DB insert happens
    original_factory = db_session_factory

    class TrackingFactory:
        def __call__(self):
            return self

        async def __aenter__(self):
            self._session = original_factory()
            self._actual = await self._session.__aenter__()
            return _TrackingSession(self._actual, db_insert_called_order)

        async def __aexit__(self, *args):
            return await self._session.__aexit__(*args)

    class _TrackingSession:
        def __init__(self, session, order_list):
            self._session = session
            self._order = order_list

        def add(self, obj):
            if isinstance(obj, LangflowCorrelation):
                self._order.append("db_insert")
            return self._session.add(obj)

        async def commit(self):
            return await self._session.commit()

        def __getattr__(self, name):
            return getattr(self._session, name)

    with (
        patch("services.langflow_trigger.httpx.AsyncClient", return_value=mock_client),
        patch.dict(
            "os.environ",
            {
                "LANGFLOW_WEBHOOK_FLOW_ID": "flow-123",
                "LANGFLOW_API_URL": "http://langflow:7860",
                "LANGFLOW_API_KEY": "key",
            },
        ),
        patch("tasks.langflow.async_session", TrackingFactory()),
    ):
        await _do_trigger("conv-1", "contact-1", {})

    # DB insert must be called before post
    assert db_insert_called_order, "DB insert was never called"
    assert post_called_order, "HTTP POST was never called"
    assert db_insert_called_order[0] == "db_insert"


@pytest.mark.asyncio
async def test_trigger_stores_correct_db_row(db_session_factory):
    """correlation_id stored in langflow_correlation with correct conversation_id, contact_id, and TTL."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    before = datetime.now(timezone.utc)

    with (
        patch("services.langflow_trigger.httpx.AsyncClient", return_value=mock_client),
        patch.dict(
            "os.environ",
            {
                "LANGFLOW_WEBHOOK_FLOW_ID": "flow-123",
                "LANGFLOW_API_URL": "http://langflow:7860",
                "LANGFLOW_API_KEY": "",
            },
        ),
        patch("tasks.langflow.async_session", db_session_factory),
    ):
        await _do_trigger("conv-99", "contact-42", {})

    # Read the stored row from DB
    async with db_session_factory() as session:
        result = await session.execute(select(LangflowCorrelation))
        rows = result.scalars().all()

    assert len(rows) == 1, f"Expected 1 LangflowCorrelation row, got {len(rows)}"
    row = rows[0]
    assert row.conversation_id == "conv-99"
    assert row.contact_id == "contact-42"

    # expires_at should be ~1h from now (3600s = 1 hour)
    expected_expiry = before + timedelta(seconds=3600)
    row_expiry = row.expires_at.replace(tzinfo=None) if row.expires_at.tzinfo is None else row.expires_at
    expected_naive = expected_expiry.replace(tzinfo=None)
    assert abs((row_expiry - expected_naive).total_seconds()) < 5


@pytest.mark.asyncio
async def test_trigger_payload_includes_required_fields(db_session_factory):
    """Payload sent to Langflow includes correlation_id, conversation_id, contact_id, callback_url."""
    captured_payloads = []

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    async def capture_post(url, *args, **kwargs):
        captured_payloads.append(kwargs.get("json", {}))
        return mock_response

    mock_client.post = capture_post

    with (
        patch("services.langflow_trigger.httpx.AsyncClient", return_value=mock_client),
        patch.dict(
            "os.environ",
            {
                "LANGFLOW_WEBHOOK_FLOW_ID": "flow-xyz",
                "LANGFLOW_API_URL": "http://langflow:7860",
                "LANGFLOW_API_KEY": "",
                "AICTX_CALLBACK_URL": "http://aictx:8000/api/v1/langflow/callback",
            },
        ),
        patch("tasks.langflow.async_session", db_session_factory),
    ):
        await _do_trigger("conv-1", "contact-2", {"extra_key": "extra_val"})

    assert len(captured_payloads) == 1
    payload = captured_payloads[0]
    assert "correlation_id" in payload
    assert payload["conversation_id"] == "conv-1"
    assert payload["contact_id"] == "contact-2"
    assert payload["callback_url"] == "http://aictx:8000/api/v1/langflow/callback"
    assert payload["extra_key"] == "extra_val"


@pytest.mark.asyncio
async def test_trigger_graceful_skip_when_flow_id_not_set(db_session_factory):
    """When LANGFLOW_WEBHOOK_FLOW_ID is not set, _do_trigger returns without HTTP call."""
    post_called = []

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    async def track_post(*args, **kwargs):
        post_called.append(True)

    mock_client.post = track_post

    with (
        patch("services.langflow_trigger.httpx.AsyncClient", return_value=mock_client),
        patch.dict("os.environ", {}, clear=True),
        patch("tasks.langflow.async_session", db_session_factory),
    ):
        await _do_trigger("conv-1", "contact-1", {})

    assert not post_called, "HTTP POST should not be called when flow ID is not configured"


@pytest.mark.asyncio
async def test_trigger_retries_on_httpx_error(db_session_factory):
    """trigger_langflow_flow task schedules a retry via defer_async on failure."""
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 500
    mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "Server error", request=MagicMock(), response=mock_response
    )

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    # Mock the chained API: task.configure(schedule_in=...).defer_async(...)
    mock_configure_result = MagicMock()
    mock_configure_result.defer_async = AsyncMock(return_value=None)

    with (
        patch("services.langflow_trigger.httpx.AsyncClient", return_value=mock_client),
        patch.dict(
            "os.environ",
            {
                "LANGFLOW_WEBHOOK_FLOW_ID": "flow-123",
                "LANGFLOW_API_URL": "http://langflow:7860",
                "LANGFLOW_API_KEY": "",
            },
        ),
        patch("tasks.langflow.async_session", db_session_factory),
        patch("tasks.langflow.trigger_langflow_flow") as mock_task,
    ):
        mock_task.configure = MagicMock(return_value=mock_configure_result)
        from tasks.langflow import _run_trigger
        # retry_count=0 → should schedule a retry, not raise
        await _run_trigger(None, "conv-1", "contact-1", {})

    # Verify configure + defer_async were called with retry_count=1 (incremented)
    mock_task.configure.assert_called_once()
    configure_kwargs = mock_task.configure.call_args.kwargs
    assert "schedule_in" in configure_kwargs
    mock_configure_result.defer_async.assert_called_once()
    call_kwargs = mock_configure_result.defer_async.call_args.kwargs
    assert call_kwargs["retry_count"] == 1
    assert call_kwargs["conversation_id"] == "conv-1"
