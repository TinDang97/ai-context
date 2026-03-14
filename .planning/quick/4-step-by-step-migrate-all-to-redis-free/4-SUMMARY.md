---
phase: quick-4
plan: 01
subsystem: database
tags: [redis, postgresql, migration, celery, procrastinate, listen-notify, pg-cache]

# Dependency graph
requires:
  - phase: none
    provides: "Standalone planning document — no runtime dependencies"
provides:
  - "Complete Redis elimination migration plan with 10 ordered steps"
  - "PostgreSQL table schemas for all 7 replacement tables"
  - "PostgresListener implementation design for LISTEN/NOTIFY fan-out"
  - "pg_cache.py service design for generic TTL cache"
  - "Procrastinate migration pattern for all 5 Celery task files"
affects: [any-redis-migration-execution-session]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "DELETE RETURNING for atomic buffer drain (equivalent to Redis LRANGE+DEL pipeline)"
    - "INSERT ON CONFLICT DO NOTHING for idempotent deduplication"
    - "UNLOGGED TABLE for ephemeral high-write data (buffer, cache, dedup)"
    - "Dedicated psycopg3 AsyncConnection in autocommit mode for LISTEN/NOTIFY"
    - "Per-channel asyncio.Queue fan-out from single PostgreSQL listener connection"
    - "NOTIFY with row ID + SELECT by ID to bypass 8KB NOTIFY payload limit"
    - "Procrastinate InMemoryConnector for task dispatch unit tests"

key-files:
  created:
    - ".planning/quick/4-step-by-step-migrate-all-to-redis-free/MIGRATION-PLAN.md"
  modified: []

key-decisions:
  - "UNLOGGED tables for conversation_buffer, conversation_meta, kv_cache, webhook_dedup, assist_notification — ephemeral data, crash-safe loss acceptable"
  - "Regular (logged) tables for langflow_correlation and langflow_result — in-flight correlation data must survive crash"
  - "kv_cache table is reused for assist cache, idle timer, AND CRM dedup (namespace-prefixed keys)"
  - "psycopg3 AsyncConnection separate from SQLAlchemy pool required for LISTEN/NOTIFY — SQLAlchemy cannot expose raw notifications due to transaction management"
  - "NOTIFY payload is row ID only — full payload stored in assist_notification to avoid 8KB limit"
  - "Steps 1–6 are purely additive: Redis still functional during migration, no coordinated deployment required"
  - "Step 5 must follow Step 1 — both modify ingest.py"
  - "Step 7 (Procrastinate) must follow ALL of Steps 1–6 — touches every task file, safest to do as one atomic change"

patterns-established: []

requirements-completed: [QUICK-4]

# Metrics
duration: 4min
completed: 2026-03-14
---

# Quick Task 4: Step-by-Step Redis Elimination Migration Plan Summary

**10-step Redis-to-PostgreSQL migration plan with 7 new UNLOGGED/regular tables, pg_cache service, PostgresListener LISTEN/NOTIFY pattern, and Procrastinate task queue replacement**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-14T04:35:04Z
- **Completed:** 2026-03-14T04:39:14Z
- **Tasks:** 1
- **Files modified:** 1

## Accomplishments
- Created 1351-line comprehensive MIGRATION-PLAN.md covering all 8 Redis usage areas
- Designed dependency graph ensuring no step leaves the system in a broken state
- Documented test migration strategy for all 14 test files using fakeredis, including
  `test_latency.py` (Step 1) and `test_models.py` TestCeleryApp (Step 7d) per checker notes
- Specified Procrastinate `InMemoryConnector` pattern as the testing strategy for task tests

## Task Commits

Each task was committed atomically:

1. **Task 1: Create comprehensive Redis-to-PostgreSQL migration plan document** - `76f9c08` (docs)

**Plan metadata:** (included in task commit — single-task quick plan)

## Files Created/Modified
- `.planning/quick/4-step-by-step-migrate-all-to-redis-free/MIGRATION-PLAN.md` — 1351-line
  step-by-step Redis elimination plan with SQL schemas, implementation code snippets, test
  migration strategy, and risk mitigation notes

## Decisions Made
- Used `kv_cache` as a single general-purpose table for assist cache, idle timer, and CRM dedup
  (namespace-prefixed keys) to reduce table count
- Chose psycopg3 `AsyncConnection` in autocommit mode over SQLAlchemy for LISTEN/NOTIFY because
  SQLAlchemy's transaction management prevents raw notification access
- Sequenced Step 7 (Procrastinate) after all data store migrations to ensure every task file
  can be converted cleanly without partial-Redis state
- Included `test_latency.py` under Step 1 and `test_models.py` TestCeleryApp under Step 7d
  as flagged by the plan checker

## Deviations from Plan

None — plan executed exactly as written (plus checker-noted additions for test_latency.py
and test_models.py TestCeleryApp).

## Issues Encountered
None.

## User Setup Required
None — this task produced a planning document only. No code was changed.

## Next Phase Readiness
- MIGRATION-PLAN.md is ready to drive execution sessions
- Suggested execution order: Step 0 first (purely additive DB migration), then Steps 1–4 in
  parallel sessions, Step 5 after Step 1, Step 6 after Step 3, Step 7 after all of 1–6,
  Steps 8–9 after Step 7
- Estimated 9–11 sessions to complete the full migration

---
*Phase: quick-4*
*Completed: 2026-03-14*
