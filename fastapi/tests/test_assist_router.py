"""Tests for assist router: context card REST endpoint and ASSIST_MODE fallback."""
import base64
import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

import jwt
import pytest
from httpx import AsyncClient, ASGITransport

from main import app
from services.assist_schemas import ContextCardResponse

# ---------------------------------------------------------------------------
# Auth helpers — Phase 25
# ---------------------------------------------------------------------------

_TEST_JWT_SECRET = "test-jwt-secret-minimum-32-chars-xxxxxxxxxxxxxxxx"


def _make_auth_header(*, user_role: str = "agent") -> dict:
    """Generate a valid JWT Bearer token header for the given role."""
    now = int(time.time())
    payload = {
        "sub": "test-user-uuid",
        "email": "test@example.com",
        "role": "authenticated",
        "aud": "authenticated",
        "iat": now,
        "exp": now + 3600,
        "app_metadata": {"user_role": user_role},
    }
    token = jwt.encode(payload, _TEST_JWT_SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


def _make_session_cookie() -> dict:
    """Generate a valid Supabase session cookie for SSE auth.

    Returns a dict suitable for use as httpx cookies parameter.
    Cookie value: base64url-encoded JSON with access_token.
    """
    now = int(time.time())
    access_token_payload = {
        "sub": "test-user-uuid",
        "email": "test@example.com",
        "role": "authenticated",
        "aud": "authenticated",
        "iat": now,
        "exp": now + 3600,
        "app_metadata": {"user_role": "agent"},
    }
    access_token = jwt.encode(access_token_payload, _TEST_JWT_SECRET, algorithm="HS256")
    session_data = json.dumps({"access_token": access_token, "refresh_token": "refresh-xyz"})
    encoded = base64.urlsafe_b64encode(session_data.encode()).decode().rstrip("=")
    # Default cookie name from Settings default
    return {"sb-localhost-auth-token": encoded}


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
async def test_context_card_returns_200(mock_card, db_session):
    """GET /api/v1/assist/{conversation_id}/context returns 200 with ContextCardResponse JSON."""
    from db.models import ConversationMeta

    # Seed ConversationMeta so endpoint can resolve contact_id
    db_session.add(ConversationMeta(
        conversation_id="7",
        contact_id="42",
        channel="email",
    ))
    await db_session.commit()

    with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)):
        with patch("routers.assist.get_async_session") as mock_session_ctx:
            mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=db_session)
            mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                response = await ac.get("/api/v1/assist/7/context", headers=_make_auth_header())

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Alice Smith"
    assert data["inferred_tier"] == "VIP"
    assert "past_issue_summary" in data
    assert "channel_history" in data


@pytest.mark.asyncio
async def test_context_card_cache_hit(db_session):
    """Cache hit: kv_cache has a cached card without DB call to build_context_card."""
    from db.models import KvCache

    card = ContextCardResponse(
        name="Bob Jones",
        channel_history=[],
        inferred_tier="Returning",
        past_issue_summary="Some old issue",
    )
    cached_json = card.model_dump_json()

    # Seed the kv_cache with the pre-cached card
    db_session.add(KvCache(
        key="assist:card:10",
        value=cached_json,
        expires_at=None,
    ))
    await db_session.commit()

    with patch("routers.assist.get_async_session") as mock_session_ctx:
        mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=db_session)
        mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch("routers.assist.build_context_card", new=AsyncMock()) as mock_build:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                response = await ac.get("/api/v1/assist/10/context", headers=_make_auth_header())

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Bob Jones"
    # build_context_card should NOT have been called
    mock_build.assert_not_called()


@pytest.mark.asyncio
async def test_context_card_cache_miss(mock_card, db_session):
    """Cache miss: DB queried, result cached, card returned."""
    from db.models import ConversationMeta, KvCache
    from sqlalchemy import select

    # No kv_cache entry — cache miss
    db_session.add(ConversationMeta(
        conversation_id="7",
        contact_id="42",
        channel="email",
    ))
    await db_session.commit()

    with patch("routers.assist.get_async_session") as mock_session_ctx:
        mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=db_session)
        mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)) as mock_build:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                response = await ac.get("/api/v1/assist/7/context", headers=_make_auth_header())

    assert response.status_code == 200
    # build_context_card was called (DB query happened)
    mock_build.assert_called_once()

    # kv_cache row should now exist
    result = await db_session.execute(
        select(KvCache.value).where(KvCache.key == "assist:card:7")
    )
    cached_value = result.scalar_one_or_none()
    assert cached_value is not None


@pytest.mark.asyncio
async def test_context_card_cache_ttl(mock_card, db_session):
    """Cache SET uses ttl_seconds=60."""
    from db.models import ConversationMeta, KvCache
    from sqlalchemy import select
    from datetime import datetime, timezone

    db_session.add(ConversationMeta(
        conversation_id="7",
        contact_id="42",
        channel="email",
    ))
    await db_session.commit()

    with patch("routers.assist.get_async_session") as mock_session_ctx:
        mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=db_session)
        mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                await ac.get("/api/v1/assist/7/context", headers=_make_auth_header())

    # Verify the kv_cache entry has an expires_at ~60s from now
    result = await db_session.execute(
        select(KvCache.expires_at).where(KvCache.key == "assist:card:7")
    )
    expires_at = result.scalar_one_or_none()
    assert expires_at is not None
    # expires_at should be approximately 60 seconds from now
    now = datetime.now(timezone.utc)
    # SQLite returns naive datetimes — make timezone-aware for comparison
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    delta = expires_at - now
    assert 55 <= delta.total_seconds() <= 65, f"Expected ~60s TTL, got {delta.total_seconds()}s"


# ---------------------------------------------------------------------------
# contact_id resolution via ConversationMeta tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_context_card_resolves_contact_id(mock_card, db_session):
    """Cache miss with ConversationMeta present: build_context_card receives resolved contact_id=42."""
    from db.models import ConversationMeta

    db_session.add(ConversationMeta(
        conversation_id="7",
        contact_id="42",
        channel="email",
    ))
    await db_session.commit()

    with patch("routers.assist.get_async_session") as mock_session_ctx:
        mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=db_session)
        mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)) as mock_build:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                response = await ac.get("/api/v1/assist/7/context", headers=_make_auth_header())

    assert response.status_code == 200
    # build_context_card must receive the resolved contact_id=42
    mock_build.assert_called_once()
    _, call_kwargs = mock_build.call_args
    assert call_kwargs.get("contact_id") == 42


@pytest.mark.asyncio
async def test_context_card_fallback_no_meta(mock_card, db_session):
    """Cache miss with no ConversationMeta: build_context_card falls back to conversation_id."""
    # No ConversationMeta row for this conversation
    with patch("routers.assist.get_async_session") as mock_session_ctx:
        mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=db_session)
        mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)) as mock_build:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                response = await ac.get("/api/v1/assist/7/context", headers=_make_auth_header())

    assert response.status_code == 200
    # build_context_card must receive conversation_id as fallback
    mock_build.assert_called_once()
    _, call_kwargs = mock_build.call_args
    # Falls back to conversation_id "7" (string from URL path)
    assert call_kwargs.get("contact_id") == "7"


# ---------------------------------------------------------------------------
# String conversation_id acceptance tests (non-numeric platform IDs)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_context_card_accepts_string_conversation_id(mock_card, db_session):
    """GET /api/v1/assist/twilio-abc123/context returns 200 (not 422) for non-numeric ID."""
    with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)):
        with patch("routers.assist.get_async_session") as mock_session_ctx:
            mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=db_session)
            mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                response = await ac.get("/api/v1/assist/twilio-abc123/context", headers=_make_auth_header())

    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"


@pytest.mark.asyncio
async def test_stream_accepts_string_conversation_id():
    """GET /api/v1/assist/twilio-abc123/stream returns non-422 status for non-numeric ID.

    RBAC-07: SSE stream requires valid Supabase session cookie (not Bearer token).
    """
    from unittest.mock import MagicMock, AsyncMock
    import asyncio

    pg_listener_mock = MagicMock()
    pg_listener_mock.subscribe = AsyncMock(return_value=asyncio.Queue())
    pg_listener_mock.unsubscribe = AsyncMock()
    app.state.pg_listener = pg_listener_mock

    with patch("routers.assist.assist_event_generator") as mock_gen:
        # Return a minimal async generator
        async def _fake_gen(*args, **kwargs):
            return
            yield  # make it an async generator

        mock_gen.return_value = _fake_gen()

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get(
                "/api/v1/assist/twilio-abc123/stream",
                cookies=_make_session_cookie(),
            )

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
    """LANGFLOW_ASSIST_FLOW_ID unset -> ASSIST_MODE == 'gemini'."""
    monkeypatch.delenv("LANGFLOW_ASSIST_FLOW_ID", raising=False)
    import importlib
    import services.langflow_client as lc
    importlib.reload(lc)
    assert lc.ASSIST_MODE == "gemini"


# ---------------------------------------------------------------------------
# Refresh endpoint tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_refresh_returns_202_with_meta(db_session):
    """POST /api/v1/assist/7/refresh with ConversationMeta: returns 202, contact_id=42 (int)."""
    from db.models import ConversationMeta
    from unittest.mock import AsyncMock, MagicMock, patch

    db_session.add(ConversationMeta(
        conversation_id="7",
        contact_id="42",
        channel="email",
    ))
    await db_session.commit()

    mock_generate = MagicMock()
    mock_generate.defer_async = AsyncMock()

    with patch("routers.assist.generate_assist", mock_generate):
        with patch("routers.assist.get_async_session") as mock_session_ctx:
            mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=db_session)
            mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                response = await ac.post("/api/v1/assist/7/refresh", headers=_make_auth_header())

    assert response.status_code == 202

    mock_generate.defer_async.assert_awaited_once()
    call_kwargs = mock_generate.defer_async.call_args.kwargs
    assert call_kwargs["conversation_id"] == "7"
    assert call_kwargs["contact_id"] == 42  # Must be int, not string "42"
    assert isinstance(call_kwargs["contact_id"], int), (
        f"contact_id must be int, got {type(call_kwargs['contact_id'])}"
    )


@pytest.mark.asyncio
async def test_refresh_returns_202_no_meta_fallback(db_session):
    """POST /api/v1/assist/7/refresh with no ConversationMeta: returns 202, contact_id=0 (int)."""
    from unittest.mock import AsyncMock, MagicMock, patch

    # No ConversationMeta inserted — fallback to contact_id=0
    mock_generate = MagicMock()
    mock_generate.defer_async = AsyncMock()

    with patch("routers.assist.generate_assist", mock_generate):
        with patch("routers.assist.get_async_session") as mock_session_ctx:
            mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=db_session)
            mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                response = await ac.post("/api/v1/assist/7/refresh", headers=_make_auth_header())

    assert response.status_code == 202

    mock_generate.defer_async.assert_awaited_once()
    call_kwargs = mock_generate.defer_async.call_args.kwargs
    assert call_kwargs["conversation_id"] == "7"
    assert call_kwargs["contact_id"] == 0  # Must be int zero, not string "0"
    assert isinstance(call_kwargs["contact_id"], int), (
        f"contact_id must be int zero, got {type(call_kwargs['contact_id'])}: {call_kwargs['contact_id']!r}"
    )


# ---------------------------------------------------------------------------
# Tests: RBAC-04 / RBAC-07 — unauthenticated requests return 401
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_context_card_without_token_returns_401():
    """GET /api/v1/assist/{id}/context without JWT returns 401 MISSING_TOKEN.

    RBAC-04: All dashboard endpoints require valid JWT.
    """
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/assist/7/context")

    assert response.status_code == 401
    assert response.json()["message"] == "MISSING_TOKEN"


@pytest.mark.asyncio
async def test_refresh_without_token_returns_401():
    """POST /api/v1/assist/{id}/refresh without JWT returns 401 MISSING_TOKEN.

    RBAC-04: All dashboard endpoints require valid JWT.
    """
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.post("/api/v1/assist/7/refresh")

    assert response.status_code == 401
    assert response.json()["message"] == "MISSING_TOKEN"


@pytest.mark.asyncio
async def test_stream_without_cookie_returns_401():
    """GET /api/v1/assist/{id}/stream without session cookie returns 401 SSE_AUTH_REQUIRED.

    RBAC-07: SSE stream uses cookie-based auth (EventSource cannot send Authorization headers).
    """
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/assist/7/stream")

    assert response.status_code == 401
    assert response.json()["message"] == "SSE_AUTH_REQUIRED"
