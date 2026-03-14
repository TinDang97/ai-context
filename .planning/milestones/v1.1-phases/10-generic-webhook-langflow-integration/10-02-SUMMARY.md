---
phase: 10-generic-webhook-langflow-integration
plan: "02"
subsystem: api
tags: [pydantic, webhook, fastapi, celery, redis, deduplication, chatwoot]

requires:
  - phase: 10-01
    provides: Alembic migration converting conversation_id/contact_id from INTEGER to TEXT

provides:
  - GenericWebhookEvent and ContactInfo Pydantic v2 models in fastapi/schemas/webhook.py
  - chatwoot_to_generic() adapter translating Chatwoot payloads to normalized envelope
  - POST /api/v1/webhooks/ingest — platform-agnostic ingest endpoint
  - Refactored /api/v1/webhooks/chatwoot endpoint using shared dispatch logic

affects:
  - 10-03-langflow-callback
  - Any future platform integration wanting to POST normalized events

tech-stack:
  added: []
  patterns:
    - Normalized event envelope pattern — all webhook sources translate to GenericWebhookEvent before dispatch
    - Shared dispatch function eliminates duplicated routing logic across endpoints
    - Adapter pattern (chatwoot_to_generic) for per-platform payload translation

key-files:
  created:
    - fastapi/schemas/__init__.py
    - fastapi/schemas/webhook.py
    - fastapi/services/webhook_adapter.py
    - fastapi/tests/test_webhook_schema.py
    - fastapi/tests/test_webhook_adapter.py
    - fastapi/tests/test_webhook_ingest.py
  modified:
    - fastapi/routers/webhooks.py

key-decisions:
  - "GenericWebhookEvent is the canonical event envelope — all adapters produce this model, all dispatch logic consumes it"
  - "chatwoot_to_generic returns None for ignored events (outgoing messages, unknown types) — caller returns 200 ignored"
  - "No HMAC on /ingest endpoint — platform-agnostic, callers handle their own auth before posting"
  - "_dispatch_event shared function handles dedup + routing for both ingest and Chatwoot endpoints"

patterns-established:
  - "Adapter pattern: per-platform chatwoot_to_generic() produces GenericWebhookEvent; future adapters follow same signature"
  - "Shared dispatch: _dispatch_event() owns dedup + celery routing; endpoint handlers only handle protocol concerns (HMAC, parsing)"

requirements-completed:
  - HOOK-01
  - HOOK-02
  - HOOK-03

duration: 22min
completed: 2026-03-13
---

# Phase 10 Plan 02: Generic Webhook Schema and Ingest Endpoint Summary

**Platform-agnostic GenericWebhookEvent envelope with Pydantic v2, Chatwoot adapter, and shared dispatch refactor eliminating duplicated routing logic**

## Performance

- **Duration:** 22 min
- **Started:** 2026-03-13T14:15:00Z
- **Completed:** 2026-03-13T14:37:00Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Created `GenericWebhookEvent` and `ContactInfo` Pydantic v2 models as the normalized event envelope
- Built `chatwoot_to_generic()` adapter translating message_created and conversation_resolved Chatwoot events
- Added `POST /api/v1/webhooks/ingest` endpoint accepting normalized events from any platform
- Refactored Chatwoot endpoint to use adapter + shared `_dispatch_event()`, eliminating 80+ lines of duplicated routing logic
- 43 new tests across schema validation, adapter mapping, and endpoint integration; 203 total tests passing

## Task Commits

1. **Task 1: GenericWebhookEvent schema and Chatwoot adapter** - `a23a342` (feat)
2. **Task 2: Generic ingest endpoint and refactored Chatwoot handler** - `6af279f` (feat)

## Files Created/Modified

- `fastapi/schemas/__init__.py` - Makes schemas a Python package
- `fastapi/schemas/webhook.py` - GenericWebhookEvent and ContactInfo Pydantic v2 models
- `fastapi/services/webhook_adapter.py` - chatwoot_to_generic() adapter function
- `fastapi/routers/webhooks.py` - Added /ingest endpoint + refactored Chatwoot handler via shared _dispatch_event()
- `fastapi/tests/test_webhook_schema.py` - 12 schema validation tests (required fields, defaults, rejection)
- `fastapi/tests/test_webhook_adapter.py` - 21 adapter mapping tests with realistic Chatwoot payload fixtures
- `fastapi/tests/test_webhook_ingest.py` - 10 integration tests for ingest endpoint and refactored Chatwoot endpoint

## Decisions Made

- GenericWebhookEvent is the single canonical event envelope — all adapters produce it, all dispatch logic consumes it, eliminating scattered event-type handling across the codebase
- No HMAC verification on `/ingest` — the endpoint is intentionally platform-agnostic; callers handle their own authentication before posting the normalized payload
- `chatwoot_to_generic` returns `None` for ignored events (outgoing messages, non-resolved status changes, unknown event types) — clean null-object pattern for the caller
- `_dispatch_event()` owns all dispatch concerns (dedup, routing, voice detection); endpoint handlers own protocol concerns only (HMAC, JSON parse)

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

- Pre-existing test failure in `tests/test_langflow_callback.py::test_callback_missing_auth_header_returns_403` (expected 403, gets 401 from HTTPBearer). Confirmed pre-existing before this plan's changes. Logged to deferred-items.

## Next Phase Readiness

- Generic ingest endpoint is live and ready for Langflow callback to use
- Chatwoot endpoint fully backward-compatible, verified by existing test suite passing
- `GenericWebhookEvent` model exported from `fastapi/schemas/webhook.py` for use in Plan 03 Langflow callback

---
*Phase: 10-generic-webhook-langflow-integration*
*Completed: 2026-03-13*

## Self-Check: PASSED

- fastapi/schemas/webhook.py: FOUND
- fastapi/services/webhook_adapter.py: FOUND
- fastapi/tests/test_webhook_schema.py: FOUND
- fastapi/tests/test_webhook_adapter.py: FOUND
- fastapi/tests/test_webhook_ingest.py: FOUND
- Commit a23a342: FOUND
- Commit 6af279f: FOUND
