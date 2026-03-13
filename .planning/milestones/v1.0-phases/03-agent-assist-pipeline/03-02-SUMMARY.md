---
phase: 03-agent-assist-pipeline
plan: "02"
subsystem: api
tags: [redis, pub-sub, sse, sse-starlette, celery, fastapi, fakeredis, asyncio]

# Dependency graph
requires:
  - phase: 03-agent-assist-pipeline
    plan: "01"
    provides: run_assist_pipeline(), AssistResponse schema, GET /context endpoint

provides:
  - SSE hub (sse_hub.py): async generator subscribing to Redis pub/sub assist:{id}, yields ServerSentEvent
  - Celery assist task (tasks/assist.py): calls run_assist_pipeline, publishes result, caches for replay
  - GET /api/v1/assist/{conversation_id}/stream SSE endpoint with X-Accel-Buffering and ping=15s
  - Last-Event-ID reconnect replay from assist:last:{id} cache (300s TTL)
  - Webhook dispatch of generate_assist.delay() on every incoming message (text + voice)
  - Webhook pub/sub close event on conversation_status_changed resolved
  - Dedicated fastapi-assist-worker in docker-compose.yml consuming assist queue

affects: [04-widget]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - TDD with failing tests first, implementation second
    - _redis_override parameter for testable async generators without real Redis
    - fakeredis.FakeServer shared server pattern for pub/sub isolation in tests
    - Consume subscribe-confirm before task dispatch to avoid pub/sub timing issues

key-files:
  created:
    - fastapi/services/sse_hub.py
    - fastapi/tasks/assist.py
    - fastapi/tests/test_sse_hub.py
    - fastapi/tests/test_assist_task.py
    - fastapi/tests/test_assist_router_sse.py
  modified:
    - fastapi/celery_app.py
    - fastapi/routers/assist.py
    - fastapi/routers/webhooks.py
    - docker-compose.yml
    - fastapi/tests/test_webhook_receiver.py

key-decisions:
  - "_redis_override keyword parameter in assist_event_generator enables injection of fakeredis without real Redis URL"
  - "fakeredis.FakeServer shared between two FakeRedis instances allows pub/sub across client/task boundary in tests"
  - "Subscribe confirmation message must be consumed before task dispatch — ignore_subscribe_messages=True on get_message() misses the actual message if subscribe confirm is first in queue"
  - "generate_assist.delay() mocked in existing webhook tests — unpatched Celery calls attempt real Redis backend connection"
  - "conversation_status_changed resolved uses payload.conversation.id with fallback to payload.id for backward compatibility"

patterns-established:
  - "_redis_override=None keyword: inject pre-configured async Redis in tests, use redis_url in production"
  - "fakeredis.FakeServer() + FakeRedis(server=server) pattern for multi-client pub/sub tests"
  - "Consume subscribe-confirm msg before task dispatch to avoid race in pub/sub read tests"

requirements-completed: [ASSIST-01, ASSIST-02, ASSIST-03, ASSIST-04, ASSIST-05]

# Metrics
duration: 9min
completed: 2026-03-12
---

# Phase 3 Plan 02: Agent Assist Delivery Infrastructure Summary

**Redis pub/sub to SSE bridge, Celery assist task with replay cache, webhook assist dispatch, and dedicated assist worker — 14 new tests, 122 total passing**

## Performance

- **Duration:** ~9 min
- **Started:** 2026-03-12T09:02:06Z
- **Completed:** 2026-03-12T09:10:26Z
- **Tasks:** 2 (both TDD)
- **Files modified:** 10

## Accomplishments

- Built `sse_hub.py`: async generator subscribing to Redis pub/sub `assist:{conversation_id}`, yielding `ServerSentEvent` with `event="assist_update"` or `event="close"`, replaying last cached response on reconnect via `assist:last:{id}`, cleaning up pub/sub subscription on `CancelledError`
- Built `tasks/assist.py`: `generate_assist` Celery task on assist queue calling `run_assist_pipeline()`, publishing result JSON to Redis pub/sub, caching at `assist:last:{id}` with 300s TTL, publishing error event after max retries exhausted
- Extended `routers/assist.py` with `GET /{conversation_id}/stream` SSE endpoint returning `EventSourceResponse` with `X-Accel-Buffering: no` header and 15s ping to survive Nginx proxy timeouts
- Extended `routers/webhooks.py`: `generate_assist.delay()` dispatched on every incoming message (text and voice paths), plus pub/sub close event published to `assist:{conversation_id}` when `conversation_status_changed` with status `resolved` arrives
- Added `fastapi-assist-worker` service to `docker-compose.yml` consuming only the `assist` queue with 4 concurrency — prevents starvation by slow extraction workers
- Extended `celery_app.py` with `tasks.assist` in the include list and `tasks.assist.*` routed to `assist` queue

## Task Commits

1. **Task 1: SSE hub, Celery assist task, celery_app routing** - `d7d3170` (feat)
2. **Task 2: SSE stream endpoint, webhook dispatch, docker-compose worker** - `d4a3866` (feat)

## Files Created/Modified

- `fastapi/services/sse_hub.py` - Async generator: Redis pub/sub subscribe, yield SSE events, replay, cleanup
- `fastapi/tasks/assist.py` - generate_assist Celery task: pipeline call, publish, cache, error handling
- `fastapi/celery_app.py` - Added tasks.assist include and assist queue routing
- `fastapi/routers/assist.py` - Added GET /{conversation_id}/stream with EventSourceResponse
- `fastapi/routers/webhooks.py` - Added generate_assist dispatch + close event on resolved
- `docker-compose.yml` - Added fastapi-assist-worker service
- `fastapi/tests/test_sse_hub.py` - 5 tests: publish, cleanup, replay, no-cache-no-replay, close-exit
- `fastapi/tests/test_assist_task.py` - 4 tests: calls pipeline, publishes, caches, error event
- `fastapi/tests/test_assist_router_sse.py` - 5 tests: SSE 200, X-Accel-Buffering, dispatch, resolved close, non-resolved ignored
- `fastapi/tests/test_webhook_receiver.py` - Added generate_assist mock to 2 incoming message tests

## Decisions Made

- `_redis_override` keyword parameter in `assist_event_generator` — injects pre-configured `fakeredis` in tests, falls through to `aioredis.from_url(redis_url)` in production; avoids monkeypatching the entire `aioredis` module in SSE hub tests
- `fakeredis.FakeServer()` shared between publisher and subscriber clients — pub/sub events cross client boundaries in tests without needing separate mock infrastructure
- Subscribe confirmation message must be consumed before running the task — `get_message(ignore_subscribe_messages=True)` skips the subscribe confirm but returns `None` if the actual message was already queued; fixed by consuming the subscribe confirm with `get_message(timeout=0.2)` before dispatch
- `generate_assist` mocked in existing webhook tests — previously unmocked calls attempted real Redis backend connections on every `delay()` call, causing 20+ retry failures per test

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed existing webhook tests breaking after generate_assist dispatch added**
- **Found during:** Task 2 (full regression run)
- **Issue:** `test_valid_incoming_message_returns_200_and_enqueues_task` and `test_message_type_zero_treated_as_incoming` failed because newly added `generate_assist.delay()` call attempted real Redis connection (Celery backend) during test execution — not mocked
- **Fix:** Added `patch("routers.webhooks.generate_assist")` alongside existing `buffer_message_task` mock in both affected tests
- **Files modified:** `fastapi/tests/test_webhook_receiver.py`
- **Verification:** 122 tests pass with `uv run pytest tests/ -x`
- **Committed in:** `d4a3866` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 — bug in existing test after new dispatch added)
**Impact on plan:** Fix necessary to maintain full regression suite green. No scope creep.

## Issues Encountered

- fakeredis pub/sub timing: `get_message(ignore_subscribe_messages=True, timeout=1.0)` returned `None` when subscribe confirmation and actual message were both queued — `ignore_subscribe_messages=True` skips the first message and the timeout fires before the second poll. Fixed by consuming the subscribe confirmation explicitly before dispatching the task.

## User Setup Required

None — no external service configuration required. All Redis and DB calls are mocked in tests; production requires `REDIS_URL` in `fastapi.env` (existing concern, not new).

## Next Phase Readiness

- SSE endpoint is live at `GET /api/v1/assist/{conversation_id}/stream` — Phase 4 widget can connect immediately
- `assist:last:{id}` cache (300s TTL) supports reconnect replay without losing the last assist result
- Dedicated `fastapi-assist-worker` prevents queue starvation — deploy with `docker compose up fastapi-assist-worker`
- `ContextCardResponse` from Plan 01 and `AssistResponse` from this plan are both ready for widget consumption

---
*Phase: 03-agent-assist-pipeline*
*Completed: 2026-03-12*
