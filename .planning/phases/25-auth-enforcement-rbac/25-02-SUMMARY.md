---
phase: 25-auth-enforcement-rbac
plan: 02
subsystem: auth
tags: [jwt, rbac, fastapi, nextjs, middleware, sse, cookie-auth]

# Dependency graph
requires:
  - phase: 25-auth-enforcement-rbac/25-01
    provides: get_required_user, require_manager, get_required_user_from_cookie, AuthenticatedUser

provides:
  - JWT enforcement on all FastAPI dashboard endpoints via Depends(get_required_user)
  - Manager-only gate on analytics endpoints via Depends(require_manager)
  - Cookie-based SSE auth on stream endpoint via inline get_required_user_from_cookie()
  - Next.js middleware role gate for /dashboard/manager/* routes (RBAC-05)
  - Webhook and langflow callback endpoints confirmed exempt from JWT (RBAC-06)
  - 14 new integration tests covering 401/403/exemption scenarios

affects: [phase 26+, any endpoint adding new routes, SSE consumers, analytics dashboard]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Depends(get_required_user) on all agent dashboard FastAPI endpoints"
    - "Depends(require_manager) on all manager analytics FastAPI endpoints"
    - "Inline get_required_user_from_cookie(request) before EventSourceResponse for SSE"
    - "app_metadata?.user_role role check in Next.js middleware for /dashboard/manager/*"
    - "conftest.py autouse fixture: set SUPABASE_JWT_SECRET + cache_clear() per test"

key-files:
  created: []
  modified:
    - fastapi/routers/conversations.py
    - fastapi/routers/assist.py
    - fastapi/routers/analytics.py
    - fastapi/tests/conftest.py
    - fastapi/tests/test_conversations_router.py
    - fastapi/tests/test_assist_router.py
    - fastapi/tests/test_analytics_router.py
    - fastapi/tests/test_webhook_receiver.py
    - fastapi/tests/test_langflow_callback.py
    - fastapi/tests/test_conversations_cursor.py
    - fastapi/tests/test_assist_router_sse.py
    - fastapi/tests/test_e2e_validation.py
    - fastapi/tests/test_error_envelope.py
    - widget/middleware.ts

key-decisions:
  - "SSE inline auth pattern: get_required_user_from_cookie(request) called before EventSourceResponse — Depends() cannot raise HTTP 401 before SSE stream starts"
  - "autouse fixture in conftest.py clears lru_cache on get_settings() per test — prevents stale cached Settings() from test pollution"
  - "Manager route check after unauthenticated redirect, before auth-route redirect — correct RBAC-04 then RBAC-05 precedence"

patterns-established:
  - "SSE-auth-pattern: Always call get_required_user_from_cookie(request) INLINE before EventSourceResponse, never via Depends()"
  - "Test-auth-pattern: Use _make_auth_header(user_role='agent'|'manager') helper per test file; default agent for most endpoints, manager for analytics"
  - "Test-sse-pattern: Use _make_session_cookie() to provide base64url-encoded Supabase session cookie for SSE tests"

requirements-completed: [RBAC-03, RBAC-04, RBAC-05, RBAC-06, RBAC-07]

# Metrics
duration: 20min
completed: 2026-03-18
---

# Phase 25 Plan 02: Auth Enforcement RBAC Summary

**JWT enforcement applied to all dashboard endpoints: conversations/assist via get_required_user, analytics via require_manager, SSE via inline cookie auth, and Next.js middleware /dashboard/manager/* role gate**

## Performance

- **Duration:** 20 min
- **Started:** 2026-03-18T03:02:00Z
- **Completed:** 2026-03-18T03:22:23Z
- **Tasks:** 2
- **Files modified:** 14

## Accomplishments

- conversations.py and assist.py endpoints gated with `Depends(get_required_user)` — 401 on missing/invalid JWT
- analytics.py all three endpoints gated with `Depends(require_manager)` — 401 without token, 403 with agent-role token
- assist.py stream endpoint: inline `get_required_user_from_cookie(request)` before EventSourceResponse — 401 without session cookie
- widget/middleware.ts: RBAC-05 role gate added for /dashboard/manager/*, redirects non-manager to /dashboard
- 14 new integration tests covering all enforcement and exemption scenarios
- webhooks.py and langflow_callback.py confirmed unchanged (RBAC-06 exemption)

## Task Commits

Each task was committed atomically:

1. **Task 1: FastAPI router JWT enforcement + test updates** - `b40e85c` (feat)
2. **Task 2: Next.js middleware role gate** - `5f0c222` (feat)

## Files Created/Modified

- `fastapi/routers/conversations.py` - Added `Depends(get_required_user)` to list and detail endpoints
- `fastapi/routers/assist.py` - Added `Depends(get_required_user)` to context/refresh; inline cookie auth on stream
- `fastapi/routers/analytics.py` - Added `Depends(require_manager)` to all three analytics endpoints
- `fastapi/tests/conftest.py` - Added autouse fixture for SUPABASE_JWT_SECRET + get_settings cache_clear()
- `fastapi/tests/test_conversations_router.py` - Added auth headers to existing tests; added 401 tests
- `fastapi/tests/test_assist_router.py` - Added auth headers, session cookie, added 401/SSE auth tests
- `fastapi/tests/test_analytics_router.py` - Added manager auth; added 401/403/200 role enforcement tests
- `fastapi/tests/test_webhook_receiver.py` - Added RBAC-06 exemption comment
- `fastapi/tests/test_langflow_callback.py` - Added RBAC-06 exemption comment
- `fastapi/tests/test_conversations_cursor.py` - Added auth headers (Rule 1 fix)
- `fastapi/tests/test_assist_router_sse.py` - Added session cookie for SSE (Rule 1 fix)
- `fastapi/tests/test_e2e_validation.py` - Added session cookie for SSE (Rule 1 fix)
- `fastapi/tests/test_error_envelope.py` - Added auth header for 404 test (Rule 1 fix)
- `widget/middleware.ts` - Added isManagerRoute + RBAC-05 role gate block

## Decisions Made

- SSE inline auth pattern: `get_required_user_from_cookie(request)` called before `EventSourceResponse` — `Depends()` on SSE cannot raise HTTP 401 before the stream starts (established in Plan 01 research)
- `autouse` fixture in conftest.py clears `lru_cache` on `get_settings()` per test — prevents stale cached `Settings()` from test isolation issues
- Manager route check positioned after unauthenticated redirect, before auth-route redirect — correct RBAC-04 then RBAC-05 precedence order

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed collateral test failures in cursor/sse/e2e/error-envelope tests**
- **Found during:** Task 1 (after adding auth enforcement)
- **Issue:** Five test files (test_conversations_cursor.py, test_assist_router_sse.py, test_e2e_validation.py, test_error_envelope.py, test_error_envelope.py validation test) called protected endpoints without auth headers and expected 200/422 — now returning 401
- **Fix:** Added `_make_auth_header()` or `_make_session_cookie()` helpers to each file and updated endpoint calls to provide credentials
- **Files modified:** test_conversations_cursor.py, test_assist_router_sse.py, test_e2e_validation.py, test_error_envelope.py
- **Verification:** `uv run pytest tests/ -q` — 476 passed, 1 pre-existing unrelated failure (test_langflow_hardening port config)
- **Committed in:** b40e85c (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - collateral test fixes)
**Impact on plan:** All collateral fixes required for correctness — auth enforcement correctly broke tests that expected unauthenticated access to succeed. No scope creep.

## Issues Encountered

None - plan executed cleanly. The `SUPABASE_JWT_SECRET` env var requirement was handled by adding a global autouse fixture to conftest.py that sets it and clears the `lru_cache` per test, preventing test isolation issues.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Phase 25 complete: all RBAC requirements (RBAC-03 through RBAC-07) satisfied
- FastAPI dashboard endpoints fully protected with JWT/role enforcement
- Next.js middleware gates /dashboard/manager/* to manager/admin only
- v2.0 milestone requirements for auth enforcement are complete

---
*Phase: 25-auth-enforcement-rbac*
*Completed: 2026-03-18*
