"""Celery task for triggering a Langflow webhook flow.

Sends a fire-and-forget POST to the configured Langflow webhook endpoint,
embedding a correlation_id so Langflow can POST the result back to aictx's
callback endpoint.

Race condition prevention: the correlation_id is stored in Redis BEFORE the
HTTP POST fires so the callback endpoint can always find it even if Langflow
responds faster than the task can store it after the POST.
"""
import asyncio
import json
import logging
import os
import uuid

from celery_app import celery

logger = logging.getLogger(__name__)

_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")

_DEFAULT_CALLBACK_URL = "http://aictx:8000/api/v1/langflow/callback"


def _async_redis_from_url():
    """Create a fresh async Redis client for use inside asyncio.run()."""
    import redis.asyncio as aioredis

    return aioredis.from_url(_REDIS_URL)


@celery.task(
    name="tasks.langflow.trigger_flow",
    queue="extraction",
    bind=True,
    max_retries=2,
    acks_late=True,
)
def trigger_langflow_flow(
    self,
    conversation_id: str,
    contact_id: str,
    context: dict,
) -> None:
    """Trigger a Langflow webhook flow for a conversation.

    Stores a correlation_id in Redis before POSTing to Langflow so the
    callback endpoint can match Langflow's response back to the originating
    conversation.

    Args:
        conversation_id: aictx conversation ID.
        contact_id: aictx contact ID.
        context: Arbitrary extra fields merged into the Langflow payload
                 (e.g. extraction summary, channel info).
    """
    asyncio.run(_run_trigger(self, _async_redis_from_url(), conversation_id, contact_id, context))


async def _run_trigger(task, redis_client, conversation_id: str, contact_id: str, context: dict) -> None:
    """Async inner function: store correlation_id, then POST to Langflow."""
    from services.langflow_trigger import post_to_langflow

    flow_id = os.environ.get("LANGFLOW_WEBHOOK_FLOW_ID", "")
    if not flow_id:
        logger.info(
            "trigger_langflow_flow: LANGFLOW_WEBHOOK_FLOW_ID not set — skipping trigger "
            "for conversation %s",
            conversation_id,
        )
        return

    api_url = os.environ.get("LANGFLOW_API_URL", "http://langflow:7860")
    api_key = os.environ.get("LANGFLOW_API_KEY", "")
    callback_url = os.environ.get("AICTX_CALLBACK_URL", _DEFAULT_CALLBACK_URL)

    correlation_id = str(uuid.uuid4())

    # Store BEFORE POST — prevents race condition where Langflow callback
    # arrives before the Redis key is written.
    await redis_client.set(
        f"langflow:cb:{correlation_id}",
        json.dumps({"conversation_id": conversation_id, "contact_id": contact_id}),
        ex=3600,
    )

    payload = {
        "correlation_id": correlation_id,
        "conversation_id": conversation_id,
        "contact_id": contact_id,
        "callback_url": callback_url,
        **context,
    }

    try:
        await post_to_langflow(flow_id, payload, api_url, api_key)
    except Exception as exc:
        logger.warning(
            "trigger_langflow_flow: POST to Langflow failed for conversation %s "
            "(attempt %d/%d): %s",
            conversation_id,
            task.request.retries + 1,
            task.max_retries + 1,
            exc,
        )
        if task.request.retries < task.max_retries:
            raise task.retry(exc=exc, countdown=10 * (2 ** task.request.retries))
        logger.error(
            "trigger_langflow_flow: max retries exceeded for conversation %s — giving up",
            conversation_id,
        )


async def _do_trigger(redis_client, conversation_id: str, contact_id: str, context: dict) -> None:
    """Public testable async function — delegates to _run_trigger with a dummy task mock.

    Used directly in unit tests to avoid Celery task machinery.
    """
    class _DummyTask:
        class request:
            retries = 0
        max_retries = 2

        def retry(self, exc, countdown=0):
            raise exc

    await _run_trigger(_DummyTask(), redis_client, conversation_id, contact_id, context)
