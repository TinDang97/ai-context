# Phase 24: Auth Surface — Additive — Research

**Researched:** 2026-03-18
**Domain:** GoTrue (supabase/auth) container setup + @supabase/ssr Next.js 15 middleware + PyJWT optional dependency + Alembic schema restriction
**Confidence:** MEDIUM-HIGH (JWT/SSR patterns HIGH from official docs; pgjwt/external-postgres path MEDIUM from community + verified deprecation notes)

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| AUTH-01 | User can sign up with email and password | GoTrue `GOTRUE_DISABLE_SIGNUP=false` + email/password provider enabled by default |
| AUTH-02 | User can log in with email and password | GoTrue `/auth/v1/token?grant_type=password` endpoint |
| AUTH-03 | User can log out (JWT session destroyed) | GoTrue `/auth/v1/logout` endpoint + @supabase/ssr `signOut()` |
| AUTH-04 | User session persists across browser refresh via refresh tokens | `GOTRUE_SECURITY_REFRESH_TOKEN_ROTATION_ENABLED=true` (default) + @supabase/ssr cookie storage |
| AUTH-05 | User can reset password via email link | GoTrue `/auth/v1/recover` endpoint + SMTP config required |
| AUTH-06 | User can log in via magic link (passwordless) | GoTrue magic link is email-based; `GOTRUE_EXTERNAL_EMAIL_MAGIC_LINK_ENABLED=true` (default) |
| AUTH-07 | User can enable MFA/TOTP on their account | GoTrue `GOTRUE_MFA_TOTP_ENROLL_ENABLED=true` + TOTP challenge/verify endpoints |
| AUTH-08 | User can log in via OAuth provider (Google, GitHub) | `GOTRUE_EXTERNAL_GOOGLE_ENABLED=true` + client ID/secret env vars |
| AUTHUI-01 | Login page with email/password form matching design system | Custom shadcn/ui form; project already uses shadcn/ui + @base-ui/react |
| AUTHUI-02 | Sign-up page with email/password registration | Same pattern as login; calls GoTrue signup via @supabase/ssr |
| AUTHUI-03 | Password reset request page | Form POSTs to GoTrue recover endpoint via supabase client |
| AUTHUI-04 | MFA/TOTP enrollment and verification screen | GoTrue enroll/challenge/verify endpoints; QR code via authenticator apps |
| AUTHUI-05 | OAuth provider buttons (Google, GitHub) on login page | `supabase.auth.signInWithOAuth({ provider: 'google' })` |
</phase_requirements>

## Summary

Phase 24 is the additive auth surface: GoTrue running and issuing valid JWTs, Next.js middleware reading them, and FastAPI accepting but not enforcing them. Nothing breaks existing callers. Three concrete plans: 24-01 (GoTrue PostgreSQL prerequisites + container), 24-02 (Auth UI pages), 24-03 (Next.js middleware + FastAPI `get_optional_user`).

The stack is already decided from prior research. This phase's research purpose is to provide exact implementation details: env var names, exact SQL for role creation, exact Alembic `env.py` change, exact middleware.ts pattern, exact `get_optional_user` dependency, and the pgjwt/Docker image situation which was flagged as unverified.

**Critical finding on pgjwt:** The `pgvector/pgvector:pg16` Docker image does NOT include pgjwt. pgjwt is a separate extension. However, pgjwt is only required if GoTrue uses it internally for PostgreSQL-side JWT signing (used in full Supabase stack for PostgREST RLS policies). For standalone GoTrue (no PostgREST), pgjwt is NOT required — GoTrue signs JWTs in Go code using `GOTRUE_JWT_SECRET`. The `pgjwt` extension is only needed for `auth.jwt()` PostgreSQL function calls from PostgREST, which we are not using. This resolves the highest-risk blocker from STATE.md.

**Primary recommendation:** Proceed with `pgvector/pgvector:pg16` as-is. Create PostgreSQL roles via init SQL. Restrict Alembic to `public` schema before GoTrue starts. Deploy GoTrue with HS256 JWT secret. Build auth UI with shadcn/ui forms and `@supabase/ssr`. Add `get_optional_user` (non-enforcing) to FastAPI. Phase is additive — zero enforcement, zero breakage.

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| supabase/auth | v2.184.0 (pin) | JWT issuance, sessions, email/password, MFA, OAuth | Official Supabase auth service; produces HS256 JWTs; manages auth schema autonomously |
| @supabase/ssr | 0.x latest | Next.js 15 App Router auth client | Official; cookie-based sessions; works with Server Components; replaces deprecated auth-helpers |
| @supabase/supabase-js | 2.x latest | Base Supabase client (required by @supabase/ssr) | Required peer dependency |
| pyjwt[crypto] | 2.12.1 | FastAPI JWT decode (HS256) | Already in prior research; NOT yet in pyproject.toml — must add |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| shadcn/ui (existing) | via shadcn CLI | Auth form components | Login, signup, password reset pages — project already has shadcn installed |
| @base-ui/react (existing) | ^1.3.0 | Accessible primitives | Already in package.json; use for accessible form elements |

### What NOT to Install
| Avoid | Why |
|-------|-----|
| @supabase/auth-helpers-nextjs | Deprecated; breaks Next.js 15 Server Components |
| python-jose | CVE-2022-29217; abandoned since 2022 |
| Supabase UI Library (@supabase/auth-ui-react) | Not recommended — uses legacy client; custom shadcn forms align with existing design system |

**Installation:**
```bash
# widget/ directory
pnpm add @supabase/ssr @supabase/supabase-js

# fastapi/ directory
uv add "pyjwt[crypto]"
```

## Architecture Patterns

### Recommended Project Structure

```
fastapi/
├── dependencies/
│   ├── settings.py       # EXISTING — add supabase_jwt_secret field
│   └── auth.py           # NEW — get_optional_user, validate_jwt
widget/
├── middleware.ts          # NEW — @supabase/ssr route protection
├── lib/
│   └── supabase/
│       ├── client.ts      # NEW — browser client (createBrowserClient)
│       └── server.ts      # NEW — server client (createServerClient)
├── app/
│   ├── login/
│   │   └── page.tsx       # NEW — login form (email/password + OAuth buttons)
│   ├── signup/
│   │   └── page.tsx       # NEW — registration form
│   ├── forgot-password/
│   │   └── page.tsx       # NEW — password reset request
│   └── auth/
│       └── callback/
│           └── route.ts   # NEW — OAuth callback handler (PKCE code exchange)
```

### Pattern 1: GoTrue Docker Compose Service

**What:** Minimal GoTrue container connected to existing PostgreSQL.
**When to use:** Always — this is the only supported deployment for this project.

```yaml
# In docker-compose.yml — add after postgres service
supabase-auth:
  image: supabase/auth:v2.184.0
  environment:
    GOTRUE_DB_DRIVER: postgres
    # supabase_auth_admin role, not postgres_admin — GoTrue owns auth schema
    DATABASE_URL: postgres://supabase_auth_admin:${AUTH_DB_PASSWORD}@postgres:5432/aictx?search_path=auth
    GOTRUE_SITE_URL: ${SITE_URL}
    GOTRUE_URI_ALLOW_LIST: ${SITE_URL}
    GOTRUE_DISABLE_SIGNUP: "false"
    GOTRUE_JWT_SECRET: ${SUPABASE_JWT_SECRET}
    GOTRUE_JWT_EXP: 3600
    GOTRUE_JWT_AUD: authenticated
    GOTRUE_JWT_DEFAULT_GROUP_NAME: authenticated
    API_EXTERNAL_URL: https://${DOMAIN}/auth/v1
    GOTRUE_API_HOST: 0.0.0.0
    GOTRUE_API_PORT: "9999"
    # SMTP — required for email/password, magic link, password reset
    GOTRUE_SMTP_HOST: ${SMTP_HOST}
    GOTRUE_SMTP_PORT: ${SMTP_PORT:-587}
    GOTRUE_SMTP_USER: ${SMTP_USER}
    GOTRUE_SMTP_PASS: ${SMTP_PASS}
    GOTRUE_SMTP_ADMIN_EMAIL: ${SMTP_FROM_EMAIL}
    GOTRUE_MAILER_AUTOCONFIRM: "false"
    # MFA/TOTP
    GOTRUE_MFA_TOTP_ENROLL_ENABLED: "true"
    GOTRUE_MFA_TOTP_VERIFY_ENABLED: "true"
    # OAuth — Google
    GOTRUE_EXTERNAL_GOOGLE_ENABLED: "false"   # enable when OAuth creds available
    GOTRUE_EXTERNAL_GOOGLE_CLIENT_ID: ${GOOGLE_OAUTH_CLIENT_ID:-}
    GOTRUE_EXTERNAL_GOOGLE_SECRET: ${GOOGLE_OAUTH_SECRET:-}
    GOTRUE_EXTERNAL_GOOGLE_REDIRECT_URI: https://${DOMAIN}/auth/v1/callback
    # OAuth — GitHub
    GOTRUE_EXTERNAL_GITHUB_ENABLED: "false"   # enable when OAuth creds available
    GOTRUE_EXTERNAL_GITHUB_CLIENT_ID: ${GITHUB_OAUTH_CLIENT_ID:-}
    GOTRUE_EXTERNAL_GITHUB_SECRET: ${GITHUB_OAUTH_SECRET:-}
    GOTRUE_EXTERNAL_GITHUB_REDIRECT_URI: https://${DOMAIN}/auth/v1/callback
    # Security
    GOTRUE_SECURITY_REFRESH_TOKEN_ROTATION_ENABLED: "true"
    GOTRUE_PASSWORD_MIN_LENGTH: "8"
    GOTRUE_RATE_LIMIT_HEADER: X-Forwarded-For
    GOTRUE_RATE_LIMIT_EMAIL_SENT: "30"
    # Logging
    LOG_LEVEL: info
  labels:
    - "traefik.enable=true"
    - "traefik.http.routers.gotrue.rule=Host(`${DOMAIN}`) && PathPrefix(`/auth/v1`)"
    - "traefik.http.routers.gotrue.entrypoints=websecure"
    - "traefik.http.routers.gotrue.tls.certresolver=letsencrypt"
    - "traefik.http.routers.gotrue.middlewares=sec-headers@docker"
    - "traefik.http.services.gotrue.loadbalancer.server.port=9999"
  depends_on:
    postgres:
      condition: service_healthy
  networks:
    - internal
    - proxy
  restart: unless-stopped
```

### Pattern 2: PostgreSQL Role Pre-flight SQL

**What:** SQL that must run against `aictx` database before GoTrue starts. Run once.
**When to use:** Part of 24-01 task — run before `docker compose up supabase-auth`.

```sql
-- Run as postgres_admin against aictx database
-- File: postgres/init-gotrue-roles.sql

-- Create postgres role alias (GoTrue migration files hardcode "postgres" role)
-- This is the recommended fix for postgres_admin conflict
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'postgres') THEN
    CREATE ROLE postgres SUPERUSER LOGIN PASSWORD 'CHANGEME_POSTGRES_ROLE_PASSWORD';
  END IF;
END
$$;

-- GoTrue auth admin role — owns auth schema, runs migrations
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'supabase_auth_admin') THEN
    CREATE ROLE supabase_auth_admin NOINHERIT CREATEROLE LOGIN PASSWORD 'CHANGEME_AUTH_ADMIN_PASSWORD';
  END IF;
END
$$;

-- Supabase supporting roles (needed by GoTrue internally)
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'authenticator') THEN
    CREATE ROLE authenticator NOINHERIT LOGIN PASSWORD 'CHANGEME_AUTHENTICATOR_PASSWORD';
  END IF;
END
$$;

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'anon') THEN
    CREATE ROLE anon NOLOGIN NOINHERIT;
  END IF;
END
$$;

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'authenticated') THEN
    CREATE ROLE authenticated NOLOGIN NOINHERIT;
  END IF;
END
$$;

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'service_role') THEN
    CREATE ROLE service_role NOLOGIN NOINHERIT BYPASSRLS;
  END IF;
END
$$;

-- Grant role memberships
GRANT anon, authenticated TO authenticator;
GRANT supabase_auth_admin TO postgres_admin;

-- Grant database access to supabase_auth_admin
GRANT ALL ON DATABASE aictx TO supabase_auth_admin;
```

**NOTE on pgjwt:** The `pgjwt` extension is NOT required for standalone GoTrue. GoTrue signs JWTs in Go using `GOTRUE_JWT_SECRET`. pgjwt is only needed for `auth.jwt()` PostgreSQL function (used by PostgREST for RLS — not deployed here). No extension installation needed. (Source: Supabase GitHub issue #36283 — pgjwt deprecated from PG17+; for PG16 it is only required if PostgREST is in use.)

### Pattern 3: Alembic env.py Schema Restriction

**What:** Restrict Alembic autogenerate to `public` schema only. Prevents DROP statements for `auth.*` tables.
**When to use:** Must be applied in 24-01 before GoTrue starts. Critical blocker if missed.

Current `env.py` has no schema restriction. Add `include_schemas` and `include_name` filter:

```python
# fastapi/db/migrations/env.py — add to both run_migrations_offline() and run_migrations_online()

def _include_name(name, type_, parent_names):
    """Filter Alembic reflection to public schema only.

    Prevents autogenerate from detecting and dropping auth.* tables managed by GoTrue.
    """
    if type_ == "schema":
        return name in (None, "public")  # None = default schema
    return True


def run_migrations_online() -> None:
    connectable = create_engine(_get_sync_url(), poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,          # Enable schema-level filtering
            include_name=_include_name,    # Only include public schema
        )
        with context.begin_transaction():
            context.run_migrations()


def run_migrations_offline() -> None:
    url = _get_sync_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_schemas=True,
        include_name=_include_name,
    )
    with context.begin_transaction():
        context.run_migrations()
```

### Pattern 4: @supabase/ssr Middleware (Next.js 15)

**What:** Route protection middleware that redirects unauthenticated users from `/dashboard/*` to `/login`.
**When to use:** 24-03 task. Additive — existing API calls unaffected.

```typescript
// widget/middleware.ts (at project root next to package.json)
import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

export async function middleware(request: NextRequest) {
  let response = NextResponse.next({ request });

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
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
    }
  );

  // CRITICAL: use getUser() not getSession()
  // getSession() only reads from cookie (no server validation)
  // getUser() calls GoTrue /auth/v1/user (validates token server-side)
  const {
    data: { user },
  } = await supabase.auth.getUser();

  const pathname = request.nextUrl.pathname;
  const isProtected =
    pathname.startsWith("/dashboard") || pathname.startsWith("/manager");

  if (!user && isProtected) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("next", pathname);
    return NextResponse.redirect(loginUrl);
  }

  return response;
}

export const config = {
  matcher: [
    // Match dashboard and manager routes, exclude _next/static, _next/image, favicon
    "/((?!_next/static|_next/image|favicon.ico).*)",
  ],
};
```

**Supabase client helpers:**
```typescript
// widget/lib/supabase/client.ts — browser client
import { createBrowserClient } from "@supabase/ssr";

export function createClient() {
  return createBrowserClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!
  );
}
```

```typescript
// widget/lib/supabase/server.ts — server component client
import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";

export async function createClient() {
  const cookieStore = await cookies();
  return createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return cookieStore.getAll();
        },
        setAll(cookiesToSet) {
          try {
            cookiesToSet.forEach(({ name, value, options }) =>
              cookieStore.set(name, value, options)
            );
          } catch {
            // Server Component — cookies can only be read, not set
          }
        },
      },
    }
  );
}
```

### Pattern 5: FastAPI get_optional_user Dependency

**What:** Non-enforcing JWT dependency. Decodes token if present, returns None if missing/invalid. Phase 24 uses this. Phase 25 switches to `get_current_user` (mandatory).
**When to use:** 24-03 task. Add to all dashboard FastAPI endpoints.

```python
# fastapi/dependencies/auth.py — NEW FILE
"""Auth dependencies for FastAPI.

Phase 24: get_optional_user — additive, non-enforcing.
Phase 25: get_current_user — mandatory enforcement.
"""
import json
import logging
from typing import Optional

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from dependencies.settings import get_settings

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticatedUser:
    """Decoded JWT claims for an authenticated Supabase user."""

    def __init__(self, payload: dict) -> None:
        self.user_id: str = payload["sub"]
        self.email: Optional[str] = payload.get("email")
        self.role: str = payload.get("role", "authenticated")
        app_meta = payload.get("app_metadata", {})
        self.user_role: str = app_meta.get("user_role", "agent")
        self.org_id: Optional[str] = app_meta.get("org_id")


def _decode_jwt(token: str) -> Optional[AuthenticatedUser]:
    """Decode and validate a Supabase HS256 JWT. Returns None on any failure."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
        )
        return AuthenticatedUser(payload)
    except jwt.ExpiredSignatureError:
        logger.debug("JWT expired")
        return None
    except jwt.InvalidTokenError as e:
        logger.debug("JWT invalid: %s", e)
        return None


def get_optional_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Optional[AuthenticatedUser]:
    """Non-enforcing JWT dependency for Phase 24 additive auth.

    Returns AuthenticatedUser if token is present and valid.
    Returns None if token is absent or invalid.
    Never raises HTTPException — additive-only.
    """
    if creds is None:
        return None
    return _decode_jwt(creds.credentials)


def get_optional_user_from_cookie(request: Request) -> Optional[AuthenticatedUser]:
    """Extract user from Supabase session cookie (for SSE endpoint).

    Cookie name: sb-<project-ref>-auth-token
    Cookie value: base64url-encoded JSON {"access_token": "...", "refresh_token": "..."}

    Used by SSE stream endpoint because EventSource cannot send Authorization headers.
    """
    import os
    cookie_name = os.environ.get("SUPABASE_COOKIE_NAME", "sb-local-auth-token")
    raw = request.cookies.get(cookie_name)
    if raw is None:
        return None
    try:
        # @supabase/ssr stores cookie as base64url-encoded JSON
        import base64
        try:
            # Try base64url decode first (new format)
            padded = raw + "=" * (-len(raw) % 4)
            data = json.loads(base64.urlsafe_b64decode(padded))
        except Exception:
            # Fall back to plain JSON (legacy format or dev)
            data = json.loads(raw)
        access_token = data.get("access_token")
        if not access_token:
            return None
        return _decode_jwt(access_token)
    except Exception:
        return None
```

**Settings update (add to existing Settings class):**
```python
# fastapi/dependencies/settings.py — add field to Settings class
class Settings(BaseSettings):
    # ... existing fields ...

    # Auth — added in Phase 24
    supabase_jwt_secret: str = ""  # optional in Phase 24 (non-enforcing)
```

### Pattern 6: Auth UI Pages (shadcn/ui)

**What:** Login, signup, password reset, MFA enrollment pages using existing shadcn/ui design system.
**When to use:** 24-02 task. Uses `createClient()` from `lib/supabase/client.ts`.

```typescript
// widget/app/login/page.tsx — simplified skeleton
"use client";
import { createClient } from "@/lib/supabase/client";
import { useRouter } from "next/navigation";

export default function LoginPage() {
  const supabase = createClient();
  const router = useRouter();

  async function handleEmailLogin(email: string, password: string) {
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (!error) router.push("/dashboard");
  }

  async function handleOAuth(provider: "google" | "github") {
    await supabase.auth.signInWithOAuth({
      provider,
      options: { redirectTo: `${location.origin}/auth/callback` },
    });
  }

  async function handleMagicLink(email: string) {
    await supabase.auth.signInWithOtp({
      email,
      options: { emailRedirectTo: `${location.origin}/auth/callback` },
    });
  }

  // ... render shadcn/ui form components
}
```

```typescript
// widget/app/auth/callback/route.ts — OAuth/magic link code exchange
import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export async function GET(request: NextRequest) {
  const { searchParams, origin } = new URL(request.url);
  const code = searchParams.get("code");
  const next = searchParams.get("next") ?? "/dashboard";

  if (code) {
    const cookieStore = await cookies();
    const supabase = createServerClient(
      process.env.NEXT_PUBLIC_SUPABASE_URL!,
      process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
      {
        cookies: {
          getAll: () => cookieStore.getAll(),
          setAll: (cs) => cs.forEach(({ name, value, options }) =>
            cookieStore.set(name, value, options)
          ),
        },
      }
    );
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) {
      return NextResponse.redirect(`${origin}${next}`);
    }
  }
  return NextResponse.redirect(`${origin}/login?error=auth_callback_failed`);
}
```

### Anti-Patterns to Avoid

- **Using `getSession()` in middleware instead of `getUser()`:** `getSession()` reads from cookie without server validation — a forged cookie passes. `getUser()` calls GoTrue `/auth/v1/user` for server-side validation. Use `getUser()` always in middleware.
- **Global JWT middleware in FastAPI:** Adding auth middleware at app level breaks Chatwoot webhooks and Langflow callbacks simultaneously. Use `Depends(get_optional_user)` per-route in Phase 24.
- **Hardcoding cookie name:** The Supabase cookie name is `sb-<project-ref>-auth-token` where project-ref is derived from `NEXT_PUBLIC_SUPABASE_URL`. Use `SUPABASE_COOKIE_NAME` env var to avoid hardcoding.
- **pgjwt installation:** Not needed for standalone GoTrue without PostgREST. Installing it adds unnecessary complexity.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| JWT signing/verification | Custom HMAC code | PyJWT + `GOTRUE_JWT_SECRET` | Edge cases in token expiry, claim validation |
| Password hashing | `hashlib` or `bcrypt` manually | GoTrue handles it | GoTrue uses bcrypt with proper salting internally |
| Refresh token rotation | Manual token store | GoTrue built-in (`GOTRUE_SECURITY_REFRESH_TOKEN_ROTATION_ENABLED`) | Rotation invalidation on reuse is complex |
| Session cookie management | Custom cookie code | @supabase/ssr cookie helpers | Browser storage, HttpOnly flags, SameSite, CSRF |
| Email templates | Custom mailer | GoTrue SMTP integration | Magic link, password reset emails are built-in |
| TOTP QR code generation | `pyotp` + `qrcode` | GoTrue `/auth/v1/factors` endpoint | Factor management, challenge/verify lifecycle |
| OAuth PKCE flow | Manual code_verifier | GoTrue + @supabase/ssr `signInWithOAuth()` | PKCE exchange is error-prone to implement |

**Key insight:** GoTrue is a purpose-built auth server. Every auth feature this phase requires (email/password, magic link, password reset, TOTP MFA, OAuth) is built into GoTrue as HTTP endpoints. The implementation work is env var configuration, not code.

## Common Pitfalls

### Pitfall 1: postgres Role Conflict
**What goes wrong:** PostgreSQL container uses `POSTGRES_USER=postgres_admin`. GoTrue migration SQL files hardcode the `postgres` role (e.g., `GRANT ... TO postgres`). GoTrue migrations fail on first start with permissions errors.
**Why it happens:** GoTrue assumes standard Supabase PostgreSQL image where superuser is named `postgres`.
**How to avoid:** Create a `postgres` superuser role as a non-disruptive alias: `CREATE ROLE postgres SUPERUSER LOGIN PASSWORD '...'`. Run this in pre-flight SQL before starting GoTrue. Verify role exists with `\du postgres` before deployment.
**Warning signs:** GoTrue container logs show `role "postgres" does not exist` and enters restart loop.

### Pitfall 2: pgjwt Not Required (Confirmed)
**What goes wrong (historical concern):** STATE.md flagged pgjwt extension availability in `pgvector/pgvector:pg16` as unverified.
**Resolution:** pgjwt is NOT required for standalone GoTrue. GoTrue signs JWTs in Go using `GOTRUE_JWT_SECRET`. The pgjwt PostgreSQL extension is only used by PostgREST's `auth.jwt()` function (not deployed). The `pgvector/pgvector:pg16` image does not include pgjwt and does not need to.
**Warning signs (false alarm):** Any task plan that says "install pgjwt extension" — this is unnecessary for this setup.

### Pitfall 3: Alembic Drops GoTrue Tables
**What goes wrong:** Running `alembic revision --autogenerate` after GoTrue creates `auth.*` tables generates DROP statements for auth.users, auth.sessions, etc.
**Why it happens:** Alembic reflects all schemas by default and treats unknown tables as candidates for deletion.
**How to avoid:** Apply the `include_name` filter in `env.py` (Pattern 3 above) BEFORE running GoTrue for the first time. Order: Alembic restriction → GoTrue startup → no conflict.
**Warning signs:** Migration file contains `op.drop_table('users', schema='auth')` — immediately delete without applying.

### Pitfall 4: Supabase Cookie Name Mismatch Between SSR and FastAPI
**What goes wrong:** The Supabase session cookie name is `sb-<project-ref>-auth-token`. The project-ref is derived from the first component of `NEXT_PUBLIC_SUPABASE_URL` host (e.g., `https://your-domain/auth/v1` → project-ref is `your-domain`). FastAPI SSE endpoint reads the cookie by name — wrong name means no auth.
**Why it happens:** Cookie name is auto-derived; developers assume a static name.
**How to avoid:** Set `SUPABASE_COOKIE_NAME` env var to match actual cookie name. Log the cookie name at FastAPI startup for verification. In development, use browser DevTools → Application → Cookies to confirm the exact cookie name.
**Warning signs:** SSE endpoint returns 401 even when user is logged in; cookie exists in browser but FastAPI can't find it.

### Pitfall 5: `getSession()` vs `getUser()` in Middleware
**What goes wrong:** Using `supabase.auth.getSession()` in middleware only reads the session cookie without server-side validation. A crafted or expired token passes the check.
**Why it happens:** `getSession()` is simpler and faster — no network call to GoTrue.
**How to avoid:** Always use `supabase.auth.getUser()` in `middleware.ts`. This makes a server-side call to GoTrue `/auth/v1/user` to validate the token. Accept the latency — middleware runs on every protected route request.
**Warning signs:** middleware.ts contains `getSession()` instead of `getUser()`.

### Pitfall 6: Next.js 15 - Cookie Handling in Server Components
**What goes wrong:** In Next.js 15 (React 19), `cookies()` from `next/headers` is async. Calling `cookies()` synchronously causes runtime errors.
**Why it happens:** Next.js 15 made `cookies()` async as part of making APIs consistently async.
**How to avoid:** `const cookieStore = await cookies()` — always await. The server client factory must be `async` and awaited at call sites.
**Warning signs:** `cookies()` called without `await`; TypeScript may not catch this if types are not strict.

### Pitfall 7: OAuth Redirect URI Mismatch
**What goes wrong:** Google/GitHub OAuth requires exact redirect URI registration. `GOTRUE_EXTERNAL_GOOGLE_REDIRECT_URI` must exactly match what's registered in Google Cloud Console.
**Why it happens:** Trailing slash, http vs https, port differences — any mismatch returns `redirect_uri_mismatch` error.
**How to avoid:** Register `https://{DOMAIN}/auth/v1/callback` in OAuth provider console. Use same value in `GOTRUE_EXTERNAL_*_REDIRECT_URI`. Do not use localhost URIs in production config.
**Warning signs:** OAuth flow returns `Error 400: redirect_uri_mismatch` after Google/GitHub redirect.

## Code Examples

### GoTrue anon key generation
GoTrue requires `NEXT_PUBLIC_SUPABASE_ANON_KEY` — a JWT signed with `GOTRUE_JWT_SECRET` for the `anon` role:

```bash
# Generate anon and service_role JWTs using GOTRUE_JWT_SECRET
# Use: https://jwt.io or a local tool
# Header: {"alg": "HS256", "typ": "JWT"}
# Anon payload:
{
  "role": "anon",
  "iss": "supabase",
  "iat": 1748390400,
  "exp": 1905811200
}
# service_role payload:
{
  "role": "service_role",
  "iss": "supabase",
  "iat": 1748390400,
  "exp": 1905811200
}
# Sign both with GOTRUE_JWT_SECRET (HS256)
# These become NEXT_PUBLIC_SUPABASE_ANON_KEY and SUPABASE_SERVICE_ROLE_KEY
```

### TOTP MFA Enrollment Flow
```typescript
// widget/app/mfa/enroll/page.tsx
async function enrollTotp() {
  const { data, error } = await supabase.auth.mfa.enroll({
    factorType: 'totp',
    friendlyName: 'Authenticator App',
  });
  // data.totp.qr_code — render as <img src={data.totp.qr_code} />
  // data.totp.secret — display for manual entry
  // data.id — factor_id for challenge/verify
}

async function verifyTotp(factorId: string, code: string) {
  const { data: challenge } = await supabase.auth.mfa.challenge({ factorId });
  const { error } = await supabase.auth.mfa.verify({
    factorId,
    challengeId: challenge.id,
    code,  // 6-digit TOTP code from authenticator app
  });
}
```

### Sign out with session cleanup
```typescript
// Ensure both GoTrue session and cookie are cleared
async function signOut() {
  await supabase.auth.signOut();
  router.push("/login");
}
```

### FastAPI endpoint with optional auth (Phase 24)
```python
# fastapi/routers/conversations.py — modified, not created
from dependencies.auth import get_optional_user, AuthenticatedUser
from typing import Optional

@router.get("/api/v1/conversations")
async def list_conversations(
    user: Optional[AuthenticatedUser] = Depends(get_optional_user),
    # ... existing params
):
    # Phase 24: log but don't enforce
    if user:
        logger.info("conversations.list", user_id=user.user_id)
    # ... existing implementation unchanged
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| @supabase/auth-helpers-nextjs | @supabase/ssr | 2023 | auth-helpers deprecated; breaks Server Components |
| python-jose for JWT | pyjwt[crypto] | 2022 (CVE) | python-jose has CVE-2022-29217; abandoned |
| GoTrue via Kong | GoTrue direct (Traefik routes /auth/v1/*) | 2024 community pattern | Kong not needed without PostgREST |
| pgjwt extension required | pgjwt deprecated/optional | PG17+ (2024) | Not needed for standalone GoTrue without PostgREST |
| @supabase/auth-ui-react | Custom shadcn/ui forms | 2024 | Auth UI library uses legacy client; custom forms align with design system |
| cookies() sync (Next.js 14) | cookies() async (Next.js 15) | Next.js 15 (2024) | Must await cookies() in all server component code |

**Deprecated/outdated:**
- `@supabase/auth-helpers-nextjs`: Deprecated. Do not use.
- `supabase/gotrue:latest` tag: Use pinned version `supabase/auth:v2.184.0`.
- `python-jose`: CVE, abandoned. Use `pyjwt[crypto]`.
- `GOTRUE_DB_DATABASE_URL` (deprecated): Use `DATABASE_URL` in newer versions.

## Open Questions

1. **SMTP provider selection**
   - What we know: GoTrue requires SMTP for email/password auth, magic links, password reset
   - What's unclear: Which SMTP provider the project uses (not in any config file)
   - Recommendation: Use `GOTRUE_MAILER_AUTOCONFIRM=true` in development to skip email confirmation; add real SMTP for production (any SMTP provider works)

2. **OAuth credentials availability**
   - What we know: Google and GitHub OAuth require client ID/secret from their respective developer consoles
   - What's unclear: Whether OAuth credentials are available for this deployment
   - Recommendation: Default `GOTRUE_EXTERNAL_GOOGLE_ENABLED=false`, `GOTRUE_EXTERNAL_GITHUB_ENABLED=false` in 24-01. Enable in a follow-up after credentials are obtained. AUTHUI-05 (OAuth buttons) can render the buttons in disabled state until enabled.

3. **Session cookie exact name in production**
   - What we know: Cookie name is `sb-<project-ref>-auth-token` where project-ref derives from `NEXT_PUBLIC_SUPABASE_URL`
   - What's unclear: The exact project-ref when `NEXT_PUBLIC_SUPABASE_URL` is `https://{DOMAIN}/auth/v1`
   - Recommendation: The project-ref would be the hostname portion. For `https://yourdomain.com/auth/v1`, it appears the cookie name is derived from the full host — must verify in browser after first login. Set `SUPABASE_COOKIE_NAME` as configurable env var.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.3.0 + pytest-asyncio 0.25.0 (FastAPI); vitest 4.x (Next.js) |
| Config file | fastapi/pyproject.toml `[tool.pytest.ini_options]`; widget/vite.config.ts (or vitest.config.ts) |
| Quick run command | `cd fastapi && uv run pytest tests/ -x --tb=short -q` |
| Full suite command | `cd fastapi && uv run pytest tests/ --tb=short && cd ../widget && pnpm test` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| AUTH-01..AUTH-08 | GoTrue issues JWT for each auth method | smoke (manual) | Manual: create test user via GoTrue API; verify JWT returned | N/A — GoTrue is external service |
| AUTH-01 | `get_optional_user` returns None for missing token | unit | `uv run pytest tests/test_auth.py::test_optional_user_missing -x` | ❌ Wave 0 |
| AUTH-02 | `get_optional_user` returns AuthenticatedUser for valid JWT | unit | `uv run pytest tests/test_auth.py::test_optional_user_valid -x` | ❌ Wave 0 |
| AUTH-03 | `get_optional_user` returns None for expired JWT | unit | `uv run pytest tests/test_auth.py::test_optional_user_expired -x` | ❌ Wave 0 |
| AUTH-04 | Cookie cookie-based extraction returns user | unit | `uv run pytest tests/test_auth.py::test_cookie_extraction -x` | ❌ Wave 0 |
| Alembic restriction | autogenerate does not include auth schema | unit | `uv run pytest tests/test_alembic.py::test_schema_restriction -x` | ❌ Wave 0 |
| AUTHUI-01..05 | Login/signup/reset/MFA/OAuth pages render | unit | `cd widget && pnpm test -- --reporter=verbose` | ❌ Wave 0 |
| middleware.ts | Unauthenticated → redirects to /login | unit | `cd widget && pnpm test -- middleware` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `cd fastapi && uv run pytest tests/test_auth.py -x --tb=short`
- **Per wave merge:** Full suite both fastapi + widget
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `fastapi/tests/test_auth.py` — covers get_optional_user, get_optional_user_from_cookie, JWT decode edge cases
- [ ] `fastapi/tests/test_alembic_restriction.py` — verifies env.py include_name filter excludes auth schema
- [ ] `widget/__tests__/middleware.test.ts` — middleware redirect behavior (mock @supabase/ssr getUser)
- [ ] `widget/__tests__/auth-pages.test.tsx` — login/signup/reset page renders and form submission

## Sources

### Primary (HIGH confidence)
- [Supabase Auth GitHub README](https://github.com/supabase/auth) — GoTrue env vars, DATABASE_URL, role requirements
- [DeepWiki: GoTrue Environment Variables](https://deepwiki.com/supabase/auth/2.1-environment-variables-reference) — Complete env var reference verified
- [Supabase @supabase/ssr docs](https://supabase.com/docs/guides/auth/server-side/creating-a-client) — createServerClient pattern, cookie handling, getUser vs getSession
- [pyjwt PyPI](https://pypi.org/project/PyJWT/) — v2.12.1 released March 2026; HS256 decode API
- [Alembic docs: include_name](https://alembic.sqlalchemy.org/en/latest/autogenerate.html#omitting-schema-names-from-the-autogenerate-process) — Schema restriction pattern
- [Supabase GitHub issue #36283](https://github.com/supabase/supabase/issues/36283) — pgjwt deprecation from PG17+; confirms pgjwt is PostgREST-specific

### Secondary (MEDIUM confidence)
- [Supabase GitHub Discussion #33843](https://github.com/orgs/supabase/discussions/33843) — External PostgreSQL setup with GoTrue; role requirements
- [Self-hosted Supabase + External PostgreSQL (dev.to)](https://dev.to/arthurkay/self-hosted-supabase-with-external-postgresql-apd) — DATABASE_URL format, pg_hba.conf notes
- [Supabase GitHub Discussion #35553](https://github.com/orgs/supabase/discussions/35553) — SSR cookie format (base64url JSON); `cookieEncoding` option

### Tertiary (LOW confidence)
- Web search: pgjwt + pgvector/pgvector:pg16 — no pre-built combined image found; confirms manual install needed if required (but it isn't for this use case)

## Metadata

**Confidence breakdown:**
- GoTrue env vars: HIGH — verified via DeepWiki official reference
- pgjwt resolution: HIGH — confirmed not required for standalone GoTrue without PostgREST
- postgres role conflict fix: MEDIUM — community-confirmed; exact SQL verified via PostgreSQL docs
- @supabase/ssr middleware pattern: HIGH — verified via official Supabase docs
- get_optional_user pattern: HIGH — standard FastAPI Depends pattern with PyJWT
- Alembic schema restriction: HIGH — verified via Alembic autogenerate docs
- Cookie name format: MEDIUM — confirmed pattern but exact name for this domain must be verified at runtime

**Research date:** 2026-03-18
**Valid until:** 2026-04-18 (GoTrue v2.x is stable; @supabase/ssr API stable as of 0.x)
