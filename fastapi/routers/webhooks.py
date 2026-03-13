"""Webhook receiver endpoints.

Accepts POST events from Chatwoot and generic platform sources. HMAC verification
is applied to the Chatwoot-specific endpoint only. The generic /ingest endpoint
is platform-agnostic and relies on the caller to produce a normalized envelope.

Design constraint: ALWAYS returns 200 — never blocks upstream retry logic.
"""
import json
import logging
import os
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Request, Response

from schemas.webhook import GenericWebhookEvent
from services.deduplication import is_duplicate
from services.hmac_verifier import verify_chatwoot_signature
from services.webhook_adapter import chatwoot_to_generic
from tasks.assist import generate_assist
from tasks.extraction import extract_voice_conversation
from tasks.ingest import buffer_message_task, trigger_extraction_task

logger = logging.getLogger(__name__)

_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")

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


@asynccontextmanager
async def get_redis_client():
    """Yield a short-lived async Redis client for request-scoped deduplication checks."""
    client = aioredis.from_url(_REDIS_URL)
    try:
        yield client
    finally:
        await client.aclose()


async def _dispatch_event(event: GenericWebhookEvent) -> Response:
    """Shared dispatch function for normalized webhook events.

    Pipeline:
    1. Deduplicate by event_id via Redis — drop silently on duplicate.
    2. Route by event_type:
       - message_created → buffer_message_task + generate_assist (voice path if audio)
       - conversation_resolved → trigger_extraction_task + Redis close event publish

    Always returns 200 Response.

    Args:
        event: Normalized GenericWebhookEvent.

    Returns:
        JSON Response with {"status": "ok"} or {"status": "ignored"}.
    """
    async with get_redis_client() as redis_client:
        if await is_duplicate(redis_client, event.event_id):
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
                    extract_voice_conversation.delay(
                        event.conversation_id,
                        audio_url,
                        contact_meta,
                    )
                    generate_assist.delay(event.conversation_id, event.contact.id)
                    return Response(content='{"status":"ok"}', media_type="application/json")
                # No audio URL extractable — fall through to text path
                logger.warning(
                    "Audio attachment found but no data_url for conversation %s",
                    event.conversation_id,
                )

            # Text path: buffer message for idle-timer extraction
            buffer_message_task.delay(
                event.conversation_id,
                event.content or "",
                event.contact.id,
                event.channel,
                event.contact.email or "",
                event.contact.name or "",
            )
            generate_assist.delay(event.conversation_id, event.contact.id)
            return Response(content='{"status":"ok"}', media_type="application/json")

        elif event.event_type == "conversation_resolved":
            trigger_extraction_task.delay(event.conversation_id, event.contact.id)
            # Publish close event to assist pub/sub so SSE connections terminate cleanly
            close_event = json.dumps({"type": "close", "reason": "conversation_resolved"})
            await redis_client.publish(f"assist:{event.conversation_id}", close_event)
            return Response(content='{"status":"ok"}', media_type="application/json")

        else:
            return Response(content='{"status":"ignored"}', media_type="application/json")


@router.post("/ingest")
async def receive_generic_webhook(event: GenericWebhookEvent) -> Response:
    """Accept normalized GenericWebhookEvent from any platform.

    No HMAC verification — callers are responsible for producing the normalized
    envelope. Returns 200 always.
    """
    return await _dispatch_event(event)


@router.post("/chatwoot")
async def receive_chatwoot_webhook(
    request: Request,
    raw_body: bytes = Depends(verify_chatwoot_signature),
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

    return await _dispatch_event(event)
