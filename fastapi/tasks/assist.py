"""Celery assist task: runs the assist pipeline and publishes to Redis pub/sub.

Provides:
- generate_assist: Celery task on the assist queue.
  Calls run_assist_pipeline(), publishes result to Redis pub/sub, caches for reconnect
  via pg_cache (kv_cache table).

Design decisions:
- asyncio.run() bridges sync Celery → async pipeline (same pattern as extraction.py)
- aioredis.from_url() per-invocation (no shared connection across workers) — used for pub/sub only
- max_retries=1: retry once with 2s countdown on failure
- After max retries, publishes error event {"type": "error", "message": ...} to the channel
  so connected SSE clients see a graceful error instead of silence
- Caches last response at assist:last:{conversation_id} via pg_cache with 300s TTL for SSE reconnect replay
"""
import asyncio
import json
import logging
import os

import redis.asyncio as aioredis

from celery_app import celery
from db.engine import async_session
from services.assist_service import run_assist_pipeline
from services.pg_cache import cache_set

logger = logging.getLogger(__name__)

_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")
_ASSIST_CACHE_TTL = 300  # seconds — used for SSE reconnect replay


@celery.task(
    name="tasks.assist.generate_assist",
    queue="assist",
    bind=True,
    max_retries=1,
    acks_late=True,
)
def generate_assist(self, conversation_id: str, contact_id: int, trace_id: str | None = None) -> None:
    """Celery entry point: dispatched on every incoming customer message.

    Calls run_assist_pipeline() asynchronously, publishes the result JSON
    to the Redis pub/sub channel assist:{conversation_id}, and caches the
    result in kv_cache for SSE reconnect replay.

    On failure: retries once with a 2s countdown. After max retries,
    publishes an error event to the pub/sub channel.

    Args:
        conversation_id: Chatwoot conversation ID.
        contact_id: Chatwoot contact ID.
        trace_id: Optional Langfuse trace ID from the webhook handler for end-to-end tracing.
    """
    asyncio.run(_run_assist(self, conversation_id, contact_id, trace_id))


async def _run_assist(task, conversation_id: str, contact_id: int, trace_id: str | None = None) -> None:
    """Async inner function: run pipeline, publish, cache result via pg_cache."""
    redis_client = aioredis.from_url(_REDIS_URL)
    channel = f"assist:{conversation_id}"
    cache_key = f"assist:last:{conversation_id}"

    try:
        async with async_session() as session:
            result = await run_assist_pipeline(session, conversation_id, contact_id, trace_id=trace_id)

            # Cache for SSE reconnect replay (Last-Event-ID support) via pg_cache
            result_json = result.model_dump_json()
            await cache_set(session, cache_key, result_json, ttl_seconds=_ASSIST_CACHE_TTL)

        # Publish result to pub/sub channel (Redis — Phase 15 will replace with PostgreSQL NOTIFY)
        result_json = result.model_dump_json()
        await redis_client.publish(channel, result_json)

        logger.info(
            "generate_assist: published result for conversation %s contact %d",
            conversation_id,
            contact_id,
        )

    except Exception as exc:
        logger.warning(
            "generate_assist: failed for conversation %s (attempt %d/%d): %s",
            conversation_id,
            task.request.retries + 1,
            task.max_retries + 1,
            exc,
        )

        if task.request.retries < task.max_retries:
            # Retry with 2s backoff
            raise task.retry(exc=exc, countdown=2)

        # Max retries exhausted — publish error event so SSE clients don't hang silently
        logger.error(
            "generate_assist: max retries exceeded for conversation %s — publishing error event",
            conversation_id,
        )
        error_event = json.dumps({"type": "error", "message": "Assist temporarily unavailable"})
        try:
            await redis_client.publish(channel, error_event)
        except Exception as pub_exc:
            logger.error(
                "generate_assist: failed to publish error event for conversation %s: %s",
                conversation_id,
                pub_exc,
            )

    finally:
        await redis_client.aclose()
