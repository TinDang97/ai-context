"""Procrastinate tasks for conversation message buffering and extraction dispatch.

Tasks are async-native (Procrastinate requirement). No asyncio.run() wrappers needed.

Buffer operations use AsyncSession (PostgreSQL via conversation_buffer table).
Timer operations use kv_cache (PostgreSQL via pg_cache service).
Zero Redis imports — all data store operations use PostgreSQL.
"""
import logging
import os

from sqlalchemy import text

from procrastinate_app import app

logger = logging.getLogger(__name__)

_IDLE_TIMEOUT_SECONDS = int(os.environ.get("CONVERSATION_IDLE_TIMEOUT", "300"))


async def cancel_job(session, job_id: int) -> None:
    """Cancel a pending Procrastinate job by ID via raw SQL DELETE.

    Only removes jobs in 'todo' status — running or completed jobs are untouched.

    Args:
        session: SQLAlchemy AsyncSession.
        job_id: Procrastinate job ID (integer stored in kv_cache as string).
    """
    await session.execute(
        text("DELETE FROM procrastinate_jobs WHERE id = :job_id AND status = 'todo'"),
        {"job_id": job_id},
    )


@app.task(name="tasks.ingest.buffer_message_task", queue="ingest")
async def buffer_message_task(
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
    await _run_buffer(
        None,
        conversation_id=conversation_id,
        content=content,
        contact_id=contact_id,
        channel=channel,
        email=email,
        name=name,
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
        existing_job_id_str = await cache_get(session, timer_key)
        if existing_job_id_str:
            try:
                await cancel_job(session, int(existing_job_id_str))
            except (ValueError, TypeError):
                logger.warning(
                    "_run_buffer: invalid job_id in kv_cache for %s: %s",
                    conversation_id,
                    existing_job_id_str,
                )

        new_job_id = await trigger_extraction_task.defer_async(
            conversation_id=conversation_id,
            schedule_in={"seconds": _IDLE_TIMEOUT_SECONDS},
        )
        await cache_set(session, timer_key, str(new_job_id), ttl_seconds=_IDLE_TIMEOUT_SECONDS + 60)
    else:
        # Production path: open a new session
        async with async_session() as session:
            await buffer_message(session, conversation_id, content, contact_id, channel, email, name)

            timer_key = f"conv:timer:{conversation_id}"
            existing_job_id_str = await cache_get(session, timer_key)
            if existing_job_id_str:
                try:
                    await cancel_job(session, int(existing_job_id_str))
                except (ValueError, TypeError):
                    logger.warning(
                        "_run_buffer: invalid job_id in kv_cache for %s: %s",
                        conversation_id,
                        existing_job_id_str,
                    )

            new_job_id = await trigger_extraction_task.defer_async(
                conversation_id=conversation_id,
                schedule_in={"seconds": _IDLE_TIMEOUT_SECONDS},
            )
            await cache_set(session, timer_key, str(new_job_id), ttl_seconds=_IDLE_TIMEOUT_SECONDS + 60)


@app.task(name="tasks.ingest.trigger_extraction_task", queue="ingest")
async def trigger_extraction_task(conversation_id: str, contact_id: str = "") -> None:
    """Drain the conversation buffer and dispatch an extraction task.

    Called either by the idle timer (after CONVERSATION_IDLE_TIMEOUT seconds of
    silence) or directly on conversation resolution. If the buffer is already
    empty (already drained by a resolution event), the task exits silently.

    Args:
        conversation_id: Chatwoot conversation ID.
        contact_id: Chatwoot contact ID (optional, used when called on resolution).
    """
    await _run_trigger(None, conversation_id=conversation_id)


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

    from tasks.extraction import extract_conversation
    await extract_conversation.defer_async(
        conversation_id=conversation_id,
        messages=messages,
        contact_meta=contact_meta,
    )
