---
phase: 22-real-time-langflow-assist-dashboard-with-live-webhook-sync
plan: 01
subsystem: testing
tags: [pytest, unit-tests, langflow, sse, hmac, webhook, docker-compose]

# Dependency graph
requires:
  - phase: 22-real-time-langflow-assist-dashboard-with-live-webhook-sync
    provides: quick-task-5 bugfixes — Langflow x-api-key header, ISO timestamps, HMAC no-header, SSE kv_cache fallback, contact_id type, sidekiq version parity
provides:
  - 25 unit tests covering _coerce_enum and _normalize_keys in langflow_client
  - ISO 8601 timestamp parsing tests for Chatwoot v4.11+ Z-suffix and +00:00 offset
  - HMAC no-header backwards compatibility test
  - SSE kv_cache fallback tests: replay from AssistNotification when cache expired, skip error/close payloads
  - Refresh endpoint tests: 202 response with correct int contact_id
  - Docker Compose sidekiq version parity test
  - Production fix: contact_id type mismatch in refresh_assist (string "0" → int 0)
affects:
  - future fastapi test phases
  - any phase touching assist pipeline or SSE stream behavior

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "TDD test extension pattern: add class TestXxx below existing test classes in file"
    - "AsyncMock + patch('module.function') pattern for testing defer_async Procrastinate tasks"
    - "_make_mock_listener factory reused across SSE hub fallback tests"

key-files:
  created:
    - fastapi/tests/test_langflow_client.py
  modified:
    - fastapi/tests/test_webhook_adapter.py
    - fastapi/tests/test_hmac_verifier.py
    - fastapi/tests/test_langflow_hardening.py
    - fastapi/tests/test_sse_hub.py
    - fastapi/tests/test_assist_router.py
    - fastapi/routers/assist.py

key-decisions:
  - "contact_id in refresh_assist changed from string '0'/meta.contact_id to int 0/int(meta.contact_id) — matches generate_assist task signature (contact_id: int)"
  - "Pre-existing test failures in test_langflow_trigger.py and test_webhook_ingest.py deferred — caused by unstaged changes to tasks/langflow.py and tasks/ingest.py outside this plan's scope"
  - "test_langflow_has_no_exposed_ports pre-existing failure logged to deferred-items.md — docker-compose langflow service still has ports key"

patterns-established:
  - "SSE fallback test pattern: insert AssistNotification row, no KvCache row, drain with short 0.15s timeout to verify skip behavior"
  - "Refresh endpoint test pattern: patch generate_assist with MagicMock + defer_async=AsyncMock, assert kwargs contact_id type"

requirements-completed: [PIPE-01, PIPE-02, PIPE-03, PIPE-04, PIPE-05, PIPE-06, SSE-01, SSE-02, SSE-03, DASH-01, INFRA-01]

# Metrics
duration: 6min
completed: 2026-03-17
---

# Phase 22 Plan 01: Backend Unit Tests + contact_id Fix Summary

**25 new unit tests pinning all six quick-task-5 bugfixes, plus production fix for contact_id string-to-int type mismatch in refresh_assist endpoint**

## Performance

- **Duration:** 6 min
- **Started:** 2026-03-17T08:04:39Z
- **Completed:** 2026-03-17T08:11:00Z
- **Tasks:** 2
- **Files modified:** 7 (1 created, 6 modified)

## Accomplishments

- Created `test_langflow_client.py` with 25 tests: _coerce_enum (exact/compound/case-insensitive/partial/fallback/unknown), _normalize_keys (nested dicts, list recursion, non-dict passthrough), x-api-key header assertion, summary→conversation_summary alias
- Extended 5 existing test files with 8 additional tests covering ISO 8601 timestamps, HMAC no-header compat, SSE kv_cache fallback, refresh endpoint 202 response with correct int contact_id
- Fixed production bug: `contact_id = meta.contact_id if meta and meta.contact_id else "0"` → `int(meta.contact_id) if meta and meta.contact_id else 0` in `refresh_assist` — prevents Procrastinate type mismatch when dispatching generate_assist task

## Task Commits

Each task was committed atomically:

1. **Task 1: Create test_langflow_client.py + extend webhook/hmac/infra tests** - `7851fbe` (test)
2. **Task 2: Extend SSE hub tests + refresh endpoint tests + fix contact_id type** - `6cefb48` (fix)

## Files Created/Modified

- `fastapi/tests/test_langflow_client.py` - 25 new tests: TestCoerceEnum (13), TestNormalizeKeys (10), TestRunViaLangflow (2)
- `fastapi/tests/test_webhook_adapter.py` - Added TestISOTimestampParsing with Z suffix, +00:00 offset, and invalid timestamp tests
- `fastapi/tests/test_hmac_verifier.py` - Added TestNoSignatureHeaders.test_no_headers_accepted_without_verification
- `fastapi/tests/test_langflow_hardening.py` - Added test_chatwoot_sidekiq_image_version_parity
- `fastapi/tests/test_sse_hub.py` - Added 3 kv_cache fallback tests: replay from notification, skip error payload, skip close payload
- `fastapi/tests/test_assist_router.py` - Added test_refresh_returns_202_with_meta and test_refresh_returns_202_no_meta_fallback
- `fastapi/routers/assist.py` - Fixed contact_id type from string to int in refresh_assist (line 117)

## Decisions Made

- contact_id fix uses `int(meta.contact_id)` to match `generate_assist(contact_id: int)` task signature — Procrastinate serializes job args as JSON and type mismatch would silently pass strings to the task
- Pre-existing unstaged modifications to `fastapi/tasks/ingest.py` and `fastapi/tasks/langflow.py` cause 3 test failures outside this plan's scope — logged to deferred-items.md

## Deviations from Plan

None — plan executed exactly as written. The contact_id fix was part of Task 2 action items in the plan.

## Issues Encountered

- libpq not on default DYLD_LIBRARY_PATH on macOS dev environment — tests require `DYLD_LIBRARY_PATH=/opt/homebrew/opt/postgresql@16/lib` prefix to resolve libpq for psycopg2. Pre-existing environment configuration issue, not caused by this plan.
- Pre-existing failing tests (3): `test_trigger_retries_on_httpx_error`, `test_buffer_message_task_stores_timer_in_kv_cache`, `test_buffer_message_task_cancels_previous_timer` — caused by unstaged changes to `tasks/langflow.py` and `tasks/ingest.py` that broke existing mock setup. Logged to deferred-items.md as out of scope.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- All bugfix behaviors from quick-task-5 are now pinned with automated tests
- contact_id type mismatch fix prevents production type errors in assist task dispatch
- Pre-existing test failures in tasks/langflow.py and tasks/ingest.py need to be addressed before full suite passes cleanly

---
*Phase: 22-real-time-langflow-assist-dashboard-with-live-webhook-sync*
*Completed: 2026-03-17*
