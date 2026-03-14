---
phase: quick
plan: 2
subsystem: api
tags: [langflow, celery, redis, gemini, anthropic, webhooks, extraction, assist]

requires: []
provides:
  - "Map of 3 Langflow flow integrations: extraction, assist, webhook-trigger"
  - "Env var reference for all Langflow configuration"
  - "Architecture pattern distinction: pull model (flows 1-2) vs push model (flow 3)"
  - "Fallback paths when flow IDs are unset"
affects: [langflow, extraction, assist, assist-service, langflow-trigger, langflow-callback]

tech-stack:
  added: []
  patterns:
    - "Dual-path execution: Langflow flow when configured, direct AI SDK when not"
    - "Fire-and-forget webhook with Redis correlation ID for race-condition prevention"
    - "All Langflow integrations are optional — graceful degradation when flow IDs unset"

key-files:
  created: []
  modified: []

key-decisions:
  - "Extraction flow falls back to Gemini when LANGFLOW_EXTRACTION_FLOW_ID is unset"
  - "Assist flow falls back to Anthropic Claude when LANGFLOW_ASSIST_FLOW_ID is unset"
  - "Webhook flow (Flow 3) uses fire-and-forget with async callback via Redis correlation tracking"
  - "Do not run Flow 1 and Flow 3 simultaneously — double-processing risk"

patterns-established: []

requirements-completed: []

duration: 5min
completed: 2026-03-14
---

# Quick Task 2: Current Langflow Workflows Summary

**3 Langflow flow integrations identified: synchronous extraction (Gemini fallback), synchronous assist (Anthropic fallback), and async webhook trigger (graceful skip fallback) — all optional via env vars**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-14T03:00:00Z
- **Completed:** 2026-03-14T03:05:37Z
- **Tasks:** 1 (investigation)
- **Files modified:** 0

## Accomplishments

- Mapped all 3 Langflow flow integrations currently built in ai-context
- Documented env var configuration for each flow
- Identified pull vs push architecture patterns
- Noted double-processing risk when Flow 1 and Flow 3 are both active
- Identified that downstream dispatch for webhook callback results is deferred (raw stored in Redis, not yet processed)

## Flow Inventory

### Flow 1: Extraction Flow (Pull Model)
- **Env var:** `LANGFLOW_EXTRACTION_FLOW_ID`
- **Source:** `fastapi/services/langflow_client.py` -> `run_extraction_flow()`
- **Input:** Conversation transcript (text string)
- **Output:** `ExtractionResult` schema (name, sentiment, key_facts, intent, issue_category, etc.)
- **Fallback:** Direct Gemini extraction via `services/gemini_extractor.py`

### Flow 2: Assist Flow (Pull Model)
- **Env var:** `LANGFLOW_ASSIST_FLOW_ID`
- **Source:** `fastapi/services/langflow_client.py` -> `run_assist_flow()` / `_run_via_langflow()`
- **Input:** Customer profile + last 20 messages + previous summary
- **Output:** `AssistResponse` schema (sentiment, 3 suggested responses, 1-3 next-best actions, summary)
- **Fallback:** Direct Anthropic Claude via `_run_via_anthropic()`

### Flow 3: Webhook Trigger Flow (Push Model)
- **Env var:** `LANGFLOW_WEBHOOK_FLOW_ID`
- **Source:** `fastapi/services/langflow_trigger.py` -> `post_to_langflow()`
- **Input:** correlation_id, conversation_id, contact_id, callback_url, context
- **Output:** Async callback to `POST /api/v1/langflow/callback` -> stored in Redis
- **Fallback:** Celery task logs info and returns without HTTP call

## Files Created/Modified

None - investigation only.

## Key Findings

1. **No flow definitions in repo** — flows must be created manually in Langflow UI; UUIDs configured via env vars
2. **All flows are optional** — every integration gracefully degrades when flow IDs are unset
3. **Webhook callback downstream dispatch is deferred** — raw results stored at `langflow:result:{correlation_id}` in Redis (TTL 1h) but not yet routed to any handler
4. **Langflow runs on PostgreSQL** (`langflow_db`) with data persisted at `./data/langflow`
5. **Version pinned:** `langflowai/langflow:1.8.0`

## Architecture Pattern

```
Pull Model (Flows 1 & 2):
  aictx --POST /api/v1/run/{flow_id}--> Langflow --response--> aictx (synchronous)

Push Model (Flow 3):
  aictx --POST /api/v1/webhook/{flow_id}--> Langflow (fire-and-forget)
  Langflow --POST /api/v1/langflow/callback--> aictx (async callback)
```

## Decisions Made

None — investigation task only.

## Deviations from Plan

None - plan was a pre-completed investigation document; SUMMARY captures findings.

## Issues Encountered

None.

## Next Phase Readiness

- Full map of existing Langflow integrations available for planning next milestone
- Deferred item noted: webhook callback dispatch logic not yet implemented — raw results stored in Redis but not routed downstream
- Risk noted: running Flow 1 (extraction pull) and Flow 3 (webhook trigger) simultaneously causes double-processing

---
*Phase: quick*
*Completed: 2026-03-14*
