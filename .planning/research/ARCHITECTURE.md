# Architecture Research

**Domain:** Enterprise foundation integration — Supabase Auth + RLS + Observability + TLS + CI/CD for existing customer intelligence platform
**Researched:** 2026-03-17
**Confidence:** MEDIUM overall (Supabase self-hosted external DB is community-supported; JWT validation, RLS patterns, Traefik, observability are HIGH)

---

## Current Architecture (v1.3 Baseline)

Before describing the target, the existing system must be understood precisely because every v2.0 decision is an integration decision, not a greenfield one.

### Existing Container Map (9 containers)

```
networks: internal (bridge), proxy (bridge)

┌─────────────────────── proxy network ──────────────────────────────────────┐
│  nginx:80                                                                    │
│    /            → chatwoot:3000  (WebSocket upgrade for Chatwoot)            │
│    /api/v1/*    → aictx:8000                                                 │
│    /widget/*    → dashboard:3000                                             │
│    /dashboard   → dashboard:3000                                             │
│    /_next/      → dashboard:3000                                             │
└─────────────────────────────────────────────────────────────────────────────┘

┌──────────────────────── internal network ───────────────────────────────────┐
│  postgres (pgvector/pgvector:pg16)                                            │
│    databases: chatwoot_db, langflow_db, app_db                               │
│    user: postgres_admin                                                       │
│                                                                               │
│  redis (7-alpine)        — Chatwoot only (Sidekiq jobs, ActionCable)         │
│  chatwoot:3000           — depends: postgres, redis                           │
│  chatwoot-sidekiq        — depends: postgres, redis                           │
│  langflow:7860           — depends: postgres                                  │
│  ollama                  — Phi-4-mini local LLM                              │
│  aictx:8000              — FastAPI, asyncpg → app_db                         │
│  aictx-worker            — Procrastinate worker (ingest/extraction/assist/crm)│
│  dashboard:3000          — Next.js 15 App Router                             │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Existing FastAPI Endpoint Surface (all unprotected)

| Router | Endpoints | Auth Today |
|--------|-----------|------------|
| webhooks | POST /api/v1/webhooks/ingest | HMAC-SHA256 only |
| assist | GET /{id}/context, GET /{id}/stream (SSE), POST /{id}/refresh | None |
| conversations | GET / (list), GET /{id}/detail | None |
| analytics | GET /api/v1/analytics | None |
| langflow_callback | POST /api/v1/langflow/callback | Bearer token (static) |
| health | GET /health | None |

### Existing SSE Implementation (critical constraint)

The SSE stream at `/api/v1/assist/{id}/stream` uses `EventSourceResponse` from `sse-starlette`. The browser `EventSource` connects with no credentials. The stream is driven by `PostgresListener` singleton on `app.state.pg_listener` using asyncpg `LISTEN/NOTIFY`. EventSource cannot send custom headers — this is a hard W3C spec constraint that shapes the SSE auth design.

---

## Target Architecture (v2.0 Enterprise Foundation)

### System Overview

```
                        ┌──────────────────────────────────────────────────────┐
                        │                  BROWSER / CLIENT                     │
                        │  Next.js 15 App Router + @supabase/ssr               │
                        │  Session: sb-<ref>-auth-token cookie (SameSite=Lax)  │
                        └──────────────────┬───────────────────────────────────┘
                                           │ HTTPS (443)
                        ┌──────────────────▼───────────────────────────────────┐
                        │                TRAEFIK v3 (replaces nginx)            │
                        │  - TLS termination (Let's Encrypt or self-signed)     │
                        │  - Rate limiting middleware (InFlightReq + RateLimit) │
                        │  - Security headers (HSTS, CSP, X-Frame-Options)     │
                        │  - Routes via Docker labels:                          │
                        │      /auth/v1/*    → gotrue:9999                      │
                        │      /api/v1/*     → aictx:8000                       │
                        │      /dashboard*   → dashboard:3000                   │
                        │      /widget/*     → dashboard:3000                   │
                        │      /_next/*      → dashboard:3000                   │
                        │      /studio*      → supabase-studio:3000 (optional)  │
                        │      /grafana*     → grafana:3001 (optional)          │
                        │      /            → chatwoot:3000 (WebSocket upgrade) │
                        └──────┬──────────┬──────────────┬───────────────────--┘
                               │          │              │
             ┌─────────────────▼──┐  ┌────▼─────┐  ┌────▼────────────────────┐
             │   GoTrue:9999       │  │  aictx   │  │  dashboard:3000         │
             │  (Supabase Auth)    │  │  :8000   │  │  (Next.js 15)           │
             │                     │  │  FastAPI │  │                         │
             │  /auth/v1/signup    │  │          │  │  /login                 │
             │  /auth/v1/token     │  │  JWT     │  │  /dashboard/agent       │
             │  /auth/v1/user      │  │  validation  │  /dashboard/manager     │
             │  /auth/v1/logout    │  │  (PyJWT) │  │                         │
             │                     │  │          │  │  middleware.ts           │
             │  JWT HS256          │  │  RLS     │  │  @supabase/ssr          │
             │  shared secret      │  │  inject  │  │                         │
             └─────────┬───────────┘  └────┬─────┘  └─────────────────────────┘
                       │                   │
             ┌─────────▼───────────────────▼────────────────────────────────────┐
             │              PostgreSQL 16 (pgvector/pgvector:pg16)               │
             │                                                                    │
             │  database: app_db                                                  │
             │    schema: public  → aictx tables (customer_profiles,              │
             │                       conversation_meta, conversation_buffer,      │
             │                       kv_cache, assist_notification, etc.)         │
             │    schema: auth    → GoTrue tables (auth.users, auth.sessions,     │
             │                       auth.refresh_tokens, etc.)                   │
             │                                                                    │
             │  database: chatwoot_db  → Chatwoot                                │
             │  database: langflow_db  → Langflow                                │
             │                                                                    │
             │  Roles: postgres_admin, supabase_auth_admin,                      │
             │         authenticator, anon, authenticated, service_role           │
             └───────────────────────────────────────────────────────────────────┘
                       │
             ┌─────────▼──────────────────────────────────────────────────────┐
             │               OBSERVABILITY (internal network only)              │
             │                                                                   │
             │  Promtail ─────→ Loki:3100 ──────┐                               │
             │  aictx /metrics → Prometheus:9090 ├──→ Grafana:3001              │
             │  (OpenTelemetry/Tempo deferred)    │                               │
             └────────────────────────────────────────────────────────────────--┘
```

### New vs Modified Components

| Component | Status | What Changes |
|-----------|--------|-------------|
| nginx | REPLACED | Traefik takes over; nginx container and nginx.conf removed |
| postgres | MODIFIED | New `auth` schema added, new roles created, `user_roles` table added to `public` |
| gotrue | NEW | Supabase Auth — JWT issuance and session management |
| supabase-studio | NEW (optional) | Admin UI for user management |
| promtail | NEW | Docker log scraper |
| loki | NEW | Log aggregation |
| prometheus | NEW | Metrics scraper and store |
| grafana | NEW | Dashboards (logs + metrics) |
| aictx | MODIFIED | PyJWT dependency added, `Depends(get_current_user)` on protected endpoints, SET LOCAL RLS injection, structured JSON logging, /metrics endpoint |
| dashboard | MODIFIED | @supabase/ssr added, middleware.ts for route protection, login page, Bearer token forwarding |

**Container count:** Remove 1 (nginx), Add 7 (gotrue, supabase-studio, promtail, loki, prometheus, grafana, traefik) = 9 → 15 containers.

---

## Integration Architecture Decisions

### Decision 1: Supabase Self-Hosted — Minimal Service Set

**Recommended: 2 new containers (gotrue + supabase-studio). Kong not needed.**

The full Supabase self-hosted compose ships ~15 services. For this project, auth and admin UI are the only requirements.

**Kong's role in full Supabase stack:** Kong is Supabase's internal API gateway that routes browser requests across all Supabase services (GoTrue, PostgREST, Realtime, Storage) and handles JWT validation for PostgREST. Since we deploy none of those services — FastAPI handles our API, SQLAlchemy handles DB access, Traefik handles routing — Kong has no function.

**GoTrue without Kong:** GoTrue is a standalone HTTP service on port 9999. Kong is a router placed in front of it in the full Supabase stack. Removing Kong means Traefik routes `/auth/v1/*` directly to `gotrue:9999`. This is the correct approach for a standalone GoTrue deployment.

**Confidence:** MEDIUM. Official Supabase docs assume full stack with Kong. Community evidence (multiple self-hosted setups) confirms GoTrue functions independently when routing is handled by a separate reverse proxy.

**What to deploy:**

```yaml
gotrue:
  image: supabase/gotrue:latest
  environment:
    GOTRUE_DB_DATABASE_URL: postgres://supabase_auth_admin:CHANGEME@postgres:5432/app_db?search_path=auth
    GOTRUE_SITE_URL: https://your-domain
    GOTRUE_JWT_SECRET: CHANGEME_STRONG_JWT_SECRET
    GOTRUE_JWT_EXP: 3600
    GOTRUE_JWT_AUD: authenticated
    GOTRUE_API_HOST: 0.0.0.0
    GOTRUE_API_PORT: 9999
    # Email auth (minimal)
    GOTRUE_SMTP_HOST: ...
    GOTRUE_EXTERNAL_EMAIL_ENABLED: "true"
  networks: [internal, proxy]

supabase-studio:
  image: supabase/studio:latest
  # Admin UI for user management — protected by Traefik BasicAuth
  networks: [internal, proxy]
```

### Decision 2: PostgreSQL Sharing Strategy

**GoTrue shares the existing `app_db` database using a dedicated `auth` schema. Recommended.**

**Required pre-flight setup (before GoTrue starts):**

```sql
-- Run once against app_db via postgres_admin
CREATE ROLE supabase_auth_admin NOINHERIT CREATEROLE LOGIN PASSWORD 'CHANGEME';
CREATE ROLE authenticator NOINHERIT LOGIN PASSWORD 'CHANGEME';
CREATE ROLE anon NOLOGIN NOINHERIT;
CREATE ROLE authenticated NOLOGIN NOINHERIT;
CREATE ROLE service_role NOLOGIN NOINHERIT BYPASSRLS;

-- GoTrue runs its own migrations into the auth schema
GRANT supabase_auth_admin TO postgres_admin;

-- Also needed: postgres role alias (GoTrue migrations hardcode "postgres")
CREATE ROLE postgres SUPERUSER LOGIN PASSWORD 'CHANGEME';
-- OR: GRANT postgres_admin TO postgres;
```

**Known issue:** Some GoTrue migration files hardcode the `postgres` role. The existing postgres container uses `POSTGRES_USER=postgres_admin`. This will cause migration failures. Mitigation options:
1. Create a `postgres` role that is a superuser (cleanest for GoTrue)
2. Change `POSTGRES_USER` in `postgres.env` to `postgres` (requires recreating postgres container — disruptive)
3. Pre-run GoTrue migrations manually with `postgres_admin` and skip auto-migration

**Recommended:** Option 1 — create the `postgres` superuser role on the existing instance. Non-disruptive.

**GoTrue migrations:** GoTrue runs Alembic-style migrations automatically at startup, creating all `auth.*` tables. These are entirely isolated from aictx's Alembic migrations which operate on the `public` schema.

**Connection pooling impact:** GoTrue has its own internal connection pool. It does not use asyncpg or SQLAlchemy. The aictx asyncpg pool (size 5-20) and GoTrue's pool are independent. Total PostgreSQL connection budget:
- aictx asyncpg: 10-20
- aictx-worker Procrastinate psycopg: 5-10
- GoTrue: 5-10
- Chatwoot: 5-20
- Langflow: 5-10
- **Total: ~30-70 connections** — well within PostgreSQL default `max_connections=100`

**Backup impact:** `pg_dump app_db` now includes the `auth` schema. To exclude: `pg_dump --exclude-schema=auth app_db`. Both aictx and GoTrue data are in one backup file by default — acceptable for self-hosted single-tenant.

**Confidence:** MEDIUM. External PostgreSQL for GoTrue is community-supported. The `postgres` role migration issue is a documented real-world friction point.

### Decision 3: FastAPI + Supabase JWT Validation

**Pattern: Dependency injection per-route (not global middleware).**

Global middleware cannot be selectively excluded. Webhooks (externally called by Chatwoot) have no JWT and must bypass auth. Dependency injection is selective and explicit.

**Library: PyJWT (not python-jose).** PyJWT is actively maintained, simpler API, fewer transitive dependencies. `python-jose` has had CVEs and is less actively maintained as of 2025.

**Supabase JWT structure:**

```json
{
  "sub": "uuid-of-user",
  "email": "agent@company.com",
  "role": "authenticated",
  "aal": "aal1",
  "session_id": "uuid",
  "app_metadata": {
    "provider": "email",
    "org_id": "org_uuid",
    "user_role": "agent"
  },
  "user_metadata": {},
  "exp": 1234567890,
  "iat": 1234567800,
  "iss": "https://your-domain/auth/v1",
  "aud": "authenticated"
}
```

`org_id` and `user_role` are custom claims injected via the Custom Access Token Hook (PostgreSQL function).

**FastAPI dependency:**

```python
# fastapi/services/auth.py
import os
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

SUPABASE_JWT_SECRET = os.environ["SUPABASE_JWT_SECRET"]
bearer_scheme = HTTPBearer(auto_error=False)

class AuthenticatedUser(BaseModel):
    user_id: str       # JWT sub (UUID)
    email: str | None
    role: str          # "authenticated" | "service_role"
    user_role: str     # app_metadata.user_role: "agent" | "manager" | "admin"
    org_id: str | None # app_metadata.org_id

def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedUser:
    if creds is None:
        raise HTTPException(status_code=401, detail="Missing authorization")
    try:
        payload = jwt.decode(
            creds.credentials,
            SUPABASE_JWT_SECRET,
            algorithms=["HS256"],
            audience="authenticated",
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

    app_meta = payload.get("app_metadata", {})
    return AuthenticatedUser(
        user_id=payload["sub"],
        email=payload.get("email"),
        role=payload.get("role", "authenticated"),
        user_role=app_meta.get("user_role", "agent"),
        org_id=app_meta.get("org_id"),
    )
```

**Endpoint protection matrix:**

| Endpoint | Protection | Reason |
|----------|-----------|--------|
| POST /api/v1/webhooks/ingest | HMAC only (no JWT) | Called by Chatwoot — no Supabase session |
| POST /api/v1/langflow/callback | Bearer token (static key) | Called by Langflow — no Supabase session |
| GET /health | None | Infrastructure health check |
| GET /api/v1/assist/* | JWT required | Dashboard endpoints |
| GET /api/v1/conversations/* | JWT required | Dashboard endpoints |
| GET /api/v1/analytics* | JWT required | Dashboard endpoints |

**Custom claims via PostgreSQL Access Token Hook:**

```sql
-- Runs before every JWT issue; injects org_id and user_role into app_metadata
CREATE TABLE public.user_roles (
    user_id   uuid PRIMARY KEY REFERENCES auth.users(id),
    org_id    text NOT NULL,
    user_role text NOT NULL DEFAULT 'agent'  -- 'agent' | 'manager' | 'admin'
);

CREATE OR REPLACE FUNCTION public.custom_access_token_hook(event jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER AS $$
DECLARE
  claims jsonb;
  v_org_id text;
  v_user_role text;
BEGIN
  claims := event->'claims';
  SELECT org_id, user_role INTO v_org_id, v_user_role
  FROM public.user_roles
  WHERE user_id = (event->>'user_id')::uuid;

  IF FOUND THEN
    claims := jsonb_set(claims, '{app_metadata,org_id}', to_jsonb(v_org_id));
    claims := jsonb_set(claims, '{app_metadata,user_role}', to_jsonb(v_user_role));
  END IF;
  RETURN jsonb_set(event, '{claims}', claims);
END;
$$;

GRANT EXECUTE ON FUNCTION public.custom_access_token_hook TO supabase_auth_admin;
-- Register in GoTrue env: GOTRUE_HOOK_CUSTOM_ACCESS_TOKEN_URI=pg-functions://...
```

### Decision 4: Next.js + Supabase Auth (@supabase/ssr)

**@supabase/ssr is the correct package for Next.js 15 App Router.** The legacy `@supabase/auth-helpers-nextjs` is deprecated. `@supabase/ssr` is the current package.

**Session model:** The package stores sessions in cookies named `sb-<project_ref>-auth-token`. The cookie contains `{access_token, refresh_token}`. Cookies are NOT httpOnly by default — the JS refresh mechanism requires access to the refresh token. This is by design per Supabase.

**Middleware protection:**

```typescript
// widget/middleware.ts (project root or src/)
import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

export async function middleware(request: NextRequest) {
  let response = NextResponse.next({ request });

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,      // https://your-domain/auth/v1
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!, // GoTrue anon key
    {
      cookies: {
        getAll() { return request.cookies.getAll(); },
        setAll(cookiesToSet) {
          cookiesToSet.forEach(({ name, value, options }) => {
            response.cookies.set(name, value, options);
          });
        },
      },
    }
  );

  // CRITICAL: use getUser() not getSession() — getUser() revalidates with GoTrue server
  const { data: { user } } = await supabase.auth.getUser();

  // Protect dashboard routes
  const isProtected = request.nextUrl.pathname.startsWith("/dashboard") ||
                      request.nextUrl.pathname.startsWith("/agent") ||
                      request.nextUrl.pathname.startsWith("/manager");

  if (!user && isProtected) {
    return NextResponse.redirect(new URL("/login", request.url));
  }

  return response;
}

export const config = {
  matcher: ["/dashboard/:path*", "/agent/:path*", "/manager/:path*"],
};
```

**Auth state flow to FastAPI API calls:**

Dashboard makes API calls to FastAPI with `Authorization: Bearer <access_token>`. The access token comes from the Supabase session.

```typescript
// In Server Component (e.g., page.tsx)
import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";

export default async function Page() {
  const cookieStore = await cookies();
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    { cookies: { getAll: () => cookieStore.getAll(), setAll: () => {} } }
  );
  const { data: { session } } = await supabase.auth.getSession();

  // Call FastAPI with Bearer token
  const res = await fetch(`${process.env.AICTX_INTERNAL_URL}/api/v1/conversations`, {
    headers: { "Authorization": `Bearer ${session?.access_token}` },
  });
  ...
}
```

For client-side hooks (browser fetch), the access token is retrieved from the browser Supabase client: `supabase.auth.getSession()`.

### Decision 5: RLS Integration with SQLAlchemy Async

**Pattern: SET LOCAL per transaction. Pool-safe by design.**

`SET LOCAL` sets a variable for the current transaction only. When the transaction commits or rolls back, the variable is discarded. The connection returns to the pool with no residual state. No pool reset hook required.

**Contrast with SET (session-scoped):** `SET "request.jwt.claims" = ...` persists across transactions. A recycled connection from the pool carries the previous user's claims. Silent data leak. Never use `SET` for RLS claims injection.

**Implementation:**

```python
# fastapi/db/rls.py
import json
from contextlib import asynccontextmanager
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker
from services.auth import AuthenticatedUser

@asynccontextmanager
async def rls_session(session_factory: sessionmaker, user: AuthenticatedUser):
    """Yield an AsyncSession with RLS claims injected for this transaction."""
    async with session_factory() as session:
        async with session.begin():
            claims = json.dumps({
                "sub": user.user_id,
                "role": user.role,
                "app_metadata": {
                    "org_id": user.org_id,
                    "user_role": user.user_role,
                },
            })
            await session.execute(
                text("SET LOCAL \"request.jwt.claims\" = :claims"),
                {"claims": claims}
            )
            yield session
```

**PostgreSQL RLS policies accessing claims:**

```sql
-- auth.jwt() is NOT available without full Supabase stack
-- Use current_setting() with GoTrue standalone
ALTER TABLE customer_profiles ENABLE ROW LEVEL SECURITY;

CREATE POLICY cp_org_isolation ON customer_profiles
  USING (
    org_id = (
      current_setting('request.jwt.claims', true)::jsonb
      -> 'app_metadata' ->> 'org_id'
    )
  );
```

**Phase gate for RLS:** Enable RLS on tables only AFTER verifying all query paths inject claims. A table with RLS enabled and no matching claims returns zero rows (default-deny). Phased rollout by table, not all at once.

**Webhook and worker paths bypass RLS:** The ingest task (Procrastinate worker) writes data as `postgres_admin` which has `BYPASSRLS` implied by superuser. Webhook paths must not use `rls_session`. Worker tasks operate on behalf of the platform, not a specific user — this is correct.

### Decision 6: Reverse Proxy — Traefik Replaces Nginx

**Traefik v3 is the correct choice.** Rationale:
- Built-in rate limiting middleware (no nginx-module or Lua required)
- Built-in security headers middleware
- Automatic TLS via Let's Encrypt (http-01 or dns-01)
- Docker label-based routing (no manual config file update when adding services)
- Supabase's Kong is not deployed — no conflict

**Routing equivalence (nginx.conf → Traefik labels):**

| nginx location | Traefik route | Service |
|---------------|---------------|---------|
| NEW `/auth/v1/*` | `/auth/v1/` PathPrefix | gotrue:9999 |
| `/api/v1/*` | `/api/v1/` PathPrefix | aictx:8000 |
| `/dashboard` | `/dashboard` PathPrefix | dashboard:3000 |
| `/widget/` | `/widget/` PathPrefix | dashboard:3000 |
| `/_next/` | `/_next/` PathPrefix | dashboard:3000 |
| `/` | catch-all | chatwoot:3000 |

**Rate limiting via Traefik middleware:**

```yaml
# traefik dynamic config
http:
  middlewares:
    api-ratelimit:
      rateLimit:
        average: 100      # requests/second per source IP
        burst: 50
        period: 1s
    security-headers:
      headers:
        stsSeconds: 31536000
        frameDeny: true
        contentTypeNosniff: true
        browserXssFilter: true
```

**WebSocket support (Chatwoot):** Traefik handles WebSocket upgrades natively. No special configuration needed unlike nginx's `proxy_set_header Upgrade` block.

**SSE support:** Traefik passes SSE through by default. The `X-Accel-Buffering: no` header that aictx already sets is still respected.

**Request flow with auth:**

```
Browser → HTTPS → Traefik (TLS + rate-limit + headers) → aictx (FastAPI)
                                                              │
                                                      get_current_user(Depends)
                                                      jwt.decode(HS256)
                                                              │
                                                      rls_session(user)
                                                      SET LOCAL claims
                                                              │
                                                      SQLAlchemy query
                                                      (PG RLS enforced)
```

### Decision 7: Observability Integration

**Stack: Promtail + Loki + Prometheus + Grafana.**

OpenTelemetry traces (Tempo) deferred to post-v2.0 — requires instrumenting every service and adds 2+ containers. Logs and metrics cover operational requirements for v2.0.

**FastAPI structured logging:**

```python
# fastapi/services/logging.py
import json, logging

class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps({
            "ts": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "user_id": getattr(record, "user_id", None),
            "conv_id": getattr(record, "conv_id", None),
        })
```

**Prometheus metrics via `prometheus-fastapi-instrumentator`:**

```python
from prometheus_fastapi_instrumentator import Instrumentator
# In lifespan startup:
Instrumentator().instrument(app).expose(app, endpoint="/metrics")
```

**Promtail config:** Scrapes Docker container logs via the Docker socket. No log agent needed on individual containers — all write to stdout/stderr.

**Grafana provisioning:** Data sources configured via YAML files mounted into the Grafana container. Prometheus at `http://prometheus:9090`, Loki at `http://loki:3100`.

**Network isolation:** All observability services on the `internal` network only. Grafana is optionally exposed via Traefik behind BasicAuth. No observability ports are publicly accessible.

### Decision 8: Migration Path — Incremental Auth Adoption

**Order is critical. Wrong order causes production outage.**

```
Step 1: Infrastructure swap (zero behavior change to users)
  ├── Replace nginx with Traefik (identical routing, add TLS)
  ├── Add GoTrue container
  ├── Run DB pre-flight: create roles, add auth schema
  ├── Start GoTrue (auto-migrates auth.* tables)
  ├── Add Observability stack
  └── VERIFICATION: all existing endpoints respond identically

Step 2: Auth surface, opt-in (additive, non-breaking)
  ├── Add @supabase/ssr to Next.js dashboard
  ├── Add /login page
  ├── Add middleware.ts (protects /dashboard routes)
  ├── Add get_current_user dependency to NEW endpoints only
  ├── Add optional JWT logging to existing endpoints (log but not reject)
  └── VERIFICATION: unauthenticated API calls still work

Step 3: Enforcement on protected endpoints
  ├── Switch JWT dependency to mandatory on dashboard endpoints
  ├── Add user_roles table + custom_access_token_hook
  ├── Update Next.js to pass Bearer token on all API calls
  └── VERIFICATION: all dashboard API calls succeed with valid JWT

Step 4: RLS (table by table)
  ├── Add org_id column to aictx tables (Alembic migration, nullable)
  ├── Backfill org_id for existing data
  ├── Add rls_session injection to all protected query paths
  ├── Enable RLS + create policies on customer_profiles
  ├── VERIFICATION: queries return correct org-scoped data
  ├── Enable RLS on conversation_meta
  ├── Continue table by table...
  └── VERIFICATION: full test suite with RLS enabled

Step 5: Hardening
  ├── Traefik rate limiting tuned
  ├── Security headers audit (CSP policy finalized)
  ├── CORS restricted to known origins
  ├── API key rotation for Langflow callback
  └── CI/CD pipeline (GitHub Actions with lint + type-check + test gates)
```

**Optional auth dependency pattern for Step 2:**

```python
def get_optional_user(
    creds: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
) -> AuthenticatedUser | None:
    if creds is None:
        return None
    try:
        return validate_jwt(creds.credentials)
    except Exception:
        return None
```

Apply `Depends(get_optional_user)` to existing endpoints during Step 2. Log presence/absence. Switch to `Depends(get_current_user)` in Step 3.

### Decision 9: SSE Authentication Strategy

**Decision: Cookie-based auth using the Supabase session cookie.**

EventSource cannot send custom headers — this is a hard W3C constraint, not a browser bug. Options evaluated:

| Option | Verdict | Reason |
|--------|---------|--------|
| Cookie-based (Supabase session) | **RECOMMENDED** | Automatic, no JS change, works same-origin |
| Query param `?token=jwt` | Avoid | JWT in URL → server access logs, browser history |
| Short-lived one-time token | Fallback if cross-origin | Complex but solves cross-origin SSE |
| Supabase Realtime channels | Overkill | Requires 3+ new containers, full Supabase stack |

**Why cookie works:** The Supabase `sb-<ref>-auth-token` cookie is `SameSite=Lax`. Browsers send it automatically with `EventSource` connections to the same origin. The dashboard and API are served through the same domain via Traefik — same-origin constraint is satisfied.

**The cookie value** is a JSON string: `{"access_token": "jwt...", "refresh_token": "..."}`. The FastAPI endpoint must parse the JSON to extract `access_token` before JWT decoding.

**FastAPI SSE endpoint with cookie auth:**

```python
@router.get("/{conversation_id}/stream")
async def stream_assist(
    request: Request,
    conversation_id: str,
    last_event_id: str | None = Header(None, alias="Last-Event-ID"),
) -> EventSourceResponse:
    # Extract JWT from Supabase session cookie
    # Cookie name: sb-<project_ref>-auth-token
    # Cookie value: JSON {"access_token": "...", "refresh_token": "..."}
    import json as _json
    cookie_name = os.environ.get("SUPABASE_COOKIE_NAME", "sb-local-auth-token")
    raw_cookie = request.cookies.get(cookie_name)
    if raw_cookie is None:
        raise HTTPException(status_code=401, detail="SSE requires Supabase session cookie")
    try:
        cookie_data = _json.loads(raw_cookie)
        access_token = cookie_data.get("access_token")
        user = validate_supabase_jwt(access_token)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid session")

    pg_listener = request.app.state.pg_listener
    async with get_async_session() as session:
        generator = assist_event_generator(
            conversation_id, pg_listener, session, last_event_id=last_event_id
        )
        return EventSourceResponse(
            generator, ping=15, headers={"X-Accel-Buffering": "no"}
        )
```

**Cross-origin fallback (if needed):** If a future requirement places the dashboard and API on different origins, use a short-lived one-time token: `POST /api/v1/auth/sse-token` (authenticated) returns a 30-second UUID token stored in `kv_cache`. Client connects `EventSource('/stream?sse_token=...')`. FastAPI validates and deletes immediately. This is complex — defer unless cross-origin SSE is required.

---

## System Overview Diagram — Complete Data Flows

### Auth Flow (Login → Subsequent Requests)

```
1. Browser → POST /auth/v1/token?grant_type=password (Traefik → GoTrue:9999)
2. GoTrue validates credentials against auth.users in app_db
3. GoTrue issues JWT (HS256, signed with SUPABASE_JWT_SECRET)
4. GoTrue calls custom_access_token_hook → injects org_id, user_role
5. @supabase/ssr sets sb-<ref>-auth-token cookie (SameSite=Lax)
6. Subsequent requests:
   Browser → GET /api/v1/conversations (Authorization: Bearer <jwt>)
   → Traefik → aictx
   → get_current_user: jwt.decode(token, SUPABASE_JWT_SECRET, aud="authenticated")
   → rls_session: SET LOCAL "request.jwt.claims" = '{sub, app_metadata}'
   → SQLAlchemy query → PostgreSQL (RLS policies filter by org_id)
   → Response
```

### Webhook Ingest Flow (Unchanged)

```
Chatwoot → POST /api/v1/webhooks/ingest (Traefik → aictx)
→ HMAC-SHA256 verify (existing)
→ Procrastinate task dispatch (no JWT, no RLS — worker runs as postgres_admin)
```

### SSE Auth Flow

```
Browser EventSource("/api/v1/assist/123/stream")
[browser sends sb-<ref>-auth-token cookie automatically — same origin]
→ Traefik → aictx
→ stream_assist: parse cookie JSON → extract access_token → jwt.decode()
→ assist_event_generator (unchanged logic)
→ EventSourceResponse
```

### Observability Flow

```
aictx stdout (JSON) ──────────────────────────────────────────────┐
chatwoot stdout      ─────────── Promtail (Docker socket) ───────→ Loki
traefik access logs  ──────────────────────────────────────────────┘
aictx GET /metrics ──────── Prometheus scrape ──────────────────────┐
                                                                      ├→ Grafana
Loki ─────────────────────────────────────────────────────────────────┘
```

---

## Component Responsibilities (v2.0)

| Component | Responsibility | Communicates With |
|-----------|---------------|-------------------|
| Traefik | TLS, rate limiting, security headers, routing | All services via Docker labels |
| GoTrue | JWT issuance, session management, user CRUD | postgres (auth schema), custom_access_token_hook |
| aictx | Business logic, JWT validation, RLS claims injection, metrics | postgres, GoTrue (shared JWT secret) |
| dashboard | UI, session management, auth state, Bearer forwarding | GoTrue (/auth/v1), aictx (/api/v1) |
| supabase-studio | User admin UI | GoTrue, postgres |
| postgres | Application data + auth schema + task queue | aictx, GoTrue, Chatwoot, Langflow |
| Prometheus | Metrics scraping and storage | aictx /metrics |
| Loki | Log aggregation | Promtail |
| Promtail | Docker container log scraping | Docker socket, Loki |
| Grafana | Visualization of logs + metrics | Prometheus, Loki |

---

## Architectural Patterns

### Pattern 1: Dependency Injection for Selective Endpoint Protection

**What:** Apply `Depends(get_current_user)` per-route or per-router, not as global middleware.
**When:** Mixed protected/unprotected endpoints in the same FastAPI app.
**Trade-offs:** Explicit (good for maintainability). Each new endpoint must add the dependency or be in a protected router. Mitigate with `APIRouter(dependencies=[Depends(get_current_user)])` to protect all routes in a router at once.

### Pattern 2: SET LOCAL for Transaction-Scoped RLS Claims

**What:** Inject JWT claims into `request.jwt.claims` via `SET LOCAL` inside `session.begin()`.
**When:** Every database transaction that serves a user request.
**Trade-offs:** ~0.1ms overhead per request (one extra SQL statement). Transaction-scoped — discarded on commit/rollback. Pool-safe. Worker tasks (Procrastinate) skip this — they run as superuser and bypass RLS by design.

### Pattern 3: Custom Access Token Hook for RBAC Claims

**What:** PostgreSQL function called by GoTrue before every JWT issue. Injects `org_id` and `user_role` from `user_roles` table into `app_metadata`.
**When:** Required for org-scoped RLS and role-based authorization decisions.
**Trade-offs:** One DB query at token issue time. Claims cached in JWT for its 1-hour lifetime — no per-request overhead.

### Pattern 4: Cookie-Based SSE Auth (Same-Origin)

**What:** Use the Supabase `sb-<ref>-auth-token` session cookie for SSE authentication. Browser sends it automatically.
**When:** SSE endpoints — EventSource API cannot send custom headers.
**Trade-offs:** Requires same-origin deployment (dashboard and API on same domain). Satisfied by Traefik routing both through the same domain. If cross-origin is ever needed, implement short-lived one-time tokens.

---

## Anti-Patterns

### Anti-Pattern 1: Global Auth Middleware Blocking Webhooks

**What people do:** Apply JWT validation middleware to all routes globally.
**Why it's wrong:** Webhook endpoints (`/api/v1/webhooks/ingest`) are called by Chatwoot with HMAC, not Supabase JWTs. Global middleware blocks them with 401.
**Do this instead:** `Depends(get_current_user)` only on dashboard/internal endpoints. Webhook routes use HMAC verification only.

### Anti-Pattern 2: SET (Session-Scoped) for RLS Claims

**What people do:** `await session.execute(text("SET \"request.jwt.claims\" = :c"))` without `SET LOCAL`.
**Why it's wrong:** Session-scoped SET persists after the transaction ends. A recycled connection from the pool carries user A's claims. User B's request gets user A's data — silent data leak.
**Do this instead:** `SET LOCAL "request.jwt.claims" = :claims` inside `session.begin()`. Transaction-scoped — discarded automatically.

### Anti-Pattern 3: Deploying Kong Without Need

**What people do:** Copy full Supabase docker-compose.yml including Kong, vector, logflare, postgrest, realtime, storage.
**Why it's wrong:** 8+ extra containers, Kong needs declarative config maintenance, adds single point of failure, all for routing GoTrue — which Traefik handles already.
**Do this instead:** Route Traefik directly to `gotrue:9999` at `/auth/v1/*`. Kong is Supabase's internal multi-service router, not a GoTrue dependency.

### Anti-Pattern 4: Enabling RLS Before Injecting Claims

**What people do:** `ALTER TABLE X ENABLE ROW LEVEL SECURITY` and create policies, then fix the broken queries.
**Why it's wrong:** PostgreSQL default-deny: a table with RLS and no matching policy returns zero rows silently. All existing queries that don't set `request.jwt.claims` return empty results.
**Do this instead:** Enable RLS per-table only after verifying all code paths touching that table inject claims via `SET LOCAL`. Enable one table at a time in staging. Verify test suite passes before production.

### Anti-Pattern 5: Query Parameter Token for SSE

**What people do:** `const es = new EventSource('/stream?token=' + jwt)`.
**Why it's wrong:** JWT appears in server access logs (Traefik, aictx), browser history, Referer headers on subsequent navigations, and analytics tracking.
**Do this instead:** Cookie-based auth on same-origin. If cross-origin is required, use short-lived one-time tokens (30s TTL, single-use, stored in kv_cache).

### Anti-Pattern 6: Starting GoTrue Before Pre-Flight DB Setup

**What people do:** Start GoTrue container without creating required roles first.
**Why it's wrong:** GoTrue migrations fail if `supabase_auth_admin` role doesn't exist or if migrations hardcoding `postgres` role fail.
**Do this instead:** Run `init-supabase-roles.sql` script as a Docker init container or pre-flight step before GoTrue starts. Use `depends_on` with a condition to enforce ordering.

---

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| GoTrue | Traefik routes `/auth/v1/*` → `gotrue:9999` | JWT secret shared via `SUPABASE_JWT_SECRET` env var |
| GoTrue → PostgreSQL | GOTRUE_DB_DATABASE_URL → `app_db` with auth schema | Requires roles pre-created |
| Prometheus | Scrapes `aictx:8000/metrics` | `prometheus-fastapi-instrumentator` auto-exposes |
| Loki | Receives pushed logs from Promtail | Promtail mounts `/var/run/docker.sock` |
| Traefik | Docker socket for service discovery, labels per service | Replaces nginx.conf blocks |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| dashboard → GoTrue | HTTPS via Traefik, @supabase/ssr cookie management | getUser() validates against GoTrue server on each protected page |
| dashboard → aictx | HTTP `Authorization: Bearer <access_token>` | Token from Supabase session |
| aictx → PostgreSQL (user requests) | asyncpg pool with SET LOCAL for RLS | rls_session context manager |
| aictx → PostgreSQL (webhooks/workers) | asyncpg pool, no RLS injection | Runs as superuser, bypasses RLS |
| GoTrue → PostgreSQL | Direct connection to `auth` schema via `supabase_auth_admin` | Separate pool, schema-isolated |
| Promtail → containers | Docker socket log scraping | All services write to stdout/stderr |
| Prometheus → aictx | HTTP GET `/metrics` every 15s | `prometheus-fastapi-instrumentator` |

---

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| 0-50 agents | Current 15-container architecture is sufficient. Single PostgreSQL, asyncpg pool, GoTrue direct on same DB. |
| 50-500 agents | Add Supavisor (Supabase connection pooler) between services and PostgreSQL. Increase `max_connections`. Consider separating GoTrue onto a dedicated PostgreSQL instance. |
| 500+ agents | Separate auth infrastructure (dedicated GoTrue + DB). Read replicas for analytics queries. Redis or external pub/sub for SSE fan-out (replace asyncpg LISTEN/NOTIFY). |

### Scaling Priorities

1. **First bottleneck:** PostgreSQL connection saturation. At scale, the asyncpg pool and GoTrue pool compete for connections. Fix: add Supavisor (PgBouncer-compatible) as a proxy in front of PostgreSQL.
2. **Second bottleneck:** SSE connection count. Each active SSE stream holds an asyncio.Queue subscribed to PostgresListener. At 200+ concurrent streams, the fan-out and queue memory become significant. Fix: externalize pub/sub to Redis pub/sub or Supabase Realtime.

---

## Sources

- [Supabase Self-Hosting Docker Guide](https://supabase.com/docs/guides/self-hosting/docker) — official (HIGH confidence)
- [Supabase Auth Architecture](https://supabase.com/docs/guides/auth/architecture) — official (HIGH confidence)
- [Supabase JWT Claims Reference](https://supabase.com/docs/guides/auth/jwt-fields) — official (HIGH confidence)
- [Supabase Custom Access Token Hook](https://supabase.com/docs/guides/auth/auth-hooks/custom-access-token-hook) — official (HIGH confidence)
- [Supabase RBAC with Custom Claims](https://supabase.com/docs/guides/database/postgres/custom-claims-and-role-based-access-control-rbac) — official (HIGH confidence)
- [Supabase Server-Side Auth for Next.js (@supabase/ssr)](https://supabase.com/docs/guides/auth/server-side/nextjs) — official (HIGH confidence)
- [PostgreSQL Roles in Supabase](https://supabase.com/docs/guides/database/postgres/roles) — official (HIGH confidence)
- [GoTrue roles/schema community discussion](https://github.com/orgs/supabase/discussions/35568) — MEDIUM confidence
- [Supabase External PostgreSQL community guide](https://dev.to/arthurkay/self-hosted-supabase-with-external-postgresql-apd) — MEDIUM confidence
- [Configure External PostgreSQL discussion](https://github.com/orgs/supabase/discussions/33843) — MEDIUM confidence
- [Supabase self-hosting runbook (Gosign)](https://www.gosign.de/en/magazine/supabase-self-hosting/) — MEDIUM confidence (confirms Kong role, community validated)
- [Validating Supabase JWT in FastAPI (PyJWT)](https://dev.to/zwx00/validating-a-supabase-jwt-locally-with-python-and-fastapi-59jf) — MEDIUM confidence
- [FastAPI observability reference implementation](https://github.com/blueswen/fastapi-observability) — HIGH confidence (reference repo)
- [Traefik vs Nginx vs Caddy 2025](https://drcodes.com/posts/nginx-vs-caddy-vs-traefik-best-reverse-proxy-for-microservices-2025) — MEDIUM confidence
- [SQLAlchemy Connection Pooling docs](https://docs.sqlalchemy.org/en/20/core/pooling.html) — official (HIGH confidence)
- Direct codebase inspection: `docker-compose.yml`, `nginx/nginx.conf`, `fastapi/routers/assist.py`, `fastapi/services/sse_hub.py`, `fastapi/db/engine.py`, `postgres/init-databases.sql` — HIGH confidence

---

*Architecture research for: v2.0 Enterprise Foundation — Supabase Auth + RLS + Observability integration*
*Researched: 2026-03-17*
