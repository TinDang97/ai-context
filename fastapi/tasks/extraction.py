"""Celery extraction task with retry and dead-letter handling.

Bridges the async extraction/upsert pipeline from synchronous Celery workers
using asyncio.run() per call.
"""
import asyncio
import logging

from celery_app import celery

logger = logging.getLogger(__name__)


@celery.task(
    name="tasks.extraction.extract_conversation",
    queue="extraction",
    bind=True,
    max_retries=3,
    acks_late=True,
)
def extract_conversation(
    self,
    conversation_id: int,
    messages: list[dict],
    contact_meta: dict | None,
) -> None:
    """Extract a customer profile from buffered conversation messages and upsert.

    Concatenates all message contents, calls the extraction service (Langflow or
    direct Gemini based on EXTRACTION_MODE), then upserts the result into PostgreSQL.

    On failure: exponential backoff (10s, 30s, 90s). After max retries, stores
    the raw conversation in failed_extractions and lets the task complete.

    Args:
        conversation_id: Chatwoot conversation ID.
        messages: List of message dicts from the conversation buffer.
                  Each dict has at minimum a "content" key.
        contact_meta: Dict with contact info (contact_id, channel, email, name).
    """
    asyncio.run(_run_extraction(self, conversation_id, messages, contact_meta or {}))


async def _run_extraction(
    task,
    conversation_id: int,
    messages: list[dict],
    contact_meta: dict,
) -> None:
    """Async inner function performing extraction and upsert."""
    from db.engine import async_session
    from services.langflow_client import run_extraction_flow
    from services.profile_upsert import store_failed_extraction, upsert_customer_profile

    # Build conversation text from buffered messages
    conversation_text = "\n".join(
        msg.get("content", "") for msg in messages if msg.get("content")
    )

    contact_id: int = int(contact_meta.get("contact_id", 0))
    channel: str = contact_meta.get("channel", "unknown")

    try:
        extraction = await run_extraction_flow(conversation_text)
    except Exception as exc:
        logger.warning(
            "extract_conversation: extraction failed for conversation %d (attempt %d/%d): %s",
            conversation_id,
            task.request.retries + 1,
            task.max_retries + 1,
            exc,
        )

        if task.request.retries < task.max_retries:
            # Exponential backoff: 10s, 30s, 90s
            countdown = 10 * (3 ** task.request.retries)
            raise task.retry(exc=exc, countdown=countdown)

        # Max retries exceeded — store in dead-letter table and complete
        logger.error(
            "extract_conversation: max retries exceeded for conversation %d — storing failure",
            conversation_id,
        )
        async with async_session() as session:
            await store_failed_extraction(
                session=session,
                conversation_id=conversation_id,
                contact_id=contact_id,
                raw_text=conversation_text,
                error_message=str(exc),
                channel=channel,
            )
            await session.commit()
        return

    # Upsert the extracted profile
    async with async_session() as session:
        await upsert_customer_profile(
            session=session,
            extraction=extraction,
            contact_id=contact_id,
            conversation_id=conversation_id,
            channel=channel,
            contact_meta=contact_meta,
        )
        await session.commit()

    logger.info(
        "extract_conversation: successfully processed conversation %d for contact %d",
        conversation_id,
        contact_id,
    )
