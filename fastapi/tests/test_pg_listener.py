"""Tests for PostgresListener: subscribe/unsubscribe/notify/fan-out.

Tests verify:
- subscribe returns an asyncio.Queue
- two subscribers to the same channel both receive the payload (fan-out)
- unsubscribe removes the queue so _dispatch no longer puts to it
- unsubscribe of the last subscriber calls remove_listener on the connection
- notify calls conn.execute("SELECT pg_notify($1, $2)", channel, payload)
- start connects using asyncpg.connect(dsn)
- stop closes the connection
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.fixture
def mock_conn():
    """AsyncMock asyncpg connection."""
    conn = AsyncMock()
    conn.add_listener = AsyncMock()
    conn.remove_listener = AsyncMock()
    conn.execute = AsyncMock()
    conn.close = AsyncMock()
    return conn


@pytest.fixture
async def listener(mock_conn):
    """PostgresListener with a pre-connected mock asyncpg connection."""
    from services.pg_notify import PostgresListener

    pl = PostgresListener()
    pl._conn = mock_conn
    return pl


# ---------------------------------------------------------------------------
# test_subscribe_returns_queue
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_subscribe_returns_queue(listener):
    """subscribe('ch') returns an asyncio.Queue."""
    q = await listener.subscribe("ch")
    assert isinstance(q, asyncio.Queue)


# ---------------------------------------------------------------------------
# test_fan_out_two_subscribers
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_fan_out_two_subscribers(listener):
    """Two subscribe('ch') calls; _dispatch puts payload in both queues."""
    q1 = await listener.subscribe("ch")
    q2 = await listener.subscribe("ch")

    # _dispatch is the synchronous callback registered with add_listener
    listener._dispatch(conn=None, pid=0, channel="ch", payload="hello")

    assert q1.get_nowait() == "hello"
    assert q2.get_nowait() == "hello"


# ---------------------------------------------------------------------------
# test_unsubscribe_removes_queue
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_unsubscribe_removes_queue(listener):
    """After unsubscribe, _dispatch no longer puts to the removed queue."""
    q1 = await listener.subscribe("ch")
    q2 = await listener.subscribe("ch")

    await listener.unsubscribe("ch", q1)

    # Dispatch — only q2 should receive
    listener._dispatch(conn=None, pid=0, channel="ch", payload="world")

    assert q2.get_nowait() == "world"
    assert q1.empty()


# ---------------------------------------------------------------------------
# test_unsubscribe_last_calls_remove_listener
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_unsubscribe_last_calls_remove_listener(listener, mock_conn):
    """When last subscriber leaves, remove_listener is called on the connection."""
    q = await listener.subscribe("last_ch")

    await listener.unsubscribe("last_ch", q)

    mock_conn.remove_listener.assert_called_once_with("last_ch", listener._dispatch)


# ---------------------------------------------------------------------------
# test_notify_calls_pg_notify
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_notify_calls_pg_notify(listener, mock_conn):
    """notify('ch', '42') calls conn.execute('SELECT pg_notify($1, $2)', 'ch', '42')."""
    await listener.notify("ch", "42")

    mock_conn.execute.assert_called_once_with("SELECT pg_notify($1, $2)", "ch", "42")


# ---------------------------------------------------------------------------
# test_start_connects
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_start_connects():
    """start(dsn) calls asyncpg.connect(dsn)."""
    from services.pg_notify import PostgresListener

    pl = PostgresListener()
    fake_conn = AsyncMock()

    with patch("services.pg_notify.asyncpg.connect", new=AsyncMock(return_value=fake_conn)) as mock_connect:
        await pl.start("postgresql://localhost/test")
        mock_connect.assert_called_once_with("postgresql://localhost/test")
        assert pl._conn is fake_conn


# ---------------------------------------------------------------------------
# test_stop_closes
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_stop_closes(listener, mock_conn):
    """stop() calls conn.close() and sets _conn to None."""
    await listener.stop()

    mock_conn.close.assert_called_once()
    assert listener._conn is None
