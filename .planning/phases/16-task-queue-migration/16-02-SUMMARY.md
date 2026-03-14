---
phase: 16-task-queue-migration
plan: "02"
subsystem: infrastructure
tags: [docker-compose, procrastinate, task-queue, celery-removal]
dependency_graph:
  requires: ["16-01"]
  provides: ["fully-celery-free infrastructure — single Procrastinate worker, no Redis in aictx"]
  affects: ["docker-compose.yml", "fastapi/routers/webhooks.py"]
tech_stack:
  added: []
  patterns:
    - "Single Procrastinate worker service covers all queues (ingest, extraction, assist, crm)"
    - "aictx service depends only on postgres — Redis dependency removed"
key_files:
  created: []
  modified:
    - docker-compose.yml
decisions:
  - "Redis service retained in docker-compose — Chatwoot (chatwoot + chatwoot-sidekiq) still requires it; full removal is Phase 17 scope (INFRA-01)"
  - "Procrastinate worker covers all 4 queues in one service — simpler operational model than 3 separate Celery workers"
  - "Task 2 test migrations were completed by 16-01 executor — all test files already had Procrastinate mock patterns; no additional changes needed"
metrics:
  duration_minutes: 15
  completed_date: "2026-03-14"
  tasks_completed: 2
  files_modified: 1
---

# Phase 16 Plan 02: Webhook Dispatcher + Docker-Compose Migration Summary

**One-liner:** Replaced 3 Celery docker-compose workers with 1 Procrastinate worker; confirmed all dispatcher and test migrations from 16-01 are complete.

## What Was Built

### Task 1: docker-compose.yml migration (new work)

Replaced three Celery worker services with a single Procrastinate worker:

| Before | After |
|--------|-------|
| `aictx-worker` (celery -A celery_app -Q ingest,extraction) | `aictx-worker` (uv run procrastinate --app=procrastinate_app.app worker --queues=ingest,extraction,assist,crm) |
| `aictx-assist-worker` (celery -A celery_app -Q assist) | (removed) |
| `aictx-crm-worker` (celery -A celery_app -Q crm) | (removed) |

Also removed `redis` from `aictx` service `depends_on` — the FastAPI app and Procrastinate worker now only need PostgreSQL.

The `redis` service itself remains because `chatwoot` and `chatwoot-sidekiq` still depend on it. Full Redis removal is Phase 17 scope.

### Task 2: Test and dispatcher migrations (verified, already complete from 16-01)

The 16-01 executor had already completed all work originally scoped for this plan:

- `fastapi/routers/webhooks.py`: 5 `defer_async()` calls, zero `.delay()` calls
- `fastapi/tests/test_models.py`: `TestProcrastinateApp` replaces `TestCeleryApp`
- All test files: zero Celery or fakeredis imports; all use `AsyncMock` on `defer_async`
- `celery_app.py`: deleted in 16-01

## Verification

All must_have conditions satisfied:

| Condition | Result |
|-----------|--------|
| webhooks.py uses defer_async (not .delay) | 5 defer_async calls, 0 .delay calls |
| docker-compose has 1 Procrastinate worker | aictx-worker with procrastinate worker command |
| No Celery worker services | aictx-assist-worker and aictx-crm-worker removed |
| aictx service has no redis dependency | depends_on: postgres only |
| TestProcrastinateApp in test_models.py | Present with 7 tests |
| Zero celery/fakeredis in test files | 0 matches |
| Full test suite passes | 304 passed, 2 skipped |

## Deviations from Plan

### Note: 16-01 executor pre-completed Task 2 scope

**Found during:** Plan start verification
**What happened:** The 16-01 executor completed all webhook dispatcher (`webhooks.py`) and test file migrations that were scoped for 16-02, because those changes were tightly coupled to the task file migrations.
**Impact:** Task 2 had zero work remaining — all Procrastinate mock patterns were already in place.
**Action:** Verified all conditions, confirmed 304 tests pass, no changes needed.

## Self-Check: PASSED

- `/Users/tindang/workspaces/tts/ai-context/docker-compose.yml`: aictx-worker with procrastinate command verified
- Commit `7ddccc4`: feat(16-task-queue-migration): replace Celery workers with single Procrastinate worker in docker-compose — confirmed in git log
- 304 tests passing — confirmed via `uv run pytest`
