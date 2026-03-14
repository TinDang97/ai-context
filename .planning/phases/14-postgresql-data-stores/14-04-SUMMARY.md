---
phase: 14-postgresql-data-stores
plan: "04"
subsystem: database
tags: [postgresql, redis, pg_cache, sse, celery, assist-pipeline, sqlalchemy]

requires:
  - phase: 14-01
    provides: pg_cache (cache_get/cache_set) backed by kv_cache table
  - phase: 14-02
    provides: ConversationBuffer table with drain_buffer/buffer_message API

provides:
  - "Assist pipeline using AsyncSession for buffer reads and pg_cache for summary caching"
  - "Context card endpoint using pg_cache and ConversationMeta for contact lookup"
  - "Celery assist task caching results via pg_cache (kv_cache) instead of Redis SET"
  - "SSE hub reading reconnect replay cache from pg_cache instead of Redis GET"

affects: [15-pubsub-migration, 17-cleanup-validation]

tech-stack:
  added: []
  patterns:
    - "session passed to sse_hub generator for pg_cache reconnect replay access"
    - "async_session imported at module level in Celery tasks for testability patching"
    - "SQLite-compat datetime handling: check tzinfo before compare in tests"

key-files:
  created: []
  modified:
    - fastapi/services/assist_service.py
    - fastapi/tasks/assist.py
    - fastapi/routers/assist.py
    - fastapi/services/sse_hub.py
    - fastapi/tests/test_assist_service.py
    - fastapi/tests/test_assist_task.py
    - fastapi/tests/test_assist_router.py
    - fastapi/tests/test_assist_router_sse.py
    - fastapi/tests/test_sse_hub.py
    - fastapi/tests/test_latency.py

key-decisions:
  - "run_assist_pipeline removes redis_client param; reads ConversationBuffer via SELECT not LRANGE"
  - "assist_event_generator accepts optional session param; None disables pg_cache reconnect replay (backward compat)"
  - "async_session imported at module level in tasks/assist.py for test patchability (not inside _run_assist)"
  - "result_json serialized once inside async_session context for cache_set; re-serialized for publish outside"
  - "Langfuse span renamed from redis_publish to cache_update to reflect actual operation"
  - "test_latency.py replaces latency_redis fixture with DB ConversationBuffer seed; Redis fixture removed entirely"

requirements-completed: [DSTORE-03]

duration: 7min
completed: "2026-03-14"
---

# Phase 14 Plan 04: Assist Cache Migration to PostgreSQL Summary

**Assist pipeline fully migrated from Redis GET/SET/LRANGE to pg_cache: ConversationBuffer SELECT for message reads, kv_cache for summary/last-result/context-card caching, SSE reconnect replay reads from kv_cache via session param**

## Performance

- **Duration:** 7 min
- **Started:** 2026-03-14T06:36:19Z
- **Completed:** 2026-03-14T06:43:00Z
- **Tasks:** 2
- **Files modified:** 10

## Accomplishments

- `run_assist_pipeline` signature changed: `redis_client` removed, reads ConversationBuffer via `SELECT ... ORDER BY created_at`, reads/writes `assist:summary:{id}` via `cache_get`/`cache_set`
- `routers/assist.py` context card endpoint migrated: `get_redis_client` context manager removed, cache read/write via `cache_get`/`cache_set`, contact_id resolved from `ConversationMeta` table via `session.get()` instead of Redis HGET
- `tasks/assist.py` migrated: `cache_set(session, "assist:last:{id}", ...)` replaces `redis_client.set(...)`, Redis retained only for `redis_client.publish()`
- `sse_hub.py` migrated: `assist_event_generator` accepts optional `session` param, reconnect replay reads from `cache_get(session, "assist:last:{id}")` instead of `redis_client.get()`
- All 43 tests pass (2 skipped — `ANTHROPIC_API_KEY` not set for integration tests)

## Task Commits

1. **Task 1: Migrate assist_service.py and routers/assist.py to PostgreSQL** - `ab96a23` (feat)
2. **Task 2: Migrate tasks/assist.py cache and sse_hub.py reconnect replay to pg_cache** - `25452c3` (feat)

## Files Created/Modified

- `fastapi/services/assist_service.py` - Removed redis_client param; reads ConversationBuffer via SELECT; uses pg_cache for summary
- `fastapi/routers/assist.py` - Removed get_redis_client context manager; uses cache_get/cache_set and ConversationMeta for contact_id
- `fastapi/tasks/assist.py` - Uses cache_set for assist:last:{id}; Redis only for publish; async_session imported at module level
- `fastapi/services/sse_hub.py` - Added optional session param; pg_cache replaces Redis GET for reconnect replay
- `fastapi/tests/test_assist_service.py` - Uses db_session fixture; seeds ConversationBuffer and KvCache; new tests for pg_cache behavior
- `fastapi/tests/test_assist_task.py` - Uses task_db fixture; patches async_session; verifies kv_cache row after task
- `fastapi/tests/test_assist_router.py` - Uses db_session fixture; seeds ConversationMeta and KvCache; TTL verified via kv_cache expires_at
- `fastapi/tests/test_assist_router_sse.py` - No structural changes needed (assist_event_generator patched at call site)
- `fastapi/tests/test_sse_hub.py` - Uses sse_db fixture; seeds KvCache for reconnect replay; added test for session=None case
- `fastapi/tests/test_latency.py` - Replaced latency_redis fixture with DB ConversationBuffer seed; removed redis arg from pipeline call

## Decisions Made

- `run_assist_pipeline` removes `redis_client` param entirely — callers no longer need to manage a Redis client just for buffer reads and summary caching
- `assist_event_generator` adds `session: Any = None` param (not required, defaults to None) for backward compat — when None, reconnect replay is skipped gracefully
- `async_session` imported at module level in `tasks/assist.py` so tests can patch `tasks.assist.async_session` without patching inside the function
- `result_json` is serialized inside the `async_session` context for `cache_set`, then re-serialized for the Redis `publish` call — avoids passing the closed session's result outside the context
- Langfuse span renamed from `redis_publish` to `cache_update` — accurate naming after migration

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed SQLite naive datetime comparison in test_context_card_cache_ttl**
- **Found during:** Task 1 (test execution — GREEN phase)
- **Issue:** SQLite returns naive datetime objects; comparing against `datetime.now(timezone.utc)` raised `TypeError: can't subtract offset-naive and offset-aware datetimes`
- **Fix:** Added `if expires_at.tzinfo is None: expires_at = expires_at.replace(tzinfo=timezone.utc)` guard before subtraction
- **Files modified:** `fastapi/tests/test_assist_router.py`
- **Verification:** Test passes on both SQLite (tests) and is compatible with PostgreSQL (tz-aware)
- **Committed in:** ab96a23 (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - Bug)
**Impact on plan:** Necessary for cross-dialect test compatibility. No scope creep.

## Issues Encountered

None beyond the SQLite datetime deviation documented above.

## Next Phase Readiness

- Phase 14 complete: all assist cache operations migrated from Redis to pg_cache
- Redis usage in assist files is now exclusively pub/sub (PUBLISH in tasks/assist.py, SUBSCRIBE in sse_hub.py)
- Phase 15 (Pub/Sub Migration) can replace these remaining Redis pub/sub usages with PostgreSQL LISTEN/NOTIFY

---
*Phase: 14-postgresql-data-stores*
*Completed: 2026-03-14*
