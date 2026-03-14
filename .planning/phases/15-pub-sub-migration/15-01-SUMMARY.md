---
phase: 15-pub-sub-migration
plan: 01
subsystem: infra
tags: [asyncpg, postgresql, listen-notify, celery, sse, pub-sub, redis-elimination]

# Dependency graph
requires:
  - phase: 14-postgresql-data-stores
    provides: AssistNotification model (UNLOGGED), KvCache, async_session factory
provides:
  - PostgresListener singleton (services/pg_notify.py) with subscribe/unsubscribe/notify/fan-out
  - FastAPI lifespan wiring creating pg_listener on app.state
  - Assist task (tasks/assist.py) using asyncpg INSERT+pg_notify with zero Redis imports
affects:
  - 15-02: SSE consumer side (sse_hub.py + routers/assist.py) needs pg_listener from app.state
  - 15-02: webhooks.py conversation_resolved close event needs pg_listener.notify()

# Tech tracking
tech-stack:
  added: []  # asyncpg already installed (0.31.0); no new packages
  patterns:
    - "PostgresListener singleton: ONE asyncpg connection, asyncio.Queue fan-out per SSE client"
    - "INSERT-before-NOTIFY: full JSON in AssistNotification table, row ID in NOTIFY payload"
    - "Per-invocation asyncpg.connect() in Celery worker (no shared FastAPI app.state in workers)"
    - "DSN normalization: strip 'postgresql+asyncpg://' to 'postgresql://' for raw asyncpg"
    - "Channel naming: assist_{conversation_id} with underscore (PG identifier constraint, not colon)"

key-files:
  created:
    - fastapi/services/pg_notify.py
    - fastapi/tests/test_pg_listener.py
  modified:
    - fastapi/main.py
    - fastapi/tasks/assist.py
    - fastapi/tests/test_assist_task.py

key-decisions:
  - "[15-01] Per-invocation asyncpg.connect() in Celery tasks — workers don't share FastAPI app.state; Phase 16 (Procrastinate) will provide long-lived worker connections"
  - "[15-01] _dispatch is synchronous def (not async) — asyncpg calls add_listener callbacks synchronously; put_nowait() required (not await queue.put())"
  - "[15-01] commit BEFORE pg_notify — INSERT row must be visible to SSE reader before NOTIFY is sent (prevents None payload race condition)"
  - "[15-01] INSERT error AssistNotification on max retries — error events use same INSERT+NOTIFY pattern as success events"

patterns-established:
  - "PostgresListener.subscribe(): first subscriber issues add_listener; subsequent reuse existing LISTEN"
  - "PostgresListener.unsubscribe(): last subscriber triggers remove_listener (UNLISTEN)"
  - "Test pattern: mock asyncpg.connect in tasks/; inject AsyncMock conn with execute tracking"

requirements-completed: [PUBSUB-01, PUBSUB-02]

# Metrics
duration: 20min
completed: 2026-03-14
---

# Phase 15 Plan 01: PostgresListener + Assist Task Pub/Sub Migration Summary

**PostgresListener singleton with asyncio.Queue fan-out and assist task migrated from aioredis.publish to asyncpg INSERT+pg_notify with zero Redis imports**

## Performance

- **Duration:** ~20 min
- **Started:** 2026-03-14T07:52:00Z
- **Completed:** 2026-03-14T08:12:10Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Created `services/pg_notify.py`: PostgresListener class with ONE asyncpg connection, subscribe/unsubscribe/notify, and synchronous _dispatch fan-out to asyncio.Queues
- Wired FastAPI lifespan in `main.py` to start/stop PostgresListener singleton on `app.state.pg_listener`
- Migrated `tasks/assist.py` from `aioredis.from_url + publish` to `asyncpg.connect + INSERT AssistNotification + pg_notify` — zero Redis imports
- Rewrote `tests/test_assist_task.py` replacing fakeredis mocks with asyncpg AsyncMock; 6 tests covering all behaviors including commit-before-notify ordering
- Created `tests/test_pg_listener.py`: 7 unit tests covering fan-out, subscribe/unsubscribe lifecycle, notify, start/stop — no real PostgreSQL needed

## Task Commits

Each task was committed atomically:

1. **Task 1: Create PostgresListener class and tests** - `afc2d37` (feat)
2. **Task 2: Wire lifespan + migrate assist task from Redis to pg_notify** - `b3db3fd` (feat)

**Plan metadata:** (docs commit — this summary)

_Note: Both tasks used TDD — tests written first, implementation second_

## Files Created/Modified

- `fastapi/services/pg_notify.py` - PostgresListener class: start/stop, subscribe/unsubscribe, notify, _dispatch fan-out
- `fastapi/tests/test_pg_listener.py` - 7 unit tests for PostgresListener with AsyncMock asyncpg connection
- `fastapi/main.py` - Added asynccontextmanager lifespan creating PostgresListener on app.state.pg_listener
- `fastapi/tasks/assist.py` - Removed all Redis imports; uses asyncpg.connect + INSERT AssistNotification + pg_notify
- `fastapi/tests/test_assist_task.py` - Rewritten: 6 tests with asyncpg mocks replacing fakeredis

## Decisions Made

- Per-invocation `asyncpg.connect()` in Celery workers: Celery workers run in a separate process and don't have access to FastAPI's `app.state.pg_listener` singleton. The simplest correct approach is to open a raw asyncpg connection per task invocation — same pattern as the previous `aioredis.from_url()`. Phase 16 (Procrastinate) will introduce a proper long-lived worker connection.
- `_dispatch` is a synchronous `def` (not async): asyncpg's `add_listener` callback is called synchronously from asyncpg's protocol layer. Async callbacks silently create unawaited coroutine objects. `put_nowait()` is used (never `await queue.put()`).
- Commit before notify: `session.commit()` is called before `conn.execute("SELECT pg_notify(...)")`. The INSERT must be visible to other connections (SSE reader) before the NOTIFY is sent, otherwise the SSE generator may read `None` for the row ID.
- Error path uses same INSERT+NOTIFY pattern: error events follow the identical AssistNotification INSERT → commit → pg_notify flow, not a separate Redis fallback.

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None — no external service configuration required. PostgreSQL LISTEN/NOTIFY is available to all database users by default.

## Next Phase Readiness

- Plan 02 (consumer side) can proceed: `PostgresListener` is importable from `services.pg_notify`, `app.state.pg_listener` is set in lifespan
- `services/sse_hub.py` still uses Redis — Plan 02 will rewrite it to use `pg_listener.subscribe()`
- `routers/webhooks.py` still uses Redis for `conversation_resolved` close event — Plan 02 scope
- `routers/assist.py` still passes `redis_url` to `sse_hub.assist_event_generator` — Plan 02 scope
- Full test suite: 304 passed, 2 skipped, 0 failed

---
*Phase: 15-pub-sub-migration*
*Completed: 2026-03-14*

## Self-Check: PASSED

All created files verified present. Both task commits (afc2d37, b3db3fd) confirmed in git log.
