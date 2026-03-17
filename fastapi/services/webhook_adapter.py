"""Adapter that translates Chatwoot native payloads to GenericWebhookEvent.

Design: one function per source platform. Each adapter is responsible for:
  - Filtering ignored events (return None)
  - Normalizing all field types (especially IDs to str)
  - Populating occurred_at from the payload timestamp or falling back to utcnow
  - Storing the full original payload in the `raw` field
"""
from __future__ import annotations

from datetime import datetime, timezone


from schemas.webhook import ContactInfo, GenericWebhookEvent


def chatwoot_to_generic(payload: dict) -> GenericWebhookEvent | None:
    """Translate a Chatwoot webhook payload to GenericWebhookEvent.

    Supported event types:
      - message_created (incoming only) → event_type="message_created"
      - conversation_status_changed + status=resolved → event_type="conversation_resolved"
      - all other events → None (caller should return 200 ignored)

    Args:
        payload: Raw Chatwoot webhook JSON payload as a dict.

    Returns:
        GenericWebhookEvent on supported events, None on ignored events.
    """
    event = payload.get("event", "")
    event_id = str(payload.get("id", ""))

    # Derive occurred_at from created_at (epoch float or ISO string) or fall back to now
    created_at_raw = payload.get("created_at")
    if created_at_raw is not None:
        try:
            occurred_at = datetime.fromtimestamp(float(created_at_raw), tz=timezone.utc)
        except (ValueError, TypeError):
            # Chatwoot v4.11+ sends ISO 8601 strings instead of epoch floats
            occurred_at = datetime.fromisoformat(str(created_at_raw).replace("Z", "+00:00"))
    else:
        occurred_at = datetime.now(tz=timezone.utc)

    if event == "message_created":
        message_type = payload.get("message_type")
        is_incoming = message_type == "incoming" or message_type == 0
        if not is_incoming:
            return None

        conversation = payload.get("conversation", {})
        conversation_id = str(conversation.get("id", ""))
        sender = conversation.get("meta", {}).get("sender", {})
        contact = ContactInfo(
            id=str(sender.get("id", "")),
            name=sender.get("name") or None,
            email=sender.get("email") or None,
            phone=sender.get("phone") or None,
        )
        inbox = payload.get("inbox", {})
        channel = inbox.get("channel_type", "")
        content = payload.get("content") or None
        attachments = payload.get("attachments") or []

        return GenericWebhookEvent(
            event_id=event_id,
            platform="chatwoot",
            event_type="message_created",
            conversation_id=conversation_id,
            contact=contact,
            channel=channel,
            content=content,
            attachments=attachments,
            occurred_at=occurred_at,
            raw=payload,
        )

    elif event == "conversation_status_changed":
        status = payload.get("status", "")
        if status != "resolved":
            return None

        conversation = payload.get("conversation", {})
        conversation_id = str(conversation.get("id") or payload.get("id", ""))
        sender = payload.get("meta", {}).get("sender", {})
        contact = ContactInfo(
            id=str(sender.get("id", "")),
            name=sender.get("name") or None,
            email=sender.get("email") or None,
        )

        return GenericWebhookEvent(
            event_id=event_id,
            platform="chatwoot",
            event_type="conversation_resolved",
            conversation_id=conversation_id,
            contact=contact,
            channel="",
            occurred_at=occurred_at,
            raw=payload,
        )

    # All other events are ignored
    return None
