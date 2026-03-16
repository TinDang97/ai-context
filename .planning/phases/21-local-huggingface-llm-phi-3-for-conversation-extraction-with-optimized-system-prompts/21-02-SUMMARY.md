---
phase: 21-local-huggingface-llm-phi-3-for-conversation-extraction-with-optimized-system-prompts
plan: 02
subsystem: api
tags: [ollama, phi4-mini, extraction, langflow, docker, gemini, dispatch]

# Dependency graph
requires:
  - phase: 21-01
    provides: extract_with_local_llm() in fastapi/services/local_extractor.py with Gemini fallback
provides:
  - Three-way EXTRACTION_MODE dispatch in langflow_client.py (langflow > local > gemini)
  - run_extraction_flow() routes to local extractor when OLLAMA_EXTRACTION_URL is set
  - Ollama Docker Compose service with healthcheck, volume mount, and model pull entrypoint
  - aictx-worker depends_on ollama service_healthy condition
affects: [docker-compose, aictx-worker, extraction-pipeline, local-llm]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Three-way env-var dispatch: LANGFLOW_EXTRACTION_FLOW_ID > OLLAMA_EXTRACTION_URL > gemini fallback"
    - "Conditional import inside function body to avoid circular imports (services.local_extractor)"
    - "Ollama Docker service: entrypoint pulls model, healthcheck verifies model presence not just server alive"

key-files:
  created: []
  modified:
    - fastapi/services/langflow_client.py
    - fastapi/tests/test_extraction.py
    - docker-compose.yml
    - aictx.env.example

key-decisions:
  - "LANGFLOW_EXTRACTION_FLOW_ID takes priority over OLLAMA_EXTRACTION_URL — existing Langflow users unaffected"
  - "Ollama service on internal network only (no proxy) — model server not externally accessible"
  - "aictx-worker depends_on ollama service_healthy; aictx API server does NOT — only worker runs extraction"
  - "GPU deploy.resources block omitted — CPU-only default, GPU is opt-in documented in env example"
  - "Healthcheck verifies model pulled (ollama list | grep phi4-mini) not just server alive — prevents premature healthy state"
  - "start_period: 120s — first-run model pull takes 2-5 minutes"
  - "OLLAMA_* vars commented out in aictx.env.example — operators opt-in to local extraction"

patterns-established:
  - "Three-way dispatch pattern: check env vars at call time (not module load) for runtime flexibility"

requirements-completed: [LLM-02, LLM-03, LLM-05, LLM-06]

# Metrics
duration: 15min
completed: 2026-03-16
---

# Phase 21 Plan 02: Wire Local Extractor Dispatch + Ollama Docker Service Summary

**Three-way EXTRACTION_MODE dispatch (langflow > local > gemini) wired into run_extraction_flow(), with Ollama as a Docker Compose service that pulls phi4-mini on startup and gates aictx-worker via healthcheck**

## Performance

- **Duration:** 15 min
- **Started:** 2026-03-16T13:15:00Z
- **Completed:** 2026-03-16T13:30:00Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments

- Added three-way dispatch to `run_extraction_flow()`: LANGFLOW_EXTRACTION_FLOW_ID (highest priority) > OLLAMA_EXTRACTION_URL (local) > Gemini (default fallback)
- EXTRACTION_MODE module variable updated to reflect three values: "langflow", "local", "gemini"
- 3 new TDD dispatch routing tests pass alongside all 16 pre-existing tests (19 total green)
- Ollama Docker service added to docker-compose.yml on internal-only network with healthcheck that verifies model is pulled
- aictx-worker depends_on ollama service_healthy — extraction worker waits for Ollama ready before starting

## Task Commits

Each task was committed atomically:

1. **Task 1: Three-way EXTRACTION_MODE dispatch + integration tests (TDD)** - `d304d1f` (feat)
2. **Task 2: Ollama Docker Compose service + env configuration** - `8adb576` (feat)

**Plan metadata:** (docs commit to follow)

_Note: TDD task had RED (implicit — test failed against unmodified code) then GREEN in same session_

## Files Created/Modified

- `fastapi/services/langflow_client.py` - Updated EXTRACTION_MODE to three-way, refactored run_extraction_flow with local branch
- `fastapi/tests/test_extraction.py` - Added 3 new dispatch routing tests (EXTR-LOCAL-03, EXTR-LOCAL-04, mode resolution)
- `docker-compose.yml` - Added ollama service, aictx-worker depends_on ollama
- `aictx.env.example` - Documented OLLAMA_EXTRACTION_URL and OLLAMA_EXTRACTION_MODEL (commented out)

## Decisions Made

- LANGFLOW_EXTRACTION_FLOW_ID takes priority over OLLAMA_EXTRACTION_URL — existing Langflow users are unaffected by Phase 21 changes
- Conditional import `from services.local_extractor import extract_with_local_llm` inside `run_extraction_flow()` body — avoids circular import at module level, follows existing `_run_via_langflow` pattern
- Ollama service on `internal` network only, not `proxy` — model server must not be externally accessible
- Only `aictx-worker` depends on ollama, not `aictx` API server — API server doesn't run extraction tasks directly
- GPU resources block omitted from Ollama service — CPU-only by default, GPU is operator opt-in
- Healthcheck uses `ollama list | grep -q phi4-mini` not just a port ping — ensures model is pulled and ready before marking healthy

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

- psycopg3 requires libpq to be in DYLD_LIBRARY_PATH on macOS for test runs. Tests run with `DYLD_LIBRARY_PATH=/opt/homebrew/opt/libpq/lib`. This is a local dev environment issue only — not a code issue.

## User Setup Required

None — new env vars are opt-in (commented out in aictx.env.example). Operators who want local extraction uncomment OLLAMA_EXTRACTION_URL.

## Next Phase Readiness

- Phase 21 (both plans) complete: local_extractor.py built (21-01) and wired into dispatch (21-02)
- Local extraction is production-ready via env configuration
- To enable: set OLLAMA_EXTRACTION_URL=http://ollama:11434 in aictx.env and run docker compose up

---
*Phase: 21-local-huggingface-llm-phi-3-for-conversation-extraction-with-optimized-system-prompts*
*Completed: 2026-03-16*
