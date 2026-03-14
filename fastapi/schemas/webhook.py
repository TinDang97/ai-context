"""Normalized webhook event schema for platform-agnostic ingestion.

Any platform (Chatwoot, Langflow, etc.) that wants to inject events into the
pipeline must translate its native payload into a GenericWebhookEvent before
POSTing to /api/v1/webhooks/ingest.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ContactInfo(BaseModel):
    """Normalized contact/sender information.

    Only id is required — all other fields are optional because not every
    platform provides full contact metadata on every event.
    """

    id: str
    name: str | None = None
    email: str | None = None
    phone: str | None = None


class GenericWebhookEvent(BaseModel):
    """Platform-agnostic normalized webhook event envelope.

    All platform-specific adapters (e.g. chatwoot_to_generic) must produce
    this model before dispatching to the Procrastinate task pipeline.

    Fields:
        event_id:        Platform-specific unique event ID (used for deduplication).
        platform:        Source platform identifier (e.g. "chatwoot", "langflow").
        event_type:      Normalized event type (e.g. "message_created", "conversation_resolved").
        conversation_id: Conversation/session ID as string.
        contact:         Normalized contact/sender info.
        channel:         Channel type string (e.g. "Channel::Email", "Channel::Api").
        content:         Message text content (None if not applicable).
        attachments:     List of attachment dicts (empty if none).
        occurred_at:     UTC timestamp when the event occurred.
        raw:             Full original payload from the source platform.
    """

    event_id: str
    platform: str
    event_type: str
    conversation_id: str
    contact: ContactInfo
    channel: str
    content: str | None = None
    attachments: list[dict] = Field(default_factory=list)
    occurred_at: datetime
    raw: dict[str, Any] = Field(default_factory=dict)
