---
phase: 24-auth-surface-additive
plan: "01"
subsystem: auth
tags: [gotrue, supabase, postgresql, alembic, pyjwt, docker, traefik, jwt]

# Dependency graph
requires:
  - phase: 23-infrastructure-foundation
    provides: "Traefik reverse proxy with sec-headers middleware; PostgreSQL on pgvector/pgvector:pg16"

provides:
  - GoTrue supabase/auth:v2.184.0 service definition in docker-compose.yml with Traefik /auth/v1 routing
  - postgres/init-gotrue-roles.sql with 6 idempotent GoTrue roles (postgres, supabase_auth_admin, authenticator, anon, authenticated, service_role)
  - Alembic env.py restricted to public schema via _include_name filter — auth.* tables invisible to autogenerate
  - pyjwt[crypto]>=2.12.0 added to fastapi dependencies
  - Settings.supabase_jwt_secret and Settings.supabase_cookie_name fields (non-enforcing defaults)
  - aictx.env.example auth section documenting all GoTrue/SMTP/OAuth env vars

affects:
  - 24-02-auth-ui-pages
  - 24-03-nextjs-middleware-fastapi-optional-user

# Tech tracking
tech-stack:
  added:
    - "pyjwt[crypto] 2.12.1 — HS256 JWT decode for FastAPI; replaces abandoned python-jose"
    - "supabase/auth:v2.184.0 — GoTrue auth server Docker image"
  patterns:
    - "GoTrue direct (no Kong) — Traefik routes /auth/v1/* directly to GoTrue container on port 9999"
    - "PostgreSQL role pre-flight — idempotent DO $$ IF NOT EXISTS role creation before GoTrue starts"
    - "Alembic include_name filter — restrict autogenerate to public schema, prevent auth.* table drops"
    - "Non-enforcing auth defaults — supabase_jwt_secret='' means existing deployments continue working"

key-files:
  created:
    - postgres/init-gotrue-roles.sql
    - fastapi/tests/test_alembic_restriction.py
  modified:
    - docker-compose.yml
    - fastapi/db/migrations/env.py
    - fastapi/dependencies/settings.py
    - fastapi/pyproject.toml
    - fastapi/uv.lock
    - aictx.env.example
    - fastapi/tests/test_settings.py

key-decisions:
  - "GoTrue direct routing via Traefik PathPrefix(/auth/v1) — no Kong needed without PostgREST"
  - "postgres superuser alias role created via init SQL — GoTrue migrations hardcode 'postgres' role; our container uses POSTGRES_USER=postgres_admin"
  - "pyjwt[crypto] not python-jose — python-jose has CVE-2022-29217 and is abandoned"
  - "pgjwt extension NOT installed — not required for standalone GoTrue without PostgREST (GoTrue signs JWTs in Go)"
  - "GOTRUE_MAILER_AUTOCONFIRM defaults to true in dev — avoids SMTP requirement for initial testing"
  - "supabase_jwt_secret defaults to empty string — additive Phase 24; Phase 25 enforces non-empty"

patterns-established:
  - "Pattern: PostgreSQL init scripts ordered with numeric prefixes (10-, 20-) for explicit execution order"
  - "Pattern: Alembic _include_name filter tests the logic in test file directly (env.py top-level code calls Alembic context at import time, making direct import non-trivial)"

requirements-completed: [AUTH-01, AUTH-02, AUTH-03, AUTH-04, AUTH-05, AUTH-06, AUTH-07, AUTH-08]

# Metrics
duration: 22min
completed: 2026-03-18
---

# Phase 24 Plan 01: GoTrue Auth Prerequisites Summary

**GoTrue supabase/auth:v2.184.0 container wired to PostgreSQL with 6 idempotent roles, Traefik /auth/v1 routing, Alembic restricted to public schema, and pyjwt[crypto] + Settings auth fields added non-enforcing**

## Performance

- **Duration:** 22 min
- **Started:** 2026-03-18T02:00:00Z
- **Completed:** 2026-03-18T02:22:51Z
- **Tasks:** 2
- **Files modified:** 8

## Accomplishments

- GoTrue v2.184.0 service definition in docker-compose.yml with full env var set (JWT, SMTP, MFA TOTP, OAuth defaults-off, rate limits, refresh token rotation), Traefik labels routing `Host(\`${DOMAIN}\`) && PathPrefix(\`/auth/v1\`)`, depends_on postgres service_healthy
- PostgreSQL init script creates all 6 GoTrue required roles idempotently using DO $$ IF NOT EXISTS blocks; postgres superuser alias solves POSTGRES_USER=postgres_admin vs GoTrue hardcoded "postgres" role conflict
- Alembic `_include_name` filter added to env.py restricts autogenerate reflection to public schema only — auth.* tables are invisible, preventing DROP migration generation
- pyjwt[crypto] 2.12.1 in pyproject.toml + uv.lock; Settings class extended with `supabase_jwt_secret: str = ""` and `supabase_cookie_name: str = "sb-localhost-auth-token"` (non-enforcing defaults)

## Task Commits

Each task was committed atomically:

1. **Task 1: GoTrue PostgreSQL prerequisites + Docker Compose service + Alembic schema restriction** - `c8c88fc` (feat)
2. **Task 2: Settings + env vars + PyJWT dependency** - `0c09fe1` (feat)

**Plan metadata:** (created with this summary — see final commit)

_Note: Task 1 used TDD approach — test file defines _include_name logic inline for isolation from Alembic context dependencies._

## Files Created/Modified

- `postgres/init-gotrue-roles.sql` - Idempotent SQL creating all 6 GoTrue required roles with role grants
- `docker-compose.yml` - Added supabase-auth service; postgres volumes renamed to 10-/20- prefixed ordering
- `fastapi/db/migrations/env.py` - Added `_include_name` filter function + `include_schemas=True`, `include_name=_include_name` in both context.configure() calls
- `fastapi/tests/test_alembic_restriction.py` - 6 unit tests for schema restriction filter logic (public, auth, None, table types, other schemas)
- `fastapi/dependencies/settings.py` - Added `supabase_jwt_secret: str = ""` and `supabase_cookie_name: str = "sb-localhost-auth-token"`
- `fastapi/pyproject.toml` - Added `pyjwt[crypto]>=2.12.0`
- `fastapi/uv.lock` - Updated with pyjwt v2.12.1 resolved
- `aictx.env.example` - Added auth section: SUPABASE_JWT_SECRET, SUPABASE_COOKIE_NAME, SMTP vars, GoTrue container vars, OAuth vars
- `fastapi/tests/test_settings.py` - Added `test_auth_settings_defaults` and `test_auth_settings_configurable`

## Decisions Made

- **postgres role alias:** GoTrue migration SQL files hardcode "postgres" role. Our PostgreSQL container uses `POSTGRES_USER=postgres_admin`. Resolution: create a `postgres SUPERUSER LOGIN` role alias via init SQL. This is idempotent and non-destructive.
- **pgjwt NOT installed:** Research confirmed pgjwt is only needed for PostgREST's `auth.jwt()` PostgreSQL function. Since PostgREST is not in this stack, pgjwt is unnecessary. `pgvector/pgvector:pg16` continues as-is.
- **GOTRUE_MAILER_AUTOCONFIRM defaulted to true:** Development convenience — avoids SMTP provider requirement during initial GoTrue testing. Production operators override with `GOTRUE_MAILER_AUTOCONFIRM=false`.
- **Test isolation approach:** `_include_name` is tested by copying the function into the test file rather than importing from env.py. Direct import fails because env.py calls `context.is_offline_mode()` at module top level, which requires active Alembic context.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- **conftest.py import chain:** Running pytest normally triggers conftest.py importing `main.py → procrastinate → psycopg → libpq` which fails on this macOS dev machine without libpq installed. Used `--noconftest` flag for test_alembic_restriction.py and test_settings.py since those tests have no fixture dependencies. This is a pre-existing issue unrelated to this plan's changes.

## User Setup Required

**External services require manual configuration before GoTrue can start:**

Before running `docker compose up supabase-auth`, operators must:

1. **PostgreSQL role passwords** — Replace `CHANGEME_*` placeholders in `postgres/init-gotrue-roles.sql` with actual passwords, OR set them as env vars and template the SQL file. Key vars:
   - `AUTH_DB_PASSWORD` — password for `supabase_auth_admin` role (matches `DATABASE_URL` in docker-compose.yml)
   - `POSTGRES_ROLE_PASSWORD` — password for `postgres` superuser alias
   - `AUTHENTICATOR_PASSWORD` — password for `authenticator` role

2. **JWT Secret** — Set `SUPABASE_JWT_SECRET` to a 32+ character random string:
   ```bash
   openssl rand -base64 32
   ```

3. **SMTP** (for email auth) — Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM_EMAIL`. For development, `GOTRUE_MAILER_AUTOCONFIRM=true` (default) bypasses email confirmation.

4. **Anon Key** — Generate `SUPABASE_ANON_KEY` as a JWT signed with `SUPABASE_JWT_SECRET` (role=anon, iss=supabase) using jwt.io or PyJWT script.

## Next Phase Readiness

- GoTrue Docker service definition is complete and ready to start once env vars and role passwords are configured
- Alembic restriction applied — safe to run GoTrue for the first time without autogenerate producing DROP statements
- pyjwt[crypto] in place — `fastapi/dependencies/auth.py` (24-03) can import immediately
- Settings fields available for 24-03's `get_optional_user` dependency

---
*Phase: 24-auth-surface-additive*
*Completed: 2026-03-18*
