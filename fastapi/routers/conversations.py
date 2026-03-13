"""Conversations list endpoint for the agent workspace dashboard.

Provides:
- GET /api/v1/conversations — list of active conversations with metadata
"""
import json
import logging
import os

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends
from pydantic import BaseModel

logger = logging.getLogger(__name__)

_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


async def get_redis():
    """Yield a Redis client. Overridden in tests via app.dependency_overrides."""
    client = aioredis.from_url(_REDIS_URL)
    try:
        yield client
    finally:
        await client.aclose()


class ConversationItem(BaseModel):
    """Single conversation entry for the dashboard conversation list."""

    conversation_id: str
    contact_name: str
    channel: str
    sentiment_label: str | None
    last_message_preview: str
    last_activity: str


@router.get("", response_model=list[ConversationItem])
async def list_conversations(redis_client=Depends(get_redis)) -> list[ConversationItem]:
    """Return active conversations sorted by last activity (most recent first).

    Enumerates conv:meta:* keys via cursor-based SCAN (not KEYS), fetches
    metadata, last buffer message, and cached assist:card for each conversation
    in a single pipeline batch.

    Returns:
        List of ConversationItem sorted by last_activity descending.
        Empty list if no conversations are active.
    """
    # Cursor-based SCAN — safe for production Redis (no blocking KEYS)
    conversation_ids: list[str] = []
    cursor = 0
    while True:
        cursor, keys = await redis_client.scan(cursor=cursor, match="conv:meta:*", count=100)
        for key in keys:
            key_str = key.decode() if isinstance(key, bytes) else key
            # Strip "conv:meta:" prefix to get conversation_id
            conv_id = key_str[len("conv:meta:"):]
            conversation_ids.append(conv_id)
        if cursor == 0:
            break

    if not conversation_ids:
        return []

    # Batch fetch: for each conv_id get meta hash, last buffer message, assist:card
    pipe = redis_client.pipeline()
    for conv_id in conversation_ids:
        pipe.hgetall(f"conv:meta:{conv_id}")
        pipe.lindex(f"conv:buffer:{conv_id}", -1)
        pipe.get(f"assist:card:{conv_id}")
    results = await pipe.execute()

    items: list[ConversationItem] = []
    for i, conv_id in enumerate(conversation_ids):
        base = i * 3
        raw_meta = results[base]        # dict[bytes, bytes] or {}
        raw_last_msg = results[base + 1]  # bytes or None
        raw_card = results[base + 2]      # bytes or None

        # Decode meta hash
        meta: dict[str, str] = {}
        if raw_meta:
            meta = {
                (k.decode() if isinstance(k, bytes) else k): (v.decode() if isinstance(v, bytes) else v)
                for k, v in raw_meta.items()
            }

        contact_name = meta.get("name", "Unknown") or "Unknown"
        channel = meta.get("channel", "unknown") or "unknown"

        # Parse last buffer message
        last_message_preview = ""
        last_activity = ""
        if raw_last_msg:
            try:
                msg_str = raw_last_msg.decode() if isinstance(raw_last_msg, bytes) else raw_last_msg
                msg = json.loads(msg_str)
                content = msg.get("content", "") or ""
                last_message_preview = content[:100]
                last_activity = msg.get("timestamp", "") or ""
            except (json.JSONDecodeError, AttributeError):
                logger.warning("Failed to parse buffer message for conv %s", conv_id)

        # Parse assist:card for sentiment
        sentiment_label: str | None = None
        if raw_card:
            try:
                card_str = raw_card.decode() if isinstance(raw_card, bytes) else raw_card
                card = json.loads(card_str)
                sentiment_label = card.get("sentiment", {}).get("label")
            except (json.JSONDecodeError, AttributeError):
                logger.warning("Failed to parse assist:card for conv %s", conv_id)

        items.append(ConversationItem(
            conversation_id=conv_id,
            contact_name=contact_name,
            channel=channel,
            sentiment_label=sentiment_label,
            last_message_preview=last_message_preview,
            last_activity=last_activity,
        ))

    # Sort by last_activity descending — ISO 8601 strings sort lexicographically
    items.sort(key=lambda x: x.last_activity, reverse=True)

    return items
