---
phase: 16-task-queue-migration
plan: 01
subsystem: infra
tags: [procrastinate, celery, postgresql, task-queue, async]

# Dependency graph
requires:
  - phase: 15-pub-sub-migration
    provides: PostgreSQL-backed pub/sub (pg_notify) for assist events and conversation resolution
  - phase: 14-postgresql-data-stores
    provides: conversation_buffer, pg_cache, webhook_dedup, langflow_correlation tables and services
provides:
  - Procrastinate app configured with PsycopgConnector reading DATABASE_URL
  - All 5 task files (ingest, extraction, assist, crm, langflow) as async Procrastinate tasks
  - cancel_job helper for Procrastinate timer cancellation via SQL DELETE
  - Manual retry pattern via retry_count parameter + defer_async with schedule_in
affects: [17-cleanup-validation]

# Tech tracking
tech-stack:
  added: [procrastinate==3.7.2, psycopg==3.3.3, psycopg-pool==3.3.0]
  patterns:
    - Procrastinate PsycopgConnector with import_paths for task discovery
    - Manual retry via retry_count parameter instead of built-in RetryStrategy (preserves dead-letter control)
    - Lazy in-function import of cross-task references to avoid circular imports (ingest -> extraction, extraction -> crm)

key-files:
  created:
    - fastapi/procrastinate_app.py
  modified:
    - fastapi/pyproject.toml
    - fastapi/tasks/ingest.py
    - fastapi/tasks/extraction.py
    - fastapi/tasks/assist.py
    - fastapi/tasks/crm.py
    - fastapi/tasks/langflow.py
    - fastapi/routers/webhooks.py
    - fastapi/tests/conftest.py
    - fastapi/tests/test_webhook_ingest.py
    - fastapi/tests/test_webhook_receiver.py
    - fastapi/tests/test_extraction.py
    - fastapi/tests/test_assist_task.py
    - fastapi/tests/test_langflow_trigger.py
    - fastapi/tests/test_models.py
  deleted:
    - fastapi/celery_app.py

key-decisions:
  - "Use manual retry_count parameter + defer_async(schedule_in=...) instead of procrastinate.RetryStrategy — preserves dead-letter insertion control at exact retry boundary"
  - "Lazy in-function import for cross-task dispatch (from tasks.extraction import extract_conversation inside _run_trigger) — prevents circular import at module load time"
  - "Keep _task_unused as first parameter in helper functions (_run_assist, _run_crm_enrich, _run_trigger) for backward compatibility with existing tests"
  - "Patch tasks.extraction.extract_conversation and tasks.crm.enrich_crm_contact (not tasks.ingest.*) in tests — lazy imports require patching the defining module, not the importing module"
  - "Remove fakeredis from conftest.py and dev-dependencies — no test now requires a Redis fixture"
  - "DSN normalization strips postgresql+asyncpg:// prefix in both procrastinate_app.py and _get_asyncpg_dsn() — psycopg3 and asyncpg have different DSN requirements"

patterns-established:
  - "Procrastinate task definition: @app.task(name='tasks.module.fn', queue='queue_name') async def fn(..., retry_count: int = 0)"
  - "Router dispatch: await task.defer_async(conversation_id=..., ...) with keyword args only"
  - "Timer cancellation: DELETE FROM procrastinate_jobs WHERE id = :job_id AND status = 'todo'"

requirements-completed: [TQUEUE-01, TQUEUE-02]

# Metrics
duration: 13min
completed: 2026-03-14
---

# Phase 16 Plan 01: Task Queue Migration Summary

**Procrastinate 3.7.2 replaces Celery+Redis across all 5 task files using PsycopgConnector and async-native task functions with manual retry_count dispatch patterns**

## Performance

- **Duration:** 13 min
- **Started:** 2026-03-14T08:45:59Z
- **Completed:** 2026-03-14T08:58:59Z
- **Tasks:** 2
- **Files modified:** 14 (+ 1 deleted celery_app.py)

## Accomplishments

- Installed procrastinate 3.7.2 with psycopg 3.3.3 connector; removed celery, redis, fakeredis
- Created procrastinate_app.py with PsycopgConnector and 5 task import_paths; deleted celery_app.py
- Migrated all 5 task files to async Procrastinate tasks with manual retry_count + defer_async pattern
- Updated webhooks router from `.delay()` to `await .defer_async()` with keyword arguments
- Updated all 304 tests (2 skipped) to use Procrastinate APIs; zero Celery/Redis imports remain

## Task Commits

Each task was committed atomically:

1. **Task 1: Install Procrastinate and create procrastinate_app.py** - `5da1b96` (feat)
2. **Task 2: Migrate all 5 task files from Celery to Procrastinate and delete celery_app.py** - `8092a71` (feat)

**Plan metadata:** (docs commit — see state_updates)

## Files Created/Modified

- `fastapi/procrastinate_app.py` — Procrastinate App with PsycopgConnector + DSN normalizer + 5 import_paths
- `fastapi/pyproject.toml` — procrastinate[psycopg]>=3.0.0 replaces celery[redis], redis, fakeredis
- `fastapi/tasks/ingest.py` — async buffer_message_task + trigger_extraction_task + cancel_job SQL helper
- `fastapi/tasks/extraction.py` — async extract_conversation + extract_voice_conversation with manual retry_count
- `fastapi/tasks/assist.py` — async generate_assist + _run_assist with manual retry_count, asyncpg per-invocation
- `fastapi/tasks/crm.py` — async enrich_crm_contact + _run_crm_enrich with manual retry_count
- `fastapi/tasks/langflow.py` — async trigger_langflow_flow + _run_trigger + _do_trigger test helper
- `fastapi/routers/webhooks.py` — await .defer_async() with keyword args replaces .delay()
- `fastapi/tests/conftest.py` — removed fakeredis fixture and import
- `fastapi/tests/test_webhook_ingest.py` — updated to use defer_async AsyncMock
- `fastapi/tests/test_webhook_receiver.py` — updated to use defer_async AsyncMock
- `fastapi/tests/test_extraction.py` — updated to patch tasks.crm.enrich_crm_contact
- `fastapi/tests/test_assist_task.py` — updated retry tests to use retry_count=1 not mock_task.request.retries
- `fastapi/tests/test_langflow_trigger.py` — updated retry test to assert defer_async called with retry_count=1
- `fastapi/tests/test_models.py` — replaced TestCeleryApp with TestProcrastinateApp
- `fastapi/celery_app.py` — DELETED

## Decisions Made

- Manual retry via `retry_count` parameter (not `procrastinate.RetryStrategy`) — preserves dead-letter insertion at exact retry boundary. `RetryStrategy` would re-raise after final attempt without triggering dead-letter store.
- Lazy in-function cross-task imports (`from tasks.extraction import extract_conversation` inside `_run_trigger`) — prevents circular imports at module load time since all task modules import from `procrastinate_app`.
- `_task_unused` first parameter kept in `_run_assist`, `_run_crm_enrich`, `_run_trigger` — backward compat with existing tests that pass a mock task object.
- Test patching strategy: patch the defining module (`tasks.crm.enrich_crm_contact`), not the importing module — Python's import system resolves the reference at call time for lazy imports.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Updated test suite for Procrastinate APIs**
- **Found during:** Task 2 (all 5 task file migrations)
- **Issue:** Test files referenced `.delay`, `celery.control.revoke`, `task.request.retries`, `mock_task.max_retries`, `fakeredis` — all Celery-specific APIs that no longer exist
- **Fix:** Updated conftest.py, test_webhook_ingest.py, test_webhook_receiver.py, test_extraction.py, test_assist_task.py, test_langflow_trigger.py, test_models.py to use `.defer_async = AsyncMock()` and `retry_count` parameters
- **Files modified:** 7 test files
- **Verification:** 304 tests pass, 2 skipped
- **Committed in:** `8092a71` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (missing critical — test suite update required by Celery→Procrastinate API change)
**Impact on plan:** Test update necessary for correctness — the plan mentioned migrating task files but test updates were implicit. No scope creep.

## Issues Encountered

- `procrastinate[psycopg]` extra doesn't exist in 3.7.2 (warning during uv install) — psycopg is installed as a direct dependency; warning is benign, library works correctly
- libpq is keg-only on macOS — requires `DYLD_LIBRARY_PATH=/opt/homebrew/Cellar/libpq/17.4/lib` for local testing; production Docker image has libpq in the standard path

## Next Phase Readiness

- Phase 17 (Cleanup + Validation) is ready: all Redis consumers eliminated, procrastinate worker can be started with `procrastinate --app procrastinate_app.app worker`
- DB migration for `procrastinate_jobs` table needed before deploying to production (Procrastinate provides `procrastinate schema apply` or Alembic migration)
- Redis service can be removed from docker-compose after Phase 17 curl validation confirms zero Redis calls

---
*Phase: 16-task-queue-migration*
*Completed: 2026-03-14*
