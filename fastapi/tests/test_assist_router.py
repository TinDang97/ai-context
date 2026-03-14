"""Tests for assist router: context card REST endpoint and ASSIST_MODE fallback."""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient, ASGITransport

from main import app
from services.assist_schemas import ContextCardResponse


# ---------------------------------------------------------------------------
# Context card REST endpoint tests
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_card():
    return ContextCardResponse(
        name="Alice Smith",
        channel_history=[{"channel": "email", "conversation_id": 7, "timestamp": "2024-01-01"}],
        inferred_tier="VIP",
        past_issue_summary="Billing issue | Account access | Refund requested | Late delivery | Wrong item",
    )


@pytest.mark.asyncio
async def test_context_card_returns_200(mock_card):
    """GET /api/v1/assist/{conversation_id}/context returns 200 with ContextCardResponse JSON."""
    with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)):
        with patch("routers.assist.get_redis_client") as mock_redis_ctx:
            fake_redis = AsyncMock()
            fake_redis.get.return_value = None  # cache miss
            fake_redis.hget = AsyncMock(return_value=None)  # no conv:meta entry
            mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_redis)
            mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            with patch("routers.assist.get_async_session") as mock_session_ctx:
                fake_session = AsyncMock()
                mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_session)
                mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                    response = await ac.get("/api/v1/assist/7/context")

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Alice Smith"
    assert data["inferred_tier"] == "VIP"
    assert "past_issue_summary" in data
    assert "channel_history" in data


@pytest.mark.asyncio
async def test_context_card_cache_hit():
    """Cache hit: Redis returns cached card without DB call."""
    card = ContextCardResponse(
        name="Bob Jones",
        channel_history=[],
        inferred_tier="Returning",
        past_issue_summary="Some old issue",
    )
    cached_json = card.model_dump_json()

    with patch("routers.assist.get_redis_client") as mock_redis_ctx:
        fake_redis = AsyncMock()
        fake_redis.get.return_value = cached_json.encode()
        mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_redis)
        mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch("routers.assist.build_context_card", new=AsyncMock()) as mock_build:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                response = await ac.get("/api/v1/assist/10/context")

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Bob Jones"
    # build_context_card should NOT have been called
    mock_build.assert_not_called()


@pytest.mark.asyncio
async def test_context_card_cache_miss(mock_card):
    """Cache miss: DB queried, result cached, card returned."""
    with patch("routers.assist.get_redis_client") as mock_redis_ctx:
        fake_redis = AsyncMock()
        fake_redis.get.return_value = None  # miss
        fake_redis.hget = AsyncMock(return_value=None)  # no conv:meta entry
        mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_redis)
        mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)) as mock_build:
            with patch("routers.assist.get_async_session") as mock_session_ctx:
                fake_session = AsyncMock()
                mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_session)
                mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                    response = await ac.get("/api/v1/assist/7/context")

    assert response.status_code == 200
    # build_context_card was called (DB query happened)
    mock_build.assert_called_once()
    # Redis SET was called to populate cache
    fake_redis.set.assert_called_once()


@pytest.mark.asyncio
async def test_context_card_cache_ttl(mock_card):
    """Cache SET uses ex=60 TTL."""
    with patch("routers.assist.get_redis_client") as mock_redis_ctx:
        fake_redis = AsyncMock()
        fake_redis.get.return_value = None
        fake_redis.hget = AsyncMock(return_value=None)  # no conv:meta entry
        mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_redis)
        mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)):
            with patch("routers.assist.get_async_session") as mock_session_ctx:
                fake_session = AsyncMock()
                mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_session)
                mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                    await ac.get("/api/v1/assist/7/context")

    # Verify SET was called with ex=60
    call_kwargs = fake_redis.set.call_args
    assert call_kwargs is not None
    # Check TTL — either positional or keyword argument
    args = call_kwargs.args if call_kwargs.args else ()
    kwargs = call_kwargs.kwargs if call_kwargs.kwargs else {}
    assert kwargs.get("ex") == 60 or (len(args) >= 3 and args[2] == 60)


# ---------------------------------------------------------------------------
# ASSIST_MODE tests
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# contact_id resolution via Redis HGET tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_context_card_resolves_contact_id(mock_card):
    """Cache miss with conv:meta present: build_context_card receives resolved contact_id=42."""
    with patch("routers.assist.get_redis_client") as mock_redis_ctx:
        fake_redis = AsyncMock()
        fake_redis.get.return_value = None  # cache miss
        fake_redis.hget = AsyncMock(return_value=b"42")  # conv:meta has contact_id=42
        mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_redis)
        mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)) as mock_build:
            with patch("routers.assist.get_async_session") as mock_session_ctx:
                fake_session = AsyncMock()
                mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_session)
                mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                    response = await ac.get("/api/v1/assist/7/context")

    assert response.status_code == 200
    # build_context_card must receive the resolved contact_id=42, NOT conversation_id=7
    mock_build.assert_called_once()
    _, call_kwargs = mock_build.call_args
    assert call_kwargs.get("contact_id") == 42


@pytest.mark.asyncio
async def test_context_card_fallback_no_meta(mock_card):
    """Cache miss with no conv:meta: build_context_card falls back to conversation_id."""
    with patch("routers.assist.get_redis_client") as mock_redis_ctx:
        fake_redis = AsyncMock()
        fake_redis.get.return_value = None  # cache miss
        fake_redis.hget = AsyncMock(return_value=None)  # no conv:meta entry
        mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_redis)
        mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)) as mock_build:
            with patch("routers.assist.get_async_session") as mock_session_ctx:
                fake_session = AsyncMock()
                mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_session)
                mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                    response = await ac.get("/api/v1/assist/7/context")

    assert response.status_code == 200
    # build_context_card must receive conversation_id as fallback (str after annotation change)
    mock_build.assert_called_once()
    _, call_kwargs = mock_build.call_args
    assert call_kwargs.get("contact_id") == "7"


# ---------------------------------------------------------------------------
# String conversation_id acceptance tests (non-numeric platform IDs)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_context_card_accepts_string_conversation_id(mock_card):
    """GET /api/v1/assist/twilio-abc123/context returns 200 (not 422) for non-numeric ID."""
    with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)):
        with patch("routers.assist.get_redis_client") as mock_redis_ctx:
            fake_redis = AsyncMock()
            fake_redis.get.return_value = None  # cache miss
            fake_redis.hget = AsyncMock(return_value=None)  # no conv:meta entry
            mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_redis)
            mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            with patch("routers.assist.get_async_session") as mock_session_ctx:
                fake_session = AsyncMock()
                mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_session)
                mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                    response = await ac.get("/api/v1/assist/twilio-abc123/context")

    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"


@pytest.mark.asyncio
async def test_stream_accepts_string_conversation_id():
    """GET /api/v1/assist/twilio-abc123/stream returns non-422 status for non-numeric ID."""
    with patch("routers.assist.assist_event_generator") as mock_gen:
        # Return a minimal async generator
        async def _fake_gen(*args, **kwargs):
            return
            yield  # make it an async generator

        mock_gen.return_value = _fake_gen()

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/assist/twilio-abc123/stream")

    assert response.status_code != 422, f"Got 422 — string conversation_id rejected by type annotation"


# ---------------------------------------------------------------------------
# ASSIST_MODE tests
# ---------------------------------------------------------------------------

def test_langflow_assist_mode_set(monkeypatch):
    """LANGFLOW_ASSIST_FLOW_ID set -> ASSIST_MODE == 'langflow'."""
    monkeypatch.setenv("LANGFLOW_ASSIST_FLOW_ID", "some-flow-id-abc123")
    # Re-evaluate the module-level constant by reimporting
    import importlib
    import services.langflow_client as lc
    importlib.reload(lc)
    assert lc.ASSIST_MODE == "langflow"


def test_langflow_assist_mode_unset(monkeypatch):
    """LANGFLOW_ASSIST_FLOW_ID unset -> ASSIST_MODE == 'anthropic'."""
    monkeypatch.delenv("LANGFLOW_ASSIST_FLOW_ID", raising=False)
    import importlib
    import services.langflow_client as lc
    importlib.reload(lc)
    assert lc.ASSIST_MODE == "anthropic"
