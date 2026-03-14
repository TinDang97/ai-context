---
phase: 15-pub-sub-migration
plan: 02
subsystem: api
tags: [postgresql, listen-notify, sse, asyncpg, webhooks, fastapi]

# Dependency graph
requires:
  - phase: 15-pub-sub-migration
    plan: 01
    provides: "PostgresListener service, AssistNotification model, pg_notify infrastructure"
provides:
  - "SSE generator (sse_hub.py) consuming from PostgresListener queues, zero Redis"
  - "Webhook handler (webhooks.py) using INSERT + pg_notify for conversation_resolved"
  - "Assist router (assist.py) passing pg_listener from app.state to SSE generator"
  - "Full test coverage with asyncio.Queue mocks and in-memory SQLite DB sessions"
affects: [16-task-queue-migration, 17-cleanup-validation]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "INSERT-before-NOTIFY: AssistNotification row committed BEFORE pg_notify (prevents race condition)"
    - "In-memory SQLite DB session override for webhook tests requiring table DDL"
    - "app.state.pg_listener passed via Request parameter throughout router chain"

key-files:
  created: []
  modified:
    - fastapi/services/sse_hub.py
    - fastapi/routers/webhooks.py
    - fastapi/routers/assist.py
    - fastapi/tests/test_sse_hub.py
    - fastapi/tests/test_assist_router_sse.py
    - fastapi/tests/test_webhook_receiver.py
    - fastapi/tests/test_assist_router.py
    - fastapi/tests/test_webhook_ingest.py

key-decisions:
  - "assist_event_generator signature: (conversation_id, pg_listener, session, last_event_id=None) — session required for AssistNotification SELECT"
  - "Channel name uses underscore: assist_{conversation_id} not assist:{conversation_id} — PostgreSQL identifiers prohibit colons"
  - "30-second asyncio.wait_for timeout on queue.get() — return cleanly; sse-starlette ping handles heartbeats"
  - "Dependency override pattern for webhook resolution tests: override _get_db_session to yield in-memory SQLite session with assist_notification table"

patterns-established:
  - "Queue-based SSE: await asyncio.wait_for(queue.get(), timeout=30.0) → session.get(AssistNotification, row_id)"
  - "Webhook pg_notify: db_session.add(notif) → flush → commit → pg_listener.notify(channel, str(row_id))"
  - "Test in-memory DB override: app.dependency_overrides[_get_db_session] = _override_get_db_session with try/finally cleanup"

requirements-completed: [PUBSUB-01, PUBSUB-02]

# Metrics
duration: 6min
completed: 2026-03-14
---

# Phase 15 Plan 02: Pub/Sub Migration — SSE Consumer and Webhook Producer Summary

**SSE generator and webhook close-event now use PostgreSQL LISTEN/NOTIFY via PostgresListener queues and INSERT AssistNotification, removing all Redis from the SSE/assist/webhook path**

## Performance

- **Duration:** 6 min
- **Started:** 2026-03-14T08:14:25Z
- **Completed:** 2026-03-14T08:20:30Z
- **Tasks:** 2
- **Files modified:** 8

## Accomplishments

- Rewrote `assist_event_generator` to subscribe via `pg_listener.subscribe(channel)`, read `AssistNotification` rows by ID from the queue, and yield SSE events — zero Redis code remaining
- Replaced Redis PUBLISH in `webhooks.py` conversation_resolved handler with INSERT + `pg_listener.notify`, passing `request.app.state.pg_listener` through the request chain
- Updated `assist.py` stream endpoint to read `pg_listener` from `app.state` and pass to the generator — no `_REDIS_URL` constant, no `os.environ` calls
- Rewrote `test_sse_hub.py` (6 tests), `test_assist_router_sse.py` (2 tests), `test_webhook_receiver.py` (+3 new pg_notify tests) with asyncio.Queue + mock PostgresListener
- Auto-fixed 3 pre-existing tests that still mocked `get_redis_client` (regression from the new code path)

## Task Commits

1. **Task 1: Rewrite sse_hub.py and its tests for PostgresListener** - `29cc7e3` (feat)
2. **Task 2: Migrate webhooks.py + assist router + update remaining tests** - `01a806c` (feat)

## Files Created/Modified

- `fastapi/services/sse_hub.py` — Rewritten: PostgresListener.subscribe() + AssistNotification SELECT, zero Redis
- `fastapi/routers/webhooks.py` — Removed get_redis_client/aioredis; INSERT AssistNotification + pg_listener.notify for conversation_resolved
- `fastapi/routers/assist.py` — Removed _REDIS_URL/os.environ; reads pg_listener from request.app.state
- `fastapi/tests/test_sse_hub.py` — Rewritten: 6 tests using asyncio.Queue + mock PostgresListener + in-memory DB
- `fastapi/tests/test_assist_router_sse.py` — Rewritten: 2 tests mocking app.state.pg_listener
- `fastapi/tests/test_webhook_receiver.py` — Updated: removed get_redis_client mocks, added pg_notify assertion tests
- `fastapi/tests/test_assist_router.py` — Auto-fixed: test_stream_accepts_string_conversation_id sets app.state.pg_listener mock
- `fastapi/tests/test_webhook_ingest.py` — Auto-fixed: 2 resolution tests use pg_listener mock + in-memory DB session override

## Decisions Made

- `assist_event_generator` session parameter now required (not Optional) — needed for `session.get(AssistNotification, row_id)` SELECT on every notification
- `asyncio.wait_for(..., timeout=30.0)` on `queue.get()` — cleans up when no notifications arrive; sse-starlette ping interval handles browser keepalive independently
- Webhook tests for conversation_resolved override `_get_db_session` FastAPI dependency with an in-memory SQLite session that has `assist_notification` table — avoids needing live DB while testing real INSERT logic

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_assist_router.py test_stream_accepts_string_conversation_id**
- **Found during:** Task 2 (full regression suite)
- **Issue:** `stream_assist` now reads `request.app.state.pg_listener`; test had no pg_listener on app.state → AttributeError
- **Fix:** Added `app.state.pg_listener = MagicMock(...)` setup before the test request
- **Files modified:** `fastapi/tests/test_assist_router.py`
- **Committed in:** `01a806c` (Task 2 commit)

**2. [Rule 1 - Bug] Fixed test_webhook_ingest.py test_conversation_resolved_calls_trigger_task**
- **Found during:** Task 2 (full regression suite)
- **Issue:** Test mocked `routers.webhooks.get_redis_client` which no longer exists; also no `assist_notification` table in test DB
- **Fix:** Replaced get_redis_client mock with dependency override (_get_db_session → in-memory SQLite) + pg_listener mock on app.state
- **Files modified:** `fastapi/tests/test_webhook_ingest.py`
- **Committed in:** `01a806c` (Task 2 commit)

**3. [Rule 1 - Bug] Fixed test_webhook_ingest.py test_chatwoot_resolution_still_works**
- **Found during:** Task 2 (full regression suite)
- **Issue:** Same as above — get_redis_client mock no longer exists
- **Fix:** Same dependency override + pg_listener mock pattern
- **Files modified:** `fastapi/tests/test_webhook_ingest.py`
- **Committed in:** `01a806c` (Task 2 commit)

---

**Total deviations:** 3 auto-fixed (Rule 1 - Bug, all regression fixes from updated API)
**Impact on plan:** All fixes necessary for test correctness. No scope creep.

## Issues Encountered

- webhook_ingest and webhook_receiver tests used real `async_session` (connecting to `test.db` SQLite file) which lacked the `assist_notification` table. Resolved via FastAPI dependency override pattern that injects in-memory SQLite session with full schema.

## Next Phase Readiness

- Zero Redis imports in all SSE/assist/webhook files — `grep -rn "redis" fastapi/services/sse_hub.py fastapi/routers/webhooks.py fastapi/routers/assist.py` exits 1
- Full Phase 15 test suite (33 tests) passes: `test_pg_listener.py`, `test_sse_hub.py`, `test_assist_task.py`, `test_assist_router_sse.py`, `test_webhook_receiver.py`
- Full regression suite (303 tests) passes with no regressions
- Ready for Phase 16: Celery → Procrastinate task queue migration

---
*Phase: 15-pub-sub-migration*
*Completed: 2026-03-14*
