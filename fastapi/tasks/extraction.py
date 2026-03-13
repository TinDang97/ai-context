"""Celery extraction task with retry and dead-letter handling.

Bridges the async extraction/upsert pipeline from synchronous Celery workers
using asyncio.run() per call.

Tasks:
- extract_conversation: text channel extraction (chat, email)
- extract_voice_conversation: voice channel — downloads audio, transcribes,
  then feeds transcript through the same extraction pipeline
"""
import asyncio
import logging

import httpx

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
    conversation_id: str,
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
    conversation_id: str,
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

    contact_id: str = str(contact_meta.get("contact_id", ""))
    channel: str = contact_meta.get("channel", "unknown")

    try:
        extraction = await run_extraction_flow(conversation_text)
    except Exception as exc:
        logger.warning(
            "extract_conversation: extraction failed for conversation %s (attempt %d/%d): %s",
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
            "extract_conversation: max retries exceeded for conversation %s — storing failure",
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
        "extract_conversation: successfully processed conversation %s for contact %s",
        conversation_id,
        contact_id,
    )

    # Dispatch CRM enrichment — failure must never cause extraction to fail
    try:
        celery.send_task(
            "tasks.crm.enrich_crm_contact",
            args=[conversation_id, contact_id, channel],
            queue="crm",
        )
    except Exception as exc:
        logger.warning(
            "extract_conversation: CRM dispatch failed for conversation %d: %s",
            conversation_id,
            exc,
        )


@celery.task(
    name="tasks.extraction.extract_voice_conversation",
    queue="extraction",
    bind=True,
    max_retries=3,
    acks_late=True,
)
def extract_voice_conversation(
    self,
    conversation_id: str,
    audio_url: str,
    contact_meta: dict | None,
) -> None:
    """Download a voice recording, transcribe it, and run through the extraction pipeline.

    Downloads the audio file from audio_url (Chatwoot attachment URL), transcribes
    it via Gemini Audio (Files API), then feeds the transcript into the same extraction
    pipeline used by text channels. Produces an identical CustomerProfile schema.

    On transcription failure: stores in failed_extractions table and returns (no retry
    for transient transcription errors — audio artifact is immutable, retry logic
    applies only to extraction phase).
    On extraction failure: exponential backoff (10s, 30s, 90s). After max retries,
    stores in failed_extractions.

    Args:
        conversation_id: Chatwoot conversation ID.
        audio_url: URL to download the audio recording (e.g. Chatwoot data_url).
        contact_meta: Dict with contact info (contact_id, channel, email, name).
    """
    asyncio.run(
        _run_voice_extraction(self, conversation_id, audio_url, contact_meta or {})
    )


async def _run_voice_extraction(
    task,
    conversation_id: str,
    audio_url: str,
    contact_meta: dict,
) -> None:
    """Async inner function for voice extraction: download → transcribe → extract → upsert."""
    from db.engine import async_session
    from services.langflow_client import run_extraction_flow
    from services.profile_upsert import store_failed_extraction, upsert_customer_profile
    from services.voice_adapter import TranscriptionError, transcribe_audio

    contact_id: str = str(contact_meta.get("contact_id", ""))
    channel: str = contact_meta.get("channel", "voice")

    # Step 1: Download audio bytes from Chatwoot attachment URL
    try:
        async with httpx.AsyncClient(timeout=60.0) as http_client:
            response = await http_client.get(audio_url)
            response.raise_for_status()
            audio_bytes = response.content
            filename = audio_url.split("/")[-1].split("?")[0] or "recording.mp3"
    except Exception as exc:
        logger.error(
            "extract_voice_conversation: audio download failed for conversation %s: %s",
            conversation_id,
            exc,
        )
        async with async_session() as session:
            await store_failed_extraction(
                session=session,
                conversation_id=conversation_id,
                contact_id=contact_id,
                raw_text=f"audio_url={audio_url}",
                error_message=f"Audio download failed: {exc}",
                channel=channel,
            )
            await session.commit()
        return

    # Step 2: Transcribe audio via Gemini Files API
    try:
        transcript = await transcribe_audio(audio_bytes, filename=filename)
    except TranscriptionError as exc:
        logger.error(
            "extract_voice_conversation: transcription failed for conversation %s: %s",
            conversation_id,
            exc,
        )
        async with async_session() as session:
            await store_failed_extraction(
                session=session,
                conversation_id=conversation_id,
                contact_id=contact_id,
                raw_text=f"audio_url={audio_url}",
                error_message=str(exc),
                channel=channel,
            )
            await session.commit()
        return

    # Step 3: Extract customer profile from transcript (same pipeline as text channels)
    try:
        extraction = await run_extraction_flow(transcript)
    except Exception as exc:
        logger.warning(
            "extract_voice_conversation: extraction failed for conversation %s (attempt %d/%d): %s",
            conversation_id,
            task.request.retries + 1,
            task.max_retries + 1,
            exc,
        )

        if task.request.retries < task.max_retries:
            countdown = 10 * (3 ** task.request.retries)
            raise task.retry(exc=exc, countdown=countdown)

        logger.error(
            "extract_voice_conversation: max retries exceeded for conversation %s — storing failure",
            conversation_id,
        )
        async with async_session() as session:
            await store_failed_extraction(
                session=session,
                conversation_id=conversation_id,
                contact_id=contact_id,
                raw_text=transcript,
                error_message=str(exc),
                channel=channel,
            )
            await session.commit()
        return

    # Step 4: Upsert the extracted profile (identical schema to text-channel profiles)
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
        "extract_voice_conversation: successfully processed conversation %s for contact %s",
        conversation_id,
        contact_id,
    )

    # Dispatch CRM enrichment — failure must never cause extraction to fail
    try:
        celery.send_task(
            "tasks.crm.enrich_crm_contact",
            args=[conversation_id, contact_id, channel],
            queue="crm",
        )
    except Exception as exc:
        logger.warning(
            "extract_voice_conversation: CRM dispatch failed for conversation %d: %s",
            conversation_id,
            exc,
        )
