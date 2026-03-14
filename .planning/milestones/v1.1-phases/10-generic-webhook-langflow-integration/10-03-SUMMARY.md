---
phase: 10-generic-webhook-langflow-integration
plan: "03"
subsystem: api
tags: [langflow, celery, redis, fastapi, webhook, bearer-auth, hmac]

# Dependency graph
requires:
  - phase: 10-01
    provides: Alembic migration + str ID types that make conversation_id/contact_id safe to pass in webhook payloads

provides:
  - Langflow webhook trigger service (post_to_langflow) — async fire-and-forget POST to /api/v1/webhook/{flow_id}
  - trigger_langflow_flow Celery task on extraction queue — stores correlation_id in Redis before POST
  - Callback Bearer token auth dependency (verify_callback_token) using hmac.compare_digest
  - POST /api/v1/langflow/callback endpoint — validates token, looks up correlation_id, stores result, returns 200
  - Celery app updated with tasks.langflow module and extraction queue routing

affects:
  - Future phases that dispatch Langflow flows and need to process callback results
  - Any plan adding downstream dispatch logic once Langflow response format is confirmed

# Tech tracking
tech-stack:
  added: []
  patterns:
    - Correlation ID stored in Redis BEFORE HTTP POST fires (race condition prevention)
    - asyncio.run() bridge for async logic inside synchronous Celery tasks (existing pattern maintained)
    - FastAPI dependency override via app.dependency_overrides[get_redis] for Redis injection in tests
    - hmac.compare_digest for constant-time Bearer token comparison
    - ConfigDict(extra="allow") on Pydantic model for tolerating unknown Langflow response fields

key-files:
  created:
    - fastapi/services/langflow_trigger.py
    - fastapi/tasks/langflow.py
    - fastapi/services/callback_auth.py
    - fastapi/routers/langflow_callback.py
    - fastapi/tests/test_langflow_trigger.py
    - fastapi/tests/test_langflow_callback.py
  modified:
    - fastapi/celery_app.py
    - fastapi/main.py

key-decisions:
  - "tasks.langflow uses extraction queue — no new queue created per Phase 10 research recommendation"
  - "Correlation ID stored before HTTP POST fires — prevents race condition where Langflow responds faster than Redis write"
  - "Downstream profile upsert / dispatch deferred — Langflow response format is a known gap; raw result stored at langflow:result:{correlation_id} for future consumers"
  - "HTTPBearer in FastAPI 0.135.1 returns 401 (not 403) for missing Authorization header — test updated to match real framework behavior"

patterns-established:
  - "langflow:cb:{correlation_id} — Redis key for in-flight Langflow correlations (3600s TTL)"
  - "langflow:result:{correlation_id} — Redis key for received Langflow results (3600s TTL)"
  - "get_redis() FastAPI dependency yields a fresh redis.asyncio client and closes it on teardown"

requirements-completed: [HOOK-04, HOOK-05, HOOK-06]

# Metrics
duration: 25min
completed: 2026-03-13
---

# Phase 10 Plan 03: Langflow Webhook Trigger and Callback Summary

**Langflow round-trip implemented: trigger_langflow_flow Celery task fires webhook with correlation_id stored in Redis, callback endpoint validates Bearer token via hmac.compare_digest and matches by correlation_id**

## Performance

- **Duration:** ~25 min
- **Started:** 2026-03-13T14:15:00Z
- **Completed:** 2026-03-13T14:40:00Z
- **Tasks:** 2
- **Files modified:** 8 (6 created, 2 modified)

## Accomplishments

- Langflow trigger service and Celery task shipping correlation_id in payload with Redis pre-store before POST
- Secured callback endpoint with constant-time HMAC token verification, one-time correlation key deletion, and raw result storage
- Full test suite green: 211 passed, 2 skipped (16 new tests across trigger and callback suites)

## Task Commits

1. **Task 1: Langflow trigger service and Celery task** - `0885fd6` (feat)
2. **Task 2: Callback auth and callback endpoint** - `4e3e9e3` (feat)

## Files Created/Modified

- `fastapi/services/langflow_trigger.py` — async post_to_langflow() fires fire-and-forget POST to Langflow webhook endpoint
- `fastapi/tasks/langflow.py` — trigger_langflow_flow Celery task; _run_trigger inner async function with Redis pre-store
- `fastapi/services/callback_auth.py` — verify_callback_token FastAPI dependency using HTTPBearer + hmac.compare_digest
- `fastapi/routers/langflow_callback.py` — POST /api/v1/langflow/callback; LangflowCallbackPayload with extra=allow; get_redis dependency
- `fastapi/tests/test_langflow_trigger.py` — 8 tests: URL construction, header handling, Redis ordering, payload fields, graceful skip, retry
- `fastapi/tests/test_langflow_callback.py` — 8 tests: valid flow, wrong token, missing auth, unconfigured secret, unknown correlation, key deletion, result storage, extra fields
- `fastapi/celery_app.py` — tasks.langflow added to include list; tasks.langflow.* routed to extraction queue
- `fastapi/main.py` — langflow_callback router included

## Decisions Made

- tasks.langflow uses the existing extraction queue (per Phase 10 research) — no new worker queue needed
- Correlation ID written to Redis before POSTing to Langflow to prevent race condition
- Downstream profile upsert deferred until Langflow response format is confirmed in production
- get_redis yields a per-request async Redis client — overrideable via dependency_overrides in tests

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Test expectation for missing auth header corrected from 403 to 401**
- **Found during:** Task 2 (callback tests RED phase)
- **Issue:** Plan spec said missing Authorization header returns 403, but FastAPI 0.135.1 HTTPBearer returns 401 for absent header
- **Fix:** Updated test name and assertion from 403 to 401 to match actual framework behavior; added clarifying docstring
- **Files modified:** fastapi/tests/test_langflow_callback.py
- **Verification:** Test passes; verified manually that FastAPI HTTPBearer returns 401 in this version
- **Committed in:** 4e3e9e3 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - test corrected to match actual framework behavior)
**Impact on plan:** No behavior change — security posture identical; only the documented expected status code was wrong.

## Issues Encountered

- Python 3.14 removed `asyncio.get_event_loop()` auto-creation — tests using `asyncio.get_event_loop().run_until_complete()` for Redis setup raised RuntimeError. Fixed by using `asyncio.run()` helper functions instead.

## User Setup Required

The following environment variables must be configured before the Langflow trigger round-trip works:

| Variable | Description |
|----------|-------------|
| `LANGFLOW_WEBHOOK_FLOW_ID` | Langflow UI -> Flow settings -> flow UUID |
| `LANGFLOW_CALLBACK_SECRET` | Random secret (openssl rand -hex 32) — same value in aictx and Langflow flow |
| `AICTX_CALLBACK_URL` | URL where aictx callback is reachable from Langflow (default: http://aictx:8000/api/v1/langflow/callback) |

Without these env vars the trigger task skips gracefully and the callback endpoint returns 500.

## Next Phase Readiness

- Langflow webhook trigger + callback round-trip is complete and tested
- Downstream dispatch (profile upsert based on Langflow result) remains deferred — blocked on Langflow response format being confirmed in production
- Phase 11 (agent workspace) can proceed independently — no dependency on Langflow result dispatch

---
*Phase: 10-generic-webhook-langflow-integration*
*Completed: 2026-03-13*
