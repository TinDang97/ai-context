---
phase: 21-local-huggingface-llm-phi-3-for-conversation-extraction-with-optimized-system-prompts
plan: 01
subsystem: api
tags: [ollama, phi4-mini, local-llm, extraction, pydantic, async, structured-output]

# Dependency graph
requires:
  - phase: 14-postgresql-data-stores
    provides: ExtractionResult Pydantic model and extract_customer_profile Gemini function
  - phase: 02-extraction-pipeline
    provides: gemini_extractor.py service that local_extractor.py imports from
provides:
  - "fastapi/services/local_extractor.py — Ollama AsyncClient extraction with JSON schema enforcement"
  - "extract_with_local_llm() exported function for use by langflow_client.py dispatch"
  - "6 unit tests covering EXTR-LOCAL-01, 02, 05, 06 and fallback/config scenarios"
affects:
  - phase 21-02 (langflow_client.py dispatch extension — imports extract_with_local_llm)
  - docker-compose.yml Ollama service addition (Plan 02)

# Tech tracking
tech-stack:
  added:
    - "ollama==0.6.1 — Python AsyncClient for structured output via format=schema_dict"
  patterns:
    - "Grammar-constrained structured output: format=ExtractionResult.model_json_schema() eliminates post-processing regex"
    - "Selective exception propagation: ConnectError propagates (Procrastinate retry); ValidationError/JSONDecodeError caught for Gemini fallback"
    - "WARNING-level fallback logging pattern: log exception message to detect silent Gemini cost bleed"

key-files:
  created:
    - fastapi/services/local_extractor.py
    - fastapi/tests/test_local_extractor.py
  modified:
    - fastapi/pyproject.toml (ollama dependency added)
    - fastapi/uv.lock (lockfile updated)

key-decisions:
  - "ValidationError and JSONDecodeError trigger immediate Gemini fallback (not Procrastinate retry) — preserves extraction SLA"
  - "httpx.ConnectError propagates unhandled — Ollama unreachable maps to Procrastinate retry semantics, not fallback"
  - "caplog assertions use caplog.text (not caplog.records) with at_level(WARNING) root logger — specific logger scoping drops records in noconftest mode"

patterns-established:
  - "Local extractor pattern: AsyncClient(host=base_url) + format=schema.model_json_schema() + options={temperature:0.0}"
  - "Fallback pattern: catch (ValueError, json.JSONDecodeError), log WARNING with exc, await extract_customer_profile(text)"

requirements-completed: [LLM-01, LLM-04, LLM-06]

# Metrics
duration: 12min
completed: 2026-03-16
---

# Phase 21 Plan 01: Local Ollama Extractor Summary

**Ollama AsyncClient extraction service with phi4-mini structured JSON output and automatic Gemini fallback on parse failure**

## Performance

- **Duration:** 12 min
- **Started:** 2026-03-16T13:11:19Z
- **Completed:** 2026-03-16T13:23:00Z
- **Tasks:** 1 (TDD — 2 commits: RED + GREEN)
- **Files modified:** 4

## Accomplishments

- Created `local_extractor.py` with `extract_with_local_llm()` using Ollama `AsyncClient` and `format=ExtractionResult.model_json_schema()` for grammar-constrained structured output
- Gemini fallback on `ValidationError`/`JSONDecodeError` with WARNING log; `httpx.ConnectError` propagates for Procrastinate retry
- All 6 tests pass covering EXTR-LOCAL-01, 02, 05, 06, malformed JSON fallback, and model env var configurability
- `ollama==0.6.1` added as dependency via `uv add`

## Task Commits

Each task was committed atomically (TDD):

1. **RED — Failing tests for local extractor** - `99b3f61` (test)
2. **GREEN — local_extractor.py implementation** - `e7e9f46` (feat)

## Files Created/Modified

- `fastapi/services/local_extractor.py` — Ollama AsyncClient extraction with Gemini fallback
- `fastapi/tests/test_local_extractor.py` — 6 unit tests covering all EXTR-LOCAL requirements
- `fastapi/pyproject.toml` — ollama dependency added
- `fastapi/uv.lock` — lockfile updated

## Decisions Made

- `ValidationError` (invalid enum like "angry") and `JSONDecodeError` (malformed JSON) both trigger immediate Gemini fallback — preserves extraction SLA without waiting for Procrastinate retry cycles
- `httpx.ConnectError` propagates — Ollama unreachable is a transient infrastructure failure that Procrastinate exponential backoff handles
- `caplog.text` used instead of `caplog.records` iteration in pytest caplog assertions when running with `--noconftest` (specific logger scoping drops records from the records list in that mode)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] caplog logger scoping drops records in noconftest mode**
- **Found during:** Task 1 GREEN phase (test assertion failure)
- **Issue:** `caplog.at_level(logging.WARNING, logger="services.local_extractor")` causes `caplog.records` to be empty even though the WARNING IS emitted and visible in "Captured log call". The specific logger filter loses records when conftest is bypassed.
- **Fix:** Changed to `caplog.at_level(logging.WARNING)` (root logger) and asserted `"falling back" in caplog.text.lower()` instead of iterating `caplog.records`
- **Files modified:** fastapi/tests/test_local_extractor.py
- **Verification:** All 6 tests pass with the corrected assertion
- **Committed in:** e7e9f46 (GREEN commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 — bug in test assertion)
**Impact on plan:** Minor test assertion adjustment — no production code affected. Behavior under test is identical.

## Issues Encountered

- psycopg/libpq not available in local dev environment — tests run with `--noconftest` to bypass the app-level `conftest.py` that imports the full FastAPI app (which pulls procrastinate → psycopg). This is the established pattern for service-level unit tests in this project.

## User Setup Required

None — no external service configuration required for this plan. Ollama Docker Compose service and `OLLAMA_EXTRACTION_URL` env var are covered in Plan 02.

## Next Phase Readiness

- `extract_with_local_llm()` is ready for Plan 02 to wire into `langflow_client.py` dispatch
- Plan 02 adds the `OLLAMA_EXTRACTION_URL` env check and `"local"` mode branch to `run_extraction_flow()`
- Plan 03 adds the Ollama Docker Compose service definition

---
*Phase: 21-local-huggingface-llm-phi-3-for-conversation-extraction-with-optimized-system-prompts*
*Completed: 2026-03-16*

## Self-Check: PASSED

- FOUND: fastapi/services/local_extractor.py
- FOUND: fastapi/tests/test_local_extractor.py
- FOUND: commit 99b3f61 (RED)
- FOUND: commit e7e9f46 (GREEN)
