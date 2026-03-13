---
phase: 03-agent-assist-pipeline
plan: "01"
subsystem: api
tags: [anthropic, claude, pydantic, redis, fastapi, sse-starlette, langfuse, structured-output, prompt-caching]

# Dependency graph
requires:
  - phase: 02-ingestion-pipeline
    provides: CustomerProfile ORM model, conversation_buffer Redis pattern, langflow_client HTTP pattern

provides:
  - AssistResponse Pydantic model for Claude structured output (sentiment, suggestions, actions, summary)
  - ContextCardResponse Pydantic model for context card REST endpoint
  - infer_tier() VIP/Returning/New heuristic based on conversation_count and sentiment history
  - build_context_card() assembles ContextCardResponse from CustomerProfile, no LLM call
  - format_sliding_window() caps at 20 messages with progressive summary prefix
  - run_assist_pipeline() loads profile + Redis buffer + summary, calls Claude, stores updated summary
  - GET /api/v1/assist/{conversation_id}/context REST endpoint with 60s Redis cache (assist:card:{id})
  - ASSIST_MODE constant in langflow_client.py ("langflow" or "anthropic") mirroring EXTRACTION_MODE
  - run_assist_flow() in langflow_client.py with Langflow and direct Anthropic SDK fallback paths

affects: [03-02-sse-celery, 04-widget]

# Tech tracking
tech-stack:
  added:
    - anthropic>=0.84.0 (Claude Sonnet 4.6 structured output via messages.parse)
    - sse-starlette>=3.3.2 (SSE streaming, used in Plan 02)
    - langfuse>=3.14.5 (latency tracing, used in Plan 03)
  patterns:
    - TDD with failing tests first, implementation second
    - ASSIST_MODE constant mirrors EXTRACTION_MODE fallback pattern
    - Module-level re-export (run_assist_flow in assist_service) enables unittest.mock.patch

key-files:
  created:
    - fastapi/services/assist_schemas.py
    - fastapi/services/assist_service.py
    - fastapi/routers/assist.py
    - fastapi/tests/test_assist_service.py
    - fastapi/tests/test_assist_router.py
  modified:
    - fastapi/services/langflow_client.py
    - fastapi/main.py
    - fastapi/pyproject.toml
    - fastapi/uv.lock

key-decisions:
  - "AssistResponse suggested_responses uses min_length=3, max_length=3 for strict exactly-3 constraint"
  - "run_assist_flow re-exported at module level in assist_service.py to enable unittest.mock.patch without import-time side effects"
  - "infer_tier falls back to profile.sentiment when channel_history entries lack 'sentiment' key"
  - "build_context_card accepts contact_id (not conversation_id) — Plan 02 will add proper conversation->contact mapping"
  - "ASSIST_MODE constant evaluated at module import time from os.environ — same pattern as EXTRACTION_MODE"

patterns-established:
  - "Module-level import re-export for patchable async dependencies: from X import fn as fn"
  - "asynccontextmanager get_redis_client() and get_async_session() for per-request resource scoping"
  - "Redis key namespacing: assist:card:{id}, assist:summary:{id}, assist:{id} (pub/sub)"

requirements-completed: [ASSIST-01, ASSIST-02, ASSIST-03, ASSIST-04, ASSIST-05]

# Metrics
duration: 20min
completed: 2026-03-12
---

# Phase 3 Plan 01: Agent Assist Core Summary

**Claude Sonnet 4.6 structured output pipeline with prompt caching, VIP/Returning/New tier heuristic, context card assembly from CustomerProfile, and cached REST endpoint — 18 new tests, zero regressions**

## Performance

- **Duration:** ~20 min
- **Started:** 2026-03-12T08:40:00Z
- **Completed:** 2026-03-12T08:59:04Z
- **Tasks:** 2 (both TDD)
- **Files modified:** 8

## Accomplishments

- Built AssistResponse Pydantic model (SentimentResult, SuggestedResponse x3, NextBestAction 1-3, conversation_summary 3-5 bullets) as Claude structured output schema
- Implemented infer_tier() heuristic with VIP/Returning/New classification, frustrated-sentiment blocking, and profile-level sentiment fallback
- Implemented run_assist_pipeline() loading CustomerProfile from DB, messages from Redis buffer (LRANGE without drain), previous summary from Redis, calling Claude via run_assist_flow(), and caching updated summary
- Delivered GET /api/v1/assist/{conversation_id}/context REST endpoint with 60s Redis TTL cache (hit path skips DB entirely)
- Extended langflow_client.py with ASSIST_MODE, run_assist_flow(), _run_via_langflow(), and _run_via_anthropic() with two prompt-cache ephemeral breakpoints (system instructions + customer profile)
- Installed anthropic, sse-starlette, and langfuse dependencies in one step

## Task Commits

1. **Task 1: Assist schemas, service core, tier logic, unit tests** - `1d1e9f9` (feat)
2. **Task 2: Context card REST endpoint and ASSIST_MODE fallback** - `2754987` (feat)

## Files Created/Modified

- `fastapi/services/assist_schemas.py` - SentimentResult, SuggestedResponse, NextBestAction, AssistResponse, ContextCardResponse Pydantic models
- `fastapi/services/assist_service.py` - infer_tier, build_context_card, format_sliding_window, run_assist_pipeline
- `fastapi/services/langflow_client.py` - ASSIST_MODE, run_assist_flow, _run_via_langflow, _run_via_anthropic, _build_profile_context
- `fastapi/routers/assist.py` - GET /api/v1/assist/{conversation_id}/context with Redis cache
- `fastapi/main.py` - Added assist router include
- `fastapi/tests/test_assist_service.py` - 12 unit tests (tier, sliding window, context card, pipeline)
- `fastapi/tests/test_assist_router.py` - 6 tests (200 response, cache hit/miss, TTL, ASSIST_MODE)
- `fastapi/pyproject.toml` + `fastapi/uv.lock` - anthropic, sse-starlette, langfuse dependencies

## Decisions Made

- `run_assist_flow` re-exported at module level in `assist_service.py` (`from services.langflow_client import run_assist_flow as run_assist_flow`) so tests can patch via `services.assist_service.run_assist_flow` without requiring local-import workarounds
- `infer_tier` checks `entry.get("sentiment")` on each channel_history entry first; falls back to `profile.sentiment` when no entries have the key — covers both enriched and unenriched history
- `build_context_card` accepts `contact_id` parameter rather than `conversation_id` — avoids needing a conversation→contact DB join in Plan 01; Plan 02 will wire in the proper mapping
- Both `_SYSTEM_PROMPT` and `_build_profile_context` output are marked `cache_control: ephemeral` in the Anthropic API request — satisfies 2048-token minimum for Sonnet 4.6 cache breakpoints

## Deviations from Plan

None — plan executed exactly as written, including TDD sequence for both tasks.

## Issues Encountered

- `unittest.mock.patch("services.assist_service.run_assist_flow")` failed initially because the function was imported inside the function body (local import). Fixed by re-exporting `run_assist_flow` at module level in `assist_service.py`.

## User Setup Required

None — no external service configuration required. Anthropic API calls are mocked in tests; real calls require `ANTHROPIC_API_KEY` in production environment (existing concern, not new).

## Next Phase Readiness

- Plan 02 can import `run_assist_pipeline` directly for Celery task wiring
- `AssistResponse` is ready for SSE serialization in Plan 02
- `ContextCardResponse` is ready for widget consumption in Phase 4
- ASSIST_MODE fallback mirrors EXTRACTION_MODE — same test patterns apply
- Concern: `build_context_card` currently uses `contact_id` as lookup; Plan 02 must resolve conversation_id → contact_id mapping before wiring into webhook dispatch

---
*Phase: 03-agent-assist-pipeline*
*Completed: 2026-03-12*
