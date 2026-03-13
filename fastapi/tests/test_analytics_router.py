"""Tests for analytics router: GET /api/v1/analytics endpoint.

Uses unittest.mock.patch to avoid SQLite jsonb_array_elements incompatibility
(PostgreSQL-only function). Per research Pitfall 1: mock async_session directly
rather than executing real SQL against the SQLite test DB.
"""
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient, ASGITransport

from main import app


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
            response = await ac.get("/api/v1/analytics?range=7d")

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
            response = await ac.get("/api/v1/analytics?range=7d")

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
            response = await ac.get("/api/v1/analytics?range=7d")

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
            response = await ac.get("/api/v1/analytics?range=30d")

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
            response = await ac.get("/api/v1/analytics?range=7d")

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
            response = await ac.get("/api/v1/analytics?range=7d")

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
            response = await ac.get("/api/v1/analytics?range=7d")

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
