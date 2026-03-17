"""Tests for the Chatwoot-to-GenericWebhookEvent adapter."""
from datetime import datetime, timezone

import pytest

from schemas.webhook import GenericWebhookEvent
from services.webhook_adapter import chatwoot_to_generic


def _message_created_payload(
    *,
    event_id: int = 123,
    conversation_id: int = 789,
    contact_id: int = 456,
    name: str = "Jane",
    email: str = "jane@example.com",
    channel: str = "Channel::Email",
    content: str = "Hello, I need help",
    message_type: str = "incoming",
    attachments: list | None = None,
) -> dict:
    return {
        "event": "message_created",
        "id": event_id,
        "content": content,
        "message_type": message_type,
        "content_type": "text",
        "created_at": 1700000000,
        "conversation": {
            "id": conversation_id,
            "meta": {
                "sender": {
                    "id": contact_id,
                    "name": name,
                    "email": email,
                }
            },
        },
        "inbox": {"channel_type": channel},
        "attachments": attachments or [],
    }


def _conversation_resolved_payload(
    *,
    event_id: int = 789,
    conversation_id: int = 789,
    contact_id: int = 456,
) -> dict:
    return {
        "event": "conversation_status_changed",
        "id": event_id,
        "status": "resolved",
        "conversation": {"id": conversation_id},
        "meta": {"sender": {"id": contact_id}},
    }


class TestChatwootToGeneric:
    """Tests for chatwoot_to_generic() adapter."""

    def test_message_created_returns_generic_event(self):
        """chatwoot_to_generic returns GenericWebhookEvent for message_created."""
        payload = _message_created_payload()
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert isinstance(result, GenericWebhookEvent)

    def test_message_created_event_id_mapped_as_str(self):
        """chatwoot_to_generic maps payload id to event_id as str."""
        payload = _message_created_payload(event_id=123)
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.event_id == "123"

    def test_message_created_platform_is_chatwoot(self):
        """chatwoot_to_generic sets platform='chatwoot'."""
        payload = _message_created_payload()
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.platform == "chatwoot"

    def test_message_created_event_type(self):
        """chatwoot_to_generic maps message_created to event_type='message_created'."""
        payload = _message_created_payload()
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.event_type == "message_created"

    def test_message_created_conversation_id_as_str(self):
        """chatwoot_to_generic maps conversation.id to conversation_id as str."""
        payload = _message_created_payload(conversation_id=789)
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.conversation_id == "789"

    def test_message_created_contact_mapped_correctly(self):
        """chatwoot_to_generic maps conversation.meta.sender to ContactInfo."""
        payload = _message_created_payload(
            contact_id=456, name="Jane", email="jane@example.com"
        )
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.contact.id == "456"
        assert result.contact.name == "Jane"
        assert result.contact.email == "jane@example.com"

    def test_message_created_channel_from_inbox(self):
        """chatwoot_to_generic maps inbox.channel_type to channel."""
        payload = _message_created_payload(channel="Channel::Email")
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.channel == "Channel::Email"

    def test_message_created_content_mapped(self):
        """chatwoot_to_generic maps content field."""
        payload = _message_created_payload(content="Hello, I need help")
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.content == "Hello, I need help"

    def test_message_created_attachments_mapped(self):
        """chatwoot_to_generic maps attachments list."""
        att = [{"file_type": "audio", "data_url": "https://example.com/audio.mp3"}]
        payload = _message_created_payload(attachments=att)
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert len(result.attachments) == 1
        assert result.attachments[0]["file_type"] == "audio"

    def test_message_created_raw_contains_full_payload(self):
        """chatwoot_to_generic stores full payload in raw."""
        payload = _message_created_payload()
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.raw == payload

    def test_conversation_resolved_returns_generic_event(self):
        """chatwoot_to_generic returns GenericWebhookEvent for conversation_status_changed+resolved."""
        payload = _conversation_resolved_payload()
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert isinstance(result, GenericWebhookEvent)

    def test_conversation_resolved_event_type(self):
        """chatwoot_to_generic sets event_type='conversation_resolved' for resolved status."""
        payload = _conversation_resolved_payload()
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.event_type == "conversation_resolved"

    def test_conversation_resolved_platform_is_chatwoot(self):
        """chatwoot_to_generic sets platform='chatwoot' for resolved event."""
        payload = _conversation_resolved_payload()
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.platform == "chatwoot"

    def test_conversation_resolved_contact_mapped(self):
        """chatwoot_to_generic maps meta.sender.id to ContactInfo.id for resolved event."""
        payload = _conversation_resolved_payload(contact_id=456)
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.contact.id == "456"

    def test_conversation_resolved_conversation_id(self):
        """chatwoot_to_generic maps conversation.id to conversation_id for resolved event."""
        payload = _conversation_resolved_payload(conversation_id=789)
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.conversation_id == "789"

    def test_conversation_not_resolved_returns_none(self):
        """chatwoot_to_generic returns None for conversation_status_changed with status != resolved."""
        payload = {
            "event": "conversation_status_changed",
            "id": 789,
            "status": "open",
            "conversation": {"id": 789},
            "meta": {"sender": {"id": 456}},
        }
        result = chatwoot_to_generic(payload)
        assert result is None

    def test_unknown_event_returns_none(self):
        """chatwoot_to_generic returns None for unknown event types."""
        payload = {"event": "conversation_created", "id": 790}
        result = chatwoot_to_generic(payload)
        assert result is None

    def test_outgoing_message_returns_none(self):
        """chatwoot_to_generic returns None for outgoing message_created events."""
        payload = _message_created_payload(message_type="outgoing")
        result = chatwoot_to_generic(payload)
        assert result is None

    def test_message_type_zero_treated_as_incoming(self):
        """chatwoot_to_generic treats message_type=0 as incoming."""
        payload = _message_created_payload()
        payload["message_type"] = 0
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.event_type == "message_created"


class TestISOTimestampParsing:
    """Tests for ISO 8601 timestamp parsing in chatwoot_to_generic (Chatwoot v4.11+)."""

    def test_message_created_iso_timestamp_z_suffix(self):
        """chatwoot_to_generic parses created_at with Z suffix (ISO 8601 UTC)."""
        payload = _message_created_payload()
        payload["created_at"] = "2026-03-17T12:00:00Z"
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.occurred_at.year == 2026
        assert result.occurred_at.month == 3
        assert result.occurred_at.day == 17

    def test_message_created_iso_timestamp_offset(self):
        """chatwoot_to_generic parses created_at with explicit +00:00 offset."""
        payload = _message_created_payload()
        payload["created_at"] = "2026-03-17T12:00:00+00:00"
        result = chatwoot_to_generic(payload)
        assert result is not None
        assert result.occurred_at.year == 2026
        assert result.occurred_at.month == 3
        assert result.occurred_at.day == 17

    def test_message_created_invalid_timestamp_raises(self):
        """chatwoot_to_generic raises ValueError for completely invalid timestamp string."""
        payload = _message_created_payload()
        payload["created_at"] = "not-a-timestamp-and-not-iso"
        with pytest.raises((ValueError, Exception)):
            chatwoot_to_generic(payload)
