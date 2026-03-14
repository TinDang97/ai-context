"""PostgreSQL LISTEN/NOTIFY fan-out service.

Provides:
- PostgresListener: singleton class managing ONE persistent asyncpg connection for LISTEN/NOTIFY.
  Multiple SSE clients subscribe via asyncio.Queue fan-out from a single add_listener callback.

Design decisions:
- Uses asyncpg (already installed) instead of psycopg3 (not installed).
- asyncpg connections are autocommit by default — no special flag needed for LISTEN.
- Dedicated connection separate from SQLAlchemy asyncpg pool (SQLAlchemy transactions block LISTEN).
- _dispatch is a synchronous def (NOT async) because asyncpg calls add_listener callbacks
  synchronously from its protocol layer. Uses queue.put_nowait() — never await queue.put().
- Channel names use underscore prefix (assist_{conversation_id}), NOT colon — PostgreSQL
  identifier constraint prohibits colons in unquoted channel names.
- INSERT-before-NOTIFY pattern: AssistNotification table stores full JSON; NOTIFY carries only
  the row ID to avoid PostgreSQL's 8KB payload limit.
"""
import asyncio
import logging
from collections import defaultdict
from typing import DefaultDict

import asyncpg

logger = logging.getLogger(__name__)

_PG_NOTIFY_CHANNEL_PREFIX = "assist_"  # underscore — PostgreSQL identifiers cannot contain colons


class PostgresListener:
    """ONE persistent asyncpg connection for LISTEN/NOTIFY fan-out.

    CRITICAL: This connection is separate from the SQLAlchemy asyncpg pool.
    SQLAlchemy manages transactions; LISTEN requires autocommit mode.
    asyncpg connections are autocommit by default — no special flag needed.

    Fan-out: each subscribe() call appends an asyncio.Queue to the channel list.
    The add_listener callback puts the payload into ALL queues for the channel.
    """

    def __init__(self) -> None:
        self._conn: asyncpg.Connection | None = None
        self._queues: DefaultDict[str, list[asyncio.Queue]] = defaultdict(list)

    async def start(self, dsn: str) -> None:
        """Open dedicated asyncpg connection. Called once in FastAPI lifespan.

        Args:
            dsn: PostgreSQL DSN in asyncpg format (postgresql://user:pass@host/db).
                 Strip 'postgresql+asyncpg://' prefix to 'postgresql://' before calling.
        """
        self._conn = await asyncpg.connect(dsn)
        logger.info("PostgresListener: connected")

    async def stop(self) -> None:
        """Close the connection. Called in FastAPI lifespan shutdown."""
        if self._conn:
            await self._conn.close()
            self._conn = None
            logger.info("PostgresListener: connection closed")

    async def notify(self, channel: str, payload: str) -> None:
        """Send pg_notify on the dedicated connection.

        Caller must INSERT AssistNotification row first and pass str(row_id) as payload.
        Channel name must be a valid PostgreSQL identifier (no colons — use underscores).

        Args:
            channel: PostgreSQL channel name (e.g. 'assist_123').
            payload: Notification payload — typically the AssistNotification row ID as a string.
        """
        assert self._conn is not None, "PostgresListener.start() must be called before notify()"
        await self._conn.execute("SELECT pg_notify($1, $2)", channel, payload)

    async def subscribe(self, channel: str) -> asyncio.Queue:
        """Register a new asyncio.Queue for the channel. Returns the Queue.

        When the first subscriber registers for a channel, issues LISTEN via asyncpg
        add_listener. Subsequent subscribers on the same channel reuse the existing listener.

        Args:
            channel: PostgreSQL channel name (e.g. 'assist_123').

        Returns:
            A new asyncio.Queue that will receive all future NOTIFY payloads for the channel.
        """
        assert self._conn is not None, "PostgresListener.start() must be called before subscribe()"
        queue: asyncio.Queue = asyncio.Queue()
        if not self._queues[channel]:
            # First subscriber — issue LISTEN via asyncpg callback
            await self._conn.add_listener(channel, self._dispatch)
            logger.debug("PostgresListener: LISTEN %s", channel)
        self._queues[channel].append(queue)
        return queue

    async def unsubscribe(self, channel: str, queue: asyncio.Queue) -> None:
        """Remove queue from fan-out list. UNLISTEN when last subscriber leaves.

        Args:
            channel: PostgreSQL channel name.
            queue: The asyncio.Queue returned by a previous subscribe() call.
        """
        try:
            self._queues[channel].remove(queue)
        except ValueError:
            pass
        if not self._queues[channel]:
            del self._queues[channel]
            if self._conn:
                await self._conn.remove_listener(channel, self._dispatch)
                logger.debug("PostgresListener: UNLISTEN %s", channel)

    def _dispatch(self, conn: asyncpg.Connection, pid: int, channel: str, payload: str) -> None:
        """asyncpg listener callback — synchronous, called from asyncpg event loop integration.

        CRITICAL: Must be a regular def, NOT async def. asyncpg calls this synchronously
        from its protocol layer. Uses put_nowait() — never await put().

        Args:
            conn: asyncpg connection (unused — we use self._conn).
            pid: PostgreSQL backend PID of the notifying process.
            channel: Channel name that received the NOTIFY.
            payload: NOTIFY payload string.
        """
        for q in list(self._queues.get(channel, [])):
            q.put_nowait(payload)
