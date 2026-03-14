"""Procrastinate periodic task for TTL-based row cleanup.

Runs hourly to delete expired rows from ephemeral UNLOGGED tables, preventing
unbounded row growth. AssistNotification uses created_at age (no expires_at).
"""
import logging
from datetime import datetime, timezone, timedelta

from sqlalchemy import delete, func

from db.engine import async_session
from db.models import (
    AssistNotification,
    KvCache,
    LangflowCorrelation,
    LangflowResult,
    WebhookDedup,
)
from procrastinate_app import app

logger = logging.getLogger(__name__)

_ASSIST_NOTIFICATION_MAX_AGE_HOURS = 1


@app.periodic(cron="0 * * * *")
@app.task(queue="ingest")
async def cleanup_expired_rows(timestamp: int) -> int:
    """Delete expired rows from all TTL-managed tables.

    Runs hourly (Procrastinate periodic scheduler injects Unix epoch timestamp).
    Returns the total count of deleted rows across all 5 tables.

    Args:
        timestamp: Unix epoch of the scheduled run (injected by Procrastinate).
    """
    total_deleted = 0
    now = datetime.now(timezone.utc)
    assist_cutoff = now - timedelta(hours=_ASSIST_NOTIFICATION_MAX_AGE_HOURS)

    async with async_session() as session:
        # kv_cache: only delete rows with an explicit expiry (NULL = no TTL)
        result = await session.execute(
            delete(KvCache).where(
                KvCache.expires_at.is_not(None),
                KvCache.expires_at < now,
            )
        )
        total_deleted += result.rowcount

        # webhook_dedup: all rows have expires_at (non-nullable)
        result = await session.execute(
            delete(WebhookDedup).where(WebhookDedup.expires_at < now)
        )
        total_deleted += result.rowcount

        # langflow_correlation: all rows have expires_at (non-nullable)
        result = await session.execute(
            delete(LangflowCorrelation).where(LangflowCorrelation.expires_at < now)
        )
        total_deleted += result.rowcount

        # langflow_result: all rows have expires_at (non-nullable)
        result = await session.execute(
            delete(LangflowResult).where(LangflowResult.expires_at < now)
        )
        total_deleted += result.rowcount

        # assist_notification: no expires_at — clean up rows older than 1 hour
        result = await session.execute(
            delete(AssistNotification).where(
                AssistNotification.created_at < assist_cutoff
            )
        )
        total_deleted += result.rowcount

        await session.commit()

    logger.info("TTL cleanup complete: %d rows deleted", total_deleted)
    return total_deleted
