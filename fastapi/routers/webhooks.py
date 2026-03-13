"""Chatwoot webhook receiver endpoint.

Accepts POST events from Chatwoot, verifies HMAC-SHA256 signature,
deduplicates via Redis, filters by event type, and dispatches Celery tasks.

Design constraint: ALWAYS returns 200 — never blocks Chatwoot's retry logic.
"""
import json
import logging
import os
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Request, Response

from services.deduplication import is_duplicate
from services.hmac_verifier import verify_chatwoot_signature
from tasks.assist import generate_assist
from tasks.extraction import extract_voice_conversation
from tasks.ingest import buffer_message_task, trigger_extraction_task

logger = logging.getLogger(__name__)

_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")

router = APIRouter(prefix="/api/v1/webhooks")

_AUDIO_FILE_TYPES = frozenset({"audio", "audio/mpeg", "audio/wav", "audio/ogg", "audio/aac", "audio/flac"})


def _find_audio_attachment(attachments: list) -> dict | None:
    """Return the first audio attachment from a Chatwoot attachments array, or None.

    Chatwoot audio attachments have file_type == "audio" (or an audio/* MIME type)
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


@router.post("/chatwoot")
async def receive_chatwoot_webhook(
    request: Request,
    raw_body: bytes = Depends(verify_chatwoot_signature),
) -> Response:
    """Accept Chatwoot webhook events.

    Processing pipeline:
    1. Verify HMAC (handled by verify_chatwoot_signature dependency — raises 401 on failure).
    2. Deduplicate by event ID — silently return 200 on duplicate.
    3. Route by event type:
       - message_created + incoming → buffer_message_task.delay()
       - conversation_status_changed + resolved → trigger_extraction_task.delay()
       - all other events → return 200 {"status": "ignored"}

    Always returns 200 — never blocks Chatwoot regardless of downstream state.
    """
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        logger.warning("Received non-JSON webhook body — ignoring")
        return Response(content='{"status":"ignored"}', media_type="application/json")

    event_type = payload.get("event", "")
    event_id = str(payload.get("id", ""))

    # Deduplication check
    async with get_redis_client() as redis_client:
        if await is_duplicate(redis_client, event_id):
            logger.debug("Duplicate webhook event %s — dropping silently", event_id)
            return Response(content='{"status":"ok"}', media_type="application/json")

    # Route by event type
    if event_type == "message_created":
        message_type = payload.get("message_type")
        # Handle both string "incoming" and integer 0 (both represent incoming messages)
        is_incoming = message_type == "incoming" or message_type == 0
        if is_incoming:
            conversation = payload.get("conversation", {})
            conversation_id = str(conversation.get("id", ""))
            sender = conversation.get("meta", {}).get("sender", {})
            contact_id = str(sender.get("id", ""))
            email = sender.get("email", "")
            name = sender.get("name", "")
            inbox = payload.get("inbox", {})
            channel = inbox.get("channel_type", "")

            # Detect voice/audio content — Chatwoot sends audio attachments with
            # content_type "audio" or attachments array entries with file_type "audio"
            content_type = payload.get("content_type", "")
            attachments = payload.get("attachments", [])
            audio_attachment = _find_audio_attachment(attachments)

            if content_type == "audio" or audio_attachment is not None:
                # Voice message: transcribe audio then extract
                audio_url = (
                    audio_attachment.get("data_url", "")
                    if audio_attachment is not None
                    else payload.get("content", "")
                )
                if audio_url:
                    contact_meta = {
                        "contact_id": contact_id,
                        "channel": channel or "voice",
                        "email": email,
                        "name": name,
                    }
                    extract_voice_conversation.delay(
                        conversation_id,
                        audio_url,
                        contact_meta,
                    )
                    generate_assist.delay(conversation_id, contact_id)
                    return Response(content='{"status":"ok"}', media_type="application/json")
                # No audio URL extractable — fall through to text path
                logger.warning(
                    "Voice content_type detected but no audio URL found for conversation %d",
                    conversation_id,
                )

            # Text path: buffer message for idle-timer extraction
            content = payload.get("content", "")
            buffer_message_task.delay(
                conversation_id,
                content,
                contact_id,
                channel,
                email,
                name,
            )
            generate_assist.delay(conversation_id, contact_id)
            return Response(content='{"status":"ok"}', media_type="application/json")
        else:
            # Outgoing or other message types — ignore
            return Response(content='{"status":"ignored"}', media_type="application/json")

    elif event_type == "conversation_status_changed":
        status = payload.get("status", "")
        if status == "resolved":
            conversation_id = str(payload.get("conversation", {}).get("id") or payload.get("id", ""))
            contact_id = str(payload.get("meta", {}).get("sender", {}).get("id", ""))
            trigger_extraction_task.delay(conversation_id, contact_id)
            # Publish close event to assist pub/sub so SSE connections terminate cleanly
            close_event = json.dumps({"type": "close", "reason": "conversation_resolved"})
            async with get_redis_client() as redis_client:
                await redis_client.publish(f"assist:{conversation_id}", close_event)
            return Response(content='{"status":"ok"}', media_type="application/json")
        else:
            return Response(content='{"status":"ignored"}', media_type="application/json")

    else:
        return Response(content='{"status":"ignored"}', media_type="application/json")
