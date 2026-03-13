---
phase: 05-crm-enrichment
plan: 01
subsystem: api
tags: [twenty-crm, celery, redis, httpx, deduplication, background-tasks]

# Dependency graph
requires:
  - phase: 02-ingestion-pipeline
    provides: CustomerProfile DB model and extraction Celery task pattern
  - phase: 03-agent-assist-pipeline
    provides: Celery asyncio.run() bridge pattern, queue isolation pattern

provides:
  - Twenty CRM REST client (find_twenty_person_by_email, patch_twenty_person, _infer_tier)
  - enrich_crm_contact Celery task on crm queue with Redis dedup and graceful skip
  - fastapi-crm-worker Docker service isolated to crm queue
  - celery_app.py routing for tasks.crm.*

affects: [06-project-proposal]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "json.dumps for Twenty REST filter params (not f-string interpolation)"
    - "TWENTY_API_KEY guard clause at task entry — empty key = silent skip"
    - "Redis dedup key crm:enriched:{conversation_id} with 24h TTL for idempotent CRM writes"

key-files:
  created:
    - fastapi/services/crm_client.py
    - fastapi/tasks/crm.py
    - fastapi/tests/test_crm_client.py
    - fastapi/tests/test_crm_task.py
  modified:
    - fastapi/celery_app.py
    - docker-compose.yml
    - fastapi.env.example

key-decisions:
  - "json.dumps for Twenty REST filter params (not f-string) — correct URL encoding per REST spec"
  - "TWENTY_API_KEY guard at task entry — empty key skips silently, CRM enrichment optional"
  - "Redis dedup key crm:enriched:{conversation_id} with 24h TTL — prevents double CRM writes on Celery retry"
  - "fastapi-crm-worker uses -c 2 concurrency (vs -c 4 for assist/extraction) — CRM writes are not latency-sensitive"
  - "patch_twenty_person reads CHATWOOT_BASE_URL at call-time via os.environ.get() — env value can change per deployment without reimport"

patterns-established:
  - "CRM client pattern: guard clause for missing API key, json.dumps filter, response.raise_for_status()"
  - "Task isolation: dedicated crm queue + separate Docker worker service so CRM writes cannot starve real-time assist pipeline"

requirements-completed: [CRM-01, CRM-02, CRM-03]

# Metrics
duration: 3min
completed: 2026-03-13
---

# Phase 05 Plan 01: CRM Enrichment Summary

**Twenty CRM REST client with enrich_crm_contact Celery task on isolated crm queue, Redis dedup (crm:enriched:{id}, 24h TTL), and fastapi-crm-worker Docker service**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-13T01:51:26Z
- **Completed:** 2026-03-13T01:54:38Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments
- Twenty CRM REST client with find_twenty_person_by_email (json.dumps filter, email guard), patch_twenty_person (name split, conversation URL, enriched attributes), _infer_tier (new/regular/enterprise)
- enrich_crm_contact Celery task on crm queue: TWENTY_API_KEY guard, Redis dedup, DB lookup, exponential backoff retry on HTTPStatusError
- Infrastructure: celery_app.py crm routing, fastapi-crm-worker Docker service (-c 2), TWENTY_API_URL/TWENTY_API_KEY/CHATWOOT_BASE_URL in fastapi.env.example
- 16 unit tests covering all behaviors (10 client + 6 task), full suite 140 passed

## Task Commits

Each task was committed atomically:

1. **Task 1 (RED): TDD tests for CRM client and task** - `2821436` (test)
2. **Task 1 (GREEN): CRM client and enrich_crm_contact task** - `b4f26b7` (feat)
3. **Task 2: Infrastructure wiring** - `d9132ef` (feat)

_Note: TDD task has separate RED (test) and GREEN (feat) commits_

## Files Created/Modified
- `fastapi/services/crm_client.py` - Twenty REST API client: find_twenty_person_by_email, patch_twenty_person, _infer_tier
- `fastapi/tasks/crm.py` - Celery enrich_crm_contact task on crm queue with Redis dedup and graceful skip
- `fastapi/tests/test_crm_client.py` - 10 unit tests for CRM client (mock httpx)
- `fastapi/tests/test_crm_task.py` - 6 unit tests for CRM task (mock crm_client, fakeredis, aiosqlite)
- `fastapi/celery_app.py` - Added tasks.crm to include + tasks.crm.* routing to crm queue
- `docker-compose.yml` - Added fastapi-crm-worker service (crm queue, -c 2 concurrency)
- `fastapi.env.example` - Added TWENTY_API_URL, TWENTY_API_KEY, CHATWOOT_BASE_URL

## Decisions Made
- json.dumps for Twenty REST filter params (not f-string) — correct URL encoding per research Pattern 3
- TWENTY_API_KEY guard at task entry — empty key skips silently; CRM enrichment is optional, not blocking
- Redis dedup key crm:enriched:{conversation_id} with 24h TTL — prevents double CRM writes on Celery retry, self-expiring
- fastapi-crm-worker uses -c 2 concurrency (vs -c 4 for assist/extraction) — CRM writes not latency-sensitive, lower resource cost
- patch_twenty_person reads CHATWOOT_BASE_URL at call-time via os.environ.get() — env value respected per call without module reimport

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None - all tests passed on first implementation run.

## User Setup Required
**External service requires manual configuration before CRM enrichment will write to Twenty.**

Configure in `fastapi.env`:
- `TWENTY_API_URL` — URL of the Twenty CRM server (e.g., `http://twenty-server:3000`)
- `TWENTY_API_KEY` — Twenty API key from Twenty Settings > API Keys
- `CHATWOOT_BASE_URL` — Base URL for Chatwoot conversation links (e.g., `http://yourdomain.com/chatwoot`)

If `TWENTY_API_KEY` is empty, the CRM enrichment task silently skips — no errors, no writes.

## Next Phase Readiness
- CRM enrichment infrastructure is complete and ready
- enrich_crm_contact task must be dispatched from tasks/extraction.py after successful upsert (Pattern 1 from research — not yet wired in this plan)
- Twenty custom fields (chatwootConversationUrl, inferredTier, lastSentiment, lastIssueCategory) must be provisioned on the Twenty Person object before first use — use `fastapi/scripts/provision_crm_fields.py` (provisioning script is out of scope for this plan per plan spec)

---
*Phase: 05-crm-enrichment*
*Completed: 2026-03-13*
