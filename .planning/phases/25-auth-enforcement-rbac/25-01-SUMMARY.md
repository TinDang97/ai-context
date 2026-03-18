---
phase: 25-auth-enforcement-rbac
plan: 01
subsystem: auth
tags: [rbac, jwt, postgresql, alembic, settings, gotrue]
dependency_graph:
  requires: [24-03]
  provides: [user_roles-table, custom_access_token_hook, get_required_user, require_manager, get_required_user_from_cookie, settings-jwt-enforcement]
  affects: [fastapi/dependencies/auth.py, fastapi/dependencies/settings.py, postgres/init-rbac.sql, docker-compose.yml]
tech_stack:
  added: []
  patterns: [TDD-red-green, Alembic-raw-sql-cross-schema-fk, SECURITY-DEFINER-hook, Pydantic-model_validator-fail-fast, FastAPI-Depends-chaining]
key_files:
  created:
    - fastapi/db/migrations/versions/0003_user_roles.py
    - postgres/init-rbac.sql
  modified:
    - fastapi/dependencies/auth.py
    - fastapi/dependencies/settings.py
    - docker-compose.yml
    - fastapi/tests/test_auth.py
    - fastapi/tests/test_settings.py
decisions:
  - "custom_access_token_hook in postgres/init-rbac.sql (not Alembic): SECURITY DEFINER functions and grants are infrastructure, not schema — separate file survives re-deployments cleanly"
  - "app_metadata.user_role path (not top-level user_role): consistent with Phase 24 AuthenticatedUser contract; no change to AuthenticatedUser required"
  - "get_required_user_from_cookie: not usable as Depends() for SSE — must be called inline before EventSourceResponse to raise 401 before stream starts"
  - "TestDecodeJwt updated: removed Phase 24 empty-secret backward-compat test; replaced with expired-token and valid-token tests matching Phase 25 behavior"
metrics:
  duration: "~6 minutes"
  completed: "2026-03-18T03:01:58Z"
  tasks_completed: 2
  tests_added: 20
  files_changed: 7
---

# Phase 25 Plan 01: RBAC Foundation — user_roles, custom_access_token_hook, JWT enforcement

One-liner: PostgreSQL RBAC foundation with custom_access_token_hook injecting roles into JWTs + mandatory FastAPI enforcement via get_required_user/require_manager/get_required_user_from_cookie + fail-fast Settings validator.

## What Was Built

### Task 1: Database Infrastructure + Settings Enforcement

**Alembic Migration 0003** (`fastapi/db/migrations/versions/0003_user_roles.py`):
- `revision = "0003"`, `down_revision = "0002"`
- Creates `public.user_roles` table: UUID PK, FK to `auth.users(id) ON DELETE CASCADE`, role TEXT with CHECK constraint `('agent', 'manager', 'admin')`
- Uses `op.execute()` raw SQL — Alembic ORM cannot resolve cross-schema FK (`public` → `auth`)
- Run AFTER GoTrue starts (auth.users must exist first)

**PostgreSQL Hook** (`postgres/init-rbac.sql`):
- `CREATE OR REPLACE FUNCTION public.custom_access_token_hook(event jsonb)` with `STABLE SECURITY DEFINER`
- Reads `public.user_roles`, injects role into `app_metadata.user_role` JWT claim
- Defaults to `"agent"` if no row in user_roles (safe for new users)
- Full grant set: `GRANT EXECUTE ON FUNCTION ... TO supabase_auth_admin`, `REVOKE ... FROM authenticated, anon, public`
- Mounted as `30-init-rbac.sql` (after `20-init-gotrue-roles.sql`)

**docker-compose.yml**:
- Added `./postgres/init-rbac.sql:/docker-entrypoint-initdb.d/30-init-rbac.sql:ro` to postgres volumes
- Added to supabase-auth environment:
  - `GOTRUE_HOOK_CUSTOM_ACCESS_TOKEN_ENABLED: "true"`
  - `GOTRUE_HOOK_CUSTOM_ACCESS_TOKEN_URI: "pg-functions://postgres/public/custom_access_token_hook"`

**Settings enforcement** (`fastapi/dependencies/settings.py`):
- Renamed `validate_database_url` to `validate_auth_config`
- Added: `if not self.supabase_jwt_secret: raise ValueError("SUPABASE_JWT_SECRET must be set...")`
- Phase 25 switches from "empty OK" (Phase 24) to fail-fast at startup

### Task 2: Auth Enforcement Dependencies

**auth.py additions** (`fastapi/dependencies/auth.py`):
- `get_required_user`: raises `HTTPException(401, "MISSING_TOKEN")` when creds is None; `HTTPException(401, "INVALID_TOKEN")` when JWT decode fails
- `require_manager`: chains on `get_required_user`; raises `HTTPException(403, "INSUFFICIENT_PERMISSIONS")` for roles not in `("manager", "admin")`
- `get_required_user_from_cookie`: calls `get_optional_user_from_cookie`, raises `HTTPException(401, "SSE_AUTH_REQUIRED")` on None
- Added `HTTPException` import

## Test Results

| Test Suite | Tests | Result |
|-----------|-------|--------|
| tests/test_settings.py | 8 | PASS |
| tests/test_auth.py | 39 | PASS |
| **Total** | **47** | **PASS** |

New tests added: 20 (3 settings + 17 auth enforcement)

## Decisions Made

1. **Hook in init-rbac.sql, not Alembic**: `SECURITY DEFINER` functions and grants are infrastructure steps — they survive container restarts via init scripts. Alembic downgrade would incorrectly delete them on rollback. Pattern consistent with `init-gotrue-roles.sql`.

2. **`app_metadata.user_role` claim path**: Official Supabase guide uses `{user_role}` at top level, but Phase 24's `AuthenticatedUser` already reads from `app_metadata.user_role`. Using `{app_metadata,user_role}` maintains consistency without changing existing code.

3. **`get_required_user_from_cookie` must be called inline**: SSE endpoints return `EventSourceResponse` — once the HTTP 200 response starts, `HTTPException` is silently dropped. Auth check must precede `EventSourceResponse()` construction.

4. **TestDecodeJwt updated**: The Phase 24 test `test_returns_none_when_jwt_secret_empty` was checking backward compat behavior now eliminated by Phase 25 Settings enforcement. Replaced with `test_returns_none_for_expired_token` and `test_returns_authenticated_user_for_valid_token`.

## Deviations from Plan

**1. [Rule 1 - Bug] TestDecodeJwt.test_returns_none_when_jwt_secret_empty required update**
- **Found during:** Task 1 GREEN phase
- **Issue:** Existing test set `SUPABASE_JWT_SECRET=""` and called `_decode_jwt()` directly. After adding the Settings validator, `get_settings()` inside `_decode_jwt` raised `ValidationError` before reaching the shortcircuit logic.
- **Fix:** Replaced the Phase 24 empty-secret test with Phase 25-appropriate tests covering expired token and valid token behavior via `_decode_jwt`.
- **Files modified:** `fastapi/tests/test_auth.py`
- **Commit:** c47b3fd

## Self-Check: PASSED

All created/modified files confirmed present. All task commits verified in git log.

| Check | Result |
|-------|--------|
| fastapi/db/migrations/versions/0003_user_roles.py | FOUND |
| postgres/init-rbac.sql | FOUND |
| fastapi/dependencies/auth.py | FOUND |
| fastapi/dependencies/settings.py | FOUND |
| commit 9ee8449 (RED settings tests) | FOUND |
| commit c47b3fd (Task 1 GREEN) | FOUND |
| commit 4646803 (RED auth tests) | FOUND |
| commit 41694cc (Task 2 GREEN) | FOUND |
