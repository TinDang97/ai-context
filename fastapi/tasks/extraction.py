"""Procrastinate extraction tasks with manual retry and dead-letter handling.

Tasks are async-native — no asyncio.run() wrappers needed.

Tasks:
- extract_conversation: text channel extraction (chat, email)
- extract_voice_conversation: voice channel — downloads audio, transcribes,
  then feeds transcript through the same extraction pipeline
"""
import logging

import httpx

from procrastinate_app import app

logger = logging.getLogger(__name__)

_MAX_RETRIES = 3


@app.task(name="tasks.extraction.extract_conversation", queue="extraction")
async def extract_conversation(
    conversation_id: str,
    messages: list[dict],
    contact_meta: dict | None,
    retry_count: int = 0,
) -> None:
    """Extract a customer profile from buffered conversation messages and upsert.

    Concatenates all message contents, calls the extraction service (Langflow or
    direct Gemini based on EXTRACTION_MODE), then upserts the result into PostgreSQL.

    On failure: exponential backoff via manual defer_async (10s, 30s, 90s).
    After max retries, stores the raw conversation in failed_extractions.

    Args:
        conversation_id: Chatwoot conversation ID.
        messages: List of message dicts from the conversation buffer.
                  Each dict has at minimum a "content" key.
        contact_meta: Dict with contact info (contact_id, channel, email, name).
        retry_count: Number of previous attempts (incremented on each retry).
    """
    await _run_extraction(conversation_id, messages, contact_meta or {}, retry_count)


async def _run_extraction(
    conversation_id: str,
    messages: list[dict],
    contact_meta: dict,
    retry_count: int = 0,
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
            retry_count + 1,
            _MAX_RETRIES + 1,
            exc,
        )

        if retry_count < _MAX_RETRIES:
            # Exponential backoff: 10s, 30s, 90s
            countdown = 10 * (3 ** retry_count)
            await extract_conversation.configure(
                schedule_in={"seconds": countdown},
            ).defer_async(
                conversation_id=conversation_id,
                messages=messages,
                contact_meta=contact_meta,
                retry_count=retry_count + 1,
            )
            return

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
        from tasks.crm import enrich_crm_contact
        await enrich_crm_contact.defer_async(
            conversation_id=conversation_id,
            contact_id=contact_id,
            channel=channel,
        )
    except Exception as exc:
        logger.warning(
            "extract_conversation: CRM dispatch failed for conversation %s: %s",
            conversation_id,
            exc,
        )


@app.task(name="tasks.extraction.extract_voice_conversation", queue="extraction")
async def extract_voice_conversation(
    conversation_id: str,
    audio_url: str,
    contact_meta: dict | None,
    retry_count: int = 0,
) -> None:
    """Download a voice recording, transcribe it, and run through the extraction pipeline.

    Downloads the audio file from audio_url (Chatwoot attachment URL), transcribes
    it via Gemini Audio (Files API), then feeds the transcript into the same extraction
    pipeline used by text channels. Produces an identical CustomerProfile schema.

    On transcription failure: stores in failed_extractions table and returns (no retry
    for transient transcription errors — audio artifact is immutable).
    On extraction failure: exponential backoff (10s, 30s, 90s). After max retries,
    stores in failed_extractions.

    Args:
        conversation_id: Chatwoot conversation ID.
        audio_url: URL to download the audio recording (e.g. Chatwoot data_url).
        contact_meta: Dict with contact info (contact_id, channel, email, name).
        retry_count: Number of previous attempts (incremented on each retry).
    """
    await _run_voice_extraction(conversation_id, audio_url, contact_meta or {}, retry_count)


async def _run_voice_extraction(
    conversation_id: str,
    audio_url: str,
    contact_meta: dict,
    retry_count: int = 0,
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
            retry_count + 1,
            _MAX_RETRIES + 1,
            exc,
        )

        if retry_count < _MAX_RETRIES:
            countdown = 10 * (3 ** retry_count)
            await extract_voice_conversation.configure(
                schedule_in={"seconds": countdown},
            ).defer_async(
                conversation_id=conversation_id,
                audio_url=audio_url,
                contact_meta=contact_meta,
                retry_count=retry_count + 1,
            )
            return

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
        from tasks.crm import enrich_crm_contact
        await enrich_crm_contact.defer_async(
            conversation_id=conversation_id,
            contact_id=contact_id,
            channel=channel,
        )
    except Exception as exc:
        logger.warning(
            "extract_voice_conversation: CRM dispatch failed for conversation %s: %s",
            conversation_id,
            exc,
        )
