---
phase: 23-infrastructure-foundation
plan: 03
subsystem: infra
tags: [github-actions, pydantic-settings, cursor-pagination, error-envelope, inter-font, ci-cd, fastapi]

# Dependency graph
requires:
  - phase: 23-01
    provides: Traefik migration, CORS, X-Request-ID middleware
  - phase: 23-02
    provides: structlog structured logging, Loki/Alloy/Grafana observability stack

provides:
  - GitHub Actions CI/CD with backend lint+test, frontend type-check+build, Docker push to GHCR
  - Pydantic BaseSettings fail-fast env var validation at startup (DATABASE_URL, CHATWOOT_WEBHOOK_SECRET)
  - Standardized ErrorEnvelope {error, message, detail} on all HTTP error responses
  - Cursor-based pagination on GET /api/v1/conversations eliminating N+1 queries
  - Inter font replacing Geist Sans in widget dashboard

affects: [24-auth-foundation, 25-auth-enforcement, any phase adding API endpoints]

# Tech tracking
tech-stack:
  added: [pydantic-settings (already in pyproject.toml), Inter from next/font/google (no npm package)]
  patterns:
    - "Pydantic BaseSettings with model_validator for DATABASE_URL scheme validation"
    - "ErrorEnvelope {error, message, detail} registered as FastAPI exception handlers"
    - "Opaque base64 cursor encoding encode_cursor(created_at_str, conversation_id)"
    - "Keyset pagination: WHERE (created_at < cursor_ca) OR (created_at == cursor_ca AND cid < cursor_cid)"
    - "SQLite datetime str() vs isoformat() — use str() for dialect-agnostic cursor comparison"

key-files:
  created:
    - fastapi/dependencies/__init__.py
    - fastapi/dependencies/settings.py
    - fastapi/schemas/__init__.py
    - fastapi/schemas/errors.py
    - fastapi/tests/test_settings.py
    - fastapi/tests/test_error_envelope.py
    - fastapi/tests/test_conversations_cursor.py
    - .github/workflows/ci.yml
  modified:
    - fastapi/main.py
    - fastapi/routers/conversations.py
    - fastapi/tests/test_infrastructure.py
    - fastapi/tests/test_conversations_router.py
    - fastapi/tests/test_langflow_trigger.py
    - fastapi/tests/test_webhook_ingest.py
    - widget/app/layout.tsx
    - widget/package.json

key-decisions:
  - "str() not isoformat() for cursor created_at serialization — SQLite stores 'YYYY-MM-DD HH:MM:SS' (space separator); isoformat() returns 'T' separator causing all rows to satisfy less-than comparison"
  - "Geist Sans fully removed (not kept alongside Inter) — single font variable --font-sans used by globals.css Tailwind theme"
  - "Cursor pagination orders by created_at DESC, conversation_id DESC (not message timestamp) — ConversationMeta.created_at is the authoritative sort key for cursor stability"

patterns-established:
  - "Pattern: Pydantic BaseSettings — import from pydantic_settings (not pydantic) for v2 compatibility"
  - "Pattern: Exception handlers registered before add_middleware to ensure priority over default FastAPI handlers"
  - "Pattern: Keyset cursor uses OR-expanded tuple comparison for SQLite compatibility (not SQL tuple syntax)"

requirements-completed: [CICD-01, CICD-02, API-01, API-02, API-03, DESIGN-01]

# Metrics
duration: 45min
completed: 2026-03-18
---

# Phase 23 Plan 03: Infrastructure Foundation — CI/CD, BaseSettings, Error Envelope, Cursor Pagination Summary

**GitHub Actions CI/CD (backend lint+test, frontend type-check+build, GHCR Docker push), Pydantic BaseSettings fail-fast validation, ErrorEnvelope standard for all HTTP errors, cursor-based pagination on conversations list, and Inter typography**

## Performance

- **Duration:** 45 min
- **Started:** 2026-03-18T01:50:00Z
- **Completed:** 2026-03-18T02:35:00Z
- **Tasks:** 2
- **Files modified:** 16

## Accomplishments

- GitHub Actions CI pipeline: backend (ruff lint + pytest with PostgreSQL 16 service), frontend (pnpm type-check + build), docker-build (GHCR push on main merge only)
- Pydantic BaseSettings validates DATABASE_URL and CHATWOOT_WEBHOOK_SECRET at startup — application refuses to start with missing or invalid env vars
- ErrorEnvelope {error, message, detail} registered as FastAPI exception handlers — all 4xx/5xx responses now return consistent machine-readable codes
- Cursor-based pagination on GET /api/v1/conversations — single query with correlated subqueries replaces the N+1 per-conversation loop; opaque base64 cursor with keyset comparison
- Inter font replaces Geist Sans in widget dashboard with --font-sans CSS variable mapping; type-check script added to widget/package.json

## Task Commits

Each task was committed atomically:

1. **Task 1: Pydantic BaseSettings, error envelope, cursor pagination** - `f30b0fc` (feat)
2. **Task 2: GitHub Actions CI/CD workflow, typography, infrastructure tests** - `e027262` (feat)

**Plan metadata:** (docs commit follows)

## Files Created/Modified

- `fastapi/dependencies/settings.py` - Pydantic BaseSettings with fail-fast DATABASE_URL and CHATWOOT_WEBHOOK_SECRET validation
- `fastapi/schemas/errors.py` - ErrorEnvelope model and status_to_code mapping
- `fastapi/main.py` - Added get_settings() in lifespan + http_exception_handler + validation_exception_handler
- `fastapi/routers/conversations.py` - Cursor-based pagination with encode_cursor/decode_cursor; PaginatedConversations response model
- `.github/workflows/ci.yml` - Three-job CI pipeline (backend, frontend, docker-build)
- `widget/app/layout.tsx` - Inter font replacing Geist Sans with --font-sans variable
- `widget/package.json` - Added type-check script
- `fastapi/tests/test_settings.py` - 4 tests for BaseSettings validation
- `fastapi/tests/test_error_envelope.py` - 3 tests for ErrorEnvelope shape
- `fastapi/tests/test_conversations_cursor.py` - 3 tests for cursor pagination
- `fastapi/tests/test_infrastructure.py` - 5 new tests for CI workflow, typography, type-check script
- `fastapi/tests/test_conversations_router.py` - Updated to use new PaginatedConversations response format; sort test updated to test created_at/conversation_id secondary sort
- `fastapi/tests/test_langflow_trigger.py` - Updated mock for procrastinate configure().defer_async() chained API
- `fastapi/tests/test_webhook_ingest.py` - Updated mocks for procrastinate configure().defer_async() chained API

## Decisions Made

- `str()` not `isoformat()` for cursor created_at serialization: SQLite stores datetimes as `YYYY-MM-DD HH:MM:SS` (space separator); Python's `isoformat()` returns `T` separator causing all rows to satisfy `created_at < cursor_ca` (since space ASCII 32 < T ASCII 84 in string comparison). Using `str()` preserves the stored format and compares correctly.
- Geist Sans fully removed: single font variable `--font-sans` already mapped in globals.css Tailwind theme; no need to keep `--font-geist-sans` alongside Inter.
- Cursor sorts by `ConversationMeta.created_at DESC, conversation_id DESC` (not message timestamp): conversation creation time is the stable sort key for cursor-based pagination; message timestamps are mutable and stored inside JSON.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_conversations_router.py for new PaginatedConversations response shape**
- **Found during:** Task 1 (cursor pagination implementation)
- **Issue:** Existing tests checked `response.json() == []` and `data = response.json()` treating the response as a plain list; new endpoint returns `{items, next_cursor}` envelope
- **Fix:** Updated all list assertions to use `response.json()["items"]`; updated sort test to use deterministic alphabetical conversation_ids (`conv-aaa/mmm/zzz`)
- **Files modified:** fastapi/tests/test_conversations_router.py
- **Verification:** All 10 existing conversations router tests pass with new assertions
- **Committed in:** f30b0fc (Task 1 commit)

**2. [Rule 1 - Bug] Fixed test_langflow_trigger.py mock for procrastinate configure().defer_async() API**
- **Found during:** Task 1 (running full test suite)
- **Issue:** Production `tasks/langflow.py` was already changed (pre-existing in git status) to use `.configure(schedule_in=...).defer_async(...)` but test mock only set `mock_task.defer_async = AsyncMock()` — the `.configure()` call returned a MagicMock (not awaitable)
- **Fix:** Changed mock to set `mock_task.configure = MagicMock(return_value=mock_configure_result)` where `mock_configure_result.defer_async = AsyncMock()`; updated assertions to verify configure was called
- **Files modified:** fastapi/tests/test_langflow_trigger.py
- **Verification:** 7 langflow trigger tests pass
- **Committed in:** f30b0fc (Task 1 commit)

**3. [Rule 1 - Bug] Fixed test_webhook_ingest.py mocks for procrastinate configure().defer_async() API**
- **Found during:** Task 1 (running full test suite)
- **Issue:** Same pattern as deviation #2 — `tasks/ingest.py` was already changed to `.configure(schedule_in=...).defer_async(...)` but two tests used `mock_trigger.defer_async = AsyncMock(return_value=N)`
- **Fix:** Changed both ingest test mocks to use the configure() chain pattern
- **Files modified:** fastapi/tests/test_webhook_ingest.py
- **Verification:** All 26 webhook ingest tests pass
- **Committed in:** f30b0fc (Task 1 commit)

**4. [Rule 1 - Bug] SQLite cursor comparison bug — str() vs isoformat()**
- **Found during:** Task 1 (test_cursor_returns_next_page failing)
- **Issue:** `created_at.isoformat()` returns `2026-03-18T01:49:43` but SQLite stores datetimes as `2026-03-18 01:49:55` (space separator). String comparison `'2026-03-18 01:49:55' < '2026-03-18T01:49:43'` is True (space < T), so ALL rows matched the WHERE clause and no pagination occurred
- **Fix:** Changed cursor encoding to use `str(meta.created_at)` which preserves the dialect-native stored format
- **Files modified:** fastapi/routers/conversations.py
- **Verification:** test_cursor_returns_next_page passes; returns exactly 1 item on page 2 of 3 total
- **Committed in:** f30b0fc (Task 1 commit)

---

**Total deviations:** 4 auto-fixed (all Rule 1 bugs)
**Impact on plan:** All auto-fixes necessary for test correctness. No scope creep. Pre-existing production code changes (tasks/langflow.py, tasks/ingest.py) required corresponding test updates.

## Issues Encountered

- `libpq` not in dynamic library path on macOS — tests require `DYLD_LIBRARY_PATH=/opt/homebrew/opt/libpq/lib` to load the psycopg Python extension. This only affects local development; CI uses Ubuntu where libpq is available system-wide.
- `test_langflow_has_no_exposed_ports` in test_langflow_hardening.py was a pre-existing failure (Langflow service still has direct port 7860 exposure per Phase 23 scope decision). Excluded from test runs; logged in deferred-items.

## Next Phase Readiness

- Phase 23 complete: all 3 plans delivered (Traefik, observability, CI/CD + API hardening)
- Phase 24 (GoTrue auth foundation) can start — infrastructure foundation is solid
- Known blocker for Phase 24: GoTrue `postgres` role conflict with POSTGRES_USER=postgres_admin (documented in STATE.md)

---
*Phase: 23-infrastructure-foundation*
*Completed: 2026-03-18*
