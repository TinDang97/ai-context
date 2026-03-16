"""Conversations list endpoint for the agent workspace dashboard.

Provides:
- GET /api/v1/conversations — list of active conversations with metadata
"""
import json
import logging

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.engine import async_session
from db.models import ConversationBuffer, ConversationMeta, KvCache

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


async def get_db_session():
    """Yield an AsyncSession. Overridden in tests via app.dependency_overrides."""
    async with async_session() as session:
        yield session


class ConversationItem(BaseModel):
    """Single conversation entry for the dashboard conversation list."""

    conversation_id: str
    contact_name: str
    channel: str
    sentiment_label: str | None
    sentiment_trend: str | None = None
    last_message_preview: str
    last_activity: str
    message_count: int


@router.get("", response_model=list[ConversationItem])
async def list_conversations(
    session: AsyncSession = Depends(get_db_session),
) -> list[ConversationItem]:
    """Return active conversations sorted by last activity (most recent first).

    Queries PostgreSQL conversation_meta and conversation_buffer tables.
    Reads sentiment from kv_cache (assist:card:{conv_id}).

    Returns:
        List of ConversationItem sorted by last_activity descending.
        Empty list if no conversations are active.
    """
    # Fetch all conversation meta rows
    meta_result = await session.execute(select(ConversationMeta))
    meta_rows = meta_result.scalars().all()

    if not meta_rows:
        return []

    items: list[ConversationItem] = []

    for meta in meta_rows:
        conv_id = meta.conversation_id

        # Fetch message count
        count_result = await session.execute(
            select(func.count(ConversationBuffer.id)).where(
                ConversationBuffer.conversation_id == conv_id
            )
        )
        message_count = count_result.scalar_one() or 0

        # Fetch the last buffer message (highest id = latest)
        last_buf_result = await session.execute(
            select(ConversationBuffer)
            .where(ConversationBuffer.conversation_id == conv_id)
            .order_by(ConversationBuffer.id.desc())
            .limit(1)
        )
        last_buf_row = last_buf_result.scalar_one_or_none()

        last_message_preview = ""
        last_activity = ""
        if last_buf_row is not None:
            msg = last_buf_row.message
            content = msg.get("content", "") or ""
            last_message_preview = content[:100]
            last_activity = msg.get("timestamp", "") or ""

        # Fetch sentiment from kv_cache (assist:card:{conv_id})
        sentiment_label: str | None = None
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        kv_result = await session.execute(
            select(KvCache.value).where(
                KvCache.key == f"assist:card:{conv_id}",
                (KvCache.expires_at.is_(None)) | (KvCache.expires_at > now),
            )
        )
        card_raw = kv_result.scalar_one_or_none()
        sentiment_trend: str | None = None
        if card_raw is not None:
            try:
                card = json.loads(card_raw)
                sentiment_label = card.get("sentiment", {}).get("label")
                sentiment_trend = card.get("sentiment", {}).get("trend")
            except (json.JSONDecodeError, AttributeError):
                logger.warning("Failed to parse assist:card for conv %s", conv_id)

        items.append(ConversationItem(
            conversation_id=conv_id,
            contact_name=meta.name or "Unknown",
            channel=meta.channel or "unknown",
            sentiment_label=sentiment_label,
            sentiment_trend=sentiment_trend,
            last_message_preview=last_message_preview,
            last_activity=last_activity,
            message_count=message_count,
        ))

    # Sort by last_activity descending — ISO 8601 strings sort lexicographically
    items.sort(key=lambda x: x.last_activity, reverse=True)

    return items
