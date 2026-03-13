"""SQLAlchemy 2.0 ORM models for the AI Context application."""
from sqlalchemy import (
    DateTime,
    Index,
    Integer,
    JSON,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, mapped_column, Mapped


class Base(DeclarativeBase):
    pass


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
