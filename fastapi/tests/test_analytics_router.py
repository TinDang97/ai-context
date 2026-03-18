"""Tests for analytics router: GET /api/v1/analytics endpoint.

Uses unittest.mock.patch to avoid SQLite jsonb_array_elements incompatibility
(PostgreSQL-only function). Per research Pitfall 1: mock async_session directly
rather than executing real SQL against the SQLite test DB.
"""
import time
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import jwt
import pytest
from httpx import AsyncClient, ASGITransport

from main import app

# ---------------------------------------------------------------------------
# Auth helpers — Phase 25
# ---------------------------------------------------------------------------

_TEST_JWT_SECRET = "test-jwt-secret-minimum-32-chars-xxxxxxxxxxxxxxxx"


def _make_auth_header(*, user_role: str = "manager") -> dict:
    """Generate a valid JWT Bearer token header for the given role.

    Defaults to 'manager' since analytics endpoints require require_manager.
    """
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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_mock_session(volume_rows: list, sentiment_rows: list):
    """Build a mock async_session context manager returning pre-built result rows."""
    mock_session = AsyncMock()
    mock_session.execute.side_effect = [
        MagicMock(all=lambda: volume_rows),
        MagicMock(all=lambda: sentiment_rows),
    ]
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = mock_session
    mock_ctx.__aexit__.return_value = None
    return mock_ctx


# ---------------------------------------------------------------------------
# Tests: 7d range
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_analytics_7d_returns_200_with_8_element_arrays():
    """GET /api/v1/analytics?range=7d returns 200 with 8-element volume and sentiment arrays."""
    with patch("routers.analytics.async_session") as mock_session_cls:
        mock_session_cls.return_value = _make_mock_session([], [])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics?range=7d", headers=_make_auth_header())

    assert response.status_code == 200
    body = response.json()
    assert body["range"] == "7d"
    assert len(body["volume"]) == 8   # 7 days + today = 8 elements
    assert len(body["sentiment"]) == 8


@pytest.mark.asyncio
async def test_get_analytics_7d_volume_items_have_correct_fields():
    """Volume items for 7d have date, chat, email, voice, other fields."""
    with patch("routers.analytics.async_session") as mock_session_cls:
        mock_session_cls.return_value = _make_mock_session([], [])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics?range=7d", headers=_make_auth_header())

    body = response.json()
    for item in body["volume"]:
        assert "date" in item
        assert "chat" in item
        assert "email" in item
        assert "voice" in item
        assert "other" in item


@pytest.mark.asyncio
async def test_get_analytics_7d_sentiment_items_have_correct_fields():
    """Sentiment items for 7d have date, positive, neutral, negative, frustrated fields."""
    with patch("routers.analytics.async_session") as mock_session_cls:
        mock_session_cls.return_value = _make_mock_session([], [])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics?range=7d", headers=_make_auth_header())

    body = response.json()
    for item in body["sentiment"]:
        assert "date" in item
        assert "positive" in item
        assert "neutral" in item
        assert "negative" in item
        assert "frustrated" in item


# ---------------------------------------------------------------------------
# Tests: 30d range
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_analytics_30d_returns_31_element_arrays():
    """GET /api/v1/analytics?range=30d returns 200 with 31-element volume and sentiment arrays."""
    with patch("routers.analytics.async_session") as mock_session_cls:
        mock_session_cls.return_value = _make_mock_session([], [])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics?range=30d", headers=_make_auth_header())

    assert response.status_code == 200
    body = response.json()
    assert body["range"] == "30d"
    assert len(body["volume"]) == 31   # 30 days + today = 31 elements
    assert len(body["sentiment"]) == 31


# ---------------------------------------------------------------------------
# Tests: empty database / no data rows
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_empty_database_returns_200_with_all_zero_data():
    """Empty database (no profiles) returns 200 with all-zero data points."""
    with patch("routers.analytics.async_session") as mock_session_cls:
        mock_session_cls.return_value = _make_mock_session([], [])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics?range=7d", headers=_make_auth_header())

    assert response.status_code == 200
    body = response.json()
    # All numeric fields should be zero
    for item in body["volume"]:
        assert item["chat"] == 0
        assert item["email"] == 0
        assert item["voice"] == 0
        assert item["other"] == 0
    for item in body["sentiment"]:
        assert item["positive"] == 0
        assert item["neutral"] == 0
        assert item["negative"] == 0
        assert item["frustrated"] == 0


# ---------------------------------------------------------------------------
# Tests: volume aggregation with channel normalization
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_volume_data_aggregates_channel_history_by_day_and_channel():
    """Volume data correctly counts channel_history entries per day/channel."""
    today = date.today()
    today_str = today.isoformat()

    volume_rows = [
        (today, "Channel::Email", 3),
        (today, "Channel::WebWidget", 5),
        (today, "api", 2),
        (today, "Channel::Voice", 1),
    ]

    with patch("routers.analytics.async_session") as mock_session_cls:
        mock_session_cls.return_value = _make_mock_session(volume_rows, [])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics?range=7d", headers=_make_auth_header())

    assert response.status_code == 200
    body = response.json()

    # Find today's data point
    today_point = next((p for p in body["volume"] if p["date"] == today_str), None)
    assert today_point is not None, f"Today ({today_str}) not found in volume array"

    # Channel::Email -> email: 3
    assert today_point["email"] == 3
    # Channel::WebWidget -> chat: 5; api -> chat: 2 => total chat = 7
    assert today_point["chat"] == 7
    # Channel::Voice -> voice: 1
    assert today_point["voice"] == 1
    # other: 0
    assert today_point["other"] == 0


# ---------------------------------------------------------------------------
# Tests: sentiment aggregation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sentiment_data_aggregates_profiles_by_last_seen_and_label():
    """Sentiment data correctly counts profiles grouped by last_seen date and sentiment label."""
    today = date.today()
    today_str = today.isoformat()

    sentiment_rows = [
        (today, "positive", 4),
        (today, "neutral", 2),
        (today, "negative", 1),
        (today, "frustrated", 3),
    ]

    with patch("routers.analytics.async_session") as mock_session_cls:
        mock_session_cls.return_value = _make_mock_session([], sentiment_rows)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics?range=7d", headers=_make_auth_header())

    assert response.status_code == 200
    body = response.json()

    today_point = next((p for p in body["sentiment"] if p["date"] == today_str), None)
    assert today_point is not None, f"Today ({today_str}) not found in sentiment array"

    assert today_point["positive"] == 4
    assert today_point["neutral"] == 2
    assert today_point["negative"] == 1
    assert today_point["frustrated"] == 3


# ---------------------------------------------------------------------------
# Tests: _normalize_channel helper directly
# ---------------------------------------------------------------------------


def test_normalize_channel_email_variants():
    """Channel::Email and 'email' both normalize to 'email'."""
    from routers.analytics import _normalize_channel
    assert _normalize_channel("Channel::Email") == "email"
    assert _normalize_channel("email") == "email"
    assert _normalize_channel("CHANNEL::EMAIL") == "email"


def test_normalize_channel_chat_variants():
    """Channel::WebWidget, api, chat all normalize to 'chat'."""
    from routers.analytics import _normalize_channel
    assert _normalize_channel("Channel::WebWidget") == "chat"
    assert _normalize_channel("api") == "chat"
    assert _normalize_channel("chat") == "chat"
    assert _normalize_channel("web_chat") == "chat"


def test_normalize_channel_voice_variants():
    """Channel::Voice and 'audio' normalize to 'voice'."""
    from routers.analytics import _normalize_channel
    assert _normalize_channel("Channel::Voice") == "voice"
    assert _normalize_channel("voice") == "voice"
    assert _normalize_channel("audio") == "voice"


def test_normalize_channel_unknown_maps_to_other():
    """Unknown channel strings normalize to 'other'."""
    from routers.analytics import _normalize_channel
    assert _normalize_channel("unknown_platform") == "other"
    assert _normalize_channel("") == "other"
    assert _normalize_channel("sms") == "other"


# ---------------------------------------------------------------------------
# Tests: _build_response helper directly
# ---------------------------------------------------------------------------


def test_build_response_7d_generates_8_dates():
    """_build_response for 7d generates exactly 8 date entries (cutoff to today inclusive)."""
    from datetime import datetime, timezone, timedelta
    from routers.analytics import _build_response

    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    result = _build_response("7d", 7, cutoff, [], [])

    assert result.range == "7d"
    assert len(result.volume) == 8
    assert len(result.sentiment) == 8


def test_build_response_30d_generates_31_dates():
    """_build_response for 30d generates exactly 31 date entries."""
    from datetime import datetime, timezone, timedelta
    from routers.analytics import _build_response

    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    result = _build_response("30d", 30, cutoff, [], [])

    assert len(result.volume) == 31
    assert len(result.sentiment) == 31


def test_build_response_volume_aggregates_same_day_same_channel():
    """_build_response correctly aggregates multiple rows for same day/channel."""
    from datetime import datetime, timezone, timedelta
    from routers.analytics import _build_response

    today = date.today()
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)

    volume_rows = [
        (today, "chat", 3),
        (today, "chat", 2),  # Same day, same channel — should sum to 5
    ]

    result = _build_response("7d", 7, cutoff, volume_rows, [])
    today_str = today.isoformat()
    today_point = next(p for p in result.volume if p.date == today_str)
    assert today_point.chat == 5


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/analytics/summary endpoint
# ---------------------------------------------------------------------------


def _make_summary_mock_session(kpi_rows, top_issues_rows):
    """Build a mock async_session for summary endpoint (2 execute calls)."""
    mock_session = AsyncMock()
    mock_session.execute.side_effect = [
        MagicMock(all=lambda: kpi_rows),
        MagicMock(all=lambda: top_issues_rows),
    ]
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = mock_session
    mock_ctx.__aexit__.return_value = None
    return mock_ctx


def _make_escalations_mock_session(escalation_rows):
    """Build a mock async_session for escalations endpoint (1 execute call)."""
    mock_session = AsyncMock()
    mock_session.execute.return_value = MagicMock(all=lambda: escalation_rows)
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = mock_session
    mock_ctx.__aexit__.return_value = None
    return mock_ctx


@pytest.mark.asyncio
async def test_summary_returns_kpi_fields():
    """GET /api/v1/analytics/summary returns total_today, frustrated_count, negative_or_frustrated_count."""
    # 3 profiles: 1 frustrated, 1 negative, 1 positive (last_seen=today)
    kpi_rows = [
        ("frustrated", 1),
        ("negative", 1),
        ("positive", 1),
    ]
    with patch("routers.analytics.async_session") as mock_cls:
        mock_cls.return_value = _make_summary_mock_session(kpi_rows, [])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics/summary", headers=_make_auth_header())

    assert response.status_code == 200
    body = response.json()
    kpi = body["kpi"]
    assert kpi["total_today"] == 3
    assert kpi["frustrated_count"] == 1
    assert kpi["negative_or_frustrated_count"] == 2


@pytest.mark.asyncio
async def test_summary_returns_top_issues():
    """GET /api/v1/analytics/summary top_issues returns categories ordered by frequency desc."""
    kpi_rows = [("positive", 5)]
    top_issues_rows = [
        ("billing", 2),
        ("shipping", 2),
        ("login", 1),
    ]
    with patch("routers.analytics.async_session") as mock_cls:
        mock_cls.return_value = _make_summary_mock_session(kpi_rows, top_issues_rows)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics/summary", headers=_make_auth_header())

    assert response.status_code == 200
    body = response.json()
    issues = body["top_issues"]
    assert len(issues) == 3
    assert issues[0]["issue_category"] == "billing"
    assert issues[0]["frequency"] == 2
    assert issues[1]["issue_category"] == "shipping"
    assert issues[1]["frequency"] == 2
    assert issues[2]["issue_category"] == "login"
    assert issues[2]["frequency"] == 1


@pytest.mark.asyncio
async def test_summary_zero_division():
    """GET /api/v1/analytics/summary returns zero counts when no profiles today."""
    with patch("routers.analytics.async_session") as mock_cls:
        mock_cls.return_value = _make_summary_mock_session([], [])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics/summary", headers=_make_auth_header())

    assert response.status_code == 200
    body = response.json()
    kpi = body["kpi"]
    assert kpi["total_today"] == 0
    assert kpi["frustrated_count"] == 0
    assert kpi["negative_or_frustrated_count"] == 0


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/analytics/escalations endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_escalations_returns_sorted_by_intensity():
    """GET /api/v1/analytics/escalations returns frustrated items sorted by intensity desc."""
    import json

    escalation_rows = [
        ("conv-1", "Alice", "email", json.dumps({"sentiment": {"label": "frustrated", "intensity": 0.9, "trend": "escalating"}})),
        ("conv-2", "Bob", "chat", json.dumps({"sentiment": {"label": "frustrated", "intensity": 0.5, "trend": "stable"}})),
    ]
    with patch("routers.analytics.async_session") as mock_cls:
        mock_cls.return_value = _make_escalations_mock_session(escalation_rows)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics/escalations", headers=_make_auth_header())

    assert response.status_code == 200
    body = response.json()
    items = body["escalations"]
    assert len(items) == 2
    assert items[0]["conversation_id"] == "conv-1"
    assert items[0]["sentiment_intensity"] == 0.9
    assert items[1]["conversation_id"] == "conv-2"
    assert items[1]["sentiment_intensity"] == 0.5


@pytest.mark.asyncio
async def test_escalations_includes_escalating_trend():
    """GET /api/v1/analytics/escalations includes entries with trend='escalating' even if label='negative'."""
    import json

    escalation_rows = [
        ("conv-3", "Carol", "voice", json.dumps({"sentiment": {"label": "negative", "intensity": 0.7, "trend": "escalating"}})),
    ]
    with patch("routers.analytics.async_session") as mock_cls:
        mock_cls.return_value = _make_escalations_mock_session(escalation_rows)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics/escalations", headers=_make_auth_header())

    assert response.status_code == 200
    body = response.json()
    items = body["escalations"]
    assert len(items) == 1
    assert items[0]["conversation_id"] == "conv-3"
    assert items[0]["sentiment_label"] == "negative"
    assert items[0]["sentiment_trend"] == "escalating"


@pytest.mark.asyncio
async def test_escalations_empty():
    """GET /api/v1/analytics/escalations returns empty list when no frustrated/escalating entries."""
    with patch("routers.analytics.async_session") as mock_cls:
        mock_cls.return_value = _make_escalations_mock_session([])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics/escalations", headers=_make_auth_header())

    assert response.status_code == 200
    body = response.json()
    assert body["escalations"] == []


# ---------------------------------------------------------------------------
# Tests: RBAC-03 / RBAC-04 — auth enforcement for analytics endpoints
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_analytics_without_token_returns_401():
    """GET /api/v1/analytics without JWT returns 401 MISSING_TOKEN.

    RBAC-04: All dashboard endpoints require valid JWT.
    """
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/analytics")

    assert response.status_code == 401
    assert response.json()["message"] == "MISSING_TOKEN"


@pytest.mark.asyncio
async def test_analytics_with_agent_role_returns_403():
    """GET /api/v1/analytics with agent-role JWT returns 403 INSUFFICIENT_PERMISSIONS.

    RBAC-03: Analytics endpoints are manager-only.
    """
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/analytics", headers=_make_auth_header(user_role="agent"))

    assert response.status_code == 403
    assert response.json()["message"] == "INSUFFICIENT_PERMISSIONS"


@pytest.mark.asyncio
async def test_analytics_with_manager_role_returns_200():
    """GET /api/v1/analytics with manager-role JWT returns 200.

    RBAC-03: Analytics endpoints are accessible to manager role.
    """
    with patch("routers.analytics.async_session") as mock_session_cls:
        mock_session_cls.return_value = _make_mock_session([], [])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics", headers=_make_auth_header(user_role="manager"))

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_analytics_summary_without_token_returns_401():
    """GET /api/v1/analytics/summary without JWT returns 401 MISSING_TOKEN."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/analytics/summary")

    assert response.status_code == 401
    assert response.json()["message"] == "MISSING_TOKEN"


@pytest.mark.asyncio
async def test_analytics_summary_with_agent_role_returns_403():
    """GET /api/v1/analytics/summary with agent-role JWT returns 403 INSUFFICIENT_PERMISSIONS."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/analytics/summary", headers=_make_auth_header(user_role="agent"))

    assert response.status_code == 403
    assert response.json()["message"] == "INSUFFICIENT_PERMISSIONS"


@pytest.mark.asyncio
async def test_analytics_summary_with_manager_role_returns_200():
    """GET /api/v1/analytics/summary with manager-role JWT returns 200."""
    with patch("routers.analytics.async_session") as mock_cls:
        mock_cls.return_value = _make_summary_mock_session([], [])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics/summary", headers=_make_auth_header(user_role="manager"))

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_analytics_escalations_without_token_returns_401():
    """GET /api/v1/analytics/escalations without JWT returns 401 MISSING_TOKEN."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/analytics/escalations")

    assert response.status_code == 401
    assert response.json()["message"] == "MISSING_TOKEN"


@pytest.mark.asyncio
async def test_analytics_escalations_with_agent_role_returns_403():
    """GET /api/v1/analytics/escalations with agent-role JWT returns 403 INSUFFICIENT_PERMISSIONS."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/v1/analytics/escalations", headers=_make_auth_header(user_role="agent"))

    assert response.status_code == 403
    assert response.json()["message"] == "INSUFFICIENT_PERMISSIONS"


@pytest.mark.asyncio
async def test_analytics_escalations_with_manager_role_returns_200():
    """GET /api/v1/analytics/escalations with manager-role JWT returns 200."""
    with patch("routers.analytics.async_session") as mock_cls:
        mock_cls.return_value = _make_escalations_mock_session([])
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/v1/analytics/escalations", headers=_make_auth_header(user_role="manager"))

    assert response.status_code == 200
