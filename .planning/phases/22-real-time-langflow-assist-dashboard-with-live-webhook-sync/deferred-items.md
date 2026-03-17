# Deferred Items — Phase 22

## Pre-existing Test Failures (out of scope for 22-02)

Found during 22-02 execution. These failures pre-date this plan.

### 1. DegradedBanner text mismatch (2 failures)

- **File:** `widget/__tests__/DegradedBanner.test.tsx`
- **Tests:** "shows 'AI assist temporarily unavailable' when status is 'stale'" and "shows 'AI assist temporarily unavailable' when status is 'degraded'"
- **Issue:** DegradedBanner renders "Generating AI assist analysis..." not "AI assist temporarily unavailable"
- **Root cause:** DegradedBanner component text has changed but tests were not updated

### 2. AssistPanel degraded text (1 failure)

- **File:** `widget/__tests__/AssistPanel.test.tsx`
- **Test:** "renders DegradedBanner AND ConnectionStatus 'Degraded' chip when status is 'degraded'"
- **Issue:** Same as above — "AI assist temporarily unavailable" text no longer rendered by DegradedBanner
- **Root cause:** Same as #1

## Pre-existing Test Failures (out of scope for 22-01)

Found during 22-01 full suite run. These failures pre-date this plan and are caused by pre-existing uncommitted modifications to `fastapi/tasks/ingest.py` and `fastapi/tasks/langflow.py`.

### 3. test_trigger_retries_on_httpx_error (1 failure)

- **File:** `fastapi/tests/test_langflow_trigger.py`
- **Test:** `test_trigger_retries_on_httpx_error`
- **Issue:** `TypeError: 'MagicMock' object can't be awaited` — mock needs `AsyncMock` for `trigger_langflow_flow.configure()` chained await
- **Root cause:** `fastapi/tasks/langflow.py` was modified (pre-existing unstaged change) to use `.configure().defer_async()` chained call instead of `defer_async(..., schedule_in=...)` but tests still mock the old API

### 4. test_buffer_message_task_stores_timer_in_kv_cache and test_buffer_message_task_cancels_previous_timer (2 failures)

- **File:** `fastapi/tests/test_webhook_ingest.py`
- **Tests:** Two timer-related buffer tests
- **Issue:** Same `TypeError: 'MagicMock' object can't be awaited` pattern
- **Root cause:** `fastapi/tasks/ingest.py` pre-existing unstaged change to chained `.configure().defer_async()` call breaks test mocks that used the old direct `defer_async(schedule_in=...)` API
