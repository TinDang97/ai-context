"""Tests for conversation buffer service."""
import json

import pytest


class TestBufferMessage:
    """Tests for buffer_message function."""

    async def test_buffer_message_appends_to_redis_list(self, redis_client):
        """buffer_message appends content to Redis list at key conv:buffer:{id}."""
        from services.conversation_buffer import buffer_message

        await buffer_message(
            redis_client,
            conversation_id=789,
            content="Hello, I need help",
            contact_id=456,
            channel="Channel::Email",
        )

        key = "conv:buffer:789"
        items = await redis_client.lrange(key, 0, -1)
        assert len(items) == 1
        msg = json.loads(items[0])
        assert msg["content"] == "Hello, I need help"
        assert msg["contact_id"] == 456
        assert msg["channel"] == "Channel::Email"
        assert "timestamp" in msg

    async def test_buffer_message_multiple_appends(self, redis_client):
        """Multiple buffer_message calls append in order."""
        from services.conversation_buffer import buffer_message

        await buffer_message(redis_client, 789, "First message", 456, "Channel::Email")
        await buffer_message(redis_client, 789, "Second message", 456, "Channel::Email")
        await buffer_message(redis_client, 789, "Third message", 456, "Channel::Email")

        key = "conv:buffer:789"
        items = await redis_client.lrange(key, 0, -1)
        assert len(items) == 3
        assert json.loads(items[0])["content"] == "First message"
        assert json.loads(items[2])["content"] == "Third message"

    async def test_buffer_message_stores_metadata_on_first_message(self, redis_client):
        """First message stores contact metadata at conv:meta:{id}."""
        from services.conversation_buffer import buffer_message

        await buffer_message(
            redis_client,
            conversation_id=789,
            content="Hello",
            contact_id=456,
            channel="Channel::Email",
            email="jane@example.com",
            name="Jane",
        )

        meta_key = "conv:meta:789"
        meta = await redis_client.hgetall(meta_key)
        assert meta[b"contact_id"] == b"456"
        assert meta[b"channel"] == b"Channel::Email"
        assert meta[b"email"] == b"jane@example.com"
        assert meta[b"name"] == b"Jane"

    async def test_buffer_message_metadata_preserved_on_subsequent_messages(
        self, redis_client
    ):
        """Subsequent messages do not overwrite existing contact metadata."""
        from services.conversation_buffer import buffer_message

        # First message sets metadata
        await buffer_message(
            redis_client, 789, "First", 456, "Channel::Email", "jane@example.com", "Jane"
        )
        # Second message with different (wrong) metadata — should not overwrite
        await buffer_message(
            redis_client, 789, "Second", 999, "Channel::Api", "other@example.com", "Other"
        )

        meta_key = "conv:meta:789"
        meta = await redis_client.hgetall(meta_key)
        # Original metadata preserved
        assert meta[b"contact_id"] == b"456"
        assert meta[b"name"] == b"Jane"


class TestDrainBuffer:
    """Tests for drain_buffer function."""

    async def test_drain_buffer_returns_all_messages_and_clears_key(self, redis_client):
        """drain_buffer returns all messages and deletes the buffer key."""
        from services.conversation_buffer import buffer_message, drain_buffer

        await buffer_message(redis_client, 789, "First", 456, "Channel::Email")
        await buffer_message(redis_client, 789, "Second", 456, "Channel::Email")

        messages, _ = await drain_buffer(redis_client, 789)

        assert len(messages) == 2
        assert messages[0]["content"] == "First"
        assert messages[1]["content"] == "Second"

        # Key should be deleted
        key = "conv:buffer:789"
        length = await redis_client.llen(key)
        assert length == 0

    async def test_drain_buffer_on_empty_key_returns_empty_list(self, redis_client):
        """drain_buffer on missing key returns empty list."""
        from services.conversation_buffer import drain_buffer

        messages, meta = await drain_buffer(redis_client, 999)

        assert messages == []
        assert meta is None

    async def test_drain_buffer_returns_contact_metadata(self, redis_client):
        """drain_buffer returns contact metadata dict."""
        from services.conversation_buffer import buffer_message, drain_buffer

        await buffer_message(
            redis_client, 789, "Hello", 456, "Channel::Email", "jane@example.com", "Jane"
        )

        messages, meta = await drain_buffer(redis_client, 789)

        assert meta is not None
        assert meta["contact_id"] == "456"
        assert meta["channel"] == "Channel::Email"
        assert meta["email"] == "jane@example.com"
        assert meta["name"] == "Jane"

    async def test_drain_buffer_deletes_meta_key(self, redis_client):
        """drain_buffer deletes the meta key after reading."""
        from services.conversation_buffer import buffer_message, drain_buffer

        await buffer_message(
            redis_client, 789, "Hello", 456, "Channel::Email", "jane@example.com", "Jane"
        )

        await drain_buffer(redis_client, 789)

        meta_key = "conv:meta:789"
        exists = await redis_client.exists(meta_key)
        assert exists == 0

    async def test_drain_buffer_isolation_between_conversations(self, redis_client):
        """Draining one conversation does not affect another."""
        from services.conversation_buffer import buffer_message, drain_buffer

        await buffer_message(redis_client, 100, "Conv 100 msg", 1, "Channel::Email")
        await buffer_message(redis_client, 200, "Conv 200 msg", 2, "Channel::Api")

        messages_100, _ = await drain_buffer(redis_client, 100)

        assert len(messages_100) == 1
        assert messages_100[0]["content"] == "Conv 100 msg"

        # Conv 200 still intact
        key_200 = "conv:buffer:200"
        items_200 = await redis_client.lrange(key_200, 0, -1)
        assert len(items_200) == 1
