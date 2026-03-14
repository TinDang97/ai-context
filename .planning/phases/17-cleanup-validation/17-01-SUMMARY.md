---
phase: 17-cleanup-validation
plan: "01"
subsystem: infra
tags: [redis-elimination, procrastinate, ttl-cleanup, postgresql, sqlalchemy, tdd]

requires:
  - phase: 16-02
    provides: "Procrastinate worker in docker-compose; all task files migrated from Celery"

provides:
  - "Zero REDIS_URL references in aictx env files (aictx.env, aictx.env.example)"
  - "Zero Celery/Redis docstring references in production code (services/, schemas/, procrastinate_app.py)"
  - "Periodic TTL cleanup Procrastinate task (cleanup_expired_rows) on hourly cron"
  - "TTL cleanup covers kv_cache, webhook_dedup, langflow_correlation, langflow_result, assist_notification"
  - "7 tests covering all cleanup behaviors (expired, non-expired, NULL expiry, row count)"

affects:
  - 17-02

tech-stack:
  added: []
  patterns:
    - "Procrastinate periodic task: @app.periodic(cron) + @app.task stacked decorators"
    - "Cross-dialect interval arithmetic: Python datetime/timedelta instead of SQL interval strings"
    - "SQLAlchemy delete() with .where() for bulk DELETE — rowcount for return value"

key-files:
  created:
    - fastapi/tasks/ttl_cleanup.py
    - fastapi/tests/test_ttl_cleanup.py
  modified:
    - aictx.env
    - aictx.env.example
    - fastapi/services/langflow_trigger.py
    - fastapi/schemas/webhook.py
    - fastapi/procrastinate_app.py
    - fastapi/tests/test_langflow_trigger.py
    - fastapi/tests/test_crm_task.py

key-decisions:
  - "Use Python datetime arithmetic for assist_notification age cutoff — avoids SQL interval type incompatibility with SQLite in tests"
  - "Reuse existing 'ingest' queue for TTL cleanup — no new queue needed (YAGNI)"
  - "NULL expires_at rows in kv_cache are preserved — NULL means no TTL, only explicit expiry triggers deletion"

patterns-established:
  - "Periodic Procrastinate task: stack @app.periodic(cron=...) on top of @app.task(queue=...) — scheduler injects timestamp arg"

requirements-completed: [INFRA-01, INFRA-02, INFRA-03, INFRA-04]

duration: 5min
completed: 2026-03-14
---

# Phase 17 Plan 01: Cleanup + Validation Summary

**Redis/Celery config and docstring elimination complete; hourly Procrastinate TTL cleanup task added for all 5 ephemeral tables**

## Performance

- **Duration:** ~5 min
- **Started:** 2026-03-14T09:47:10Z
- **Completed:** 2026-03-14T09:52:22Z
- **Tasks:** 2
- **Files modified:** 9

## Accomplishments

- Removed `REDIS_URL=redis://redis:6379` from `aictx.env` and `aictx.env.example` — aictx services have zero Redis config
- Updated all stale Celery/Redis docstring references in production code to Procrastinate equivalents
- Created `fastapi/tasks/ttl_cleanup.py` with hourly periodic cleanup task covering all 5 TTL-managed tables
- Registered `tasks.ttl_cleanup` in `procrastinate_app.py` import_paths
- 7 tests pass covering all cleanup behaviors

## Task Commits

Each task was committed atomically:

1. **Task 1: Remove Redis/Celery references from aictx config and production code** - `29d2f67` (chore)
2. **Task 2 RED: Add failing tests for TTL cleanup** - `3cdee64` (test)
3. **Task 2 GREEN: Create periodic TTL cleanup Procrastinate task** - `01ff5d3` (feat)

## Files Created/Modified

- `aictx.env` - Removed REDIS_URL line (gitignored, not committed)
- `aictx.env.example` - Removed REDIS_URL line
- `fastapi/services/langflow_trigger.py` - Module docstring: "Celery task" → "Procrastinate task", "Redis" → "database"
- `fastapi/schemas/webhook.py` - GenericWebhookEvent docstring: "Celery task pipeline" → "Procrastinate task pipeline"
- `fastapi/procrastinate_app.py` - Removed "Replaces celery_app.py." line; added "tasks.ttl_cleanup" to import_paths
- `fastapi/tests/test_langflow_trigger.py` - Module docstring updated
- `fastapi/tests/test_crm_task.py` - Module docstring updated
- `fastapi/tasks/ttl_cleanup.py` - New: periodic cleanup task
- `fastapi/tests/test_ttl_cleanup.py` - New: 7 tests

## Decisions Made

- Python datetime arithmetic for assist_notification age cutoff (`now - timedelta(hours=1)`) — SQL interval strings are not portable to SQLite which is used in tests
- Reused existing `ingest` queue for TTL cleanup — no new queue needed (YAGNI)
- kv_cache rows with `expires_at IS NULL` are preserved — NULL means indefinite TTL

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed SQL interval type incompatibility with SQLite**
- **Found during:** Task 2 (GREEN implementation)
- **Issue:** Initial implementation used `func.cast("1 hour", type_=None)` for assist_notification cleanup cutoff; SQLite raises `CompileError: Can't generate DDL for NullType()`
- **Fix:** Replaced with Python `datetime.now(timezone.utc) - timedelta(hours=1)` passed as a bound parameter — works identically on both SQLite (tests) and PostgreSQL (production)
- **Files modified:** fastapi/tasks/ttl_cleanup.py
- **Verification:** All 7 tests pass on first run after fix
- **Committed in:** 01ff5d3 (Task 2 GREEN commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - cross-dialect bug)
**Impact on plan:** Essential fix for test compatibility. No scope creep. Production behavior unchanged.

## Issues Encountered

- psycopg import fails without `DYLD_LIBRARY_PATH=/opt/homebrew/opt/postgresql@16/lib` on macOS (libpq not on system path). Pre-existing environment issue — tests run with the env var set. Does not affect Docker deployment where libpq is available system-wide.

## Next Phase Readiness

- INFRA-01/02/03/04 all satisfied
- Procrastinate worker will pick up ttl_cleanup on next hourly cron
- Ready for Phase 17-02 (curl validation of endpoints)

---
*Phase: 17-cleanup-validation*
*Completed: 2026-03-14*
