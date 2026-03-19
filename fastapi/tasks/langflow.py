"""Procrastinate task for triggering a Langflow webhook flow.

Sends a fire-and-forget POST to the configured Langflow webhook endpoint,
embedding a correlation_id so Langflow can POST the result back to aictx's
callback endpoint.

Race condition prevention: the correlation_id is stored in PostgreSQL BEFORE
the HTTP POST fires so the callback endpoint can always find it even if Langflow
responds faster than the task can store it after the POST.
"""
import logging
import os
import uuid
from datetime import datetime, timedelta, timezone

from db.engine import async_session
from db.models import LangflowCorrelation
from procrastinate_app import app

logger = logging.getLogger(__name__)

_DEFAULT_CALLBACK_URL = "http://aictx:8000/api/v1/langflow/callback"
_MAX_RETRIES = 2


@app.task(name="tasks.langflow.trigger_flow", queue="extraction")
async def trigger_langflow_flow(
    conversation_id: str,
    contact_id: str,
    context: dict,
    retry_count: int = 0,
) -> None:
    """Trigger a Langflow webhook flow for a conversation.

    Stores a correlation_id in PostgreSQL (langflow_correlation table) before
    POSTing to Langflow so the callback endpoint can match Langflow's response
    back to the originating conversation.

    Args:
        conversation_id: aictx conversation ID.
        contact_id: aictx contact ID.
        context: Arbitrary extra fields merged into the Langflow payload
                 (e.g. extraction summary, channel info).
        retry_count: Number of previous attempts (incremented on each retry).
    """
    await _run_trigger(None, conversation_id, contact_id, context, retry_count)


async def _run_trigger(
    _task_unused,
    conversation_id: str,
    contact_id: str,
    context: dict,
    retry_count: int = 0,
) -> None:
    """Async inner function: store correlation_id in DB, then POST to Langflow.

    The _task_unused parameter is kept for backward compatibility with existing tests
    that call _run_trigger(mock_task, conversation_id, contact_id, context).
    """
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
    # arrives before the DB row is written.
    async with async_session() as session:
        session.add(LangflowCorrelation(
            correlation_id=correlation_id,
            conversation_id=str(conversation_id),
            contact_id=str(contact_id),
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=3600),
        ))
        await session.commit()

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
            retry_count + 1,
            _MAX_RETRIES + 1,
            exc,
        )
        if retry_count < _MAX_RETRIES:
            await trigger_langflow_flow.configure(
                schedule_in={"seconds": 10 * (2 ** retry_count)},
            ).defer_async(
                conversation_id=conversation_id,
                contact_id=contact_id,
                context=context,
                retry_count=retry_count + 1,
            )
            return
        logger.error(
            "trigger_langflow_flow: max retries exceeded for conversation %s — giving up",
            conversation_id,
        )


async def _do_trigger(conversation_id: str, contact_id: str, context: dict) -> None:
    """Public testable async function — delegates to _run_trigger with no task mock.

    Used directly in unit tests to avoid Procrastinate task machinery.
    """
    await _run_trigger(None, conversation_id, contact_id, context)
