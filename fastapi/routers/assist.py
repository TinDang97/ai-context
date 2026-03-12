"""Agent assist REST endpoints.

Provides:
- GET /api/v1/assist/{conversation_id}/context — context card (cached 60s)
- GET /api/v1/assist/{conversation_id}/stream  — SSE stream of assist_update events
"""
import logging
import os
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import APIRouter, Header
from sse_starlette.sse import EventSourceResponse

from services.assist_schemas import ContextCardResponse
from services.assist_service import build_context_card
from services.sse_hub import assist_event_generator

logger = logging.getLogger(__name__)

_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")

router = APIRouter(prefix="/api/v1/assist")


@asynccontextmanager
async def get_redis_client():
    """Yield a short-lived async Redis client for request-scoped cache operations."""
    client = aioredis.from_url(_REDIS_URL)
    try:
        yield client
    finally:
        await client.aclose()


@asynccontextmanager
async def get_async_session():
    """Yield a short-lived async SQLAlchemy session for request-scoped DB operations."""
    from db.engine import async_session  # noqa: PLC0415 — avoids import-time DB connection

    async with async_session() as session:
        yield session


@router.get("/{conversation_id}/context", response_model=ContextCardResponse)
async def get_context_card(conversation_id: int) -> ContextCardResponse:
    """Return the context card for a conversation.

    First checks Redis cache at `assist:card:{conversation_id}` (60s TTL).
    On miss, queries CustomerProfile from DB, assembles card, and caches result.

    Args:
        conversation_id: Chatwoot conversation ID.

    Returns:
        ContextCardResponse with name, channel_history, inferred_tier, past_issue_summary.
    """
    cache_key = f"assist:card:{conversation_id}"

    async with get_redis_client() as redis_client:
        # Cache hit path
        cached = await redis_client.get(cache_key)
        if cached is not None:
            cached_str = cached.decode() if isinstance(cached, bytes) else cached
            return ContextCardResponse.model_validate_json(cached_str)

        # Cache miss — query DB
        async with get_async_session() as session:
            # For the context card, we look up by contact_id derived from conversation.
            # In v1, we accept conversation_id and use it as contact_id lookup.
            # The build_context_card function accepts contact_id; in v1 we pass
            # conversation_id as contact_id since the context card is per-contact.
            # Plan 02 will refine this with a proper conversation->contact mapping.
            card = await build_context_card(session, contact_id=conversation_id)

        # Store in Redis with 60s TTL
        await redis_client.set(cache_key, card.model_dump_json(), ex=60)

    return card


@router.get("/{conversation_id}/stream")
async def stream_assist(
    conversation_id: int,
    last_event_id: str | None = Header(None, alias="Last-Event-ID"),
) -> EventSourceResponse:
    """Stream assist_update events for a conversation via Server-Sent Events.

    Subscribes to the Redis pub/sub channel assist:{conversation_id} and
    streams events to the connected agent browser. Supports reconnect via
    the Last-Event-ID header — replays the last cached response on reconnect.

    The X-Accel-Buffering: no header is critical — it disables Nginx proxy
    buffering so SSE frames are flushed immediately to the browser.

    Args:
        conversation_id: Chatwoot conversation ID.
        last_event_id: Value of the Last-Event-ID header sent by reconnecting clients.

    Returns:
        EventSourceResponse with assist_update events from Redis pub/sub.
        Ping every 15s keeps the connection alive through Nginx proxy timeouts.
    """
    generator = assist_event_generator(conversation_id, last_event_id, _REDIS_URL)
    return EventSourceResponse(
        generator,
        ping=15,
        headers={"X-Accel-Buffering": "no"},
    )
