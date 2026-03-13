---
phase: 02-ingestion-pipeline
plan: 02
subsystem: api
tags: [fastapi, redis, celery, chatwoot, webhook, hmac, deduplication]

# Dependency graph
requires:
  - phase: 02-01-ingestion-pipeline
    provides: HMAC verifier (verify_chatwoot_signature), deduplication (is_duplicate), celery_app, DB models
provides:
  - POST /api/v1/webhooks/chatwoot endpoint with HMAC + dedup + event routing
  - services/conversation_buffer.py — Redis conversation message accumulator
  - tasks/ingest.py — Celery buffer_message_task and trigger_extraction_task
  - fastapi-worker service in docker-compose.yml
affects: [03-langflow-extraction, extraction task interface]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Redis list (RPUSH/LRANGE+DEL pipeline) for ordered message accumulation per conversation"
    - "Redis hash (HSETNX) for contact metadata — first message wins, subsequent calls are idempotent"
    - "Celery revoke + apply_async countdown for reschedulable idle timers"
    - "asynccontextmanager for per-request Redis client lifecycle in FastAPI endpoints"
    - "asyncio.run() inside Celery sync tasks to call async Redis services"

key-files:
  created:
    - fastapi/services/conversation_buffer.py
    - fastapi/tasks/ingest.py
    - fastapi/routers/webhooks.py
    - fastapi/tests/test_conversation_buffer.py
    - fastapi/tests/test_webhook_receiver.py
  modified:
    - fastapi/main.py
    - docker-compose.yml

key-decisions:
  - "message_type == 0 (integer) treated as incoming — handles both string and integer variants from Chatwoot"
  - "asynccontextmanager get_redis_client() used for per-request Redis connection in webhook endpoint — avoids lifespan complexity at this stage"
  - "Celery tasks use asyncio.run() + aioredis.from_url() to reuse async buffer service — avoids duplicating Redis logic in sync code"
  - "HSETNX for contact metadata — first message wins, idempotent on subsequent calls, no conditional logic needed"

patterns-established:
  - "TDD: RED (failing tests) -> GREEN (minimal implementation) -> verify all pass"
  - "Per-task atomic commits with feat(phase-plan) scope prefix"

requirements-completed: [INGEST-01, INGEST-02]

# Metrics
duration: 3min
completed: 2026-03-12
---

# Phase 2 Plan 02: Webhook Receiver Summary

**Chatwoot webhook receiver with HMAC verification, Redis deduplication, per-conversation message buffering, and Celery task dispatch on resolution or idle timeout**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-12T07:33:45Z
- **Completed:** 2026-03-12T07:37:01Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments
- Conversation buffer service accumulates messages per conversation in Redis with atomic drain-on-dispatch
- Celery ingest tasks handle message buffering with reschedulable idle timers (revoke + apply_async countdown)
- Webhook endpoint verifies HMAC, deduplicates events, filters outgoing messages, and dispatches tasks — always returns 200
- Celery worker container defined in docker-compose.yml serving ingest and extraction queues
- 17 new tests (9 buffer + 8 webhook integration); 31 total tests pass with zero regressions

## Task Commits

Each task was committed atomically:

1. **Task 1: Conversation buffer service and Celery ingest tasks** - `879401e` (feat)
2. **Task 2: Webhook router endpoint and integration tests** - `7e32a85` (feat)

**Plan metadata:** (final docs commit — see below)

_Note: TDD tasks had RED (tests) → GREEN (implementation) cycle within each commit_

## Files Created/Modified
- `fastapi/services/conversation_buffer.py` - Redis RPUSH/pipeline accumulator with HSETNX contact metadata
- `fastapi/tasks/ingest.py` - buffer_message_task (idle timer scheduling) and trigger_extraction_task (drain + dispatch)
- `fastapi/routers/webhooks.py` - POST /api/v1/webhooks/chatwoot with HMAC Depends, dedup, event routing
- `fastapi/main.py` - Added app.include_router(webhooks.router)
- `fastapi/tests/test_conversation_buffer.py` - 9 unit tests for buffer/drain operations
- `fastapi/tests/test_webhook_receiver.py` - 8 integration tests for all webhook scenarios
- `docker-compose.yml` - Added fastapi-worker Celery worker service

## Decisions Made
- `message_type == 0` (integer) treated as incoming — both string and integer forms observed in Chatwoot payloads (documented as open question in RESEARCH.md, resolved here)
- `asynccontextmanager get_redis_client()` used for per-request Redis in webhook endpoint — simpler than lifespan state at this stage
- Celery sync tasks use `asyncio.run()` with fresh `aioredis.from_url()` — reuses async buffer service without duplicating Redis logic
- `HSETNX` for contact metadata — first message sets it, subsequent calls are no-ops, no conditional branching needed

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Self-Check: PASSED

All files present, both commits verified (879401e, 7e32a85).

## Next Phase Readiness
- Inbound data path complete: Chatwoot events enter the system reliably with at-most-once processing
- Phase 3 (Langflow extraction) can now consume drained conversation buffers via `tasks.extraction.extract_conversation` Celery task
- `drain_buffer` returns `(list[dict], dict | None)` — messages and contact metadata — ready for LLM extraction prompting

---
*Phase: 02-ingestion-pipeline*
*Completed: 2026-03-12*
