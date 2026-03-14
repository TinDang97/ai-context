"""SQLAlchemy 2.0 ORM models for the AI Context application."""
from sqlalchemy import (
    BigInteger,
    DateTime,
    Index,
    Integer,
    JSON,
    String,
    Text,
    event,
    func,
)
from sqlalchemy.engine import Connection
from sqlalchemy.orm import DeclarativeBase, mapped_column, Mapped
from sqlalchemy.schema import CreateTable


class Base(DeclarativeBase):
    pass


@event.listens_for(Base.metadata, "before_create")
def _strip_unlogged_for_non_pg(target, connection: Connection, **kwargs) -> None:  # noqa: ARG001
    """Strip UNLOGGED table prefix when the dialect is not PostgreSQL.

    SQLite does not understand UNLOGGED and raises a syntax error.
    The prefix is only meaningful for PostgreSQL; on other dialects we
    temporarily remove it so that schema creation (used in unit tests) succeeds.
    We save the original prefix list and register an after_create listener to restore it.
    """
    if connection.dialect.name != "postgresql":
        for table in target.sorted_tables:
            prefixes = getattr(table, "_prefixes", None)
            if prefixes and "UNLOGGED" in prefixes:
                table._prefixes_backup = list(prefixes)  # type: ignore[attr-defined]
                prefixes.clear()


@event.listens_for(Base.metadata, "after_create")
def _restore_unlogged_after_create(target, connection: Connection, **kwargs) -> None:  # noqa: ARG001
    """Restore UNLOGGED prefixes after DDL creation so model introspection still works."""
    if connection.dialect.name != "postgresql":
        for table in target.sorted_tables:
            backup = getattr(table, "_prefixes_backup", None)
            if backup is not None:
                table._prefixes.extend(backup)
                del table._prefixes_backup  # type: ignore[attr-defined]


class CustomerProfile(Base):
    """One row per Chatwoot contact — updated on every extraction."""

    __tablename__ = "customer_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chatwoot_contact_id: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sentiment: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )  # positive | neutral | negative | frustrated
    intent: Mapped[str | None] = mapped_column(Text, nullable=True)
    issue_category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # List[str], max 20 enforced in application layer
    key_facts: Mapped[list] = mapped_column(JSON, default=list, nullable=True)
    # List[{channel, conversation_id, timestamp}]
    channel_history: Mapped[list] = mapped_column(JSON, default=list, nullable=True)
    conversation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    first_seen: Mapped[object] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=True,
    )
    last_seen: Mapped[object] = mapped_column(
        DateTime(timezone=True),
        onupdate=func.now(),
        nullable=True,
    )


class FailedExtraction(Base):
    """Safety net — records conversations where Gemini extraction failed."""

    __tablename__ = "failed_extractions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )
    contact_id: Mapped[str] = mapped_column(String(255), nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    channel: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[object] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=True,
    )


# ---------------------------------------------------------------------------
# Redis Replacement Tables (added in migration 0002)
# ---------------------------------------------------------------------------


class ConversationBuffer(Base):
    """Replaces Redis LIST conv:buffer:* — one row per buffered message.

    UNLOGGED for performance: ephemeral buffer data, acceptable to lose on crash.
    Note: UNLOGGED is a PostgreSQL-specific DDL directive; aiosqlite ignores the prefix.
    """

    __tablename__ = "conversation_buffer"
    __table_args__ = {"prefixes": ["UNLOGGED"]}

    # BigInteger for PostgreSQL; Integer for SQLite (BigInteger doesn't auto-increment
    # in SQLite because SQLite only supports INTEGER rowid, not BIGINT).
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer(), "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    conversation_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    # Use JSON (not JSONB) so the ORM model works with both PostgreSQL and aiosqlite.
    # The Alembic migration uses JSONB explicitly for PostgreSQL.
    message: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ConversationMeta(Base):
    """Replaces Redis HASH conv:meta:* — one row per active conversation.

    UNLOGGED: metadata is reconstructed from webhooks on crash recovery.
    """

    __tablename__ = "conversation_meta"
    __table_args__ = {"prefixes": ["UNLOGGED"]}

    conversation_id: Mapped[str] = mapped_column(Text, primary_key=True)
    contact_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    channel: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str] = mapped_column(Text, nullable=False, default="")
    name: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class KvCache(Base):
    """Generic key-value cache with optional TTL.

    Replaces: assist:last:*, assist:summary:*, assist:card:*, conv:timer:*, crm:enriched:*
    UNLOGGED: cache data, safe to lose on crash.
    """

    __tablename__ = "kv_cache"
    __table_args__ = {"prefixes": ["UNLOGGED"]}

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class WebhookDedup(Base):
    """Replaces Redis SET NX webhook:dedup:* — deduplication by event_id.

    UNLOGGED: a crash loses the last batch window at most (dedup window is 24h).
    """

    __tablename__ = "webhook_dedup"
    __table_args__ = {"prefixes": ["UNLOGGED"]}

    event_id: Mapped[str] = mapped_column(Text, primary_key=True)
    created_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class LangflowCorrelation(Base):
    """Replaces langflow:cb:* — maps correlation_id to conversation + contact.

    Regular (not UNLOGGED): correlation data matters for correct callback routing.
    """

    __tablename__ = "langflow_correlation"

    correlation_id: Mapped[str] = mapped_column(Text, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(Text, nullable=False)
    contact_id: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class LangflowResult(Base):
    """Replaces langflow:result:* — stores Langflow response keyed by correlation_id.

    Regular (not UNLOGGED): result data matters.
    """

    __tablename__ = "langflow_result"

    correlation_id: Mapped[str] = mapped_column(Text, primary_key=True)
    conversation_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Use JSON for portability; Alembic migration uses JSONB for PostgreSQL.
    result: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class AssistNotification(Base):
    """Stores payloads for LISTEN/NOTIFY — avoids PostgreSQL 8KB NOTIFY payload limit.

    Replaces direct Redis pub/sub (assist:{conversation_id} channels).
    UNLOGGED: ephemeral notification data.
    """

    __tablename__ = "assist_notification"
    __table_args__ = {"prefixes": ["UNLOGGED"]}

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer(), "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    conversation_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
