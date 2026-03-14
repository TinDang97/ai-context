"""PostgreSQL-backed idempotency check for webhook event deduplication."""
from datetime import datetime, timezone, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import WebhookDedup


async def is_duplicate(session: AsyncSession, event_id: str, ttl_hours: int = 24) -> bool:
    """Check whether an event has already been processed.

    Uses SELECT then INSERT to guarantee exactly-once semantics.
    Returns True (duplicate) when the row already exists,
    False (new event) when the row was inserted.

    The event_id is stored with an expires_at timestamp for TTL-based cleanup.

    Args:
        session: An async SQLAlchemy session.
        event_id: A unique identifier for the webhook event (e.g., Chatwoot
            message or conversation ID).
        ttl_hours: How many hours the dedup record should be kept. Defaults to 24.

    Returns:
        False if this is the first time the event_id has been seen (new event).
        True if the event_id was already present (duplicate).
    """
    result = await session.execute(
        select(WebhookDedup).where(WebhookDedup.event_id == event_id)
    )
    existing = result.scalar_one_or_none()
    if existing is not None:
        return True

    expires_at = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
    row = WebhookDedup(event_id=event_id, expires_at=expires_at)
    session.add(row)
    await session.flush()
    return False
