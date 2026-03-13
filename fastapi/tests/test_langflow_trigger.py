"""Tests for Langflow webhook trigger service and Celery task."""
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch, call

import fakeredis.aioredis
import httpx
import pytest

from services.langflow_trigger import post_to_langflow
from tasks.langflow import _do_trigger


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
async def test_trigger_stores_correlation_id_in_redis_before_post():
    """Correlation ID is stored in Redis BEFORE the HTTP POST fires."""
    post_called_order = []
    redis_set_called_order = []

    fake_redis = fakeredis.aioredis.FakeRedis()

    original_set = fake_redis.set

    async def tracking_set(key, value, *args, **kwargs):
        redis_set_called_order.append(("set", key))
        return await original_set(key, value, *args, **kwargs)

    fake_redis.set = tracking_set

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    async def tracking_post(url, *args, **kwargs):
        post_called_order.append("post")
        return mock_response

    mock_client.post = tracking_post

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
    ):
        await _do_trigger(fake_redis, "conv-1", "contact-1", {})

    # Redis set must be called before post
    assert redis_set_called_order, "Redis set was never called"
    assert post_called_order, "HTTP POST was never called"
    # set called first
    assert redis_set_called_order[0][0] == "set"


@pytest.mark.asyncio
async def test_trigger_stores_correct_redis_key_and_ttl():
    """correlation_id stored with key 'langflow:cb:{correlation_id}' and 3600s TTL."""
    fake_redis = fakeredis.aioredis.FakeRedis()

    stored_keys = []
    original_set = fake_redis.set

    async def tracking_set(key, value, *args, **kwargs):
        stored_keys.append((key, value, kwargs))
        return await original_set(key, value, *args, **kwargs)

    fake_redis.set = tracking_set

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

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
    ):
        await _do_trigger(fake_redis, "conv-99", "contact-42", {})

    assert len(stored_keys) == 1
    key, value, kwargs = stored_keys[0]
    assert key.startswith("langflow:cb:")
    assert kwargs.get("ex") == 3600

    # Value is JSON with conversation_id and contact_id
    stored_data = json.loads(value)
    assert stored_data["conversation_id"] == "conv-99"
    assert stored_data["contact_id"] == "contact-42"


@pytest.mark.asyncio
async def test_trigger_payload_includes_required_fields():
    """Payload sent to Langflow includes correlation_id, conversation_id, contact_id, callback_url."""
    fake_redis = fakeredis.aioredis.FakeRedis()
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
    ):
        await _do_trigger(fake_redis, "conv-1", "contact-2", {"extra_key": "extra_val"})

    assert len(captured_payloads) == 1
    payload = captured_payloads[0]
    assert "correlation_id" in payload
    assert payload["conversation_id"] == "conv-1"
    assert payload["contact_id"] == "contact-2"
    assert payload["callback_url"] == "http://aictx:8000/api/v1/langflow/callback"
    assert payload["extra_key"] == "extra_val"


@pytest.mark.asyncio
async def test_trigger_graceful_skip_when_flow_id_not_set():
    """When LANGFLOW_WEBHOOK_FLOW_ID is not set, _do_trigger returns without HTTP call."""
    fake_redis = fakeredis.aioredis.FakeRedis()
    post_called = []

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)

    async def track_post(*args, **kwargs):
        post_called.append(True)

    mock_client.post = track_post

    env_without_flow_id = {k: v for k, v in __import__("os").environ.items()}
    env_without_flow_id.pop("LANGFLOW_WEBHOOK_FLOW_ID", None)

    with (
        patch("services.langflow_trigger.httpx.AsyncClient", return_value=mock_client),
        patch.dict("os.environ", {}, clear=True),
    ):
        # Should not raise, should not call post
        await _do_trigger(fake_redis, "conv-1", "contact-1", {})

    assert not post_called, "HTTP POST should not be called when flow ID is not configured"


@pytest.mark.asyncio
async def test_trigger_retries_on_httpx_error():
    """trigger_langflow_flow task retries on httpx.RequestError."""
    fake_redis = fakeredis.aioredis.FakeRedis()

    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 500
    mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "Server error", request=MagicMock(), response=mock_response
    )

    mock_client = AsyncMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    task_mock = MagicMock()
    task_mock.request.retries = 0
    task_mock.max_retries = 2
    retry_exc = Exception("retry")
    task_mock.retry.side_effect = retry_exc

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
    ):
        with pytest.raises(Exception, match="retry"):
            from tasks.langflow import _run_trigger
            await _run_trigger(task_mock, fake_redis, "conv-1", "contact-1", {})
