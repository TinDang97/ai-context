---
phase: 14-postgresql-data-stores
plan: 03
subsystem: database
tags: [postgresql, sqlalchemy, deduplication, langflow, webhook, celery, redis-elimination]

requires:
  - phase: 14-01
    provides: "WebhookDedup, LangflowCorrelation, LangflowResult ORM models; async_session factory; Alembic migration 0002"

provides:
  - "PostgreSQL-backed is_duplicate() via SELECT+INSERT on WebhookDedup table with TTL"
  - "Webhook router using AsyncSession for deduplication (Redis retained only for pub/sub)"
  - "CRM task using is_duplicate with 'crm:enriched:' namespace prefix; zero Redis imports"
  - "Langflow trigger task storing LangflowCorrelation row before HTTP POST; zero Redis imports"
  - "Langflow callback router using SELECT+DELETE+INSERT on LangflowCorrelation/LangflowResult; zero Redis imports"

affects:
  - 14-04
  - 15-pubsub-migration

tech-stack:
  added: []
  patterns:
    - "is_duplicate(session, event_id, ttl_hours) — SELECT then INSERT into WebhookDedup; returns True on duplicate"
    - "Celery task dedup: async_session() context manager inside _run_*() async inner function"
    - "One-time-use correlation: SELECT + DELETE + INSERT in single transaction"
    - "FastAPI Depends(_get_db_session) pattern for router-level DB sessions"

key-files:
  created: []
  modified:
    - fastapi/services/deduplication.py
    - fastapi/routers/webhooks.py
    - fastapi/tasks/crm.py
    - fastapi/tasks/langflow.py
    - fastapi/routers/langflow_callback.py
    - fastapi/tests/test_deduplication.py
    - fastapi/tests/test_webhook_receiver.py
    - fastapi/tests/test_crm_task.py
    - fastapi/tests/test_langflow_trigger.py
    - fastapi/tests/test_langflow_callback.py

key-decisions:
  - "SELECT+INSERT over INSERT ON CONFLICT for is_duplicate — avoids session-level rollback invalidating subsequent operations in same session"
  - "CRM dedup reuses WebhookDedup table with 'crm:enriched:' prefix — no dedicated table needed (YAGNI)"
  - "Redis retained in webhooks.py only for conversation_resolved pub/sub publish — Phase 15 scope"
  - "Langflow callback uses SELECT then DELETE (not DELETE RETURNING) for SQLite test compatibility"
  - "LangflowCorrelation row deleted before LangflowResult insert — ensures one-time use atomically"

patterns-established:
  - "TDD RED-GREEN: write failing tests first; implement minimal production code to pass"
  - "SQLite timezone handling: row.expires_at.replace(tzinfo=None) for naive datetime comparisons in tests"
  - "Session factory patch pattern: patch('module.async_session', db_session_factory) for Celery task tests"
  - "FastAPI dependency override for DB: app.dependency_overrides[module.get_db_session] = async_override"

requirements-completed: [DSTORE-02, DSTORE-04, DSTORE-05]

duration: 8min
completed: 2026-03-14
---

# Phase 14 Plan 03: Deduplication and Langflow Correlation Migration Summary

**Webhook dedup, CRM dedup, and Langflow correlation/result storage migrated from Redis to PostgreSQL via WebhookDedup, LangflowCorrelation, and LangflowResult ORM models; 39 tests pass; 4 files have zero Redis imports**

## Performance

- **Duration:** 8 min
- **Started:** 2026-03-14T06:23:59Z
- **Completed:** 2026-03-14T06:32:15Z
- **Tasks:** 2
- **Files modified:** 10

## Accomplishments
- Rewrote `is_duplicate()` to use `SELECT + INSERT` on `WebhookDedup` table with configurable TTL — replaces Redis `SET NX EX`
- Updated webhook router to inject `AsyncSession` via `Depends(_get_db_session)` for dedup; Redis access narrowed to pub/sub only
- Removed all Redis imports from `crm.py` and `langflow.py` and `langflow_callback.py`
- Langflow trigger stores `LangflowCorrelation` row before POST (race-condition safe); callback uses atomic SELECT+DELETE+INSERT
- 39 tests pass across all 5 plan test files

## Task Commits

Each task was committed atomically:

1. **Task 1: Migrate dedup service, webhook router, CRM task** - `1908459` (feat)
2. **Task 2: Migrate Langflow correlation and result storage** - `bcbfbd3` (feat)

## Files Created/Modified
- `fastapi/services/deduplication.py` - Rewritten: AsyncSession-based SELECT+INSERT on WebhookDedup table
- `fastapi/routers/webhooks.py` - Updated: DB session dependency for dedup; Redis only for pub/sub
- `fastapi/tasks/crm.py` - Rewritten: zero Redis; is_duplicate with 'crm:enriched:' prefix
- `fastapi/tasks/langflow.py` - Rewritten: zero Redis; LangflowCorrelation INSERT before POST
- `fastapi/routers/langflow_callback.py` - Rewritten: zero Redis; SELECT+DELETE+INSERT pattern
- `fastapi/tests/test_deduplication.py` - Rewritten: db_session fixtures; TTL and pre-seeding tests
- `fastapi/tests/test_webhook_receiver.py` - Updated: added test asserting AsyncSession passed to is_duplicate
- `fastapi/tests/test_crm_task.py` - Rewritten: no fakeredis; WebhookDedup seed for idempotency test
- `fastapi/tests/test_langflow_trigger.py` - Rewritten: db_session_factory replaces fakeredis; correlation row verified
- `fastapi/tests/test_langflow_callback.py` - Rewritten: db fixtures; DELETE/replay/result-storage tests

## Decisions Made
- Used SELECT+INSERT (not INSERT ON CONFLICT) for `is_duplicate` to avoid SQLAlchemy session rollback invalidating subsequent operations in the same session after a constraint violation
- CRM dedup reuses `WebhookDedup` table with `crm:enriched:` prefix — no separate table needed
- Langflow callback uses SELECT then DELETE (not `DELETE RETURNING`) for SQLite test compatibility
- Redis retained in `webhooks.py` for conversation_resolved pub/sub publish only — Phase 15 will migrate this

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] SQLite returns timezone-naive datetimes for DateTime(timezone=True) columns**
- **Found during:** Task 1 (test_deduplication.py row TTL check)
- **Issue:** `row.expires_at` from SQLite was naive; comparison with `datetime.now(timezone.utc)` raised `TypeError: can't subtract offset-naive and offset-aware datetimes`
- **Fix:** Added `.replace(tzinfo=None)` on the row value before comparison in tests
- **Files modified:** fastapi/tests/test_deduplication.py
- **Verification:** All 7 deduplication tests pass
- **Committed in:** 1908459 (Task 1 commit)

**2. [Rule 1 - Bug] Test used deprecated `asyncio.get_event_loop()` (Python 3.14 removed it)**
- **Found during:** Task 2 (test_langflow_callback.py)
- **Issue:** `asyncio.get_event_loop().run_until_complete()` raised `RuntimeError: There is no current event loop` in Python 3.14
- **Fix:** Replaced with `asyncio.run()` pattern using an inner async function
- **Files modified:** fastapi/tests/test_langflow_callback.py
- **Verification:** All 9 callback tests pass
- **Committed in:** bcbfbd3 (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (2 Rule 1 bugs)
**Impact on plan:** Both auto-fixes corrected test code for Python 3.14 and SQLite compatibility. No scope creep.

## Issues Encountered
- `INSERT ON CONFLICT` approach for `is_duplicate` caused session state corruption after rollback — third call to `is_duplicate` on same session would insert successfully (false negative). Switched to SELECT+INSERT pattern which avoids any rollback.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- All deduplication and Langflow correlation/result storage migrated to PostgreSQL
- Redis imports removed from 4 files (`deduplication.py`, `crm.py`, `langflow.py`, `langflow_callback.py`)
- Webhooks router still imports `redis.asyncio` for pub/sub publish — Phase 15 scope
- Ready for Plan 14-04 (remaining Phase 14 plans)

---
*Phase: 14-postgresql-data-stores*
*Completed: 2026-03-14*

## Self-Check: PASSED

- FOUND: fastapi/services/deduplication.py
- FOUND: fastapi/routers/webhooks.py
- FOUND: fastapi/tasks/crm.py
- FOUND: fastapi/tasks/langflow.py
- FOUND: fastapi/routers/langflow_callback.py
- FOUND: .planning/phases/14-postgresql-data-stores/14-03-SUMMARY.md
- FOUND: commit 1908459 (Task 1)
- FOUND: commit bcbfbd3 (Task 2)
- FOUND: commit 9991ee4 (docs)
- Zero Redis imports verified: deduplication.py, crm.py, langflow.py, langflow_callback.py — all 0
- 39 tests pass: test_deduplication.py (7), test_webhook_receiver.py (9), test_crm_task.py (6), test_langflow_trigger.py (8), test_langflow_callback.py (9)
