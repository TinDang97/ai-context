---
phase: 02-ingestion-pipeline
plan: 03
subsystem: api
tags: [fastapi, gemini, langflow, celery, postgresql, sqlalchemy, pydantic, extraction, upsert]

# Dependency graph
requires:
  - phase: 02-01-ingestion-pipeline
    provides: CustomerProfile and FailedExtraction ORM models, async_engine, async_session
  - phase: 02-02-ingestion-pipeline
    provides: Celery extraction task interface (tasks.extraction.extract_conversation), drain_buffer messages format
provides:
  - services/gemini_extractor.py — ExtractionResult Pydantic model + async extract_customer_profile()
  - services/langflow_client.py — run_extraction_flow() with Langflow/Gemini dual-mode
  - services/profile_upsert.py — upsert_customer_profile() with full merge semantics + store_failed_extraction()
  - tasks/extraction.py — extract_conversation Celery task with retry/dead-letter
affects: [03-langflow-extraction, 05-crm-sync]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Gemini structured output via response_mime_type=application/json + response_json_schema=Pydantic.model_json_schema()"
    - "EXTRACTION_MODE env flag: Langflow when LANGFLOW_EXTRACTION_FLOW_ID set, direct Gemini otherwise"
    - "Fetch-update-within-transaction for JSON list merge (key_facts dedup+cap, channel_history append)"
    - "FIFO cap on key_facts: existing + new deduplicated, then take last 20"
    - "asyncio.run() bridge in Celery sync tasks for async extraction/upsert services"
    - "Exponential backoff retry: countdown = 10 * (3 ** retries) → 10s, 30s, 90s"
    - "Dead-letter via failed_extractions table — no infinite loop, max_retries exceeded → store + complete"

key-files:
  created:
    - fastapi/services/gemini_extractor.py
    - fastapi/services/langflow_client.py
    - fastapi/services/profile_upsert.py
    - fastapi/tasks/extraction.py
    - fastapi/tests/test_extraction.py
    - fastapi/tests/test_profile_upsert.py

key-decisions:
  - "EXTRACTION_MODE fallback: direct Gemini when LANGFLOW_EXTRACTION_FLOW_ID unset — enables testing without Langflow running"
  - "key_facts merge: fetch existing row first, append new facts, exact-string dedup, FIFO cap at 20 — SELECT then UPDATE within transaction is correct approach for list merge vs. ON CONFLICT DO UPDATE which cannot handle merge logic"
  - "email/phone first-value-wins from contact_meta: HSETNX semantics — avoids overwriting known contact data with later blank values"
  - "Dead-letter via failed_extractions table — after max retries, task stores failure and returns cleanly instead of raising (no Celery dead-letter queue complexity needed)"

patterns-established:
  - "TDD: RED (failing tests) -> GREEN (minimal implementation) -> verify all pass, per-task atomic commit"
  - "SQLite+aiosqlite in-memory test DB for async SQLAlchemy integration tests — no real PostgreSQL required"

requirements-completed: [INGEST-03, INGEST-05]

# Metrics
duration: 4min
completed: 2026-03-12
---

# Phase 2 Plan 03: Extraction Pipeline Summary

**Gemini 2.5 Flash structured extraction → PostgreSQL upsert with key_facts dedup+cap-20, channel_history append, and Celery retry/dead-letter via failed_extractions table**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-12T07:39:45Z
- **Completed:** 2026-03-12T07:43:13Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments
- Gemini extractor returns validated ExtractionResult (name, intent, issue_category, sentiment, key_facts) using structured JSON output with Pydantic schema
- Langflow client calls /api/v1/run/{flow_id} with nested response parsing; falls back to direct Gemini when flow ID not configured
- Profile upsert enforces one row per contact_id: key_facts append+dedup+FIFO-cap-20, channel_history append, conversation_count increment, scalar fields overwritten
- Failed extractions stored in safety-net table — no data silently lost; Celery task completes cleanly after max retries
- 14 new tests (7 extraction + 7 upsert); 82 total tests pass with zero regressions

## Task Commits

Each task was committed atomically:

1. **Task 1: Gemini extractor service, Langflow client, and extraction tests** - `291afcb` (feat)
2. **Task 2: Profile upsert service, extraction Celery task, and upsert tests** - `9a0afb2` (feat)

**Plan metadata:** (final docs commit — see below)

_Note: TDD tasks had RED (tests fail on import) -> GREEN (all tests pass) cycle within each commit_

## Files Created/Modified
- `fastapi/services/gemini_extractor.py` - ExtractionResult Pydantic model; extract_customer_profile() using Gemini 2.5 Flash structured JSON
- `fastapi/services/langflow_client.py` - run_extraction_flow() with Langflow API call + EXTRACTION_MODE fallback to direct Gemini
- `fastapi/services/profile_upsert.py` - upsert_customer_profile() with full merge semantics; store_failed_extraction() for safety net
- `fastapi/tasks/extraction.py` - extract_conversation Celery task (queue=extraction, bind=True, max_retries=3) with exponential backoff and dead-letter
- `fastapi/tests/test_extraction.py` - 7 unit tests: valid extraction, sentiment enum, key_facts type, Langflow API path, nested response parsing, non-200 error
- `fastapi/tests/test_profile_upsert.py` - 7 integration tests using SQLite in-memory DB: create, update-no-dup, key_facts merge, channel_history, conversation_count, scalar overwrite, failed extraction

## Decisions Made
- EXTRACTION_MODE fallback to direct Gemini when LANGFLOW_EXTRACTION_FLOW_ID unset — allows testing and development without Langflow instance running
- Fetch-then-update within transaction for key_facts merge (not ON CONFLICT DO UPDATE) — correct approach when list merge logic requires reading existing values
- email/phone first-value-wins semantics from contact_meta — mirrors HSETNX pattern from Plan 02-02, avoids overwriting known data with blank values
- Dead-letter via failed_extractions table — simpler than Celery dead-letter queue configuration, queryable from application layer

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Self-Check: PASSED

Files verified: all 6 created files exist. Commits verified: 291afcb, 9a0afb2.

## Next Phase Readiness
- Full extraction pipeline active: Chatwoot events → Redis buffer → Celery → Gemini/Langflow → PostgreSQL profile
- Phase 3 (Langflow extraction flows) can now build flows that receive conversation text and return ExtractionResult-compatible JSON
- profile_upsert.py merge logic ready for Phase 5 (CRM sync) — provides reliable one-row-per-contact source of truth

---
*Phase: 02-ingestion-pipeline*
*Completed: 2026-03-12*
