"""Analytics endpoint for the manager analytics dashboard.

Provides:
- GET /api/v1/analytics?range=7d|30d — conversation volume by channel/day
  and sentiment distribution by day, zero-filled for all days in range.
"""
import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from db.engine import async_session

logger = logging.getLogger(__name__)

router = APIRouter(tags=["analytics"])


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class VolumePoint(BaseModel):
    """Conversation volume by channel for a single day."""

    date: str
    chat: int = 0
    email: int = 0
    voice: int = 0
    other: int = 0


class SentimentPoint(BaseModel):
    """Sentiment label distribution for a single day."""

    date: str
    positive: int = 0
    neutral: int = 0
    negative: int = 0
    frustrated: int = 0


class AnalyticsResponse(BaseModel):
    """Full analytics payload with volume and sentiment chart datasets."""

    range: str
    volume: list[VolumePoint]
    sentiment: list[SentimentPoint]


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------


@router.get("/api/v1/analytics", response_model=AnalyticsResponse)
async def get_analytics(range: str = "7d") -> AnalyticsResponse:
    """Return conversation volume and sentiment aggregates for the requested date range.

    Volume is computed by unnesting channel_history JSON array entries
    via jsonb_array_elements (PostgreSQL) and grouping by day + channel.

    Sentiment is computed by grouping customer_profiles by DATE(last_seen)
    and sentiment label.

    Both arrays are zero-filled to cover every day in the range (cutoff to today).

    Args:
        range: "7d" (default) for last 7 days + today (8 points),
               "30d" for last 30 days + today (31 points).

    Returns:
        AnalyticsResponse with volume and sentiment arrays.
    """
    days = 30 if range == "30d" else 7
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    async with async_session() as session:
        volume_rows = (
            await session.execute(
                text("""
                    SELECT
                        DATE(entry->>'timestamp') AS day,
                        entry->>'channel' AS channel,
                        COUNT(*) AS cnt
                    FROM customer_profiles,
                         jsonb_array_elements(channel_history::jsonb) AS entry
                    WHERE entry->>'timestamp' >= :cutoff
                    GROUP BY day, channel
                    ORDER BY day
                """),
                {"cutoff": cutoff.isoformat()},
            )
        ).all()

        sentiment_rows = (
            await session.execute(
                text("""
                    SELECT
                        DATE(last_seen) AS day,
                        sentiment,
                        COUNT(*) AS cnt
                    FROM customer_profiles
                    WHERE last_seen >= :cutoff
                      AND sentiment IS NOT NULL
                    GROUP BY day, sentiment
                    ORDER BY day
                """),
                {"cutoff": cutoff},
            )
        ).all()

    return _build_response(range, days, cutoff, volume_rows, sentiment_rows)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_response(
    range_str: str,
    days: int,
    cutoff: datetime,
    volume_rows: list,
    sentiment_rows: list,
) -> AnalyticsResponse:
    """Build day-indexed analytics response with zero-fill for missing days.

    Generates all dates from cutoff to today (inclusive), then maps query
    result rows into per-day dicts. Days with no data are emitted as zero.

    Args:
        range_str: Original range string ("7d" or "30d") — echoed in response.
        days: Number of days before today for cutoff (7 or 30).
        cutoff: Cutoff datetime for the range start.
        volume_rows: List of (day, channel, cnt) tuples from volume query.
        sentiment_rows: List of (day, sentiment, cnt) tuples from sentiment query.

    Returns:
        AnalyticsResponse with zero-filled volume and sentiment arrays.
    """
    # Generate all dates in range: cutoff.date() ... today (inclusive)
    cutoff_date = cutoff.date()
    all_dates = [
        (cutoff_date + timedelta(days=i)).isoformat()
        for i in range(days + 1)
    ]

    # Aggregate volume rows by day and normalized channel key
    vol: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in volume_rows:
        day, channel, cnt = row[0], row[1], row[2]
        day_str = day.isoformat() if hasattr(day, "isoformat") else str(day)
        key = _normalize_channel(channel or "")
        vol[day_str][key] += int(cnt)

    volume = [
        VolumePoint(
            date=d,
            chat=vol[d].get("chat", 0),
            email=vol[d].get("email", 0),
            voice=vol[d].get("voice", 0),
            other=vol[d].get("other", 0),
        )
        for d in all_dates
    ]

    # Aggregate sentiment rows by day and label
    sent: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in sentiment_rows:
        day, label, cnt = row[0], row[1], row[2]
        day_str = day.isoformat() if hasattr(day, "isoformat") else str(day)
        if label:
            sent[day_str][label] += int(cnt)

    sentiment = [
        SentimentPoint(
            date=d,
            positive=sent[d].get("positive", 0),
            neutral=sent[d].get("neutral", 0),
            negative=sent[d].get("negative", 0),
            frustrated=sent[d].get("frustrated", 0),
        )
        for d in all_dates
    ]

    return AnalyticsResponse(range=range_str, volume=volume, sentiment=sentiment)


def _normalize_channel(channel: str) -> str:
    """Map raw channel strings to chart-friendly keys.

    Handles both plain strings and Chatwoot "Channel::" prefixed format
    (case-insensitive).

    Mapping:
        email              -> email
        voice, audio       -> voice
        chat, web, api     -> chat
        everything else    -> other

    Args:
        channel: Raw channel string from channel_history entry.

    Returns:
        One of: "email", "voice", "chat", "other".
    """
    c = channel.lower()
    if "email" in c:
        return "email"
    if "voice" in c or "audio" in c:
        return "voice"
    if "chat" in c or "web" in c or "api" in c:
        return "chat"
    return "other"
