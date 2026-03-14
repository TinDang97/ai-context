"""PostgreSQL-backed conversation message accumulator.

Buffers incoming messages per conversation until resolution or idle timeout.
Uses the conversation_buffer table (replaces Redis LIST conv:buffer:*) and
the conversation_meta table (replaces Redis HASH conv:meta:*).
"""
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import ConversationBuffer, ConversationMeta


async def buffer_message(
    session: AsyncSession,
    conversation_id: str,
    content: str,
    contact_id: str,
    channel: str,
    email: str = "",
    name: str = "",
) -> None:
    """Append a message to the conversation buffer.

    Inserts a row into conversation_buffer and upserts conversation_meta
    using first-message-wins semantics (INSERT OR IGNORE / ON CONFLICT DO NOTHING).

    Args:
        session: Async SQLAlchemy session.
        conversation_id: Chatwoot conversation ID.
        content: Message text content.
        contact_id: Chatwoot contact ID of the sender.
        channel: Chatwoot channel type (e.g., "Channel::Email").
        email: Contact email address (optional, only stored on first message).
        name: Contact display name (optional, only stored on first message).
    """
    message = {
        "content": content,
        "contact_id": contact_id,
        "channel": channel,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    session.add(ConversationBuffer(conversation_id=conversation_id, message=message))

    # First-message-wins: INSERT OR IGNORE (SQLite) / ON CONFLICT DO NOTHING (PostgreSQL)
    # Using SQLite-compatible dialect insert which maps to the correct SQL for each engine.
    dialect_name = session.bind.dialect.name if session.bind else _get_dialect(session)

    if dialect_name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        stmt = (
            pg_insert(ConversationMeta)
            .values(
                conversation_id=conversation_id,
                contact_id=str(contact_id),
                channel=channel,
                email=email,
                name=name,
            )
            .on_conflict_do_nothing(index_elements=["conversation_id"])
        )
        await session.execute(stmt)
    else:
        # SQLite: use INSERT OR IGNORE via the sqlite dialect insert
        stmt = (
            sqlite_insert(ConversationMeta)
            .values(
                conversation_id=conversation_id,
                contact_id=str(contact_id),
                channel=channel,
                email=email,
                name=name,
            )
            .prefix_with("OR IGNORE")
        )
        await session.execute(stmt)

    await session.commit()


def _get_dialect(session: AsyncSession) -> str:
    """Extract dialect name from session when session.bind is None (typical for async)."""
    # For async sessions, access the dialect through the sync engine
    try:
        return session.get_bind().dialect.name  # type: ignore[return-value]
    except Exception:
        return "unknown"


async def drain_buffer(
    session: AsyncSession,
    conversation_id: str,
) -> tuple[list[dict], dict | None]:
    """Atomically read and delete all buffered messages for a conversation.

    Selects all buffer rows in insertion order, then deletes them.
    Also reads and deletes the conversation_meta row.

    Cross-dialect note: PostgreSQL supports DELETE ... RETURNING which allows
    atomic read+delete in one statement. SQLite does not. We use a two-step
    SELECT then DELETE within the same session for portability.

    Args:
        session: Async SQLAlchemy session.
        conversation_id: Chatwoot conversation ID.

    Returns:
        A tuple of (messages, contact_meta):
        - messages: List of message dicts ordered by insertion (id ASC).
        - contact_meta: Dict with contact fields, or None if no meta found.
    """
    # Read buffer rows ordered by id (insertion order)
    buf_result = await session.execute(
        select(ConversationBuffer)
        .where(ConversationBuffer.conversation_id == conversation_id)
        .order_by(ConversationBuffer.id)
    )
    buf_rows = buf_result.scalars().all()

    # Read meta row
    meta_result = await session.execute(
        select(ConversationMeta).where(ConversationMeta.conversation_id == conversation_id)
    )
    meta_row = meta_result.scalar_one_or_none()

    if not buf_rows and meta_row is None:
        return [], None

    messages = [row.message for row in buf_rows]

    contact_meta: dict | None = None
    if meta_row is not None:
        contact_meta = {
            "contact_id": meta_row.contact_id,
            "channel": meta_row.channel,
            "email": meta_row.email,
            "name": meta_row.name,
        }

    # Delete buffer rows
    await session.execute(
        delete(ConversationBuffer).where(ConversationBuffer.conversation_id == conversation_id)
    )
    # Delete meta row
    await session.execute(
        delete(ConversationMeta).where(ConversationMeta.conversation_id == conversation_id)
    )

    await session.commit()

    return messages, contact_meta
