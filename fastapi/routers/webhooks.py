"""Webhook receiver endpoints.

Accepts POST events from Chatwoot and generic platform sources. HMAC verification
is applied to the Chatwoot-specific endpoint only. The generic /ingest endpoint
is platform-agnostic and relies on the caller to produce a normalized envelope.

Design constraint: ALWAYS returns 200 — never blocks upstream retry logic.
"""
import json
import logging

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from db.engine import async_session
from db.models import AssistNotification
from schemas.webhook import GenericWebhookEvent
from services.deduplication import is_duplicate
from services.hmac_verifier import verify_chatwoot_signature
from services.webhook_adapter import chatwoot_to_generic
from tasks.assist import generate_assist
from tasks.extraction import extract_voice_conversation
from tasks.ingest import buffer_message_task, trigger_extraction_task

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/webhooks")

_AUDIO_FILE_TYPES = frozenset({"audio", "audio/mpeg", "audio/wav", "audio/ogg", "audio/aac", "audio/flac"})


def _find_audio_attachment(attachments: list) -> dict | None:
    """Return the first audio attachment from an attachments array, or None.

    Audio attachments have file_type == "audio" (or an audio/* MIME type)
    and a data_url field pointing to the recording file.
    """
    for att in attachments:
        if not isinstance(att, dict):
            continue
        file_type = att.get("file_type", "")
        if file_type in _AUDIO_FILE_TYPES or str(file_type).startswith("audio"):
            return att
    return None


async def _dispatch_event(event: GenericWebhookEvent, db_session: AsyncSession, request: Request) -> Response:
    """Shared dispatch function for normalized webhook events.

    Pipeline:
    1. Deduplicate by event_id via PostgreSQL webhook_dedup table — drop silently on duplicate.
    2. Route by event_type:
       - message_created → buffer_message_task + generate_assist (voice path if audio)
       - conversation_resolved → trigger_extraction_task + INSERT AssistNotification + pg_notify

    Always returns 200 Response.

    Args:
        event: Normalized GenericWebhookEvent.
        db_session: AsyncSession for PostgreSQL-backed deduplication and notification insert.
        request: FastAPI Request for accessing app.state.pg_listener.

    Returns:
        JSON Response with {"status": "ok"} or {"status": "ignored"}.
    """
    if await is_duplicate(db_session, event.event_id):
        logger.debug("Duplicate webhook event %s — dropping silently", event.event_id)
        return Response(content='{"status":"ok"}', media_type="application/json")

    if event.event_type == "message_created":
        audio_attachment = _find_audio_attachment(event.attachments)

        if audio_attachment is not None:
            # Voice message: transcribe audio then extract
            audio_url = audio_attachment.get("data_url", "")
            if audio_url:
                contact_meta = {
                    "contact_id": event.contact.id,
                    "channel": event.channel or "voice",
                    "email": event.contact.email or "",
                    "name": event.contact.name or "",
                }
                await extract_voice_conversation.defer_async(
                    conversation_id=event.conversation_id,
                    audio_url=audio_url,
                    contact_meta=contact_meta,
                )
                await generate_assist.defer_async(
                    conversation_id=event.conversation_id,
                    contact_id=event.contact.id,
                )
                return Response(content='{"status":"ok"}', media_type="application/json")
            # No audio URL extractable — fall through to text path
            logger.warning(
                "Audio attachment found but no data_url for conversation %s",
                event.conversation_id,
            )

        # Text path: buffer message for idle-timer extraction
        await buffer_message_task.defer_async(
            conversation_id=event.conversation_id,
            content=event.content or "",
            contact_id=event.contact.id,
            channel=event.channel,
            email=event.contact.email or "",
            name=event.contact.name or "",
        )
        await generate_assist.defer_async(
            conversation_id=event.conversation_id,
            contact_id=event.contact.id,
        )
        return Response(content='{"status":"ok"}', media_type="application/json")

    elif event.event_type == "conversation_resolved":
        await trigger_extraction_task.defer_async(
            conversation_id=event.conversation_id,
            contact_id=event.contact.id,
        )

        # INSERT AssistNotification row, then pg_notify so SSE connections terminate cleanly.
        # Commit BEFORE notify — row must be visible to SSE reader before NOTIFY is sent.
        close_event = json.dumps({"type": "close", "reason": "conversation_resolved"})
        notif = AssistNotification(
            conversation_id=str(event.conversation_id),
            payload=close_event,
        )
        db_session.add(notif)
        await db_session.flush()
        row_id = notif.id
        await db_session.commit()

        pg_listener = request.app.state.pg_listener
        await pg_listener.notify(f"assist_{event.conversation_id}", str(row_id))

        return Response(content='{"status":"ok"}', media_type="application/json")

    else:
        return Response(content='{"status":"ignored"}', media_type="application/json")


async def _get_db_session() -> AsyncSession:
    """FastAPI dependency yielding a database session."""
    async with async_session() as session:
        yield session


@router.post("/ingest")
async def receive_generic_webhook(
    request: Request,
    event: GenericWebhookEvent,
    session: AsyncSession = Depends(_get_db_session),
) -> Response:
    """Accept normalized GenericWebhookEvent from any platform.

    No HMAC verification — callers are responsible for producing the normalized
    envelope. Returns 200 always.
    """
    return await _dispatch_event(event, session, request)


@router.post("/chatwoot")
async def receive_chatwoot_webhook(
    request: Request,
    raw_body: bytes = Depends(verify_chatwoot_signature),
    session: AsyncSession = Depends(_get_db_session),
) -> Response:
    """Accept Chatwoot webhook events.

    Processing pipeline:
    1. Verify HMAC (handled by verify_chatwoot_signature dependency — raises 401 on failure).
    2. Translate payload to GenericWebhookEvent via chatwoot_to_generic adapter.
    3. If adapter returns None (ignored event), return 200 {"status": "ignored"}.
    4. Otherwise delegate to _dispatch_event (dedup + routing).

    Always returns 200 — never blocks Chatwoot regardless of downstream state.
    """
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        logger.warning("Received non-JSON webhook body — ignoring")
        return Response(content='{"status":"ignored"}', media_type="application/json")

    event = chatwoot_to_generic(payload)
    if event is None:
        return Response(content='{"status":"ignored"}', media_type="application/json")

    return await _dispatch_event(event, session, request)
