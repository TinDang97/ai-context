---
phase: 07-integration-bug-fixes
plan: 01
subsystem: api
tags: [nginx, fastapi, redis, routing, context-card]

# Dependency graph
requires:
  - phase: 03-agent-assist-pipeline
    provides: assist.py get_context_card endpoint with Redis cache
  - phase: 02-ingestion-pipeline
    provides: conv:meta:{conversation_id} Redis hash written by conversation_buffer
provides:
  - Nginx webhook location block routing /api/v1/webhooks/ to fastapi_app
  - assist.py contact_id resolved via Redis HGET from conv:meta hash
  - Fallback to conversation_id when conv:meta key absent (cold-start)
affects: [03-agent-assist-pipeline, 02-ingestion-pipeline]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - Redis HGET conv:meta:{conversation_id} for contact_id resolution before DB query
    - Infrastructure-as-code config parse test pattern for nginx.conf webhook routing
    - TDD RED/GREEN for integration bug fixes — write failing test first, then fix

key-files:
  created:
    - fastapi/tests/test_infrastructure.py
  modified:
    - fastapi/routers/assist.py
    - fastapi/tests/test_assist_router.py
    - nginx/nginx.conf

key-decisions:
  - "Redis HGET conv:meta:{conversation_id} contact_id field resolves correct customer before DB query — eliminates always-Unknown context card"
  - "Fallback: when conv:meta absent, pass conversation_id as contact_id — preserves cold-start behavior without crashing"
  - "Nginx /api/v1/webhooks/ uses plain proxy_pass only — no WebSocket headers (those belong to Chatwoot catch-all only)"
  - "test_nginx_webhook_location follows infrastructure-as-code config-parse pattern from Phase 1 — catches nginx routing drift in CI without running stack"

patterns-established:
  - "Config-parse test pattern: read nginx.conf as text, assert routing directives present (no running stack needed)"
  - "HGET before DB: resolve foreign key from Redis hash before querying DB — avoids wrong-ID lookups"

requirements-completed: [ASSIST-01]

# Metrics
duration: 8min
completed: 2026-03-13
---

# Phase 7 Plan 01: Integration Bug Fixes Summary

**Nginx webhook route restored to FastAPI via new location block; assist.py now resolves real contact_id from Redis conv:meta hash instead of always passing conversation_id**

## Performance

- **Duration:** 8 min
- **Started:** 2026-03-13T07:43:27Z
- **Completed:** 2026-03-13T07:51:00Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- Fixed webhook POST routing: added `location /api/v1/webhooks/` block in nginx.conf that proxy_passes to fastapi_app — webhooks no longer fall through to Chatwoot Rails
- Fixed context card contact_id bug: assist.py now does `HGET conv:meta:{conversation_id} contact_id` before DB query — customers show real name, not "Unknown"
- Added cold-start fallback: when conv:meta key absent, conversation_id used as fallback — no crash on first-ever message
- Created test_infrastructure.py with config-parse test for nginx webhook routing — catches routing regressions in CI without running stack

## Task Commits

Each task was committed atomically:

1. **Task 1: Fix assist.py contact_id lookup via Redis HGET (TDD)** - `e0f780b` (feat)
2. **Task 2: Add Nginx webhook location block** - `2b8d84a` (feat)

**Plan metadata:** (docs commit — see final commit)

_Note: Task 1 used TDD (RED then GREEN). Task 2 satisfied the already-written infrastructure test._

## Files Created/Modified
- `fastapi/routers/assist.py` - Added HGET conv:meta lookup before build_context_card call; removed stale Plan 02 comment
- `fastapi/tests/test_assist_router.py` - Added test_context_card_resolves_contact_id, test_context_card_fallback_no_meta; updated 3 existing tests with hget=AsyncMock(None)
- `fastapi/tests/test_infrastructure.py` - New infrastructure config-parse tests; test_nginx_webhook_location
- `nginx/nginx.conf` - Added location /api/v1/webhooks/ block with proxy_pass http://fastapi_app

## Decisions Made
- Redis HGET conv:meta:{conversation_id} contact_id used for customer resolution — the hash is written by conversation_buffer (Phase 2) on first message, so it's available before assist endpoint is called
- Plain proxy_pass only for webhook location — no WebSocket headers (those are only needed for the Chatwoot catch-all); server-level proxy_set_header directives inherited automatically
- Infrastructure-as-code config-parse test pattern: read nginx.conf as text file, assert string presence — catches drift without running nginx binary

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Both integration defects resolved — E2E pipeline is now reachable via port 80 and context cards return real customer data
- Phase 7 Plan 02 can proceed (further integration fixes or smoke testing)

---
*Phase: 07-integration-bug-fixes*
*Completed: 2026-03-13*
