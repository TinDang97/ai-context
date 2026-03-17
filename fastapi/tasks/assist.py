"""Procrastinate assist task: runs the assist pipeline and publishes to PostgreSQL LISTEN/NOTIFY.

Provides:
- generate_assist: Procrastinate task on the assist queue.
  Calls run_assist_pipeline(), INSERTs AssistNotification row, calls pg_notify,
  and caches for reconnect via pg_cache (kv_cache table).

Design decisions:
- Procrastinate is async-native — no asyncio.run() wrapper needed
- asyncpg.connect() per-invocation for pg_notify (no shared connection across workers)
  — Procrastinate workers don't share FastAPI's app.state.pg_listener singleton
- Manual retry via retry_count param: retry once with 2s countdown on failure
- After max retries, INSERTs error event AssistNotification + pg_notify so SSE clients
  see a graceful error instead of silence
- Caches last response at assist:last:{conversation_id} via pg_cache with 300s TTL
  for SSE reconnect replay
- Channel format: assist_{conversation_id} (underscore, not colon — PG identifier constraint)
- INSERT-before-NOTIFY pattern: full JSON stored in AssistNotification; NOTIFY carries row ID
  to stay within PostgreSQL's 8KB NOTIFY payload limit
"""
import json
import logging
import os

import asyncpg

from db.engine import async_session
from db.models import AssistNotification
from procrastinate_app import app
from services.assist_service import run_assist_pipeline
from services.pg_cache import cache_set

logger = logging.getLogger(__name__)

_DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://localhost/aicontext")
_ASSIST_CACHE_TTL = 300  # seconds — used for SSE reconnect replay
_MAX_RETRIES = 1


def _get_asyncpg_dsn() -> str:
    """Return asyncpg-compatible DSN from DATABASE_URL environment variable.

    asyncpg does not accept SQLAlchemy-style 'postgresql+asyncpg://' DSNs.
    Strip the driver suffix if present.
    """
    dsn = os.environ.get("DATABASE_URL", "postgresql://localhost/aicontext")
    if dsn.startswith("postgresql+asyncpg://"):
        dsn = dsn.replace("postgresql+asyncpg://", "postgresql://", 1)
    return dsn


@app.task(name="tasks.assist.generate_assist", queue="assist")
async def generate_assist(
    conversation_id: str,
    contact_id: int,
    trace_id: str | None = None,
    retry_count: int = 0,
) -> None:
    """Procrastinate entry point: dispatched on every incoming customer message.

    Calls run_assist_pipeline() asynchronously, INSERTs AssistNotification row,
    sends pg_notify with the row ID, and caches the result in kv_cache for
    SSE reconnect replay.

    On failure: retries once with a 2s countdown via manual defer_async.
    After max retries, inserts an error notification and calls pg_notify so SSE
    clients don't hang silently.

    Args:
        conversation_id: Chatwoot conversation ID.
        contact_id: Chatwoot contact ID.
        trace_id: Optional Langfuse trace ID from the webhook handler for end-to-end tracing.
        retry_count: Number of previous attempts (incremented on each retry).
    """
    await _run_assist(None, conversation_id, contact_id, trace_id, retry_count)


async def _run_assist(
    _task_unused,
    conversation_id: str,
    contact_id: int,
    trace_id: str | None = None,
    retry_count: int = 0,
) -> None:
    """Async inner function: run pipeline, INSERT AssistNotification, pg_notify, cache result.

    The _task_unused parameter is kept for backward compatibility with existing tests
    that call _run_assist(mock_task, conversation_id, contact_id).
    """
    dsn = _get_asyncpg_dsn()
    conn = await asyncpg.connect(dsn)
    channel = f"assist_{conversation_id}"
    cache_key = f"assist:last:{conversation_id}"

    try:
        async with async_session() as session:
            result = await run_assist_pipeline(session, conversation_id, contact_id, trace_id=trace_id)

            # Cache for SSE reconnect replay (Last-Event-ID support) via pg_cache
            result_json = result.model_dump_json()
            await cache_set(session, cache_key, result_json, ttl_seconds=_ASSIST_CACHE_TTL)

            # INSERT AssistNotification row — MUST be committed before pg_notify
            notif = AssistNotification(
                conversation_id=str(conversation_id),
                payload=result_json,
            )
            session.add(notif)
            await session.flush()  # gets notif.id without committing
            row_id = notif.id
            await session.commit()  # MUST commit BEFORE notify — row must be visible to SSE reader

        # Send pg_notify with the row ID — SSE generator reads the full payload by ID
        await conn.execute("SELECT pg_notify($1, $2)", channel, str(row_id))

        logger.info(
            "generate_assist: notified conversation %s contact %s (row_id=%s)",
            conversation_id,
            contact_id,
            row_id,
        )

    except Exception as exc:
        logger.warning(
            "generate_assist: failed for conversation %s (attempt %d/%d): %s",
            conversation_id,
            retry_count + 1,
            _MAX_RETRIES + 1,
            exc,
        )

        if retry_count < _MAX_RETRIES:
            # Retry with 2s backoff via manual defer_async
            await generate_assist.configure(
                schedule_in={"seconds": 2},
            ).defer_async(
                conversation_id=conversation_id,
                contact_id=contact_id,
                trace_id=trace_id,
                retry_count=retry_count + 1,
            )
            return

        # Max retries exhausted — insert error notification and pg_notify so SSE clients don't hang
        logger.error(
            "generate_assist: max retries exceeded for conversation %s — sending error notification",
            conversation_id,
        )
        error_event = json.dumps({"type": "error", "message": "Assist temporarily unavailable"})
        try:
            async with async_session() as err_session:
                err_notif = AssistNotification(
                    conversation_id=str(conversation_id),
                    payload=error_event,
                )
                err_session.add(err_notif)
                await err_session.flush()
                err_row_id = err_notif.id
                await err_session.commit()
            await conn.execute("SELECT pg_notify($1, $2)", channel, str(err_row_id))
        except Exception as pub_exc:
            logger.error(
                "generate_assist: failed to send error notification for conversation %s: %s",
                conversation_id,
                pub_exc,
            )

    finally:
        await conn.close()
