---
phase: 24-auth-surface-additive
plan: 03
subsystem: auth
tags: [jwt, pyjwt, fastapi, nextjs, supabase, ssr, middleware, bearer-token, cookie-auth]

requires:
  - phase: 24-01
    provides: pyjwt dependency, Settings.supabase_jwt_secret + supabase_cookie_name fields
  - phase: 24-02
    provides: Auth UI pages (login, signup, forgot-password) that middleware now protects

provides:
  - FastAPI get_optional_user: non-enforcing JWT Bearer dependency (returns AuthenticatedUser or None)
  - FastAPI get_optional_user_from_cookie: Supabase session cookie extractor for SSE endpoints
  - FastAPI AuthenticatedUser: dataclass parsing sub, email, role, user_role, org_id from JWT
  - FastAPI _decode_jwt: HS256 validation with audience=authenticated, empty-secret shortcircuit
  - Next.js middleware.ts: @supabase/ssr route protection for /dashboard/* and /manager/*
  - 21 FastAPI unit tests + 16 middleware unit tests covering all code paths

affects: [25-auth-enforcement, future-dashboard-routes, future-sse-endpoints]

tech-stack:
  added:
    - "@supabase/ssr 0.9.0 (widget) — Next.js 15 App Router Supabase client"
    - "@supabase/supabase-js 2.99.2 (widget) — Supabase base client"
  patterns:
    - "Non-enforcing JWT dependency pattern: get_optional_user returns None instead of raising HTTPException"
    - "HTTPBearer(auto_error=False) for FastAPI optional Bearer auth"
    - "vi.hoisted() for vitest mock factories that reference outer variables"
    - "Supabase cookie base64url JSON decode with plain JSON fallback"

key-files:
  created:
    - fastapi/dependencies/auth.py
    - fastapi/tests/test_auth.py
    - widget/middleware.ts
    - widget/__tests__/middleware.test.ts
  modified:
    - widget/package.json (added @supabase/ssr + @supabase/supabase-js)

key-decisions:
  - "get_optional_user uses HTTPBearer(auto_error=False) — FastAPI never auto-rejects missing Bearer tokens in Phase 24"
  - "_decode_jwt returns None when supabase_jwt_secret is empty string — zero-config backward compatibility"
  - "middleware.ts skips Supabase entirely when NEXT_PUBLIC_SUPABASE_URL not set — backward compatible"
  - "middleware.ts uses getUser() not getSession() — server-side GoTrue validation (Pitfall 5 from research)"
  - "vi.hoisted() required for vitest mock vars referenced inside vi.mock() factories"
  - "get_optional_user_from_cookie tries base64url decode first, falls back to plain JSON — handles both production and dev cookie formats"

patterns-established:
  - "Phase 24 auth contract: every dependency returns Optional[AuthenticatedUser], never raises HTTPException"
  - "Phase 25 will switch to get_current_user (mandatory enforcement via 401 HTTPException)"
  - "FastAPI auth dependencies live in fastapi/dependencies/auth.py — import pattern: from dependencies.auth import get_optional_user, AuthenticatedUser"
  - "Next.js middleware at widget root (next to package.json) — matches all routes except static assets via config.matcher"

requirements-completed: [AUTH-01, AUTH-02, AUTH-03, AUTH-04, AUTH-05, AUTH-06, AUTH-07, AUTH-08]

duration: 10min
completed: 2026-03-18
---

# Phase 24 Plan 03: JWT Plumbing End-to-End Summary

**PyJWT HS256 FastAPI optional auth dependency + @supabase/ssr Next.js middleware protecting /dashboard and /manager routes with 37 unit tests covering all auth code paths**

## Performance

- **Duration:** ~10 min
- **Started:** 2026-03-18T02:21:00Z
- **Completed:** 2026-03-18T02:31:52Z
- **Tasks:** 2
- **Files modified:** 4 created, 1 modified (package.json)

## Accomplishments

- FastAPI `AuthenticatedUser` dataclass parses sub, email, role, user_role (from app_metadata), org_id from Supabase HS256 JWT payload
- `get_optional_user` accepts Bearer tokens, decodes via PyJWT with audience=authenticated, returns None on any failure — never raises HTTPException
- `get_optional_user_from_cookie` reads Supabase session cookie by configurable name, decodes base64url JSON to extract access_token
- `_decode_jwt` shortcircuits to None when supabase_jwt_secret is empty (backward compatible for deployments without auth)
- 21 FastAPI unit tests covering: missing/valid/expired/wrong-secret/wrong-audience/malformed JWT, AuthenticatedUser claim parsing, cookie absent/valid-base64url/plain-json/invalid/expired/custom-name
- Next.js middleware.ts at widget root using @supabase/ssr createServerClient + getUser() for server-side GoTrue validation
- Middleware redirects unauthenticated /dashboard/* and /manager/* to /login?next=<path>
- Middleware redirects authenticated users from /login, /signup, /forgot-password to /dashboard
- Middleware skips entirely when NEXT_PUBLIC_SUPABASE_URL not set (backward compatible)
- 16 middleware unit tests with vi.hoisted() pattern for proper vitest mock hoisting

## Task Commits

Each task was committed atomically:

1. **Task 1: FastAPI auth dependency** - `e91b0de` (feat) — TDD: 21 tests RED then GREEN
2. **Task 2: Next.js middleware** - `cb75c8d` (feat) — middleware.ts + 16 tests

## Files Created/Modified

- `fastapi/dependencies/auth.py` — AuthenticatedUser, _decode_jwt, get_optional_user, get_optional_user_from_cookie
- `fastapi/tests/test_auth.py` — 21 unit tests for all auth code paths
- `widget/middleware.ts` — @supabase/ssr route protection middleware at widget root
- `widget/__tests__/middleware.test.ts` — 16 unit tests with vi.hoisted() mock pattern
- `widget/package.json` — added @supabase/ssr 0.9.0 + @supabase/supabase-js 2.99.2

## Decisions Made

- `HTTPBearer(auto_error=False)`: FastAPI's default is to raise 403 if Authorization header absent. auto_error=False disables this so get_optional_user receives None instead.
- `_decode_jwt` empty-secret shortcircuit: PyJWT would raise `InvalidKeyError` for empty secret. Explicit check returns None before attempting decode.
- `vi.hoisted()`: vitest hoists `vi.mock()` calls to top of file but the factory closures run before variable declarations. Must use `vi.hoisted()` to declare mock functions in a way that's available when factories execute.
- `getUser()` not `getSession()`: `getSession()` reads cookies without network validation — a forged token passes. `getUser()` calls GoTrue /auth/v1/user to validate server-side. Required for security.

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

- **vitest hoisting**: `vi.mock()` factory for `next/server` referenced `mockNextResponse` before initialization, causing `ReferenceError`. Fixed by using `vi.hoisted()` to declare all mock functions before mock factories run.
- **Pre-existing test failures**: DegradedBanner.test.tsx (2 failures) and AssistPanel.test.tsx (1 failure) exist before this plan — text matcher fails because component text changed. These are out-of-scope pre-existing failures, documented in deferred-items.

## User Setup Required

None - no external service configuration required beyond what 24-01 already established (SUPABASE_JWT_SECRET env var).

## Next Phase Readiness

- Phase 25 (auth enforcement) can now switch from `get_optional_user` to `get_current_user` by raising 401 instead of returning None
- Auth surface is complete: GoTrue issues JWTs (24-01), UI lets users log in (24-02), middleware protects routes (24-03), FastAPI has decode infrastructure (24-03)
- Zero breakage to existing API endpoints — all are still callable without JWT

## Self-Check: PASSED

- [x] `fastapi/dependencies/auth.py` — FOUND
- [x] `fastapi/tests/test_auth.py` — FOUND
- [x] `widget/middleware.ts` — FOUND
- [x] `widget/__tests__/middleware.test.ts` — FOUND
- [x] `.planning/phases/24-auth-surface-additive/24-03-SUMMARY.md` — FOUND
- [x] Commit `e91b0de` (Task 1) — FOUND
- [x] Commit `cb75c8d` (Task 2) — FOUND

---
*Phase: 24-auth-surface-additive*
*Completed: 2026-03-18*
