---
phase: 03-agent-assist-pipeline
verified: 2026-03-12T10:00:00Z
status: passed
score: 12/12 must-haves verified
re_verification: false
gaps: []
human_verification:
  - test: "End-to-end SSE delivery with real Anthropic API"
    expected: "p95 latency under 3 seconds for 10 concurrent conversations; SSE events arrive in agent browser"
    why_human: "Integration test (test_latency.py) skips without ANTHROPIC_API_KEY; plan 03 SUMMARY records human approval, but this verifier cannot rerun the live API test"
---

# Phase 3: Agent Assist Pipeline Verification Report

**Phase Goal:** Claude generates a customer context card, live sentiment, suggested responses, and action prompts for every active conversation — streamed to agents with p95 latency under 3 seconds.
**Verified:** 2026-03-12T10:00:00Z
**Status:** passed
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Context card REST endpoint returns name, channel_history, inferred_tier, past_issue_summary from CustomerProfile | VERIFIED | `GET /{conversation_id}/context` in `routers/assist.py:45`; queries `CustomerProfile` via `build_context_card()` with 60s Redis TTL |
| 2 | Inferred tier logic classifies contacts as VIP, Returning, or New based on conversation_count and sentiment history | VERIFIED | `infer_tier()` in `assist_service.py:34`; VIP at count≥10 with no frustrated history, Returning at ≥5, New below 5; 14 unit tests cover all branches |
| 3 | Assist service calls Claude and returns AssistResponse (sentiment, 3 suggestions, 1-3 actions, summary) | VERIFIED | `run_assist_pipeline()` calls `run_assist_flow()` → `_run_via_anthropic()` using `AsyncAnthropic.messages.create` with JSON schema; result validated as `AssistResponse` |
| 4 | Prompt caching marks system prompt + profile prefix with cache_control ephemeral | VERIFIED | `langflow_client.py:179,184` — two `"cache_control": {"type": "ephemeral"}` blocks on system instructions and profile context |
| 5 | Sliding context window caps at 20 messages; previous summary fed back into prompt | VERIFIED | `format_sliding_window()` in `assist_service.py:130`; caps at `messages[-20:]`, prepends `previous_summary` when present |
| 6 | ASSIST_MODE fallback: direct Anthropic SDK when LANGFLOW_ASSIST_FLOW_ID is unset | VERIFIED | `ASSIST_MODE` constant in `langflow_client.py:22`; `run_assist_flow()` branches on `os.environ.get("LANGFLOW_ASSIST_FLOW_ID")` |
| 7 | SSE endpoint streams assist_update events to connected agents via Redis pub/sub | VERIFIED | `assist_event_generator()` in `sse_hub.py:27`; subscribes to `assist:{id}`, yields `ServerSentEvent(event="assist_update")`; wired via `EventSourceResponse` in `routers/assist.py:105` |
| 8 | Celery assist task dispatched on every incoming customer message alongside existing buffer task | VERIFIED | `webhooks.py:128,146` — `generate_assist.delay(conversation_id, contact_id)` on both text and voice paths after `buffer_message_task.delay()` |
| 9 | Assist task loads profile, messages, summary, calls Claude, publishes result to Redis pub/sub | VERIFIED | `tasks/assist.py:67` calls `run_assist_pipeline()`; `tasks/assist.py:71` publishes `result_json` to `assist:{conversation_id}` |
| 10 | Dedicated assist Celery queue prevents starvation by extraction workers | VERIFIED | `celery_app.py:12` includes `tasks.assist`; `celery_app.py:24` routes `tasks.assist.*` to `assist` queue; `docker-compose.yml` has `fastapi-assist-worker` consuming `-Q assist` with concurrency 4 |
| 11 | Server closes SSE connection when conversation is resolved via conversation_status_changed webhook | VERIFIED | `webhooks.py:152-161` — on `conversation_status_changed` + `resolved`, publishes `{"type": "close", "reason": "conversation_resolved"}` to `assist:{conversation_id}`; `sse_hub.py:99-106` yields `event="close"` and returns |
| 12 | Langfuse traces capture the full assist pipeline with nested spans | VERIFIED | `assist_service.py:234,241,265,283` — outer `assist_pipeline` span wrapping `load_context`, `claude_call` (generation type), and `redis_publish` spans; no-ops when credentials absent |

**Score:** 12/12 truths verified

---

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `fastapi/services/assist_schemas.py` | AssistResponse, SentimentResult, SuggestedResponse, NextBestAction, ContextCardResponse Pydantic models | VERIFIED | 72 lines; all 5 models present with field constraints (min/max_length, Literal types, float range) |
| `fastapi/services/assist_service.py` | run_assist_pipeline(), infer_tier(), format_sliding_window(), build_context_card() | VERIFIED | 289 lines; all 4 exports present; Langfuse instrumentation on pipeline; CustomerProfile query wired |
| `fastapi/routers/assist.py` | GET /api/v1/assist/{conversation_id}/context and /stream REST+SSE endpoints | VERIFIED | 110 lines; both endpoints present; Redis cache on context card; EventSourceResponse with X-Accel-Buffering and ping=15 |
| `fastapi/services/langflow_client.py` | run_assist_flow() with ASSIST_MODE fallback; AsyncAnthropic with prompt caching | VERIFIED | 242 lines; ASSIST_MODE constant, run_assist_flow(), _run_via_langflow(), _run_via_anthropic(), _extract_json(), _build_profile_context() all present |
| `fastapi/services/sse_hub.py` | assist_event_generator subscribing to Redis pub/sub | VERIFIED | 138 lines; async generator with subscribe, listen loop, close event handling, CancelledError cleanup |
| `fastapi/tasks/assist.py` | generate_assist Celery task on assist queue | VERIFIED | 112 lines; task decorator with `queue="assist"`, `max_retries=1`, `acks_late=True`; publishes result and error events; caches at `assist:last:{id}` |
| `fastapi/celery_app.py` | assist queue routing added | VERIFIED | `tasks.assist` in include list; `tasks.assist.*` routed to `assist` queue |
| `fastapi/routers/webhooks.py` | generate_assist.delay() dispatch + conversation_status_changed close event | VERIFIED | `generate_assist.delay()` on both text and voice paths; close event published on resolved |
| `fastapi/tests/test_latency.py` | Integration test validating p95 < 3s for 10 concurrent assist calls | VERIFIED | 198 lines; `test_p95_latency_under_3s` uses `asyncio.gather` with semaphore; skips without `ANTHROPIC_API_KEY` |
| `docker-compose.yml` (fastapi-assist-worker service) | Dedicated assist worker | VERIFIED | Service present with `celery -A celery_app worker -Q assist -c 4 --loglevel=info` |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `routers/webhooks.py` | `tasks/assist.py` | `generate_assist.delay(conversation_id, contact_id)` | WIRED | Lines 128, 146 — dispatched on text and voice incoming message paths |
| `tasks/assist.py` | `services/assist_service.py` | `run_assist_pipeline()` called inside `asyncio.run()` | WIRED | Line 67 — `await run_assist_pipeline(redis_client, session, conversation_id, contact_id, trace_id=trace_id)` |
| `tasks/assist.py` | Redis pub/sub | `redis_client.publish(f'assist:{conversation_id}', result_json)` | WIRED | Line 71 — publishes serialized `AssistResponse` JSON |
| `services/sse_hub.py` | Redis pub/sub | `pubsub.subscribe(f'assist:{conversation_id}')` + `async for message in pubsub.listen()` | WIRED | Lines 72, 80 — subscribes and iterates pub/sub messages |
| `routers/assist.py` | `services/sse_hub.py` | `EventSourceResponse(assist_event_generator(...))` | WIRED | Lines 104-109 — imports and wraps generator in EventSourceResponse |
| `routers/webhooks.py` | Redis pub/sub | `redis_client.publish(f"assist:{conversation_id}", close_event)` on resolved | WIRED | Lines 159-161 — publishes `{"type": "close", "reason": "conversation_resolved"}` |
| `services/assist_service.py` | `services/langflow_client.py` | `run_assist_flow()` re-exported at module level | WIRED | Line 23 — `from services.langflow_client import run_assist_flow as run_assist_flow` |
| `services/assist_service.py` | `db/models.py` | `select(CustomerProfile).where(...)` in both `build_context_card` and `run_assist_pipeline` | WIRED | Lines 97-99, 243-245 |
| `services/langflow_client.py` | Anthropic API | `AsyncAnthropic().messages.create()` with JSON schema in system prompt | WIRED | Lines 170, 194 — async client, two ephemeral cache_control blocks |
| `services/assist_service.py` | Langfuse | `langfuse.start_as_current_observation` context managers | WIRED | Lines 234, 241, 265, 283 — 4 spans on assist_pipeline, load_context, claude_call, redis_publish |

---

### Requirements Coverage

| Requirement | Source Plans | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| ASSIST-01 | 03-01, 03-02, 03-03 | Agent sees customer context card when opening a conversation (name, channel history, inferred tier, past issues) | SATISFIED | `GET /api/v1/assist/{conversation_id}/context` returns `ContextCardResponse` built from `CustomerProfile`; Redis-cached at 60s TTL |
| ASSIST-02 | 03-01, 03-02, 03-03 | Live sentiment indicator updates after each customer message | SATISFIED | `generate_assist.delay()` dispatched on every `message_created` incoming event; `AssistResponse.sentiment` (SentimentResult with label, intensity, trend) published via SSE to agent browser |
| ASSIST-03 | 03-01, 03-02, 03-03 | Claude generates 2-3 suggested responses based on current conversation context | SATISFIED | `AssistResponse.suggested_responses` is `list[SuggestedResponse]` with `min_length=3, max_length=3`; Claude generates exactly 3 per turn via JSON schema prompt |
| ASSIST-04 | 03-01, 03-02, 03-03 | Claude surfaces next-best-action prompts appropriate to conversation state | SATISFIED | `AssistResponse.next_best_actions` is `list[NextBestAction]` with `min_length=1, max_length=3`; action, reason, priority per item |
| ASSIST-05 | 03-01, 03-02, 03-03 | Auto-generated conversation summary updated as conversation progresses | SATISFIED | `AssistResponse.conversation_summary` (3-5 bullet list); stored at `assist:summary:{id}` in Redis; fed back as `previous_summary` into next pipeline call |

All 5 required ASSIST requirements verified. No orphaned requirements found.

---

### Anti-Patterns Found

None. Scanned all 6 core phase 3 production files for TODO/FIXME/placeholder comments, empty return stubs, and console.log-only implementations. Zero hits.

---

### Human Verification Required

#### 1. End-to-End SSE Delivery Under Real API Load

**Test:** Start the stack (`docker compose up -d`), run `ANTHROPIC_API_KEY=your-key uv run pytest tests/test_latency.py -x -v -s`, then curl `http://localhost:8000/api/v1/assist/1/stream` in one terminal while triggering a webhook in another.
**Expected:** Integration test confirms p95 < 3.0 seconds for 10 concurrent calls; SSE terminal receives `event: assist_update` events with valid JSON; sending a `conversation_status_changed` resolved webhook closes the SSE stream with `event: close`.
**Why human:** The latency integration tests skip without `ANTHROPIC_API_KEY`. The SUMMARY for plan 03 records a human "approved" signal, but this verifier cannot re-execute live API calls to independently confirm p95 compliance.

---

### Notable Deviation (Not a Gap)

Plan 03-01 specified `anthropic.messages.parse(output_format=AssistResponse)`. The actual implementation uses `AsyncAnthropic().messages.create()` with the JSON schema embedded in the system prompt and `_extract_json()` for parsing. This was an intentional auto-fix (documented in 03-03-SUMMARY.md) for two reasons: (1) `messages.parse` + `output_format` is Anthropic SDK-specific and blocks `ANTHROPIC_BASE_URL` provider support; (2) the sync `Anthropic()` client blocks the event loop under concurrent load. The replacement is functionally equivalent and superior for production.

---

## Summary

Phase 3 goal is achieved. All 12 observable truths are verified against the actual codebase — not against SUMMARY claims. The pipeline delivers:

- A cached REST context card assembled from `CustomerProfile` with VIP/Returning/New tier inference
- Claude-generated `AssistResponse` (sentiment + 3 suggestions + 1-3 actions + summary) via `AsyncAnthropic` with two prompt-cache ephemeral breakpoints
- Real-time SSE delivery via Redis pub/sub fan-out from a dedicated Celery assist worker
- Clean SSE connection teardown when conversations resolve
- Langfuse observability spans across load_context, claude_call, and redis_publish stages
- 124 tests passing (2 skipped: live API integration), zero regressions on 90 existing Phase 2 tests

The one human-verification item (live p95 latency confirmation) is noted in plan 03-03-SUMMARY.md as approved by the human operator on 2026-03-12.

---

_Verified: 2026-03-12T10:00:00Z_
_Verifier: Claude (gsd-verifier)_
