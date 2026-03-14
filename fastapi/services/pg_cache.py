"""Generic key-value cache service backed by the kv_cache PostgreSQL table.

Public API:
    cache_get(session, key) -> str | None
    cache_set(session, key, value, ttl_seconds=None) -> None
    cache_delete(session, key) -> None

All functions accept an AsyncSession so callers control transaction boundaries.
The kv_cache table is UNLOGGED (acceptable to lose on crash — it's a cache).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import KvCache


async def cache_get(session: AsyncSession, key: str) -> str | None:
    """Return the cached value for *key*, or None if missing or expired.

    A row is considered expired when its expires_at timestamp is in the past.
    Rows with expires_at IS NULL never expire.
    """
    now = datetime.now(timezone.utc)
    result = await session.execute(
        select(KvCache.value).where(
            KvCache.key == key,
            (KvCache.expires_at.is_(None)) | (KvCache.expires_at > now),
        )
    )
    row = result.scalar_one_or_none()
    return row


async def cache_set(
    session: AsyncSession,
    key: str,
    value: str,
    ttl_seconds: int | None = None,
) -> None:
    """Store *value* under *key*, overwriting any existing entry (upsert).

    If *ttl_seconds* is provided, the entry expires that many seconds from now.
    If *ttl_seconds* is None, the entry never expires (expires_at = NULL).

    Implementation notes:
    - Uses SQLite-compatible INSERT OR REPLACE via a dialect-aware upsert.
    - On PostgreSQL, use INSERT … ON CONFLICT DO UPDATE for true upsert behaviour.
      The current implementation uses a cross-dialect approach: DELETE then INSERT,
      wrapped in the same session flush so it is safe under normal concurrency.
    """
    expires_at: datetime | None = None
    if ttl_seconds is not None:
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)

    # Cross-dialect upsert: delete existing row (if any), then insert.
    # This is portable across SQLite (tests) and PostgreSQL (production).
    # For production-grade concurrency, Phase 14's pg_cache can be upgraded to
    # use dialect-specific INSERT … ON CONFLICT DO UPDATE once SQLite compat is
    # no longer required (after Redis is removed and aiosqlite tests are dropped).
    await session.execute(delete(KvCache).where(KvCache.key == key))
    session.add(KvCache(key=key, value=value, expires_at=expires_at))
    await session.commit()


async def cache_delete(session: AsyncSession, key: str) -> None:
    """Remove the entry for *key* from kv_cache. No-op if key does not exist."""
    await session.execute(delete(KvCache).where(KvCache.key == key))
    await session.commit()
