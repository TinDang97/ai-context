"""Celery tasks for conversation message buffering and extraction dispatch.

Tasks are synchronous (Celery requirement). Async I/O runs in a fresh event loop
via asyncio.run() since Celery workers do not maintain an event loop.

Buffer operations use AsyncSession (PostgreSQL via conversation_buffer table).
Timer operations use kv_cache (PostgreSQL via pg_cache service).
Zero Redis imports — all data store operations use PostgreSQL.
"""
import asyncio
import logging
import os

from celery_app import celery

logger = logging.getLogger(__name__)

_IDLE_TIMEOUT_SECONDS = int(os.environ.get("CONVERSATION_IDLE_TIMEOUT", "300"))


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
    1. Write the message to the PostgreSQL conversation_buffer via buffer_message.
    2. Cancel the previous idle timer (if any) by reading its ID from kv_cache.
    3. Schedule a new trigger_extraction_task after CONVERSATION_IDLE_TIMEOUT seconds.
    4. Persist the new timer task ID in kv_cache so it can be cancelled by the next message.

    Args:
        conversation_id: Chatwoot conversation ID.
        content: Message text content.
        contact_id: Chatwoot contact (sender) ID.
        channel: Chatwoot channel type string.
        email: Contact email (optional).
        name: Contact display name (optional).
    """
    from db.engine import async_session

    asyncio.run(
        _run_buffer(
            None,
            conversation_id=conversation_id,
            content=content,
            contact_id=contact_id,
            channel=channel,
            email=email,
            name=name,
        )
    )


async def _run_buffer(
    session_or_none,
    conversation_id: str,
    content: str,
    contact_id: str,
    channel: str,
    email: str = "",
    name: str = "",
) -> None:
    """Async implementation of buffer_message_task.

    Accepts an optional pre-existing session for testing. When session_or_none is None,
    opens a new session from async_session factory (production path).
    """
    from db.engine import async_session
    from services.conversation_buffer import buffer_message
    from services.pg_cache import cache_get, cache_set

    if session_or_none is not None:
        # Test path: use provided session directly
        session = session_or_none
        await buffer_message(session, conversation_id, content, contact_id, channel, email, name)

        timer_key = f"conv:timer:{conversation_id}"
        existing_task_id = await cache_get(session, timer_key)
        if existing_task_id:
            celery.control.revoke(existing_task_id, terminate=False)

        new_task = trigger_extraction_task.apply_async(
            args=[conversation_id],
            countdown=_IDLE_TIMEOUT_SECONDS,
        )
        await cache_set(session, timer_key, new_task.id, ttl_seconds=_IDLE_TIMEOUT_SECONDS + 60)
    else:
        # Production path: open a new session
        async with async_session() as session:
            await buffer_message(session, conversation_id, content, contact_id, channel, email, name)

            timer_key = f"conv:timer:{conversation_id}"
            existing_task_id = await cache_get(session, timer_key)
            if existing_task_id:
                celery.control.revoke(existing_task_id, terminate=False)

            new_task = trigger_extraction_task.apply_async(
                args=[conversation_id],
                countdown=_IDLE_TIMEOUT_SECONDS,
            )
            await cache_set(session, timer_key, new_task.id, ttl_seconds=_IDLE_TIMEOUT_SECONDS + 60)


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
    asyncio.run(_run_trigger(None, conversation_id=conversation_id))


async def _run_trigger(
    session_or_none,
    conversation_id: str,
) -> None:
    """Async implementation of trigger_extraction_task.

    Accepts an optional pre-existing session for testing. When session_or_none is None,
    opens a new session from async_session factory (production path).
    """
    from db.engine import async_session
    from services.conversation_buffer import drain_buffer
    from services.pg_cache import cache_delete

    if session_or_none is not None:
        # Test path: use provided session directly
        session = session_or_none
        messages, contact_meta = await drain_buffer(session, conversation_id)
        await cache_delete(session, f"conv:timer:{conversation_id}")
    else:
        # Production path: open a new session
        async with async_session() as session:
            messages, contact_meta = await drain_buffer(session, conversation_id)
            await cache_delete(session, f"conv:timer:{conversation_id}")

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

    # Dispatch the extraction task (Celery dispatch remains in Phase 14; Procrastinate in Phase 16)
    celery.send_task(
        "tasks.extraction.extract_conversation",
        args=[conversation_id, messages, contact_meta],
        queue="extraction",
    )
