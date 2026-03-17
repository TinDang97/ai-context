---
phase: quick-5
plan: 1
subsystem: assist-pipeline
tags: [bug-fix, async, sse, gemini, frontend]
dependency_graph:
  requires: []
  provides: [non-blocking-gemini-calls, sse-error-routing, frontend-error-state]
  affects: [fastapi/services/langflow_client.py, fastapi/services/gemini_extractor.py, fastapi/services/sse_hub.py, widget/hooks/useAssistStream.ts, widget/lib/types.ts]
tech_stack:
  added: []
  patterns: [async-genai-aio, sse-error-event-routing, reducer-error-action]
key_files:
  created:
    - fastapi/tests/test_langflow_gemini_async.py
  modified:
    - fastapi/services/langflow_client.py
    - fastapi/services/gemini_extractor.py
    - fastapi/services/sse_hub.py
    - fastapi/tests/test_extraction.py
    - fastapi/tests/test_sse_hub.py
    - widget/hooks/useAssistStream.ts
    - widget/lib/types.ts
decisions:
  - "google-genai async API: client.aio.models.generate_content (not client.models.generate_content) is the correct non-blocking pattern for async contexts"
  - "SSE error events are terminal — generator returns after yielding assist_error, same as close behavior"
  - "Frontend assist_error listener closes EventSource to prevent reconnect loop after server error"
metrics:
  duration: ~20 minutes
  completed: 2026-03-17
  tasks_completed: 2
  files_changed: 7
---

# Quick Task 5: Fix AI Assist Temporarily Unavailable — Summary

**One-liner:** Fixed three cascading failures — sync Gemini blocking event loop, error events misrouted as assist_update, frontend blind-casting all SSE data as AssistResponse.

## Tasks Completed

| Task | Description | Commit |
|------|-------------|--------|
| 1 (RED) | Failing tests for async Gemini API verification | a4f65d5 |
| 1 (GREEN) | Fix sync-blocking Gemini calls to use client.aio.models.generate_content | abfbb3a |
| 2 (RED) | Failing test for SSE error event routing | 8013f16 |
| 2 (GREEN) | SSE error routing + frontend ASSIST_ERROR handling | c1b1642 |

## Root Cause Analysis

Three cascading issues caused "Assist temporarily unavailable":

1. **Sync Gemini call blocking event loop** — `client.models.generate_content()` is synchronous. Called inside `async def _run_via_gemini()` and `async def extract_customer_profile()`, it blocks the entire asyncio event loop. This causes timeouts that exhaust retries.

2. **Error events misrouted as assist_update** — When the backend catches the error and sends `{"type": "error", ...}` via `AssistNotification`, `sse_hub.py` emits all non-close payloads as `event="assist_update"`. The error is indistinguishable from normal data at the frontend.

3. **Blind cast to AssistResponse** — `useAssistStream.ts` did `JSON.parse(msgEvent.data) as AssistResponse` on every `assist_update` event. An error payload `{"type": "error", "message": "..."}` causes a silent validation failure — no user-visible state transition.

## Changes Made

### fastapi/services/langflow_client.py
- Line 189: `client.models.generate_content(...)` → `await client.aio.models.generate_content(...)`
- `client.aio` is the async sub-client provided by google-genai v1.66.0+

### fastapi/services/gemini_extractor.py
- Line 52: Same fix — `client.models.generate_content(...)` → `await client.aio.models.generate_content(...)`

### fastapi/services/sse_hub.py
- Added error branch between close check and assist_update fallback
- `type="error"` payloads yield `event="assist_error"` with `return` (terminal, same as close)
- Updated module docstring and function Yields docstring

### fastapi/tests/test_extraction.py
- Updated 4 existing tests: replaced `mock_client.models.generate_content.return_value` (MagicMock) with `mock_client.aio.models.generate_content = AsyncMock(return_value=...)` to match new async API pattern

### fastapi/tests/test_langflow_gemini_async.py (new)
- `test_run_via_gemini_uses_async_api`: mocks at genai.Client level, asserts `.aio.models.generate_content` was awaited, sync `.models.generate_content` was NOT called
- `test_run_via_gemini_returns_valid_assist_response`: verifies correct AssistResponse returned
- `test_extract_customer_profile_uses_async_api`: same async-path verification for gemini_extractor
- `test_extract_customer_profile_async_returns_correct_fields`: verifies correct ExtractionResult returned

### fastapi/tests/test_sse_hub.py
- Added `test_sse_yields_error_event`: inserts error AssistNotification, asserts `event="assist_error"`, generator terminates cleanly

### widget/lib/types.ts
- Added `ASSIST_ERROR` to `AssistAction` union: `| { type: "ASSIST_ERROR"; payload: string }`

### widget/hooks/useAssistStream.ts
- Added `ASSIST_ERROR` reducer case → `status: "degraded"`, `lastUpdated: Date.now()`
- Added `assist_error` EventSource listener → dispatches ASSIST_ERROR + calls `es.close()`
- Updated `assist_update` listener: guards against error payloads before casting to AssistResponse

## Verification

- Backend tests: `pytest tests/test_langflow_gemini_async.py tests/test_extraction.py tests/test_sse_hub.py` — 24 passed
- TypeScript type check: `npx tsc --noEmit` — 5 pre-existing test-file errors unchanged, no new errors
- Full backend suite: 342 passed, 4 pre-existing failures unrelated to this fix (test_langflow_hardening, test_langflow_trigger, test_webhook_ingest mock setup issues)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Test fixture VALID_ASSIST_JSON had only 2 conversation_summary items**
- **Found during:** Task 1 GREEN
- **Issue:** AssistResponse schema requires min 3 conversation_summary items; test fixture had 2, causing ValidationError
- **Fix:** Added 3rd item "Issue was escalated." to VALID_ASSIST_JSON in test_langflow_gemini_async.py
- **Files modified:** fastapi/tests/test_langflow_gemini_async.py
- **Commit:** abfbb3a

**2. [Rule 2 - Missing functionality] Existing test_extraction.py mocks were incompatible with async API change**
- **Found during:** Task 1 GREEN
- **Issue:** 4 tests used `mock_client.models.generate_content.return_value = mock_response` (sync MagicMock pattern); after changing to async API, tests raised "MagicMock object can't be awaited"
- **Fix:** Updated all 4 tests to use `mock_client.aio.models.generate_content = AsyncMock(return_value=mock_response)`
- **Files modified:** fastapi/tests/test_extraction.py
- **Commit:** abfbb3a

## Self-Check: PASSED
