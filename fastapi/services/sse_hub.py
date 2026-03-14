"""SSE hub: bridges Redis pub/sub to Server-Sent Events (SSE) streams.

Provides:
- assist_event_generator: async generator that subscribes to Redis pub/sub
  channel assist:{conversation_id} and yields ServerSentEvent objects.

Key behaviors:
- Replays last cached response when Last-Event-ID is present (reconnect support)
  — reads from kv_cache (pg_cache) instead of Redis GET
- Yields assist_update events for normal assistant messages
- Yields a close event and terminates when {"type": "close"} message arrives
- Cleans up pub/sub subscription and Redis connection on CancelledError (disconnect)
- Heartbeat is handled by sse-starlette's ping parameter — not implemented here
"""
import asyncio
import json
import logging
import time
from collections.abc import AsyncGenerator
from typing import Any

import redis.asyncio as aioredis
from sse_starlette.sse import ServerSentEvent

logger = logging.getLogger(__name__)


async def assist_event_generator(
    conversation_id: str,
    last_event_id: str | None,
    redis_url: str,
    session: Any = None,
    *,
    _redis_override: Any = None,
) -> AsyncGenerator[ServerSentEvent, None]:
    """Async generator: subscribe to Redis pub/sub, yield SSE events.

    Args:
        conversation_id: Chatwoot conversation ID.
        last_event_id: Value of Last-Event-ID header from reconnecting client.
                       When set and a cached response exists in kv_cache, replays it first.
        redis_url: Redis connection URL (e.g. redis://localhost:6379).
        session: Optional AsyncSession for reading reconnect cache from kv_cache.
                 When None, reconnect replay is skipped (no pg_cache access).
        _redis_override: Inject a pre-configured Redis client (for testing).
                         When provided, redis_url is not used.

    Yields:
        ServerSentEvent with event="assist_update" for normal messages.
        ServerSentEvent with event="close" for terminal close messages.
    """
    from services.pg_cache import cache_get

    redis_client: Any
    if _redis_override is not None:
        redis_client = _redis_override
    else:
        redis_client = aioredis.from_url(redis_url)

    pubsub = redis_client.pubsub()
    channel = f"assist:{conversation_id}"

    try:
        # Replay last cached response if client is reconnecting — read from pg_cache
        if last_event_id is not None and session is not None:
            cache_key = f"assist:last:{conversation_id}"
            cached = await cache_get(session, cache_key)
            if cached is not None:
                event_id = str(int(time.time() * 1000))
                logger.debug(
                    "assist_event_generator: replaying cached response for conversation %s",
                    conversation_id,
                )
                yield ServerSentEvent(data=cached, event="assist_update", id=event_id)

        # Subscribe to the pub/sub channel
        await pubsub.subscribe(channel)
        logger.debug(
            "assist_event_generator: subscribed to %s for conversation %s",
            channel,
            conversation_id,
        )

        # Listen for messages
        async for message in pubsub.listen():
            if message["type"] != "message":
                # Skip subscribe/unsubscribe confirmation messages
                continue

            raw_data = message["data"]
            data_str = raw_data.decode() if isinstance(raw_data, bytes) else raw_data

            try:
                parsed = json.loads(data_str)
            except (json.JSONDecodeError, ValueError):
                logger.warning(
                    "assist_event_generator: invalid JSON on channel %s — skipping",
                    channel,
                )
                continue

            msg_type = parsed.get("type")

            if msg_type == "close":
                # Server-initiated close: yield a close event then stop
                logger.info(
                    "assist_event_generator: received close event for conversation %s — terminating",
                    conversation_id,
                )
                yield ServerSentEvent(data=data_str, event="close")
                return

            # Normal assist message
            event_id = str(int(time.time() * 1000))
            yield ServerSentEvent(data=data_str, event="assist_update", id=event_id)

    except asyncio.CancelledError:
        logger.debug(
            "assist_event_generator: client disconnected from conversation %s",
            conversation_id,
        )
        raise
    finally:
        # Always clean up pub/sub subscription and close connections
        try:
            await pubsub.unsubscribe(channel)
        except Exception:
            pass
        try:
            await pubsub.aclose()
        except Exception:
            pass
        # Only close the Redis client if we created it (not an injected override)
        if _redis_override is None:
            try:
                await redis_client.aclose()
            except Exception:
                pass
        logger.debug(
            "assist_event_generator: cleanup complete for conversation %s",
            conversation_id,
        )
