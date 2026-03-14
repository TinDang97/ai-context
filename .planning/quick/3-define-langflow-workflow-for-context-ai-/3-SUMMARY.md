---
phase: quick
plan: 3
subsystem: docs
tags: [langflow, gemini, anthropic, extraction, assist, webhook, async-callback, redis]

requires:
  - "quick-2: langflow workflow map (correlation IDs, env vars, fallback paths)"
provides:
  - "Flow 1 spec: Extraction flow (Gemini 2.5 Flash, 4-node pull, ExtractionResult schema)"
  - "Flow 2 spec: Assist pipeline (Claude Sonnet 4, 5-node pull, AssistResponse schema)"
  - "Flow 3 spec: Webhook trigger (6-node async callback, correlation_id lifecycle)"
affects: [langflow, extraction, assist, webhook-trigger, langflow-callback]

tech-stack:
  added: []
  patterns:
    - "Node-by-node Langflow flow specifications with exact schemas and verbatim prompts"
    - "Self-contained builder docs: no Python source reference required to recreate flows"

key-files:
  created:
    - docs/langflow-workflows/extraction-flow.md
    - docs/langflow-workflows/assist-flow.md
    - docs/langflow-workflows/webhook-trigger-flow.md
  modified: []

key-decisions:
  - "Prompt text is copied verbatim from Python source (not paraphrased) to ensure LLM output matches Python parser expectations"
  - "Tier inference (VIP/Returning/New) is left to Claude via system prompt guidelines, not pre-computed and passed explicitly"
  - "Flow 3 prompt node is left deliberately customizable — use-case-specific analysis defined by operator, not hardcoded"

patterns-established: []

requirements-completed: []

duration: 20min
completed: 2026-03-14
---

# Quick Task 3: Langflow Workflow Specifications Summary

**3 Langflow flow specification documents created — extraction (Gemini, 4-node pull), assist (Claude, 5-node pull), webhook trigger (6-node async callback) — each self-contained so a builder can recreate the flow in Langflow UI without referencing Python source code**

## Performance

- **Duration:** 20 min
- **Started:** 2026-03-14
- **Completed:** 2026-03-14
- **Tasks:** 2
- **Files created:** 3

## Commits

| Task | Commit | Files |
|------|--------|-------|
| 1: Extraction + Assist flows | 728859a | docs/langflow-workflows/extraction-flow.md, docs/langflow-workflows/assist-flow.md |
| 2: Webhook trigger flow | abf1eb5 | docs/langflow-workflows/webhook-trigger-flow.md |

## Accomplishments

- Created `docs/langflow-workflows/extraction-flow.md`: Full Flow 1 spec with verbatim `_EXTRACTION_PROMPT`, `ExtractionResult` JSON schema, 4-node layout (Chat Input → Prompt → Google Generative AI → Chat Output), Langflow response parsing path, setup instructions
- Created `docs/langflow-workflows/assist-flow.md`: Full Flow 2 spec with verbatim `_SYSTEM_PROMPT`, full `AssistResponse` JSON schema (including nested `SentimentResult`, `SuggestedResponse`, `NextBestAction`), 5-node layout including Python Function parse node, input payload shape documentation
- Created `docs/langflow-workflows/webhook-trigger-flow.md`: Full Flow 3 spec with 6-node async callback architecture, `correlation_id` lifecycle documentation, callback contract, deferred dispatch note, double-processing WARNING, and 4 use case examples (journey mapping, escalation prediction, QA scoring, pattern detection)

## Specifications Produced

### Flow 1: Extraction Flow

- **Path:** `docs/langflow-workflows/extraction-flow.md`
- **Nodes:** Chat Input → Prompt → Google Generative AI → Chat Output
- **Input:** `{"input_value": "<conversation transcript string>"}`
- **Output:** `ExtractionResult` JSON via `data["outputs"][0]["outputs"][0]["results"]["message"]["text"]`
- **Env:** `LANGFLOW_EXTRACTION_FLOW_ID`, `LANGFLOW_API_URL`, `LANGFLOW_API_KEY`, `GOOGLE_API_KEY`

### Flow 2: Assist Pipeline

- **Path:** `docs/langflow-workflows/assist-flow.md`
- **Nodes:** Chat Input → Python Function (parse) → Prompt → Anthropic → Chat Output
- **Input:** `{"input_value": "<JSON string: {profile, messages[-20:], previous_summary}>"}`
- **Output:** `AssistResponse` JSON (sentiment, 3 suggested responses, 1-3 actions, 3-5 summary bullets)
- **Env:** `LANGFLOW_ASSIST_FLOW_ID`, `LANGFLOW_API_URL`, `LANGFLOW_API_KEY`, `ANTHROPIC_API_KEY`

### Flow 3: Webhook Trigger

- **Path:** `docs/langflow-workflows/webhook-trigger-flow.md`
- **Nodes:** Webhook Input → Python Function (extract) → Prompt → LLM → Python Function (format) → API Request (callback)
- **Input:** `POST /api/v1/webhook/{flow_id}` with `{correlation_id, conversation_id, contact_id, callback_url, context}`
- **Callback:** `POST {callback_url}` with `Authorization: Bearer {LANGFLOW_CALLBACK_TOKEN}` and `{correlation_id, result, status}`
- **Env:** `LANGFLOW_WEBHOOK_FLOW_ID`, `LANGFLOW_CALLBACK_TOKEN`, `LANGFLOW_API_URL`, `LANGFLOW_API_KEY`

## Deviations from Plan

None — plan executed exactly as written.

## Self-Check

### Files Exist

- [x] `docs/langflow-workflows/extraction-flow.md` — contains ExtractionResult, _EXTRACTION_PROMPT verbatim, 4-node spec, setup instructions
- [x] `docs/langflow-workflows/assist-flow.md` — contains AssistResponse, _SYSTEM_PROMPT verbatim, 5-node spec, input payload shape
- [x] `docs/langflow-workflows/webhook-trigger-flow.md` — contains correlation_id lifecycle, callback contract, double-processing WARNING, use cases

### Schema Accuracy

- [x] `ExtractionResult` fields match `fastapi/services/gemini_extractor.py` exactly
- [x] `AssistResponse` (+ `SentimentResult`, `SuggestedResponse`, `NextBestAction`) match `fastapi/services/assist_schemas.py` exactly
- [x] Extraction prompt copied verbatim from `_EXTRACTION_PROMPT` in `gemini_extractor.py`
- [x] System prompt copied verbatim from `_SYSTEM_PROMPT` in `assist_service.py`
- [x] Input payload shape matches `_run_via_langflow()` in `langflow_client.py` exactly
- [x] Webhook trigger payload matches `post_to_langflow()` in `langflow_trigger.py` exactly
- [x] Response parsing path `data["outputs"][0]["outputs"][0]["results"]["message"]["text"]` matches both `run_extraction_flow()` and `_run_via_langflow()`

## Self-Check: PASSED
