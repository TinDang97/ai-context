---
phase: 05-crm-enrichment
plan: 02
subsystem: api
tags: [twenty-crm, celery, httpx, extraction, crm-dispatch, provisioning]

# Dependency graph
requires:
  - phase: 05-crm-enrichment-01
    provides: enrich_crm_contact Celery task on crm queue, celery_app.py routing
  - phase: 02-ingestion-pipeline
    provides: extraction.py pattern — asyncio.run() bridge, profile upsert

provides:
  - CRM enrichment trigger in extraction pipeline (text and voice channels)
  - provision_crm_fields.py idempotent script for Twenty Person custom fields

affects: []

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "CRM dispatch after session.commit() in try/except — failure logged, extraction never fails"
    - "patch tasks.extraction.celery for unit tests — celery is module-level import, not local"

key-files:
  created:
    - fastapi/scripts/provision_crm_fields.py
  modified:
    - fastapi/tasks/extraction.py
    - fastapi/tests/test_extraction.py

key-decisions:
  - "Patch tasks.extraction.celery (not celery_app.celery) for test isolation — celery is imported at module load time via 'from celery_app import celery', so tests must patch the name in the consuming module"
  - "try/except wraps send_task call — CRM dispatch is fire-and-forget; profile already committed before dispatch attempt"
  - "provision_crm_fields.py uses httpx.AsyncClient + asyncio.run() consistent with rest of codebase async patterns"
  - "404 on POST /rest/metadata/fields logged as warning with manual instructions — Twenty version compatibility guard"

patterns-established:
  - "CRM dispatch pattern: after session.commit() + success log, wrap send_task in try/except with logger.warning on failure"
  - "Test isolation for module-level imports: patch the attribute on the importing module, not the source module"

requirements-completed: [CRM-01, CRM-03]

# Metrics
duration: 5min
completed: 2026-03-13
---

# Phase 05 Plan 02: CRM Enrichment Trigger and Provisioning Script Summary

**CRM dispatch wired into text and voice extraction tasks via celery.send_task after upsert commit, with idempotent provision_crm_fields.py for Twenty Person custom fields**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-13T01:55:39Z
- **Completed:** 2026-03-13T02:00:04Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments
- `_run_extraction` and `_run_voice_extraction` both dispatch `enrich_crm_contact` to the crm queue after successful upsert commit, wrapped in try/except so CRM failures never cause extraction failures
- 3 new TDD tests: dispatch verification (text), failure isolation (text), dispatch verification (voice) — all pass, 143 total tests green
- `provision_crm_fields.py` provisions 4 custom fields on Twenty Person object (chatwootConversationUrl, inferredTier, lastSentiment, lastIssueCategory), idempotent, guards on missing TWENTY_API_KEY, handles 404 with manual instructions

## Task Commits

Each task was committed atomically:

1. **Task 1 (RED): Failing CRM dispatch tests** - `c60f112` (test)
2. **Task 1 (GREEN): Wire CRM dispatch into extraction** - `0356e5f` (feat)
3. **Task 2: Custom field provisioning script** - `dedf4a4` (feat)

_Note: TDD task has separate RED (test) and GREEN (feat) commits_

## Files Created/Modified
- `fastapi/tasks/extraction.py` - Added CRM send_task dispatch after upsert in both _run_extraction and _run_voice_extraction
- `fastapi/tests/test_extraction.py` - Added 3 CRM dispatch tests (dispatch verified, failure isolation, voice dispatch)
- `fastapi/scripts/provision_crm_fields.py` - Idempotent provisioning script for 4 Twenty Person custom fields

## Decisions Made
- Patch `tasks.extraction.celery` not `celery_app.celery` for test isolation — celery is a module-level import via `from celery_app import celery`; patching the source module has no effect on the already-bound name in the consuming module
- 404 guard on `POST /rest/metadata/fields` with manual instructions — Twenty CRM metadata API behavior varies by version; graceful degradation preferred over hard failure

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
- Test isolation: initial patch target `tasks.extraction.run_extraction_flow` failed because `run_extraction_flow` is imported inside the function body (local import), not at module level. Fixed by patching at the service module level (`services.langflow_client.run_extraction_flow`) and by using `tasks.extraction.celery` for the celery mock. No code changes needed — test-only adjustment.

## User Setup Required
**External services require manual configuration before CRM enrichment writes to Twenty.**

Configure in `fastapi.env`:
- `TWENTY_API_URL` — URL of the Twenty CRM server (e.g., `http://twenty-server:3000`)
- `TWENTY_API_KEY` — Twenty API key from Twenty Settings > API Keys

Provision custom fields before first use:
```bash
uv run python scripts/provision_crm_fields.py
```

## Next Phase Readiness
- CRM enrichment pipeline is fully wired: extraction -> dispatch -> enrich_crm_contact -> Twenty CRM
- Phase 05 is complete: CRM client, task, queue isolation, extraction trigger, and provisioning script all delivered
- Twenty instance must have TWENTY_API_KEY set and custom fields provisioned for live enrichment to work

## Self-Check: PASSED

All files and commits verified present.

---
*Phase: 05-crm-enrichment*
*Completed: 2026-03-13*
