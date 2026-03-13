"""Tests for GenericWebhookEvent and ContactInfo Pydantic schemas."""
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from schemas.webhook import ContactInfo, GenericWebhookEvent


class TestContactInfo:
    """Tests for ContactInfo model."""

    def test_accepts_id_only(self):
        """ContactInfo accepts id-only; name, email, phone are optional."""
        contact = ContactInfo(id="42")
        assert contact.id == "42"
        assert contact.name is None
        assert contact.email is None
        assert contact.phone is None

    def test_accepts_all_fields(self):
        """ContactInfo accepts all optional fields."""
        contact = ContactInfo(id="42", name="Jane", email="jane@example.com", phone="+1234567890")
        assert contact.id == "42"
        assert contact.name == "Jane"
        assert contact.email == "jane@example.com"
        assert contact.phone == "+1234567890"

    def test_rejects_missing_id(self):
        """ContactInfo raises ValidationError when id is missing."""
        with pytest.raises(ValidationError):
            ContactInfo(name="Jane")


class TestGenericWebhookEvent:
    """Tests for GenericWebhookEvent model."""

    def _make_valid_event(self, **overrides) -> dict:
        base = {
            "event_id": "evt-001",
            "platform": "chatwoot",
            "event_type": "message_created",
            "conversation_id": "789",
            "contact": {"id": "456", "name": "Jane", "email": "jane@example.com"},
            "channel": "Channel::Email",
            "occurred_at": datetime(2025, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
        }
        base.update(overrides)
        return base

    def test_validates_all_required_fields(self):
        """GenericWebhookEvent validates all required fields successfully."""
        data = self._make_valid_event()
        event = GenericWebhookEvent(**data)
        assert event.event_id == "evt-001"
        assert event.platform == "chatwoot"
        assert event.event_type == "message_created"
        assert event.conversation_id == "789"
        assert event.contact.id == "456"
        assert event.channel == "Channel::Email"
        assert event.occurred_at == datetime(2025, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

    def test_rejects_missing_platform(self):
        """GenericWebhookEvent raises ValidationError when platform is missing."""
        data = self._make_valid_event()
        del data["platform"]
        with pytest.raises(ValidationError):
            GenericWebhookEvent(**data)

    def test_rejects_missing_event_id(self):
        """GenericWebhookEvent raises ValidationError when event_id is missing."""
        data = self._make_valid_event()
        del data["event_id"]
        with pytest.raises(ValidationError):
            GenericWebhookEvent(**data)

    def test_rejects_missing_conversation_id(self):
        """GenericWebhookEvent raises ValidationError when conversation_id is missing."""
        data = self._make_valid_event()
        del data["conversation_id"]
        with pytest.raises(ValidationError):
            GenericWebhookEvent(**data)

    def test_rejects_missing_occurred_at(self):
        """GenericWebhookEvent raises ValidationError when occurred_at is missing."""
        data = self._make_valid_event()
        del data["occurred_at"]
        with pytest.raises(ValidationError):
            GenericWebhookEvent(**data)

    def test_defaults_attachments_to_empty_list(self):
        """GenericWebhookEvent defaults attachments to empty list."""
        event = GenericWebhookEvent(**self._make_valid_event())
        assert event.attachments == []

    def test_defaults_raw_to_empty_dict(self):
        """GenericWebhookEvent defaults raw to empty dict."""
        event = GenericWebhookEvent(**self._make_valid_event())
        assert event.raw == {}

    def test_defaults_content_to_none(self):
        """GenericWebhookEvent defaults content to None."""
        event = GenericWebhookEvent(**self._make_valid_event())
        assert event.content is None

    def test_accepts_content_value(self):
        """GenericWebhookEvent accepts explicit content string."""
        event = GenericWebhookEvent(**self._make_valid_event(content="Hello, help me"))
        assert event.content == "Hello, help me"

    def test_accepts_attachments_list(self):
        """GenericWebhookEvent accepts non-empty attachments list."""
        att = [{"file_type": "audio", "data_url": "https://example.com/audio.mp3"}]
        event = GenericWebhookEvent(**self._make_valid_event(attachments=att))
        assert len(event.attachments) == 1
        assert event.attachments[0]["file_type"] == "audio"

    def test_accepts_raw_payload(self):
        """GenericWebhookEvent accepts raw payload dict."""
        raw = {"event": "message_created", "id": 123}
        event = GenericWebhookEvent(**self._make_valid_event(raw=raw))
        assert event.raw["id"] == 123
