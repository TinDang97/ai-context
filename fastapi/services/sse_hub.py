"""SSE hub: bridges PostgreSQL LISTEN/NOTIFY to Server-Sent Events (SSE) streams.

Provides:
- assist_event_generator: async generator that subscribes to a PostgresListener queue
  for channel assist_{conversation_id} and yields ServerSentEvent objects.

Key behaviors:
- Reads AssistNotification row by ID from the queue payload (avoids 8KB NOTIFY limit)
- Replays last cached response when Last-Event-ID is present (reconnect support)
  — reads from kv_cache (pg_cache)
- Yields assist_update events for normal assistant messages
- Yields assist_error event and terminates when {"type": "error"} message arrives
- Yields a close event and terminates when {"type": "close"} message arrives
- Cleans up PostgresListener subscription on CancelledError (disconnect)
- Heartbeat is handled by sse-starlette's ping parameter — not implemented here
"""
import asyncio
import json
import logging
import time
from collections.abc import AsyncGenerator
from typing import Any

from sse_starlette.sse import ServerSentEvent

logger = logging.getLogger(__name__)


async def assist_event_generator(
    conversation_id: str,
    pg_listener: Any,
    session: Any,
    last_event_id: str | None = None,
) -> AsyncGenerator[ServerSentEvent, None]:
    """Async generator: subscribe to PostgresListener queue, yield SSE events.

    Subscribes to channel assist_{conversation_id} on the provided PostgresListener.
    For each notification, reads the corresponding AssistNotification row by ID and
    yields a ServerSentEvent with the stored payload.

    Args:
        conversation_id: Chatwoot conversation ID (string or integer string).
        pg_listener: PostgresListener instance (from app.state.pg_listener).
        session: AsyncSession for reading AssistNotification rows and kv_cache.
        last_event_id: Value of Last-Event-ID header from reconnecting client.
                       When set and a cached response exists in kv_cache, replays it first.

    Yields:
        ServerSentEvent with event="assist_update" for normal messages.
        ServerSentEvent with event="assist_error" for server-sent error payloads (terminal).
        ServerSentEvent with event="close" for terminal close messages.
    """
    from db.models import AssistNotification
    from services.pg_cache import cache_get

    channel = f"assist_{conversation_id}"
    queue: asyncio.Queue = await pg_listener.subscribe(channel)
    logger.debug(
        "assist_event_generator: subscribed to %s for conversation %s",
        channel,
        conversation_id,
    )

    try:
        # Replay last response on connect — try kv_cache first, fall back to assist_notification
        if session is not None:
            cache_key = f"assist:last:{conversation_id}"
            cached = await cache_get(session, cache_key)
            if cached is None:
                # kv_cache expired — fall back to latest assist_notification row
                from sqlalchemy import select  # noqa: PLC0415
                result = await session.execute(
                    select(AssistNotification.payload)
                    .where(AssistNotification.conversation_id == str(conversation_id))
                    .order_by(AssistNotification.id.desc())
                    .limit(1)
                )
                row = result.scalar_one_or_none()
                if row is not None:
                    # Only replay non-error/non-close payloads
                    try:
                        parsed_check = json.loads(row)
                        if parsed_check.get("type") not in ("error", "close"):
                            cached = row
                    except (json.JSONDecodeError, ValueError):
                        pass
            if cached is not None:
                event_id = str(int(time.time() * 1000))
                logger.debug(
                    "assist_event_generator: replaying response for conversation %s",
                    conversation_id,
                )
                yield ServerSentEvent(data=cached, event="assist_update", id=event_id)

        # Listen for notifications
        while True:
            try:
                row_id_str = await asyncio.wait_for(queue.get(), timeout=30.0)
            except asyncio.TimeoutError:
                # Keepalive timeout — return cleanly; sse-starlette ping handles heartbeats
                logger.debug(
                    "assist_event_generator: queue timeout for conversation %s — exiting cleanly",
                    conversation_id,
                )
                return

            # Fetch the AssistNotification row by ID
            row_id = int(row_id_str)
            row = await session.get(AssistNotification, row_id)
            if row is None:
                logger.warning(
                    "assist_event_generator: AssistNotification id=%d not found for conversation %s",
                    row_id,
                    conversation_id,
                )
                continue

            data_str = row.payload

            try:
                parsed = json.loads(data_str)
            except (json.JSONDecodeError, ValueError):
                logger.warning(
                    "assist_event_generator: invalid JSON in AssistNotification id=%d — skipping",
                    row_id,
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

            if msg_type == "error":
                # Server-sent error: yield assist_error event and terminate
                logger.warning(
                    "assist_event_generator: received error event for conversation %s: %s",
                    conversation_id,
                    parsed.get("message", "unknown error"),
                )
                yield ServerSentEvent(data=data_str, event="assist_error", id=str(int(time.time() * 1000)))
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
        # Always clean up PostgresListener subscription
        try:
            await pg_listener.unsubscribe(channel, queue)
        except Exception:
            pass
        logger.debug(
            "assist_event_generator: cleanup complete for conversation %s",
            conversation_id,
        )
