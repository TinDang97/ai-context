# Phase 25: Auth Enforcement + RBAC — Research

**Researched:** 2026-03-18
**Domain:** Supabase GoTrue JWT enforcement, PostgreSQL custom_access_token_hook, FastAPI RBAC dependency injection, SSE cookie auth, Next.js role-gating
**Confidence:** HIGH (all critical paths verified against official Supabase docs, existing codebase, and Phase 24 implementation)

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| RBAC-01 | JWT contains user role claim (agent, manager, admin) via custom access token hook | custom_access_token_hook SQL + user_roles table + GoTrue env vars documented below |
| RBAC-02 | FastAPI middleware validates Supabase JWT on all protected endpoints | get_required_user dependency pattern derived from existing get_optional_user in auth.py |
| RBAC-03 | Manager API endpoints reject non-manager/admin JWTs with 403 | require_manager dependency pattern + endpoint matrix documented below |
| RBAC-04 | Next.js middleware redirects unauthenticated users to login page | Already implemented in middleware.ts Phase 24; enforcement is now the goal |
| RBAC-05 | Next.js middleware restricts /dashboard/manager/* to manager/admin roles | JWT role claim read from session cookie; middleware.ts addition documented below |
| RBAC-06 | Webhook and Langflow callback endpoints exempt from JWT (existing HMAC/Bearer) | Exemption confirmed — no change to webhooks.py or langflow_callback.py |
| RBAC-07 | SSE streaming endpoint authenticated via Supabase cookie (EventSource limitation) | get_optional_user_from_cookie already implemented in Phase 24; enforcement upgrade documented |
</phase_requirements>

---

## Summary

Phase 25 switches the FastAPI auth layer from additive (Phase 24's `get_optional_user`) to mandatory enforcement (`get_required_user`). Three parallel workstreams run simultaneously: (1) PostgreSQL `user_roles` table + `custom_access_token_hook` function that injects role into every JWT at issuance time, (2) FastAPI dependency upgrades — all dashboard endpoints get `get_required_user`, analytics endpoints get `require_manager`, SSE gets cookie enforcement, webhooks/callback remain untouched, (3) Next.js middleware enhancement that reads the role claim from the decoded JWT and redirects non-manager users away from `/dashboard/manager/*`.

Phase 24 built all the supporting infrastructure: `get_optional_user`, `get_optional_user_from_cookie`, `_decode_jwt`, `AuthenticatedUser`, `supabase_jwt_secret`/`supabase_cookie_name` settings, and `middleware.ts`. Phase 25 activates enforcement without rewriting any of that — it extends what exists.

**Primary recommendation:** Implement RBAC-01 (custom_access_token_hook) first because every other requirement depends on the role claim existing in the JWT. Without the hook, `AuthenticatedUser.user_role` always defaults to `"agent"` — manager enforcement would silently fail.

---

## Standard Stack

### Core (already installed — no new dependencies required)

| Library | Version | Purpose | Status |
|---------|---------|---------|--------|
| `pyjwt[crypto]` | >=2.12.0 | JWT decode in `_decode_jwt()` | Already in pyproject.toml |
| `fastapi` | >=0.115.0 | `Depends()` injection for RBAC | Already installed |
| `@supabase/ssr` | current | Next.js session cookie reads | Already installed in widget |
| `pydantic-settings` | >=2.13.1 | Settings with `supabase_jwt_secret` | Already installed |
| `alembic` | >=1.14.0 | Migration for `user_roles` table | Already installed |

### No New Dependencies

Phase 25 requires zero new package installs. All libraries needed for JWT validation, FastAPI dependency injection, Next.js session reading, and Alembic migrations are already present from Phase 24.

**Installation:** Nothing to install.

---

## Architecture Patterns

### Pattern 1: custom_access_token_hook — Exact SQL

**What:** A PostgreSQL function in the `public` schema that GoTrue invokes before every JWT issuance. It reads from `public.user_roles`, injects `user_role` into `app_metadata` in the JWT claims, and returns the modified event.

**Critical design choice for this project:** The official Supabase RBAC guide injects `user_role` at the JWT top level (`'{user_role}'` path). This project already has `AuthenticatedUser` reading from `app_metadata.user_role` (Phase 24 code). Use `'{app_metadata,user_role}'` path for consistency with existing code — no change to `AuthenticatedUser` required.

```sql
-- Source: Supabase RBAC guide + Phase 24 AuthenticatedUser contract
-- Run as postgres_admin against app_db

-- Step 1: Create user_roles table (Alembic migration 0003)
CREATE TABLE public.user_roles (
    user_id  UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    role     TEXT NOT NULL DEFAULT 'agent'
             CHECK (role IN ('agent', 'manager', 'admin'))
);

-- Step 2: Create the hook function
CREATE OR REPLACE FUNCTION public.custom_access_token_hook(event jsonb)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
AS $$
DECLARE
    claims    jsonb;
    v_role    text;
BEGIN
    claims := event->'claims';

    SELECT role INTO v_role
    FROM public.user_roles
    WHERE user_id = (event->>'user_id')::uuid;

    IF FOUND THEN
        claims := jsonb_set(claims, '{app_metadata,user_role}', to_jsonb(v_role));
    ELSE
        -- Default to agent if no row in user_roles
        claims := jsonb_set(claims, '{app_metadata,user_role}', '"agent"');
    END IF;

    RETURN jsonb_set(event, '{claims}', claims);
END;
$$;

-- Step 3: Grants (CRITICAL — hook silently skips without these)
GRANT USAGE ON SCHEMA public TO supabase_auth_admin;
GRANT EXECUTE ON FUNCTION public.custom_access_token_hook TO supabase_auth_admin;
REVOKE EXECUTE ON FUNCTION public.custom_access_token_hook FROM authenticated, anon, public;
GRANT ALL ON TABLE public.user_roles TO supabase_auth_admin;
REVOKE ALL ON TABLE public.user_roles FROM authenticated, anon, public;
```

**Verification:** After hook registration, log in as a test user — inspect the JWT at jwt.io. The `app_metadata.user_role` field must appear. If absent, check GoTrue logs for hook execution errors.

### Pattern 2: GoTrue Hook Registration (docker-compose.yml)

Add two env vars to the `supabase-auth` service:

```yaml
# In docker-compose.yml under supabase-auth.environment:
GOTRUE_HOOK_CUSTOM_ACCESS_TOKEN_ENABLED: "true"
GOTRUE_HOOK_CUSTOM_ACCESS_TOKEN_URI: "pg-functions://postgres/public/custom_access_token_hook"
```

**Important:** The URI format is `pg-functions://postgres/{schema}/{function_name}`. The `postgres` in the URI refers to the PostgreSQL role GoTrue uses to call the function — here it means the database connection, not specifically the `postgres` user. GoTrue uses `supabase_auth_admin` for this call, which is why the `GRANT EXECUTE ... TO supabase_auth_admin` above is mandatory.

**Source:** Verified via Calvin C. Chan blog (2024) and GitHub discussion #22957 — two independent self-hosted sources confirm these exact env var names.

### Pattern 3: get_required_user — Mandatory JWT Enforcement

**What:** Upgrade from Phase 24's non-raising `get_optional_user` to a mandatory enforcer. Add to `fastapi/dependencies/auth.py` alongside the existing function — do not remove `get_optional_user`.

```python
# Source: Derived from existing auth.py + ARCHITECTURE.md Decision 3
# Add to fastapi/dependencies/auth.py

def get_required_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> AuthenticatedUser:
    """Mandatory JWT enforcement for Phase 25.

    Raises HTTPException(401) when token is absent or invalid.
    NEVER returns None — callers always receive AuthenticatedUser.

    Usage:
        @router.get("/api/v1/conversations")
        async def list_conversations(
            user: AuthenticatedUser = Depends(get_required_user),
        ):
            ...
    """
    if creds is None:
        raise HTTPException(status_code=401, detail="MISSING_TOKEN")
    user = _decode_jwt(creds.credentials)
    if user is None:
        raise HTTPException(status_code=401, detail="INVALID_TOKEN")
    return user
```

**Key:** `supabase_jwt_secret` must be non-empty in Phase 25. Add a `model_validator` to `Settings` that raises `ValueError` when `supabase_jwt_secret` is empty — this converts the Phase 24 "defaults to empty" behavior into fail-fast startup enforcement.

### Pattern 4: require_manager — Role-Gating Dependency

**What:** A dependency factory that chains on `get_required_user` and adds a role check. Raises 403 (not 401) for authenticated users without the manager/admin role.

```python
# Source: FastAPI RBAC canonical pattern
# Add to fastapi/dependencies/auth.py

def require_manager(
    user: AuthenticatedUser = Depends(get_required_user),
) -> AuthenticatedUser:
    """Require manager or admin role. Raises 403 for agent-role users.

    Usage:
        @router.get("/api/v1/analytics")
        async def get_analytics(
            user: AuthenticatedUser = Depends(require_manager),
        ):
            ...
    """
    if user.user_role not in ("manager", "admin"):
        raise HTTPException(
            status_code=403,
            detail="INSUFFICIENT_PERMISSIONS",
        )
    return user
```

**Important:** 401 vs 403 distinction — 401 means "not authenticated" (no/invalid token), 403 means "authenticated but not authorized" (valid token, wrong role). This matters for client-side error handling.

### Pattern 5: SSE Cookie Enforcement

**What:** Upgrade the SSE stream endpoint from no auth to mandatory cookie auth. The `get_optional_user_from_cookie` function already exists in Phase 24 and handles the base64url decoding. Phase 25 adds the enforcement layer.

```python
# Source: ARCHITECTURE.md Decision 9 + existing get_optional_user_from_cookie
# Modify fastapi/routers/assist.py stream_assist endpoint

from dependencies.auth import get_optional_user_from_cookie

@router.get("/{conversation_id}/stream")
async def stream_assist(
    request: Request,
    conversation_id: str,
    last_event_id: str | None = Header(None, alias="Last-Event-ID"),
) -> EventSourceResponse:
    # Cookie auth — EventSource cannot send Authorization headers (W3C spec)
    user = get_optional_user_from_cookie(request)
    if user is None:
        raise HTTPException(status_code=401, detail="SSE_AUTH_REQUIRED")

    pg_listener = request.app.state.pg_listener
    async with get_async_session() as session:
        generator = assist_event_generator(
            conversation_id, pg_listener, session, last_event_id=last_event_id
        )
        return EventSourceResponse(
            generator,
            ping=15,
            headers={"X-Accel-Buffering": "no"},
        )
```

**Note:** `get_optional_user_from_cookie` cannot be used as a `Depends()` argument for SSE because SSE endpoints use `EventSourceResponse` — the HTTP error must be raised before the SSE generator starts. The inline call + manual raise pattern above is correct.

### Pattern 6: Endpoint Protection Matrix — Final State

| Endpoint | Auth Type | Dependency | Change in Phase 25 |
|----------|-----------|-----------|-------------------|
| `POST /api/v1/webhooks/ingest` | HMAC only | None (exempt) | No change |
| `POST /api/v1/webhooks/chatwoot` | HMAC-SHA256 | `verify_chatwoot_signature` (exempt) | No change |
| `POST /api/v1/langflow/callback` | Bearer static key | `verify_callback_token` (exempt) | No change |
| `GET /health` | None | None | No change |
| `GET /api/v1/assist/{id}/context` | JWT Bearer | `get_required_user` | Phase 24: no auth → Phase 25: mandatory |
| `POST /api/v1/assist/{id}/refresh` | JWT Bearer | `get_required_user` | Phase 24: no auth → Phase 25: mandatory |
| `GET /api/v1/assist/{id}/stream` | Cookie | inline cookie check | Phase 24: no auth → Phase 25: cookie mandatory |
| `GET /api/v1/conversations` | JWT Bearer | `get_required_user` | Phase 24: optional → Phase 25: mandatory |
| `GET /api/v1/conversations/{id}/detail` | JWT Bearer | `get_required_user` | Phase 24: optional → Phase 25: mandatory |
| `GET /api/v1/analytics` | JWT Bearer | `require_manager` | Phase 24: no auth → Phase 25: manager only |
| `GET /api/v1/analytics/summary` | JWT Bearer | `require_manager` | Phase 24: no auth → Phase 25: manager only |
| `GET /api/v1/analytics/escalations` | JWT Bearer | `require_manager` | Phase 24: no auth → Phase 25: manager only |

**Decision rationale for analytics:** All three analytics endpoints (`/analytics`, `/analytics/summary`, `/analytics/escalations`) live in `analytics.py` and serve the manager dashboard at `/dashboard/manager/*`. Manager-only access is architecturally correct — agents see individual conversations, managers see aggregated data.

**Decision rationale for assist/conversations:** `get_required_user` not `require_manager` — any authenticated agent or manager can view a conversation and its assist context.

### Pattern 7: Next.js Middleware Role Gate for /dashboard/manager/*

**What:** Extend `widget/middleware.ts` to read the JWT role from the session and redirect non-manager users away from manager routes.

```typescript
// Source: Supabase Auth + @supabase/ssr cookie access pattern
// Modify widget/middleware.ts

export async function middleware(request: NextRequest) {
  let response = NextResponse.next({ request });

  const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

  if (!supabaseUrl || !supabaseAnonKey) {
    return response;
  }

  const supabase = createServerClient(supabaseUrl, supabaseAnonKey, {
    cookies: {
      getAll() { return request.cookies.getAll(); },
      setAll(cookiesToSet) {
        cookiesToSet.forEach(({ name, value }) =>
          request.cookies.set(name, value)
        );
        response = NextResponse.next({ request });
        cookiesToSet.forEach(({ name, value, options }) =>
          response.cookies.set(name, value, options)
        );
      },
    },
  });

  const { data: { user } } = await supabase.auth.getUser();

  const pathname = request.nextUrl.pathname;
  const isProtected = pathname.startsWith("/dashboard") || pathname.startsWith("/manager");
  const isManagerRoute = pathname.startsWith("/dashboard/manager");
  const isAuthRoute =
    pathname.startsWith("/login") ||
    pathname.startsWith("/signup") ||
    pathname.startsWith("/forgot-password") ||
    pathname.startsWith("/auth/") ||
    pathname.startsWith("/mfa/");

  // RBAC-04: Redirect unauthenticated users to login
  if (!user && isProtected) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("next", pathname);
    return NextResponse.redirect(loginUrl);
  }

  // RBAC-05: Restrict /dashboard/manager/* to manager/admin
  if (user && isManagerRoute) {
    // user_metadata and app_metadata are available on the user object
    // app_metadata.user_role is set by custom_access_token_hook
    const userRole = (user.app_metadata?.user_role as string) ?? "agent";
    if (!["manager", "admin"].includes(userRole)) {
      return NextResponse.redirect(new URL("/dashboard", request.url));
    }
  }

  // Redirect authenticated users away from auth routes
  if (user && isAuthRoute) {
    return NextResponse.redirect(new URL("/dashboard", request.url));
  }

  return response;
}
```

**Critical note on `user.app_metadata`:** The `user` object returned by `supabase.auth.getUser()` in the middleware contains `app_metadata` from the GoTrue server response — this includes the `user_role` injected by `custom_access_token_hook`. This is reliable because `getUser()` fetches from GoTrue server, not from a local cookie.

### Pattern 8: Alembic Migration 0003 — user_roles Table

```python
# fastapi/db/migrations/versions/0003_user_roles.py
"""Add user_roles table for RBAC.

Revision ID: 0003
Revises: 0002
Create Date: 2026-03-18
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"

def upgrade() -> None:
    # user_roles is in public schema (Alembic scope)
    # FK to auth.users which is in auth schema (GoTrue managed)
    op.execute("""
        CREATE TABLE public.user_roles (
            user_id  UUID PRIMARY KEY
                     REFERENCES auth.users(id) ON DELETE CASCADE,
            role     TEXT NOT NULL DEFAULT 'agent'
                     CHECK (role IN ('agent', 'manager', 'admin'))
        )
    """)
    # Hook function and grants run separately (not in Alembic)
    # Reason: SECURITY DEFINER functions and role grants are infrastructure
    # steps that must be idempotent and survive re-deployments cleanly.

def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.user_roles")
```

**Alembic FK cross-schema note:** The `REFERENCES auth.users(id)` FK crosses from `public` to `auth` schema. PostgreSQL allows this. Alembic `include_name` filter already allows `public` schema; it does not need to see `auth.*` to create a FK into it. The `op.execute()` approach (raw SQL) avoids Alembic trying to resolve the `auth.users` table metadata.

### Pattern 9: Settings — Enforce Non-Empty JWT Secret

**What:** Phase 24 defaults `supabase_jwt_secret` to `""` for backward compat. Phase 25 must enforce non-empty as a startup gate.

```python
# Modify fastapi/dependencies/settings.py

@model_validator(mode="after")
def validate_auth_config(self) -> "Settings":
    if not self.database_url.startswith(("postgresql://", "postgresql+asyncpg://")):
        raise ValueError("DATABASE_URL must start with postgresql:// or postgresql+asyncpg://")
    if not self.supabase_jwt_secret:
        raise ValueError(
            "SUPABASE_JWT_SECRET must be set in Phase 25. "
            "Set SUPABASE_JWT_SECRET to the same value as GOTRUE_JWT_SECRET."
        )
    return self
```

**Alternative approach if backward compat is needed:** Instead of fail-fast, use a feature flag `AUTH_ENFORCEMENT_ENABLED=true` in settings. When false, `get_required_user` falls back to `get_optional_user` behavior. This lets a fresh deployment without GoTrue still start. Given the project already has GoTrue running (Phase 24 complete), fail-fast is the cleaner choice.

### Recommended Project Structure Changes

```
fastapi/
├── dependencies/
│   └── auth.py              # ADD: get_required_user, require_manager
├── dependencies/
│   └── settings.py          # MODIFY: validate supabase_jwt_secret non-empty
├── routers/
│   ├── assist.py             # MODIFY: add cookie auth to stream, get_required_user to others
│   ├── conversations.py      # MODIFY: add get_required_user to both endpoints
│   ├── analytics.py          # MODIFY: add require_manager to all 3 endpoints
│   ├── webhooks.py           # NO CHANGE
│   └── langflow_callback.py  # NO CHANGE
├── db/migrations/versions/
│   └── 0003_user_roles.py    # NEW: user_roles table migration
└── tests/
    └── test_auth.py          # EXTEND: add get_required_user + require_manager tests

widget/
└── middleware.ts             # MODIFY: add manager role gate

docker-compose.yml            # MODIFY: add hook env vars to supabase-auth

postgres/
└── init-rbac.sql             # NEW (or manual): hook function + grants
```

### Anti-Patterns to Avoid

- **Do not use `get_optional_user` on any protected endpoint after Phase 25.** It silently passes unauthenticated requests. The Phase 24 docstring explicitly says "Phase 24 additive-only." Phase 25 replaces it with `get_required_user` on all protected routes.
- **Do not add JWT middleware globally to the FastAPI app.** Webhooks and langflow_callback have their own auth and must remain exempt. `Depends()` per-endpoint is the correct approach.
- **Do not read `user_role` from the JWT `role` field.** The `role` field is GoTrue's internal role (`"authenticated"`). The app role is in `app_metadata.user_role` (injected by hook).
- **Do not put JWT in SSE URL query params.** JWT in URL → persisted in access logs, browser history, Traefik logs. Cookie auth is the only acceptable SSE auth method.
- **Do not run the hook function migration inside Alembic `upgrade()`.** The `SECURITY DEFINER` function and its grants are infrastructure steps. Put them in a separate `init-rbac.sql` or run them manually to avoid accidental downgrade deletion.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| JWT validation | Custom HMAC verify | `pyjwt.decode()` (already present) | Handles exp, aud, iss, signature; single line |
| Role injection into JWT | Custom JWT signing middleware | `custom_access_token_hook` PostgreSQL function | GoTrue calls it automatically; no FastAPI code needed |
| Cookie parsing | Custom base64 + JSON parser | `get_optional_user_from_cookie()` (already written) | Already handles base64url and plain JSON fallback |
| Next.js auth state | Custom cookie reader | `supabase.auth.getUser()` via `@supabase/ssr` | Server-side GoTrue validation; prevents forged cookie attacks |
| Manager role check | Custom middleware layer | `require_manager` dependency chaining `get_required_user` | FastAPI `Depends()` is composable and testable |

---

## Common Pitfalls

### Pitfall 1: Hook Silently Skips Without GRANTS

**What goes wrong:** The `custom_access_token_hook` function exists but GRANT statements are missing. GoTrue calls the hook — the call fails with a PostgreSQL permission error. GoTrue swallows the error and issues the JWT without the custom claims. The `user_role` claim is absent. `AuthenticatedUser.user_role` defaults to `"agent"`. Manager routes silently pass all users through.

**Why it happens:** GoTrue is designed to be fault-tolerant with hooks — a hook failure does not break login. This is safe for production but means silent claim omission on misconfiguration.

**How to avoid:** After deploying the hook, log in as a test user and decode the JWT at jwt.io. Verify `app_metadata.user_role` is present. Add a smoke test that decodes a real login JWT.

**Warning signs:** All users get `user_role = "agent"` in decoded tokens. GoTrue logs show `ERROR hook custom_access_token failed` messages.

### Pitfall 2: user_roles FK to auth.users Fails if GoTrue Not Running

**What goes wrong:** The Alembic migration for `user_roles` creates a FK `REFERENCES auth.users(id)`. If run before GoTrue has started and created `auth.users`, the migration fails with "relation auth.users does not exist."

**How to avoid:** Run migration 0003 only AFTER GoTrue has started successfully at least once (creating `auth.*` tables). Sequence: `docker-compose up supabase-auth` → wait for healthy → `alembic upgrade head`.

**Warning signs:** Migration fails with `psycopg2.errors.UndefinedTable: relation "auth.users" does not exist`.

### Pitfall 3: Next.js Middleware user.app_metadata Is Stale After Role Change

**What goes wrong:** A user's role is updated in `user_roles` table, but their existing JWT session still contains the old role. The middleware reads stale `app_metadata.user_role` from the current session. The user continues accessing manager routes until their JWT expires (1 hour by default).

**How to avoid:** This is expected JWT behavior. Document that role changes take up to `GOTRUE_JWT_EXP` seconds (3600 = 1 hour) to take effect. For immediate role revocation in production: either force-logout the user via GoTrue admin API or reduce JWT expiry.

**Mitigation if needed:** GoTrue admin endpoint to invalidate sessions: `DELETE /admin/users/{user_id}/sessions` (requires `service_role` key).

### Pitfall 4: SSE 401 Delivered After Stream Starts

**What goes wrong:** `HTTPException(401)` is raised inside the `EventSourceResponse` generator (after the HTTP 200 response has been sent). The error is silently dropped — the client sees an empty stream and reconnects forever.

**How to avoid:** Auth check must happen BEFORE `EventSourceResponse()` is constructed. The inline pattern (Pattern 5 above) with `if user is None: raise HTTPException` before creating the generator is correct. Never put the auth check inside the async generator function.

**Warning signs:** SSE endpoint returns HTTP 200 to unauthenticated clients. Browser DevTools shows SSE connection open but no events.

### Pitfall 5: supabase_jwt_secret Validation Breaks Phase 24 Tests

**What goes wrong:** Adding `validate_auth_config` that requires non-empty `supabase_jwt_secret` breaks all existing tests that monkeypatch settings without setting `SUPABASE_JWT_SECRET`. Tests fail with `ValueError: SUPABASE_JWT_SECRET must be set`.

**How to avoid:** Check existing test fixtures before adding the validator. `test_auth.py` already sets `SUPABASE_JWT_SECRET` via `monkeypatch.setenv`. Other test files (e.g., `test_webhook_receiver.py`) may not — add `SUPABASE_JWT_SECRET=test-secret` to those test `conftest.py` fixtures or the global conftest.

### Pitfall 6: GOTRUE_HOOK_CUSTOM_ACCESS_TOKEN_URI Points to Wrong Schema

**What goes wrong:** URI set to `pg-functions://postgres/auth/custom_access_token_hook` (wrong schema) instead of `pg-functions://postgres/public/custom_access_token_hook`. Function exists in `public` schema but URI specifies `auth`. Hook silently skips.

**How to avoid:** Always use `public` schema in the URI because the function is in `public` (Alembic manages `public`, GoTrue manages `auth`). The URI format is `pg-functions://postgres/{schema}/{function_name}`.

---

## Code Examples

### Complete auth.py additions (Phase 25 final state of new functions)

```python
# Source: Derived from existing auth.py Phase 24 + RBAC requirements

def get_required_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> AuthenticatedUser:
    """Mandatory JWT enforcement. Raises 401 on missing or invalid token."""
    if creds is None:
        raise HTTPException(status_code=401, detail="MISSING_TOKEN")
    user = _decode_jwt(creds.credentials)
    if user is None:
        raise HTTPException(status_code=401, detail="INVALID_TOKEN")
    return user


def require_manager(
    user: AuthenticatedUser = Depends(get_required_user),
) -> AuthenticatedUser:
    """Require manager or admin role. Raises 403 for agent-role users."""
    if user.user_role not in ("manager", "admin"):
        raise HTTPException(status_code=403, detail="INSUFFICIENT_PERMISSIONS")
    return user
```

### Conversations router endpoint signature (after Phase 25)

```python
# Source: fastapi/routers/conversations.py modified
from dependencies.auth import AuthenticatedUser, get_required_user

@router.get("", response_model=PaginatedConversations)
async def list_conversations(
    limit: int = 50,
    cursor: Optional[str] = None,
    session: AsyncSession = Depends(get_db_session),
    user: AuthenticatedUser = Depends(get_required_user),  # ADD THIS
) -> PaginatedConversations:
    ...

@router.get("/{conversation_id}/detail", response_model=ConversationDetailResponse)
async def get_conversation_detail(
    conversation_id: str,
    session: AsyncSession = Depends(get_db_session),
    user: AuthenticatedUser = Depends(get_required_user),  # ADD THIS
) -> ConversationDetailResponse:
    ...
```

### Analytics router endpoint signatures (after Phase 25)

```python
# Source: fastapi/routers/analytics.py modified
from dependencies.auth import AuthenticatedUser, require_manager

@router.get("/api/v1/analytics", response_model=AnalyticsResponse)
async def get_analytics(
    range: str = "7d",
    user: AuthenticatedUser = Depends(require_manager),  # ADD THIS
) -> AnalyticsResponse:
    ...

@router.get("/api/v1/analytics/summary", response_model=SummaryResponse)
async def get_analytics_summary(
    user: AuthenticatedUser = Depends(require_manager),  # ADD THIS
) -> SummaryResponse:
    ...

@router.get("/api/v1/analytics/escalations", response_model=EscalationsResponse)
async def get_analytics_escalations(
    user: AuthenticatedUser = Depends(require_manager),  # ADD THIS
) -> EscalationsResponse:
    ...
```

### Assist context and refresh endpoint signatures (after Phase 25)

```python
# Source: fastapi/routers/assist.py modified
from dependencies.auth import AuthenticatedUser, get_required_user

@router.get("/{conversation_id}/context", response_model=ContextCardResponse)
async def get_context_card(
    conversation_id: str,
    user: AuthenticatedUser = Depends(get_required_user),  # ADD THIS
) -> ContextCardResponse:
    ...

@router.post("/{conversation_id}/refresh")
async def refresh_assist(
    conversation_id: str,
    user: AuthenticatedUser = Depends(get_required_user),  # ADD THIS
) -> Response:
    ...
```

---

## State of the Art

| Old Approach (Phase 24) | Phase 25 Approach | Why Changed |
|------------------------|-------------------|-------------|
| `get_optional_user` — never raises | `get_required_user` — raises 401 | Enforcement phase requires rejection |
| No analytics protection | `require_manager` — raises 403 | RBAC-03 requirement |
| SSE stream — no auth | Cookie auth mandatory | RBAC-07 requirement |
| `user_role` defaults to "agent" in JWT | `custom_access_token_hook` injects real role | RBAC-01 requirement |
| Next.js: unauthenticated redirect only | Next.js: unauthenticated + role gate | RBAC-05 requirement |
| `supabase_jwt_secret` optional (empty OK) | `supabase_jwt_secret` required (fail-fast) | Enforcement requires secret configured |

**Deprecated patterns after Phase 25:**
- `get_optional_user` on protected endpoints: remove from all `assist`, `conversations`, `analytics` routes. Keep only if needed for truly optional auth in future routes.
- Phase 24 "log but don't reject" pattern on dashboard endpoints: fully replaced by hard rejection.

---

## Open Questions

1. **Hook function placement — Alembic vs manual SQL**
   - What we know: The `user_roles` table must be in Alembic (it's a public schema table that the app ORM may eventually reference). The function + grants are infrastructure, not schema migration.
   - What's unclear: Whether to put the function creation in a separate `postgres/init-rbac.sql` init script (running at container start) or in a one-time manual step.
   - Recommendation: Put the Alembic migration for the `user_roles` TABLE in `0003_user_roles.py`. Put the FUNCTION + GRANTS in a separate `postgres/init-rbac.sql` that runs as part of the postgres init scripts (similar to `init-gotrue-roles.sql`). This separates schema from infrastructure.

2. **Initial user population in user_roles**
   - What we know: New users that log in for the first time have no row in `user_roles`. The hook defaults them to `"agent"`.
   - What's unclear: Whether an admin UI for assigning roles is needed in Phase 25 or if direct SQL inserts are acceptable.
   - Recommendation: Direct SQL for Phase 25 — `INSERT INTO user_roles (user_id, role) VALUES ('{uuid}', 'manager')`. No admin UI needed until v2.1.

3. **conftest.py SUPABASE_JWT_SECRET propagation**
   - What we know: Adding fail-fast validation to Settings will break tests that don't set `SUPABASE_JWT_SECRET`.
   - What's unclear: Which of the 35+ test files in `fastapi/tests/` currently set this env var.
   - Recommendation: Before adding the validator, audit `conftest.py` and all test files. Add `SUPABASE_JWT_SECRET` to the global conftest fixture if absent. `test_auth.py` already sets it via `patch_settings`.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest + pytest-asyncio (already configured) |
| Config file | `fastapi/pyproject.toml` — `[tool.pytest.ini_options]` with `asyncio_mode = "auto"` |
| Quick run command | `cd fastapi && uv run pytest tests/test_auth.py -x -q` |
| Full suite command | `cd fastapi && uv run pytest tests/ -x -q` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| RBAC-01 | JWT contains user_role in app_metadata after hook | unit (mock hook, assert claim) | `uv run pytest tests/test_auth.py -k "user_role" -x` | Partial (test_auth.py exists; hook-specific tests need Wave 0) |
| RBAC-02 | get_required_user raises 401 for missing/invalid token | unit | `uv run pytest tests/test_auth.py -k "required" -x` | Wave 0 (get_required_user tests needed) |
| RBAC-03 | require_manager raises 403 for agent-role JWT | unit | `uv run pytest tests/test_auth.py -k "manager" -x` | Wave 0 (require_manager tests needed) |
| RBAC-04 | middleware.ts redirects unauthenticated to /login | integration (Next.js middleware) | `cd widget && pnpm test` (if configured) | manual-only for middleware |
| RBAC-05 | middleware.ts redirects non-manager away from /dashboard/manager/* | integration | manual-only for middleware role gate | manual-only |
| RBAC-06 | Webhook + callback endpoints still return 200 with existing auth, reject JWT | integration | `uv run pytest tests/test_webhook_receiver.py tests/test_langflow_callback.py -x` | Exists (verify no 401 regression) |
| RBAC-07 | SSE returns 401 without cookie, 200 with valid cookie | unit + integration | `uv run pytest tests/test_assist_router.py -k "stream" -x` | Partial (stream tests exist; cookie auth case needed) |

### Sampling Rate

- **Per task commit:** `cd fastapi && uv run pytest tests/test_auth.py -x -q`
- **Per wave merge:** `cd fastapi && uv run pytest tests/ -x -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `tests/test_auth.py` — extend with `get_required_user` and `require_manager` test classes (file exists, new test classes needed)
- [ ] `tests/test_assist_router.py` — add SSE cookie auth enforcement tests (`stream_assist` with missing cookie → 401, with valid cookie → 200)
- [ ] `tests/test_conversations_router.py` — verify both endpoints return 401 without token after Phase 25
- [ ] `tests/test_analytics_router.py` — verify all 3 analytics endpoints return 401 without token and 403 with agent-role token

*(No new framework install needed — all infrastructure in place)*

---

## Sources

### Primary (HIGH confidence)
- [Supabase Custom Access Token Hook Docs](https://supabase.com/docs/guides/auth/auth-hooks/custom-access-token-hook) — function signature, GRANT statements
- [Supabase Custom Claims & RBAC Guide](https://supabase.com/docs/guides/database/postgres/custom-claims-and-role-based-access-control-rbac) — user_roles table schema, hook SQL, full GRANT set
- `fastapi/dependencies/auth.py` (Phase 24) — existing `AuthenticatedUser`, `_decode_jwt`, `get_optional_user`, `get_optional_user_from_cookie` — direct codebase read
- `fastapi/routers/analytics.py`, `conversations.py`, `assist.py`, `webhooks.py`, `langflow_callback.py` — all endpoints read directly; protection matrix derived from actual code
- `widget/middleware.ts` (Phase 24) — existing auth check; extension for RBAC-05 derived from existing pattern
- `docker-compose.yml` — GoTrue env var positions verified; hook vars added to existing `supabase-auth.environment` section

### Secondary (MEDIUM confidence)
- [Calvin C. Chan blog — self-hosted Supabase custom claims](https://calvincchan.com/blog/240321_supabase_custom_claim) — confirms `GOTRUE_HOOK_CUSTOM_ACCESS_TOKEN_ENABLED` and `GOTRUE_HOOK_CUSTOM_ACCESS_TOKEN_URI` env var names for Docker deployment
- [GitHub discussion #22957 — custom access token hook self-hosted](https://github.com/orgs/supabase/discussions/22957) — independently confirms same env var names
- `.planning/research/ARCHITECTURE.md` — Decision 3 (FastAPI JWT), Decision 9 (SSE cookie), Decision 8 (migration steps) — prior research at HIGH confidence already validated

### Tertiary (LOW confidence — not used for prescriptive recommendations)
- WebSearch general FastAPI RBAC pattern results — corroborate the `Depends()` chaining pattern; not relied upon for specific implementation

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new dependencies; all libraries verified in pyproject.toml
- Custom access token hook SQL: HIGH — sourced from two official Supabase docs pages
- GoTrue hook env vars: MEDIUM-HIGH — official docs + two independent community confirmations
- Architecture patterns: HIGH — derived directly from Phase 24 codebase + prior research decisions
- Pitfalls: HIGH — derived from actual code paths and verified prior research

**Research date:** 2026-03-18
**Valid until:** 2026-06-18 (90 days — Supabase auth hook API is stable; hook SQL pattern won't change)
