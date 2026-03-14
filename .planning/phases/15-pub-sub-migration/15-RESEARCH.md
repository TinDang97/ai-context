# Phase 15: Pub/Sub Migration - Research

**Researched:** 2026-03-14
**Domain:** PostgreSQL LISTEN/NOTIFY, asyncio.Queue fan-out, SSE streaming
**Confidence:** HIGH

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| PUBSUB-01 | Assist SSE streaming uses PostgreSQL LISTEN/NOTIFY instead of Redis PUBLISH/SUBSCRIBE | PostgresListener class using asyncpg `add_listener` + `execute("SELECT pg_notify(...)")` replaces aioredis in `tasks/assist.py`, `routers/webhooks.py`, `services/sse_hub.py` |
| PUBSUB-02 | PostgresListener class fans out notifications to multiple SSE clients via asyncio queues | Single asyncpg persistent connection; each `subscribe()` call appends an `asyncio.Queue` to a per-channel list; `add_listener` callback puts payload into all queues |
</phase_requirements>

---

## Summary

Phase 15 replaces Redis PUBLISH/SUBSCRIBE with PostgreSQL LISTEN/NOTIFY for real-time assist event delivery to SSE clients. The migration is isolated to five files: `services/pg_notify.py` (new), `services/sse_hub.py`, `tasks/assist.py`, `routers/webhooks.py`, and `routers/assist.py`, plus `main.py` for lifespan wiring.

The critical architectural decision concerns the driver: the migration plan specifies psycopg3, but **asyncpg is already installed** (`asyncpg>=0.30.0` in pyproject.toml, version 0.31.0 confirmed). asyncpg's `add_listener(channel, callback)` / `remove_listener(channel, callback)` API provides callback-based LISTEN/NOTIFY natively without importing psycopg3. Using asyncpg avoids adding a new dependency and stays consistent with the project's existing async driver.

The `AssistNotification` table (UNLOGGED, already created in Phase 14 migration `0002_redis_replacement_tables.py`) stores full JSON payloads to avoid PostgreSQL's 8KB NOTIFY payload limit. The NOTIFY carries only the row ID as payload; the SSE generator fetches the full payload by ID. Fan-out to multiple simultaneous SSE clients is achieved by asyncio.Queue per SSE connection, all fed from a single `add_listener` callback.

**Primary recommendation:** Implement `PostgresListener` using asyncpg (already installed) rather than psycopg3 (not installed). Use `asyncpg.connect()` for the dedicated listener connection; use `connection.execute("SELECT pg_notify($1, $2)", channel, payload)` to send notifications from the task/webhook side.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| asyncpg | 0.31.0 (installed) | Dedicated LISTEN/NOTIFY connection | Already in production deps; native async callback-based LISTEN/NOTIFY; no new dependency needed |
| sse-starlette | >=3.3.2 (installed) | SSE response streaming | Already used; `EventSourceResponse` wraps the async generator |
| asyncio.Queue | stdlib | Fan-out buffer per SSE client | Zero-dependency; clean producer/consumer decoupling |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| SQLAlchemy asyncpg | >=2.0.36 (installed) | Read `AssistNotification` rows by ID in SSE generator | Existing session pattern; reuse `async_session` |
| FastAPI lifespan | fastapi (installed) | Initialize/shutdown `PostgresListener` | Application-level singleton; stored as `app.state.pg_listener` |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| asyncpg `add_listener` | psycopg3 `conn.notifies()` async iterator | psycopg3 not installed; adds dependency; migration plan's code example uses psycopg3 but asyncpg is superior fit for this project |
| asyncpg `add_listener` | SQLAlchemy `text("LISTEN ...")` | SQLAlchemy manages transactions — cannot run LISTEN in transactional context; dedicated raw connection is required regardless |
| asyncio.Queue per SSE client | asyncio.Event + shared list | Queue gives ordered delivery and natural backpressure; Event gives no ordering guarantee |

**Installation (psycopg3 NOT needed — asyncpg already covers this):**
```bash
# No new packages needed — asyncpg 0.31.0 already installed
# If psycopg3 is preferred in future: uv add "psycopg[binary]>=3.1"
```

---

## Architecture Patterns

### Recommended Project Structure

```
fastapi/
├── services/
│   ├── pg_notify.py     # NEW: PostgresListener class (asyncio.Queue fan-out)
│   └── sse_hub.py       # REWRITE: remove Redis; use PostgresListener.subscribe()
├── tasks/
│   └── assist.py        # MODIFY: INSERT AssistNotification + pg_notify.notify()
├── routers/
│   ├── assist.py        # MODIFY: pass pg_listener from app.state
│   └── webhooks.py      # MODIFY: replace get_redis_client() with pg_notify.notify()
└── main.py              # MODIFY: lifespan start/stop PostgresListener
```

### Pattern 1: PostgresListener Singleton (asyncpg-based)

**What:** One persistent asyncpg connection held for the lifetime of the FastAPI process. All LISTEN commands go through it. Callbacks dispatch to per-channel asyncio.Queue lists.

**When to use:** Any pub/sub fan-out where multiple concurrent consumers (SSE connections) must receive the same notifications from a single PostgreSQL NOTIFY.

**Example:**
```python
# services/pg_notify.py
import asyncio
import logging
from collections import defaultdict
from typing import DefaultDict

import asyncpg

logger = logging.getLogger(__name__)

_PG_NOTIFY_CHANNEL_PREFIX = "assist_"  # underscore — PostgreSQL identifiers cannot start with colon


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
        """Open dedicated asyncpg connection. Called once in FastAPI lifespan."""
        # asyncpg DSN format: postgresql://user:pass@host/db
        # Convert asyncpg+asyncpg:// URL to plain postgresql:// if needed
        self._conn = await asyncpg.connect(dsn)

    async def notify(self, channel: str, payload: str) -> None:
        """Send pg_notify on the dedicated connection.

        Caller must INSERT AssistNotification row first and pass str(row_id) as payload.
        Channel name must be a valid PostgreSQL identifier (no colons — use underscores).
        """
        assert self._conn is not None
        await self._conn.execute("SELECT pg_notify($1, $2)", channel, payload)

    async def subscribe(self, channel: str) -> asyncio.Queue:
        """Register a new asyncio.Queue for the channel. Returns the Queue."""
        assert self._conn is not None
        queue: asyncio.Queue = asyncio.Queue()
        if not self._queues[channel]:
            # First subscriber — issue LISTEN via asyncpg callback
            await self._conn.add_listener(channel, self._dispatch)
        self._queues[channel].append(queue)
        return queue

    async def unsubscribe(self, channel: str, queue: asyncio.Queue) -> None:
        """Remove queue from fan-out list. UNLISTEN when last subscriber leaves."""
        try:
            self._queues[channel].remove(queue)
        except ValueError:
            pass
        if not self._queues[channel]:
            del self._queues[channel]
            if self._conn:
                await self._conn.remove_listener(channel, self._dispatch)

    def _dispatch(self, conn: asyncpg.Connection, pid: int, channel: str, payload: str) -> None:
        """asyncpg listener callback — synchronous, called from asyncpg event loop integration."""
        for q in list(self._queues.get(channel, [])):
            q.put_nowait(payload)

    async def stop(self) -> None:
        """Close the connection. Called in FastAPI lifespan shutdown."""
        if self._conn:
            await self._conn.close()
            self._conn = None
```

### Pattern 2: FastAPI Lifespan Wiring

**What:** PostgresListener initialized at startup, stored as `app.state.pg_listener`, accessed from routers via `request.app.state.pg_listener`.

**When to use:** Any application-level singleton that needs async startup/shutdown.

**Example:**
```python
# main.py
from contextlib import asynccontextmanager
import os
from fastapi import FastAPI
from services.pg_notify import PostgresListener

@asynccontextmanager
async def lifespan(app: FastAPI):
    dsn = os.environ.get("DATABASE_URL", "postgresql://localhost/aicontext")
    # Strip asyncpg dialect prefix if present
    if dsn.startswith("postgresql+asyncpg://"):
        dsn = dsn.replace("postgresql+asyncpg://", "postgresql://", 1)
    pg_listener = PostgresListener()
    await pg_listener.start(dsn)
    app.state.pg_listener = pg_listener
    yield
    await pg_listener.stop()

app = FastAPI(lifespan=lifespan)
```

### Pattern 3: INSERT-before-NOTIFY (8KB Payload Workaround)

**What:** Store full JSON in `assist_notification` table, NOTIFY with only the row ID. The SSE generator reads the row by ID to get the full payload.

**When to use:** Always — PostgreSQL NOTIFY payload is limited to 8KB. Assist responses can exceed this.

**Example:**
```python
# In tasks/assist.py _run_assist — replace Redis publish block
from db.models import AssistNotification

async with async_session() as session:
    result = await run_assist_pipeline(session, conversation_id, contact_id, trace_id=trace_id)
    result_json = result.model_dump_json()
    await cache_set(session, cache_key, result_json, ttl_seconds=_ASSIST_CACHE_TTL)

    notif = AssistNotification(
        conversation_id=str(conversation_id),
        payload=result_json,
    )
    session.add(notif)
    await session.flush()
    row_id = notif.id
    await session.commit()

channel = f"assist_{conversation_id}"  # underscore, not colon
await pg_listener.notify(channel, str(row_id))
```

### Pattern 4: SSE Generator Using PostgresListener

**What:** `assist_event_generator` subscribes to a Queue, reads row IDs from it, fetches full payload from `AssistNotification`, yields SSE events.

**Example:**
```python
# services/sse_hub.py
import asyncio
import json
import logging
import time
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import select
from sse_starlette.sse import ServerSentEvent

from db.models import AssistNotification
from services.pg_cache import cache_get
from services.pg_notify import PostgresListener

logger = logging.getLogger(__name__)


async def assist_event_generator(
    conversation_id: str,
    pg_listener: PostgresListener,
    session: Any,
    last_event_id: str | None = None,
) -> AsyncGenerator[ServerSentEvent, None]:
    channel = f"assist_{conversation_id}"
    queue = await pg_listener.subscribe(channel)
    try:
        # Replay last cached result on reconnect
        if last_event_id is not None:
            cached = await cache_get(session, f"assist:last:{conversation_id}")
            if cached is not None:
                event_id = str(int(time.time() * 1000))
                yield ServerSentEvent(data=cached, event="assist_update", id=event_id)

        # Stream live notifications
        while True:
            row_id_str = await asyncio.wait_for(queue.get(), timeout=30.0)
            result = await session.execute(
                select(AssistNotification.payload).where(
                    AssistNotification.id == int(row_id_str)
                )
            )
            payload = result.scalar_one_or_none()
            if payload is None:
                continue
            try:
                parsed = json.loads(payload)
            except (json.JSONDecodeError, ValueError):
                logger.warning("assist_event_generator: invalid JSON for row %s", row_id_str)
                continue
            event_id = str(int(time.time() * 1000))
            if parsed.get("type") == "close":
                yield ServerSentEvent(data=payload, event="close")
                return
            yield ServerSentEvent(data=payload, event="assist_update", id=event_id)

    except asyncio.TimeoutError:
        # Timeout is normal — keepalive is handled by sse-starlette ping parameter
        return
    except asyncio.CancelledError:
        logger.debug("assist_event_generator: client disconnected for %s", conversation_id)
        raise
    finally:
        await pg_listener.unsubscribe(channel, queue)
```

### Pattern 5: Webhook pg_notify (conversation_resolved close event)

**What:** Replace `get_redis_client()` context manager in `routers/webhooks.py` with a call to `pg_listener.notify()`.

**Example:**
```python
# routers/webhooks.py conversation_resolved branch
elif event.event_type == "conversation_resolved":
    trigger_extraction_task.delay(event.conversation_id, event.contact.id)
    close_event = json.dumps({"type": "close", "reason": "conversation_resolved"})
    # INSERT into assist_notification, then NOTIFY
    async with async_session() as session:
        notif = AssistNotification(
            conversation_id=str(event.conversation_id),
            payload=close_event,
        )
        session.add(notif)
        await session.flush()
        row_id = notif.id
        await session.commit()
    pg_listener = request.app.state.pg_listener
    await pg_listener.notify(f"assist_{event.conversation_id}", str(row_id))
```

### Anti-Patterns to Avoid

- **Colon in channel names:** PostgreSQL identifiers cannot contain colons. The existing code uses `assist:{conversation_id}` — Phase 15 MUST change to `assist_{conversation_id}` (underscore).
- **LISTEN inside a SQLAlchemy transaction:** SQLAlchemy wraps all operations in transactions. LISTEN issued inside a transaction does not take effect until COMMIT, and asyncpg in SQLAlchemy mode never exposes the raw connection for LISTEN. The dedicated `PostgresListener` connection is mandatory.
- **Per-request asyncpg connections for LISTEN:** Opening a new connection per SSE request defeats the purpose — each connection would only receive NOTIFYs sent after that specific LISTEN. The singleton pattern with fan-out is required.
- **asyncio.Queue.put() in async callback:** asyncpg's `add_listener` callback is called synchronously from asyncpg's protocol layer. Use `queue.put_nowait()` not `await queue.put()` in `_dispatch`.
- **Sharing one Queue across multiple SSE clients:** Each SSE connection MUST get its own `asyncio.Queue`. Sharing one queue means only one client receives each notification.
- **Forgetting to unsubscribe on disconnect:** CancelledError (client disconnect) must be caught in `finally` to call `pg_listener.unsubscribe()`, otherwise the queue list grows unbounded.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| LISTEN/NOTIFY async integration | Custom TCP framing | asyncpg `add_listener` / `remove_listener` | asyncpg handles protocol-level notify framing, reconnect, and event dispatch |
| SSE keepalive/ping | Manual ping loop | `sse-starlette` `ping` parameter | Already configured at 15s; duplicating adds complexity |
| Payload size management | Truncation or compression | INSERT-before-NOTIFY pattern (AssistNotification table) | PostgreSQL 8KB limit is a hard protocol constraint; the table indirection is the standard solution |
| Thread-safe queue dispatch | asyncio.Event + polling | `asyncio.Queue.put_nowait()` from sync callback | asyncpg callbacks run in the event loop thread; `put_nowait` is safe and non-blocking |

**Key insight:** asyncpg's LISTEN/NOTIFY support has been production-stable since 0.15 (current: 0.31). The callback registration model is designed specifically for fan-out scenarios. Custom event dispatch machinery is unnecessary and error-prone.

---

## Common Pitfalls

### Pitfall 1: Channel Name Contains Colon

**What goes wrong:** `pg_notify("assist:123", ...)` raises `asyncpg.exceptions.InvalidNameError` or silently fails because `:` is not a valid PostgreSQL identifier character.

**Why it happens:** Redis channel names use `assist:{conversation_id}` with colons. PostgreSQL identifier rules prohibit colons in unquoted identifiers. Quoted identifiers work but add complexity.

**How to avoid:** Use underscore: `assist_{conversation_id}`. Apply this change consistently across `tasks/assist.py`, `routers/webhooks.py`, and `services/sse_hub.py`.

**Warning signs:** `InvalidNameError` at runtime; NOTIFY silently sends to wrong channel.

### Pitfall 2: DSN Format Mismatch

**What goes wrong:** `asyncpg.connect("postgresql+asyncpg://...")` raises `ValueError` — asyncpg does not understand SQLAlchemy-style DSNs with driver suffix.

**Why it happens:** `db/engine.py` converts `postgresql://` to `postgresql+asyncpg://` for SQLAlchemy. The raw asyncpg connection needs the plain `postgresql://` format.

**How to avoid:** Strip the `+asyncpg` dialect suffix before passing to `asyncpg.connect()`. In `main.py` lifespan: `dsn = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://", 1)`.

**Warning signs:** `ValueError: invalid DSN` at startup.

### Pitfall 3: Callback is Coroutine, Called Synchronously

**What goes wrong:** If `_dispatch` is defined as `async def`, asyncpg's synchronous call site cannot await it — the callback silently creates a coroutine object that is never scheduled.

**Why it happens:** asyncpg calls `add_listener` callbacks synchronously in its event loop integration. Unlike psycopg3's `async for notify in conn.notifies()`, asyncpg uses a sync callback pattern.

**How to avoid:** `_dispatch` must be a regular `def`, not `async def`. Use `queue.put_nowait()` (sync, non-blocking) not `await queue.put()`.

**Warning signs:** SSE clients never receive events despite NOTIFY being issued; no exceptions raised.

### Pitfall 4: Tests Cannot Mock asyncpg LISTEN/NOTIFY with SQLite

**What goes wrong:** Unit tests using the `db_session` (SQLite in-memory) fixture cannot test LISTEN/NOTIFY because SQLite has no pub/sub.

**Why it happens:** LISTEN/NOTIFY is a PostgreSQL-only protocol feature.

**How to avoid:** Mock `PostgresListener` entirely in unit tests. Inject a pre-populated `asyncio.Queue` directly — do not call `pg_listener.subscribe()` in tests that use SQLite. Test `PostgresListener` itself with `AsyncMock` or integration tests against a real PostgreSQL instance.

**Warning signs:** Tests hang waiting on `queue.get()` that never receives a payload.

### Pitfall 5: pg_listener.notify() Called Before INSERT is Committed

**What goes wrong:** The SSE generator receives the row ID from the NOTIFY, executes `SELECT ... WHERE id = <row_id>`, and gets `None` because the INSERT transaction has not yet committed.

**Why it happens:** INSERT + flush gives you the row ID, but the row is not visible to other connections until `session.commit()`. NOTIFY must be called AFTER commit.

**How to avoid:** Always commit before calling `pg_listener.notify()`. In `_run_assist`: `await session.commit()` first, then `await pg_listener.notify(...)`. Do not combine in the same `async with async_session()` block if notify happens outside it.

**Warning signs:** SSE generator returns `None` payload intermittently; race condition that appears under load.

### Pitfall 6: Missing pg_listener Access in webhooks.py

**What goes wrong:** `routers/webhooks.py` needs `app.state.pg_listener` but the router functions receive `session: AsyncSession` from a dependency, not `request: Request`.

**Why it happens:** The existing `_dispatch_event(event, db_session)` function signature does not accept `request`. Accessing `app.state` requires the `Request` object.

**How to avoid:** Add `request: Request` parameter to `_dispatch_event` and to both `receive_generic_webhook` and `receive_chatwoot_webhook`. Or inject `pg_listener` as a FastAPI dependency.

---

## Code Examples

### asyncpg NOTIFY (verified against asyncpg 0.31.0 in this project's venv)

```python
# Source: asyncpg connection.py (add_listener at line 139, execute at line 314)
import asyncpg

conn = await asyncpg.connect("postgresql://user:pass@localhost/db")

# Send notification (payload must be str, channel must be valid identifier)
await conn.execute("SELECT pg_notify($1, $2)", "assist_123", "42")

# Register listener (callback is sync def)
def on_notify(connection, pid, channel, payload):
    print(f"Received on {channel}: {payload}")

await conn.add_listener("assist_123", on_notify)

# Remove listener (UNLISTEN issued automatically when no more listeners)
await conn.remove_listener("assist_123", on_notify)
await conn.close()
```

### Fan-out Queue Test Pattern (no real PostgreSQL needed)

```python
# tests/test_sse_hub.py — new pattern for Phase 15
import asyncio
from unittest.mock import AsyncMock, MagicMock

async def test_sse_yields_on_notify():
    queue = asyncio.Queue()

    mock_listener = MagicMock()
    mock_listener.subscribe = AsyncMock(return_value=queue)
    mock_listener.unsubscribe = AsyncMock()

    # Simulate NOTIFY arriving
    async def send_notification():
        await asyncio.sleep(0.05)
        # Insert a fake AssistNotification row ID
        queue.put_nowait("1")

    asyncio.create_task(send_notification())
    # Test the generator with mock_listener injected
```

### AssistNotification INSERT Pattern (existing model, Phase 14)

```python
# Source: fastapi/db/models.py (AssistNotification at line 235)
# Already defined — no new migration needed
from db.models import AssistNotification

notif = AssistNotification(
    conversation_id=str(conversation_id),
    payload=result_json,
)
session.add(notif)
await session.flush()   # Gets notif.id without committing
row_id = notif.id
await session.commit()  # Must commit BEFORE calling notify()
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Redis PUBLISH `assist:{id}` | PostgreSQL `pg_notify` + asyncpg `add_listener` | Phase 15 | Eliminates Redis from real-time delivery path |
| aioredis pubsub.listen() async loop | asyncio.Queue per SSE client fed by single pg listener | Phase 15 | N SSE clients share 1 DB connection instead of N Redis connections |
| Per-call `aioredis.from_url()` | Singleton `PostgresListener` started in lifespan | Phase 15 | Long-lived connection; no per-request overhead |
| Full JSON payload in Redis PUBLISH | Row ID in NOTIFY, full JSON in `assist_notification` table | Phase 15 | Avoids 8KB NOTIFY payload limit |

**Deprecated/outdated in Phase 15:**
- `services/sse_hub.py` Redis imports: replaced entirely with `PostgresListener`
- `tasks/assist.py` `aioredis.from_url()` + `redis_client.publish()`: replaced with INSERT + `pg_listener.notify()`
- `routers/webhooks.py` `get_redis_client()` context manager: replaced with `pg_listener.notify()`
- `routers/assist.py` `_REDIS_URL` constant: removed

---

## Open Questions

1. **asyncpg connection uses same DATABASE_URL credentials as SQLAlchemy pool**
   - What we know: `db/engine.py` uses `DATABASE_URL` env var; asyncpg raw connection needs the same
   - What's unclear: Whether the pg user has sufficient privileges for LISTEN/NOTIFY (standard PostgreSQL allows all users)
   - Recommendation: No privilege concern — LISTEN/NOTIFY is available to all pg users by default; strip `+asyncpg` from DSN before passing to `asyncpg.connect()`

2. **asyncpg connection resilience on PostgreSQL restart**
   - What we know: asyncpg does not auto-reconnect on connection loss
   - What's unclear: Whether a production PostgreSQL restart would permanently disable SSE until the FastAPI process restarts
   - Recommendation: For Phase 15 scope, this is acceptable (YAGNI — connection loss is recoverable by SSE client reconnect + pg_cache replay). Add reconnect logic only if PERF-01 (v2) requires it.

3. **Number of simultaneous SSE connections in production**
   - What we know: All SSE clients share one asyncpg connection for LISTEN; each gets one asyncio.Queue
   - What's unclear: Peak concurrent agent count (determines queue memory usage)
   - Recommendation: Not a concern for Phase 15 — asyncio.Queue is lightweight (~200 bytes empty); 1000 simultaneous queues is negligible

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 8.x + pytest-asyncio 0.25.x |
| Config file | `fastapi/pyproject.toml` (`[tool.pytest.ini_options]`, `asyncio_mode = "auto"`) |
| Quick run command | `cd fastapi && uv run pytest tests/test_sse_hub.py tests/test_assist_task.py tests/test_assist_router_sse.py tests/test_webhook_receiver.py -x -v` |
| Full suite command | `cd fastapi && uv run pytest tests/ -x -v` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PUBSUB-01 | `pg_notify` called instead of Redis PUBLISH in `tasks/assist.py` | unit | `cd fastapi && uv run pytest tests/test_assist_task.py -x -v` | ✅ (rewrite) |
| PUBSUB-01 | `pg_notify` called for `conversation_resolved` close event in `routers/webhooks.py` | unit | `cd fastapi && uv run pytest tests/test_webhook_receiver.py -x -v` | ✅ (rewrite) |
| PUBSUB-01 | `AssistNotification` row inserted before NOTIFY | unit | `cd fastapi && uv run pytest tests/test_assist_task.py::test_generate_assist_inserts_notification -x -v` | ❌ Wave 0 |
| PUBSUB-02 | Two asyncio.Queues for same channel both receive notification | unit | `cd fastapi && uv run pytest tests/test_pg_listener.py::test_fan_out_two_subscribers -x -v` | ❌ Wave 0 |
| PUBSUB-02 | SSE generator yields assist_update event after queue receives row ID | unit | `cd fastapi && uv run pytest tests/test_sse_hub.py -x -v` | ✅ (rewrite) |
| PUBSUB-02 | SSE generator cleanup calls `pg_listener.unsubscribe` on disconnect | unit | `cd fastapi && uv run pytest tests/test_sse_hub.py::test_sse_cleanup_on_disconnect -x -v` | ✅ (rewrite) |
| PUBSUB-01+02 | Zero Redis imports in `services/sse_hub.py` | static | `grep -n "redis" fastapi/services/sse_hub.py` exits 1 | manual |

### Sampling Rate

- **Per task commit:** `cd fastapi && uv run pytest tests/test_sse_hub.py tests/test_assist_task.py tests/test_assist_router_sse.py tests/test_webhook_receiver.py -x`
- **Per wave merge:** `cd fastapi && uv run pytest tests/ -x`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `fastapi/tests/test_pg_listener.py` — covers PUBSUB-02 fan-out, subscribe/unsubscribe, dispatch callback; tests `PostgresListener` with mocked asyncpg connection
- [ ] `fastapi/tests/test_assist_task.py` — add `test_generate_assist_inserts_notification` verifying `AssistNotification` row created before `pg_listener.notify()` is called

*(Existing test files `test_sse_hub.py`, `test_assist_task.py`, `test_assist_router_sse.py`, `test_webhook_receiver.py` require full rewrites to remove Redis mock patterns and inject `PostgresListener` mocks instead.)*

---

## Sources

### Primary (HIGH confidence)

- asyncpg source (installed 0.31.0) — `add_listener` signature at `connection.py:139`, `remove_listener` at `connection.py:161`, `execute` at `connection.py:314`
- `.planning/quick/4-step-by-step-migrate-all-to-redis-free/MIGRATION-PLAN.md` — Step 6 (Assist pub/sub), lines 774-968; architecture decisions; test strategy
- `fastapi/db/models.py` — `AssistNotification` model (line 235); already created in Phase 14 migration
- `fastapi/services/sse_hub.py` — current Redis implementation; full replacement target
- `fastapi/tasks/assist.py` — current Redis PUBLISH pattern; replace with INSERT + notify
- `fastapi/routers/webhooks.py` — `get_redis_client()` context manager; replace with pg_notify
- `fastapi/pyproject.toml` — confirms asyncpg 0.31.0 installed, psycopg3 NOT installed

### Secondary (MEDIUM confidence)

- asyncpg documentation: callback-based LISTEN/NOTIFY is documented as the primary API for async notification handling; `add_listener` callbacks must be synchronous def (not async def) or a coroutine function (asyncpg 0.24+ supports both, but sync is simpler for put_nowait)

### Tertiary (LOW confidence)

- None

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — asyncpg already installed and confirmed functional; all patterns derived from actual installed source code
- Architecture: HIGH — derived from migration plan written for this exact codebase + confirmed current code structure
- Pitfalls: HIGH — derived from asyncpg source inspection (callback sync requirement), existing code patterns (DSN format in engine.py), and PostgreSQL protocol constraints (8KB limit, identifier rules)

**Research date:** 2026-03-14
**Valid until:** 2026-06-14 (asyncpg API is stable; PostgreSQL LISTEN/NOTIFY protocol unchanged since PG9)
