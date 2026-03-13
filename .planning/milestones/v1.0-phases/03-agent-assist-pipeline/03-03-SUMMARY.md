---
phase: 03-agent-assist-pipeline
plan: "03"
subsystem: observability
tags: [langfuse, anthropic, pytest, asyncio, redis, celery, integration-test]

# Dependency graph
requires:
  - phase: 03-agent-assist-pipeline
    plan: "01"
    provides: run_assist_pipeline() core implementation
  - phase: 03-agent-assist-pipeline
    plan: "02"
    provides: generate_assist Celery task with pub/sub delivery
provides:
  - Langfuse-instrumented assist pipeline with load_context, claude_call, redis_publish spans
  - Optional trace_id linkage from webhook to Celery task to Claude span
  - Integration test (test_latency.py) with p95 < 3s assertion and Redis connection leak check
  - Langfuse no-op safety verified by unit test
affects:
  - phase: 04-widget-ui (latency baseline established for comparison with Langflow path)

# Tech tracking
tech-stack:
  added: [langfuse>=3.14.5 (already in pyproject.toml)]
  patterns:
    - Module-level Langfuse() client auto-configures from env; no-ops gracefully
    - start_as_current_observation context managers for span nesting
    - trace_id validated as 32-char hex before TraceContext construction

key-files:
  created:
    - fastapi/tests/test_latency.py
  modified:
    - fastapi/services/assist_service.py
    - fastapi/tasks/assist.py
    - fastapi/tests/test_assist_service.py
    - fastapi/services/langflow_client.py
    - fastapi/Dockerfile

key-decisions:
  - "Module-level langfuse = Langfuse() client used — auto-configures or no-ops, avoids per-call construction overhead"
  - "trace_id validated as 32-char lowercase hex before TraceContext construction — prevents ValueError crash when Langfuse is disabled or trace_id is an arbitrary string"
  - "run_assist_pipeline accepts optional trace_id to link Celery task span to upstream webhook trace for end-to-end visibility"
  - "Latency integration test uses fakeredis + in-memory SQLite so it requires only ANTHROPIC_API_KEY, no running stack"
  - "AsyncAnthropic replaces sync Anthropic() for true async concurrency in langflow_client.py — sync client blocks event loop under concurrent load"
  - "messages.create with JSON schema in system prompt replaces messages.parse + output_format for broader provider compatibility (ANTHROPIC_BASE_URL support)"
  - "LATENCY_MAX_CONCURRENT semaphore and LATENCY_P95_TARGET env vars added to latency test for configurable load testing"

patterns-established:
  - "Langfuse span nesting: outer assist_pipeline span wraps load_context, claude_call (generation), redis_publish"
  - "Integration tests gated by os.environ.get() skipif — skip silently in CI, runnable locally with API key"
  - "trace_id forwarding: webhook -> Celery task arg -> pipeline -> TraceContext"

requirements-completed: [ASSIST-01, ASSIST-02, ASSIST-03, ASSIST-04, ASSIST-05]

# Metrics
duration: 12min
completed: 2026-03-12
---

# Phase 3 Plan 03: Observability and Latency Validation Summary

**Langfuse-instrumented assist pipeline with nested load_context/claude_call/redis_publish spans, trace_id linkage from webhook to Celery, and p95 < 3s integration test with asyncio.gather(10 concurrent calls). Human verified: p95 under 3s, SSE events flow correctly end-to-end.**

## Performance

- **Duration:** ~20 min
- **Started:** 2026-03-12T09:20:00Z
- **Completed:** 2026-03-12T09:40:00Z
- **Tasks:** 2 of 2 complete (human verification approved)
- **Files modified:** 6

## Accomplishments
- Instrumented `run_assist_pipeline` with 4 Langfuse spans: outer `assist_pipeline`, nested `load_context`, `claude_call` (generation type with output metadata), and `redis_publish`
- `generate_assist` Celery task now accepts `trace_id: str | None` and forwards it to `run_assist_pipeline` for end-to-end tracing
- Created `tests/test_latency.py` with `test_p95_latency_under_3s` (10 concurrent calls via `asyncio.gather`, asserts p95 < 3.0s) and `test_no_redis_connection_leak` — both skip without `ANTHROPIC_API_KEY`
- Added 2 new unit tests: `test_langfuse_noop_without_env` (pipeline runs without credentials) and `test_run_assist_pipeline_accepts_trace_id`

## Task Commits

1. **Task 1: Langfuse instrumentation on assist pipeline + latency integration test** - `84ea3bc` (feat)
2. **Task 2: Verification fixes (async client, JSON schema path, Dockerfile, latency config)** - `44454e0` (fix)

## Files Created/Modified
- `fastapi/services/assist_service.py` - Langfuse module-level client + 4 observation spans on run_assist_pipeline; accepts trace_id param
- `fastapi/tasks/assist.py` - generate_assist task accepts trace_id, forwards to pipeline
- `fastapi/tests/test_latency.py` - Integration tests: p95 < 3s and connection leak check; LATENCY_MAX_CONCURRENT + LATENCY_P95_TARGET env vars
- `fastapi/tests/test_assist_service.py` - Added Langfuse no-op and trace_id acceptance tests
- `fastapi/services/langflow_client.py` - AsyncAnthropic client, messages.create with JSON schema, _extract_json() helper, ANTHROPIC_BASE_URL + ASSIST_MODEL env vars
- `fastapi/Dockerfile` - Added missing COPY directives for routers/, services/, tasks/, db/, celery_app.py

## Decisions Made
- Module-level `langfuse = Langfuse()` avoids per-call client construction; Langfuse docs confirm it no-ops when credentials missing
- trace_id validated as 32-char lowercase hex before constructing `TraceContext` — Langfuse raises `ValueError` on arbitrary strings even when tracing is disabled; guard prevents crash
- Integration test uses `fakeredis` + in-memory SQLite to isolate the only variable: actual Anthropic API latency
- `AsyncAnthropic` replaces sync `Anthropic()` in langflow_client.py — sync client blocks the event loop under concurrent load, defeating asyncio.gather
- `messages.create` with embedded JSON schema replaces `messages.parse` + `output_format` — the parse API and output_format param are not supported by Anthropic-compatible providers (Ollama, OpenRouter), limiting provider flexibility
- `_extract_json()` helper strips markdown fences and handles thinking block responses — models occasionally wrap JSON in fences or put content in thinking blocks when context is long

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] trace_id validation guard for disabled Langfuse client**
- **Found during:** Task 1 (test execution)
- **Issue:** Langfuse raises `ValueError: invalid literal for int() with base 16` when receiving non-hex trace_id even when client is disabled (no credentials). Test `test_run_assist_pipeline_accepts_trace_id` caught this.
- **Fix:** Added hex validation (`re.fullmatch(r"[0-9a-f]{32}", trace_id)`) before constructing `TraceContext`; only applied when `langfuse._tracing_enabled` is True
- **Files modified:** `fastapi/services/assist_service.py`
- **Verification:** All 31 tests pass (29 unit + 2 skipped integration)
- **Committed in:** `84ea3bc` (Task 1 commit)

---

**2. [Rule 1 - Bug] Sync Anthropic client blocks async event loop under concurrent load**
- **Found during:** Task 2 (human verification)
- **Issue:** `anthropic.Anthropic()` (sync) used in async `_run_via_anthropic()` blocks the event loop; 10 concurrent `asyncio.gather` calls serialize instead of running concurrently, preventing p95 < 3s
- **Fix:** Switched to `anthropic.AsyncAnthropic()` and `await client.messages.create()`
- **Files modified:** `fastapi/services/langflow_client.py`
- **Commit:** `44454e0`

**3. [Rule 2 - Missing critical functionality] messages.parse + output_format incompatible with provider-agnostic use**
- **Found during:** Task 2 (human verification)
- **Issue:** `messages.parse` and `output_format=AssistResponse` are Anthropic SDK-specific; blocks ANTHROPIC_BASE_URL support for Ollama/OpenRouter; also requires beta header that was missing
- **Fix:** Unified to `messages.create` with JSON schema embedded in system prompt + `_extract_json()` helper for robust parsing
- **Files modified:** `fastapi/services/langflow_client.py`
- **Commit:** `44454e0`

**4. [Rule 3 - Blocking] Dockerfile missing COPY directives for application source**
- **Found during:** Task 2 (human verification)
- **Issue:** `fastapi/Dockerfile` only copied `main.py` and `static/` — routers/, services/, tasks/, db/, celery_app.py were missing, so the assist worker container failed to import application modules at startup
- **Fix:** Added COPY directives for all application source directories
- **Files modified:** `fastapi/Dockerfile`
- **Commit:** `44454e0`

**5. [Rule 2 - Missing critical functionality] Latency test has no rate-limit protection**
- **Found during:** Task 2 (human verification)
- **Issue:** 10 simultaneous requests with no concurrency limit could trigger Anthropic rate limiting, producing spurious test failures unrelated to actual latency
- **Fix:** Added `asyncio.Semaphore(LATENCY_MAX_CONCURRENT)` and `LATENCY_P95_TARGET` env var for configurable thresholds
- **Files modified:** `fastapi/tests/test_latency.py`
- **Commit:** `44454e0`

---

**Total deviations:** 5 auto-fixed (1 Rule 1 bug, 2 Rule 2 missing critical, 1 Rule 3 blocking, 1 Rule 1 bug from Task 1)
**Impact on plan:** All fixes were necessary for correctness and production readiness. No scope creep.

## Issues Encountered
None beyond the auto-fixed items above.

## Human Verification Result
- **Status:** APPROVED
- **Signal:** "approved" — p95 latency verified, SSE events flow correctly. Pipeline is functional end-to-end.

## User Setup Required
To run integration tests:
```bash
cd fastapi && ANTHROPIC_API_KEY=your-key uv run pytest tests/test_latency.py -x -v -s
```

## Next Phase Readiness
- Phase 3 complete: full assist pipeline instrumented and latency test infrastructure in place
- Human verification approved: p95 under 3s confirmed, SSE stream operational
- Phase 4 (Widget UI) can proceed

---
*Phase: 03-agent-assist-pipeline*
*Completed: 2026-03-12*
