"""Celery tasks for conversation message buffering and extraction dispatch.

Tasks are synchronous (Celery requirement). Redis I/O uses sync redis-py client
to avoid asyncio event loop conflicts inside Celery workers.
"""
import asyncio
import json
import logging
import os

import redis

from celery_app import celery

logger = logging.getLogger(__name__)

_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")
_IDLE_TIMEOUT_SECONDS = int(os.environ.get("CONVERSATION_IDLE_TIMEOUT", "300"))


def _get_sync_redis() -> redis.Redis:
    """Create a synchronous Redis client from the configured REDIS_URL."""
    return redis.Redis.from_url(_REDIS_URL, decode_responses=False)


@celery.task(name="tasks.ingest.buffer_message_task", queue="ingest", bind=True)
def buffer_message_task(
    self,
    conversation_id: str,
    content: str,
    contact_id: str,
    channel: str,
    email: str = "",
    name: str = "",
) -> None:
    """Buffer a single incoming message and reschedule the idle extraction timer.

    On each new message:
    1. Write the message to the Redis conversation buffer via async buffer_message.
    2. Cancel the previous idle timer (if any) for this conversation.
    3. Schedule a new trigger_extraction_task after CONVERSATION_IDLE_TIMEOUT seconds.
    4. Persist the new timer task ID so it can be cancelled by the next message.

    Args:
        conversation_id: Chatwoot conversation ID.
        content: Message text content.
        contact_id: Chatwoot contact (sender) ID.
        channel: Chatwoot channel type string.
        email: Contact email (optional).
        name: Contact display name (optional).
    """
    from services.conversation_buffer import buffer_message

    # Buffer the message using async function — run in a fresh event loop
    asyncio.run(
        buffer_message(
            _async_redis_from_url(),
            conversation_id,
            content,
            contact_id,
            channel,
            email,
            name,
        )
    )

    timer_key = f"conv:timer:{conversation_id}"
    r = _get_sync_redis()

    # Cancel previous idle timer if one exists
    old_task_id = r.get(timer_key)
    if old_task_id:
        celery.control.revoke(old_task_id.decode(), terminate=False)

    # Schedule new idle extraction timer
    new_task = trigger_extraction_task.apply_async(
        args=[conversation_id],
        countdown=_IDLE_TIMEOUT_SECONDS,
    )
    r.set(timer_key, new_task.id, ex=_IDLE_TIMEOUT_SECONDS + 60)


@celery.task(name="tasks.ingest.trigger_extraction_task", queue="ingest", bind=True)
def trigger_extraction_task(self, conversation_id: str, contact_id: str = "") -> None:
    """Drain the conversation buffer and dispatch an extraction task.

    Called either by the idle timer (after CONVERSATION_IDLE_TIMEOUT seconds of
    silence) or directly on conversation resolution. If the buffer is already
    empty (already drained by a resolution event), the task exits silently.

    Args:
        conversation_id: Chatwoot conversation ID.
        contact_id: Chatwoot contact ID (optional, used when called on resolution).
    """
    from services.conversation_buffer import drain_buffer

    messages, contact_meta = asyncio.run(
        drain_buffer(_async_redis_from_url(), conversation_id)
    )

    if not messages:
        logger.info(
            "trigger_extraction_task: buffer already empty for conversation %s — skipping",
            conversation_id,
        )
        return

    logger.info(
        "trigger_extraction_task: dispatching extraction for conversation %s (%d messages)",
        conversation_id,
        len(messages),
    )

    # Clean up the idle timer key
    r = _get_sync_redis()
    r.delete(f"conv:timer:{conversation_id}")

    # Dispatch the extraction task
    celery.send_task(
        "tasks.extraction.extract_conversation",
        args=[conversation_id, messages, contact_meta],
        queue="extraction",
    )


def _async_redis_from_url():
    """Create a fresh async Redis client for use inside asyncio.run()."""
    import redis.asyncio as aioredis

    return aioredis.from_url(_REDIS_URL)
