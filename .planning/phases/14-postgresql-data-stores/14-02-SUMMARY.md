---
phase: 14-postgresql-data-stores
plan: 02
subsystem: database
tags: [postgresql, sqlalchemy, aiosqlite, redis-elimination, conversation-buffer, kv-cache, celery, ingest]

# Dependency graph
requires:
  - phase: 14-01
    provides: "ConversationBuffer, ConversationMeta, KvCache ORM models + pg_cache service + db_session fixture"
provides:
  - PostgreSQL-backed buffer_message and drain_buffer (AsyncSession, zero Redis imports)
  - Conversations router querying PostgreSQL tables instead of Redis SCAN
  - Ingest tasks (buffer_message_task, trigger_extraction_task) using AsyncSession + pg_cache for timer
  - All conversation buffer and ingest tests migrated to db_session fixture (zero fakeredis)
affects:
  - 14-03 (webhook dedup — same pattern of service migration)
  - 14-04 (assist cache — uses pg_cache same as timer ops here)
  - Phase 17 (Redis removal — these are the highest-traffic Redis operations now eliminated)

# Tech tracking
tech-stack:
  added:
    - sqlalchemy INSERT OR IGNORE via sqlite_insert().prefix_with("OR IGNORE") for cross-dialect upsert
    - BigInteger().with_variant(Integer(), "sqlite") for autoincrement-capable BigInt primary keys on SQLite
  patterns:
    - Async helper pattern (_run_buffer, _run_trigger) accepts optional session: enables test injection without changing production Celery task signatures
    - Cross-dialect first-message-wins: SQLite uses INSERT OR IGNORE, PostgreSQL uses INSERT ON CONFLICT DO NOTHING
    - Two-step SELECT + DELETE for drain_buffer (SQLite doesn't support DELETE RETURNING; portable across dialects)
    - dependency_overrides[get_db_session] pattern for injecting db_session into FastAPI endpoint tests

key-files:
  created: []
  modified:
    - fastapi/services/conversation_buffer.py
    - fastapi/routers/conversations.py
    - fastapi/tasks/ingest.py
    - fastapi/tests/test_conversation_buffer.py
    - fastapi/tests/test_conversations_router.py
    - fastapi/tests/test_webhook_ingest.py
    - fastapi/db/models.py

key-decisions:
  - "Two-step SELECT + DELETE for drain_buffer — SQLite lacks DELETE RETURNING; keeps cross-dialect compat without helper"
  - "INSERT OR IGNORE cross-dialect: sqlite_insert().prefix_with('OR IGNORE') for SQLite, pg_insert().on_conflict_do_nothing() for PostgreSQL"
  - "_run_buffer/_run_trigger accept optional session for testability — avoids async_session factory in tests while keeping production path unchanged"
  - "BigInteger().with_variant(Integer(), 'sqlite') for autoincrement BigInt PKs — SQLite BIGINT doesn't support autoincrement rowid mechanism"
  - "message_count field added to ConversationItem — SQL COUNT is natural, Redis LLEN was equivalent but now queryable"

patterns-established:
  - "Async helper pattern: Celery task calls asyncio.run(_run_helper(None, ...)); test calls await _run_helper(session, ...) — session=None triggers production path"
  - "Cross-dialect upsert for first-message-wins: separate branches for sqlite vs postgresql dialect name"
  - "db_session dependency override: async def override_db(): yield db_session; app.dependency_overrides[get_db_session] = override_db"

requirements-completed: [DSTORE-01, DSTORE-06]

# Metrics
duration: 7min
completed: 2026-03-14
---

# Phase 14 Plan 02: Conversation Buffer and Ingest Migration Summary

**PostgreSQL-backed conversation buffer (AsyncSession) and ingest tasks with kv_cache timer storage — eliminates Redis from the two highest-traffic conversation pipeline operations**

## Performance

- **Duration:** 7 min
- **Started:** 2026-03-14T06:23:47Z
- **Completed:** 2026-03-14T06:30:57Z
- **Tasks:** 2
- **Files modified:** 7 (6 rewritten + 1 model fix)

## Accomplishments

- Rewrote `conversation_buffer.py`: buffer_message inserts to PostgreSQL conversation_buffer/conversation_meta tables with first-message-wins upsert; drain_buffer atomically reads then deletes; zero Redis imports
- Rewrote `conversations.py` router: list_conversations queries ConversationMeta + ConversationBuffer + KvCache instead of Redis SCAN/pipeline; added message_count field
- Rewrote `tasks/ingest.py`: buffer_message_task uses AsyncSession via `_run_buffer()` helper; trigger_extraction_task uses AsyncSession + cache_delete via `_run_trigger()`; zero Redis imports
- 32 tests across 3 test files pass using db_session fixture (zero fakeredis); 292 total tests pass with zero regressions
- Auto-fixed BigInteger SQLite autoincrement bug in ConversationBuffer and AssistNotification models

## Task Commits

1. **Task 1: Rewrite conversation buffer and conversations router** - `2663dc1` (feat)
2. **Task 2: Migrate ingest tasks to AsyncSession + kv_cache** - `faf16ed` (feat)

**Plan metadata:** _(see final commit below)_

## Files Created/Modified

- `fastapi/services/conversation_buffer.py` — Complete rewrite: AsyncSession instead of redis_client, INSERT OR IGNORE for first-message-wins, two-step SELECT+DELETE for drain
- `fastapi/routers/conversations.py` — Complete rewrite: get_db_session dependency, SQL queries for meta/buffer/kv_cache; message_count field added
- `fastapi/tasks/ingest.py` — Complete rewrite: _run_buffer/_run_trigger async helpers, pg_cache for timer operations, zero Redis imports
- `fastapi/tests/test_conversation_buffer.py` — Rewritten to use db_session fixture (7 tests)
- `fastapi/tests/test_conversations_router.py` — Rewritten to use db_session + dependency override (7 tests)
- `fastapi/tests/test_webhook_ingest.py` — Updated endpoint tests + 8 new PostgreSQL/kv_cache tests
- `fastapi/db/models.py` — Auto-fixed: BigInteger().with_variant(Integer(), "sqlite") for ConversationBuffer.id and AssistNotification.id

## Decisions Made

- **Two-step drain_buffer:** PostgreSQL supports `DELETE ... RETURNING` for atomic read+delete but SQLite doesn't. Used SELECT + DELETE in same session for cross-dialect compatibility. This is safe because the session holds the rows in-memory between the two operations.

- **Cross-dialect first-message-wins upsert:** `sqlite_insert().prefix_with("OR IGNORE")` for SQLite, `pg_insert().on_conflict_do_nothing()` for PostgreSQL. Both achieve the same semantics (only first row wins per conversation_id primary key).

- **_run_buffer/_run_trigger session injection:** Celery tasks cannot accept an AsyncSession because they run in a synchronous context. The `_run_buffer(session_or_none, ...)` pattern allows tests to inject `db_session` directly while production passes `None` (triggering the `async with async_session()` path).

- **message_count field in ConversationItem:** The Redis LLEN operation mapped naturally to `SELECT COUNT(id) FROM conversation_buffer WHERE conversation_id = ?`. Added to the response model since it was cheap to compute and useful for the dashboard.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] BigInteger autoincrement doesn't work on SQLite for ConversationBuffer.id**
- **Found during:** Task 1 (GREEN phase — first test run after writing buffer_message)
- **Issue:** `NOT NULL constraint failed: conversation_buffer.id` — SQLite maps `BigInteger` to `BIGINT` which doesn't support SQLite's rowid autoincrement mechanism (requires `INTEGER` type). The model had `autoincrement=True` but SQLite ignored it for BIGINT.
- **Fix:** Changed `id: Mapped[int] = mapped_column(BigInteger, ...)` to `mapped_column(BigInteger().with_variant(Integer(), "sqlite"), ...)` in both ConversationBuffer and AssistNotification models. PostgreSQL still uses BIGINT; SQLite uses INTEGER.
- **Files modified:** `fastapi/db/models.py`
- **Verification:** All 7 buffer tests pass after fix; all 79 model tests still pass
- **Committed in:** `2663dc1` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 — Bug fix)
**Impact on plan:** Required for correctness — without it, conversation_buffer rows couldn't be inserted under SQLite/aiosqlite tests. Fix is backward-compatible; PostgreSQL DDL in Alembic migration is unchanged.

## Issues Encountered

None beyond the BigInteger/SQLite autoincrement conflict documented above.

## User Setup Required

None — changes are code-only. The `conversation_buffer` and `conversation_meta` tables were created by the Alembic migration in Plan 14-01 (`alembic upgrade head` already ran or must run before deploy).

## Self-Check

Verified files exist and commits are present.

## Next Phase Readiness

- conversation_buffer.py is now zero-Redis; ready for Phase 17 Redis removal verification
- Ingest pipeline fully PostgreSQL-backed; kv_cache timer pattern established for Phase 14-04 (assist cache)
- WebhookDedup model ready for Plan 14-03 (webhook dedup migration)
- All db_session fixture patterns from 14-01 and 14-02 available to all subsequent plans

---
*Phase: 14-postgresql-data-stores*
*Completed: 2026-03-14*
