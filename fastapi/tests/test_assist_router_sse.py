"""Tests for assist router SSE stream endpoint.

Tests verify:
- GET /api/v1/assist/{conversation_id}/stream returns 200 with text/event-stream
- X-Accel-Buffering: no header is present on SSE endpoint
"""
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient, ASGITransport

from main import app


# ---------------------------------------------------------------------------
# test_stream_endpoint_returns_sse
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_stream_endpoint_returns_sse():
    """GET /api/v1/assist/{conversation_id}/stream returns 200 with text/event-stream."""
    async def _mock_generator(*args, **kwargs):
        yield {"data": '{"test": 1}', "event": "assist_update"}

    pg_listener_mock = MagicMock()
    pg_listener_mock.subscribe = AsyncMock(return_value=asyncio.Queue())
    pg_listener_mock.unsubscribe = AsyncMock()
    app.state.pg_listener = pg_listener_mock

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

    pg_listener_mock = MagicMock()
    pg_listener_mock.subscribe = AsyncMock(return_value=asyncio.Queue())
    pg_listener_mock.unsubscribe = AsyncMock()
    app.state.pg_listener = pg_listener_mock

    with patch("routers.assist.assist_event_generator", side_effect=_mock_generator):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            async with ac.stream("GET", "/api/v1/assist/1/stream") as response:
                assert response.headers.get("x-accel-buffering") == "no"
