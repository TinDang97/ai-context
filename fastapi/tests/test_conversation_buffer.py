"""Tests for conversation buffer service using PostgreSQL (db_session fixture)."""
import pytest


class TestBufferMessage:
    """Tests for buffer_message with AsyncSession."""

    async def test_buffer_message_inserts_buffer_row(self, db_session):
        """buffer_message inserts a row into conversation_buffer."""
        from services.conversation_buffer import buffer_message
        from sqlalchemy import select
        from db.models import ConversationBuffer

        await buffer_message(
            db_session,
            conversation_id="789",
            content="Hello, I need help",
            contact_id="456",
            channel="Channel::Email",
        )

        result = await db_session.execute(
            select(ConversationBuffer).where(ConversationBuffer.conversation_id == "789")
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        msg = rows[0].message
        assert msg["content"] == "Hello, I need help"
        assert msg["contact_id"] == "456"
        assert msg["channel"] == "Channel::Email"
        assert "timestamp" in msg

    async def test_buffer_message_upserts_conversation_meta(self, db_session):
        """buffer_message upserts a row into conversation_meta (one per conversation)."""
        from services.conversation_buffer import buffer_message
        from sqlalchemy import select
        from db.models import ConversationMeta

        await buffer_message(
            db_session,
            conversation_id="789",
            content="Hello",
            contact_id="456",
            channel="Channel::Email",
            email="jane@example.com",
            name="Jane",
        )

        result = await db_session.execute(
            select(ConversationMeta).where(ConversationMeta.conversation_id == "789")
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        meta = rows[0]
        assert meta.contact_id == "456"
        assert meta.channel == "Channel::Email"
        assert meta.email == "jane@example.com"
        assert meta.name == "Jane"

    async def test_buffer_message_two_calls_two_buffer_rows_one_meta_row(self, db_session):
        """Two buffer_message calls for same conversation → 2 buffer rows, 1 meta row."""
        from services.conversation_buffer import buffer_message
        from sqlalchemy import select
        from db.models import ConversationBuffer, ConversationMeta

        await buffer_message(
            db_session, "789", "First message", "456", "Channel::Email",
            "jane@example.com", "Jane"
        )
        await buffer_message(
            db_session, "789", "Second message", "456", "Channel::Email",
            "other@example.com", "Other"
        )

        buf_result = await db_session.execute(
            select(ConversationBuffer).where(ConversationBuffer.conversation_id == "789")
        )
        buf_rows = buf_result.scalars().all()
        assert len(buf_rows) == 2

        meta_result = await db_session.execute(
            select(ConversationMeta).where(ConversationMeta.conversation_id == "789")
        )
        meta_rows = meta_result.scalars().all()
        assert len(meta_rows) == 1
        # First-message-wins: original metadata preserved
        assert meta_rows[0].name == "Jane"
        assert meta_rows[0].email == "jane@example.com"


class TestDrainBuffer:
    """Tests for drain_buffer with AsyncSession."""

    async def test_drain_buffer_returns_all_messages_and_meta(self, db_session):
        """drain_buffer returns all messages and meta, then deletes them."""
        from services.conversation_buffer import buffer_message, drain_buffer
        from sqlalchemy import select
        from db.models import ConversationBuffer, ConversationMeta

        await buffer_message(
            db_session, "789", "First", "456", "Channel::Email", "jane@example.com", "Jane"
        )
        await buffer_message(
            db_session, "789", "Second", "456", "Channel::Email"
        )

        messages, meta = await drain_buffer(db_session, "789")

        assert len(messages) == 2
        assert messages[0]["content"] == "First"
        assert messages[1]["content"] == "Second"

        assert meta is not None
        assert meta["contact_id"] == "456"
        assert meta["name"] == "Jane"
        assert meta["email"] == "jane@example.com"

        # Buffer should be empty after drain
        buf_result = await db_session.execute(
            select(ConversationBuffer).where(ConversationBuffer.conversation_id == "789")
        )
        assert buf_result.scalars().all() == []

        # Meta should be gone after drain
        meta_result = await db_session.execute(
            select(ConversationMeta).where(ConversationMeta.conversation_id == "789")
        )
        assert meta_result.scalars().all() == []

    async def test_drain_buffer_empty_returns_empty_list_and_none(self, db_session):
        """drain_buffer on empty conversation returns ([], None)."""
        from services.conversation_buffer import drain_buffer

        messages, meta = await drain_buffer(db_session, "nonexistent-conv")

        assert messages == []
        assert meta is None

    async def test_drain_buffer_second_call_is_empty(self, db_session):
        """drain_buffer on same conversation twice: second call returns ([], None)."""
        from services.conversation_buffer import buffer_message, drain_buffer

        await buffer_message(db_session, "789", "Hello", "456", "Channel::Email")

        messages1, meta1 = await drain_buffer(db_session, "789")
        assert len(messages1) == 1

        messages2, meta2 = await drain_buffer(db_session, "789")
        assert messages2 == []
        assert meta2 is None

    async def test_drain_buffer_does_not_affect_other_conversations(self, db_session):
        """Draining one conversation does not affect another."""
        from services.conversation_buffer import buffer_message, drain_buffer
        from sqlalchemy import select
        from db.models import ConversationBuffer

        await buffer_message(db_session, "100", "Conv 100 msg", "1", "Channel::Email")
        await buffer_message(db_session, "200", "Conv 200 msg", "2", "Channel::Api")

        messages_100, _ = await drain_buffer(db_session, "100")

        assert len(messages_100) == 1
        assert messages_100[0]["content"] == "Conv 100 msg"

        # Conv 200 still intact
        result = await db_session.execute(
            select(ConversationBuffer).where(ConversationBuffer.conversation_id == "200")
        )
        rows = result.scalars().all()
        assert len(rows) == 1
