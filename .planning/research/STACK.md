# Stack Research

**Domain:** Enterprise Foundation — Auth, RBAC, Observability, API Security, CI/CD, TLS (v2.0)
**Researched:** 2026-03-17
**Confidence:** MEDIUM-HIGH (most libraries verified via official docs/PyPI; Supabase self-hosted external-DB path has community-documented rough edges — see critical notes)

> This file covers ONLY stack additions/changes required for the v2.0 Enterprise Foundation milestone.
> The existing validated stack is unchanged (FastAPI + SQLAlchemy async + asyncpg + PostgreSQL 16 +
> Procrastinate + Next.js 15 + shadcn/ui + Tailwind CSS + Docker Compose + Nginx).
> Do not re-introduce or alter those decisions.

---

## Context: What Already Exists (Do Not Re-research)

- FastAPI + SQLAlchemy async + asyncpg + PostgreSQL 16 (pgvector + procrastinate schemas)
- Procrastinate (PostgreSQL-native task queue), psycopg3 for Procrastinate, asyncpg for LISTEN/NOTIFY
- Next.js 15 App Router + shadcn/ui + Tailwind CSS + Recharts
- Docker Compose (9 containers), Nginx reverse proxy
- Alembic migrations, HMAC webhook verification, Bearer token callback auth

---

## Recommended Stack

### 1. Authentication — Supabase Auth (GoTrue only)

| Technology | Version | Docker Image | Purpose | Why Recommended |
|------------|---------|-------------|---------|-----------------|
| supabase/auth | v2.184.0 | `supabase/auth:v2.184.0` | JWT issuance, session management, user CRUD, password reset | Eliminates all custom auth code; GoTrue ships with email/password, magic-link, OAuth, MFA; production-hardened |
| PyJWT | 2.12.1 | — (Python package) | FastAPI JWT validation | Pure Python; RS256 + HS256; actively maintained (v2.12.1 released March 2026); `python-jose` is abandoned (last release 2022, known CVEs) |
| @supabase/ssr | 0.x latest | — (npm package) | Next.js 15 App Router auth client | Official replacement for deprecated `@supabase/auth-helpers-nextjs`; handles cookie-based sessions with Server Components and Server Actions |
| @supabase/supabase-js | 2.x latest | — (npm package) | Supabase base client dependency | Required by `@supabase/ssr` |

**Architecture decision — Supabase Auth with SHARED PostgreSQL 16 instance:**

GoTrue connects to any PostgreSQL via `DATABASE_URL` / `GOTRUE_DB_DRIVER=postgres`. It creates its own `auth` schema and does not touch the `public` schema where application data lives.

This means the Supabase "installation" is ONE new Docker container: `supabase/auth`. Skip all other Supabase services.

**Services to skip from Supabase stack:**
- Kong API gateway — we have Traefik; Kong duplicates functionality
- PostgREST — we have FastAPI; PostgREST is irrelevant
- Supabase Studio — dev convenience only; exclude from production
- Realtime, Storage, imgproxy, Edge Functions — not needed for this project

**Required steps to use existing PostgreSQL:**

```bash
# 1. Create required roles on existing PostgreSQL
psql -U postgres aictx << 'EOF'
CREATE ROLE supabase_auth_admin NOINHERIT CREATEROLE LOGIN PASSWORD 'your-auth-admin-password';
CREATE ROLE authenticator NOINHERIT LOGIN PASSWORD 'your-authenticator-password';
CREATE ROLE anon NOLOGIN NOINHERIT;
CREATE ROLE authenticated NOLOGIN NOINHERIT;
CREATE ROLE service_role NOLOGIN NOINHERIT BYPASSRLS;
GRANT anon, authenticated TO authenticator;
EOF

# 2. Install pgjwt extension (required by GoTrue)
# If using stock PostgreSQL 16, install from source or use supabase-postgres image
# On Ubuntu/Debian: apt-get install postgresql-16-pgjwt

# 3. Run GoTrue migration scripts against existing DB (one-time init)
# These scripts are in docker/volumes/db/init/ of supabase/supabase repo
# They create the auth schema, tables, and functions
```

**Docker Compose service:**
```yaml
supabase-auth:
  image: supabase/auth:v2.184.0
  environment:
    GOTRUE_DB_DRIVER: postgres
    DATABASE_URL: postgres://supabase_auth_admin:${AUTH_DB_PASSWORD}@postgres:5432/aictx
    GOTRUE_SITE_URL: ${SITE_URL}
    GOTRUE_URI_ALLOW_LIST: ${SITE_URL}
    GOTRUE_DISABLE_SIGNUP: "false"
    GOTRUE_JWT_SECRET: ${JWT_SECRET}
    GOTRUE_JWT_EXP: 3600
    GOTRUE_JWT_DEFAULT_GROUP_NAME: authenticated
    API_EXTERNAL_URL: ${API_EXTERNAL_URL}
    PORT: 9999
  depends_on:
    postgres:
      condition: service_healthy
```

**FastAPI JWT validation pattern (HS256):**

```python
# fastapi/dependencies/auth.py
import os
import jwt  # PyJWT
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

bearer_scheme = HTTPBearer()
SUPABASE_JWT_SECRET = os.getenv("SUPABASE_JWT_SECRET")

async def require_auth(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> dict:
    try:
        payload = jwt.decode(
            credentials.credentials,
            SUPABASE_JWT_SECRET,
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "role"]},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")
    return payload

async def require_manager(claims: dict = Depends(require_auth)) -> dict:
    if claims.get("role") != "manager":
        raise HTTPException(status_code=403, detail="Manager role required")
    return claims
```

For RS256 (asymmetric — recommended for production to enable key rotation without secret sharing):
```python
from jwt import PyJWKClient
jwks_client = PyJWKClient("http://supabase-auth:9999/.well-known/jwks.json")

async def require_auth(credentials: ...) -> dict:
    signing_key = jwks_client.get_signing_key_from_jwt(credentials.credentials)
    payload = jwt.decode(credentials.credentials, signing_key, algorithms=["RS256"])
    return payload
```

**Next.js 15 client setup:**
```typescript
// lib/supabase/client.ts
import { createBrowserClient } from '@supabase/ssr'

export function createClient() {
  return createBrowserClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!
  )
}
```

**RBAC approach — application-layer, not database RLS:**

Since we use FastAPI (not PostgREST), Supabase RLS policies (`auth.uid()`) are NOT automatically enforced — they require injecting JWT claims into each PostgreSQL session via `SET LOCAL`. For v2.0, apply RBAC at the FastAPI `Depends()` layer:
- Extract `role` from JWT claim (`anon`, `authenticated`, `manager`, `agent`)
- Apply role checks via dependency injection in route definitions
- Database RLS as optional Phase 2 hardening (requires session-level `SET LOCAL "request.jwt.claims"` before every query)

---

### 2. Reverse Proxy — Traefik v3 (replaces Nginx)

| Technology | Version | Docker Image | Purpose | Why Recommended |
|------------|---------|-------------|---------|-----------------|
| Traefik | v3.6.10 | `traefik:v3.6` | Reverse proxy, auto-TLS (ACME/Let's Encrypt), rate limiting, security headers, Docker service discovery | Rate limiting and security headers are first-class built-in middleware; ACME is zero-config; Docker label routing eliminates nginx.conf management |

**Why Traefik over Caddy:**
- Caddy's official Docker image has NO built-in rate limiting. `caddy-ratelimit` requires building a custom Caddy image with the plugin — adds CI/CD complexity.
- Traefik `ratelimit` middleware is built-in and configurable per-route via Docker labels (average, burst, period, sourceCriterion).
- Traefik's web dashboard provides live route inspection — operational value.

**Why Traefik over keeping Nginx:**
- Nginx requires manual cert management (certbot + cron); Traefik ACME is zero-config.
- Nginx requires config reload on route changes; Traefik detects Docker container changes automatically.
- Nginx security headers are per-location blocks; Traefik middleware is reusable and composable.

**Core Docker Compose service:**
```yaml
traefik:
  image: traefik:v3.6
  command:
    - --api.dashboard=true
    - --providers.docker=true
    - --providers.docker.exposedbydefault=false
    - --entrypoints.web.address=:80
    - --entrypoints.websecure.address=:443
    - --certificatesresolvers.letsencrypt.acme.httpchallenge=true
    - --certificatesresolvers.letsencrypt.acme.httpchallenge.entrypoint=web
    - --certificatesresolvers.letsencrypt.acme.email=${ACME_EMAIL}
    - --certificatesresolvers.letsencrypt.acme.storage=/letsencrypt/acme.json
  volumes:
    - /var/run/docker.sock:/var/run/docker.sock:ro
    - letsencrypt:/letsencrypt
  ports:
    - "80:80"
    - "443:443"
```

**Rate limiting middleware labels (per service):**
```yaml
labels:
  - "traefik.http.middlewares.api-ratelimit.ratelimit.average=100"
  - "traefik.http.middlewares.api-ratelimit.ratelimit.burst=50"
  - "traefik.http.middlewares.api-ratelimit.ratelimit.period=1m"
  - "traefik.http.middlewares.api-ratelimit.ratelimit.sourcecriterion.ipstrategy.depth=1"
```

**Security headers middleware labels:**
```yaml
labels:
  - "traefik.http.middlewares.sec-headers.headers.contentTypeNosniff=true"
  - "traefik.http.middlewares.sec-headers.headers.browserXssFilter=true"
  - "traefik.http.middlewares.sec-headers.headers.forceSTSHeader=true"
  - "traefik.http.middlewares.sec-headers.headers.stsSeconds=31536000"
  - "traefik.http.middlewares.sec-headers.headers.stsIncludeSubdomains=true"
  - "traefik.http.middlewares.sec-headers.headers.frameDeny=true"
  - "traefik.http.middlewares.sec-headers.headers.contentSecurityPolicy=default-src 'self'"
```

**FastAPI service routing label pattern:**
```yaml
labels:
  - "traefik.enable=true"
  - "traefik.http.routers.aictx.rule=Host(`yourdomain.com`) && PathPrefix(`/api`)"
  - "traefik.http.routers.aictx.tls.certresolver=letsencrypt"
  - "traefik.http.services.aictx.loadbalancer.server.port=8000"
  - "traefik.http.routers.aictx.middlewares=api-ratelimit@docker,sec-headers@docker"
```

---

### 3. Observability — PLG Stack (Prometheus + Loki + Grafana + Alloy)

**Decision: PLG stack (4 containers total), NOT SigNoz, NOT full LGTM stack.**

| Technology | Version | Docker Image | Purpose | Why Recommended |
|------------|---------|-------------|---------|-----------------|
| Prometheus | v3.10.0 | `prom/prometheus:v3.10.0` | Metrics scraping + storage | Industry standard; FastAPI exposes `/metrics` via instrumentator; zero vendor lock-in; distroless variant available |
| Loki | v3.6.7 | `grafana/loki:3.6.7` | Log aggregation | Indexes labels only (not full text) — minimal RAM; single-binary mode runs <200MB; push model fits Docker logs well |
| Grafana | v12.4 | `grafana/grafana:12.4.0` | Metrics + logs dashboard | Single UI for Prometheus and Loki; pre-built FastAPI dashboards importable from grafana.com |
| Grafana Alloy | v1.13.x | `grafana/alloy:latest` | OTel collector + log shipper | Replaces deprecated Promtail; single agent collects container stdout/stderr for Loki AND handles OTLP traces; one container for all telemetry collection |

**Why NOT SigNoz:**
- Requires 4 containers minimum (ClickHouse + ZooKeeper + query-service + otel-collector) with 4GB RAM Docker minimum.
- ClickHouse is a heavy operational dependency for a single-tenant self-hosted deployment.
- PLG achieves equivalent observability goals at ~600MB RAM combined vs SigNoz's 4GB+.

**Why NOT full LGTM (Tempo + Mimir added):**
- Tempo (distributed tracing) and Mimir (long-term metrics storage) add 2 more containers and significant config overhead.
- Mimir is horizontal Prometheus for multi-tenant scale — irrelevant for single-tenant self-hosted.
- Tempo traces can be added in Phase 3+ when OpenTelemetry instrumentation is mature; not MVP for v2.0.

**Why NOT Uptrace:**
- Requires ClickHouse — same heavyweight dependency as SigNoz without SigNoz's better developer experience.
- Smaller community, less actively maintained.

**FastAPI Prometheus instrumentation:**
```python
# main.py
from prometheus_fastapi_instrumentator import Instrumentator

instrumentator = Instrumentator()
instrumentator.instrument(app).expose(app, endpoint="/metrics")
```

Package: `prometheus-fastapi-instrumentator` — auto-instruments all routes with latency histograms, request count, HTTP status distribution.

**Alloy config for Docker log collection (alloy-config.alloy):**
```hcl
loki.source.docker "default" {
  host       = "unix:///var/run/docker.sock"
  targets    = discovery.docker.all.targets
  labels     = {"job" = "docker"}
  forward_to = [loki.write.default.receiver]
}

loki.write "default" {
  endpoint {
    url = "http://loki:3100/loki/api/v1/push"
  }
}
```

---

### 4. Structured Logging — structlog

| Library | Version | Purpose | Why Recommended |
|---------|---------|---------|-----------------|
| structlog | 25.5.0 | Structured JSON logging for FastAPI | First-class asyncio support; OTel trace ID injection natively supported; wraps stdlib so SQLAlchemy/httpx logs route through same pipeline; processor pipeline enables PII redaction |

**Why NOT loguru:**
- Loguru lacks first-class OpenTelemetry support. Injecting trace IDs requires bridging through stdlib `logging` which loses async context propagation.
- structlog has a native OTel processor that injects `trace_id` and `span_id` into every log record automatically.

**Why NOT python-json-logger:**
- `python-json-logger` is a stdlib `logging` formatter, not a structured logging library. It serializes existing log records as JSON but provides none of structlog's processor pipeline, context binding, or async features.
- Use `python-json-logger` as a structlog output renderer if needed, not as a standalone solution.

**Configuration pattern:**
```python
# fastapi/logging_config.py
import structlog
import logging

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    logger_factory=structlog.PrintLoggerFactory(),
)
```

Alloy reads container stdout JSON and forwards to Loki with labels from Docker metadata (container name, service name, image).

---

### 5. Error Tracking — GlitchTip

| Technology | Version | Docker Image | Purpose | Why Recommended |
|------------|---------|-------------|---------|-----------------|
| GlitchTip | 6.0.10 | `glitchtip/glitchtip:latest` | Exception capture, stack traces, uptime monitoring | 256MB RAM in all-in-one mode; MIT license; Sentry SDK compatible (DSN drop-in); uses existing PostgreSQL |
| sentry-sdk | 2.x | — (Python package) | FastAPI error capture | Standard Sentry SDK works unchanged with GlitchTip DSN |

**Why GlitchTip over Sentry self-hosted:**
- Sentry self-hosted v26.x requires 15+ containers (Kafka + ClickHouse + Zookeeper + more); 32GB RAM recommended.
- GlitchTip v6 all-in-one: 1 container + existing PostgreSQL = 256MB RAM.
- GlitchTip v6 uptime monitoring included — catches service outages without additional tooling.
- Sentry SDK compatibility means zero code changes when switching DSN.

**GlitchTip uses existing PostgreSQL 16 — but on a SEPARATE database:**
```yaml
glitchtip:
  image: glitchtip/glitchtip:latest
  environment:
    DATABASE_URL: postgresql://glitchtip:${GLITCHTIP_DB_PASSWORD}@postgres:5432/glitchtip
    SECRET_KEY: ${GLITCHTIP_SECRET_KEY}
    EMAIL_URL: ${EMAIL_URL}
    GLITCHTIP_DOMAIN: https://${ERRORS_SUBDOMAIN}
    SERVER_ROLE: all-in-one
  depends_on:
    - postgres
  ports:
    - "8001:8000"
```

Create `glitchtip` database + role separately from `aictx` to allow granular backup/restore.

**FastAPI integration:**
```python
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

sentry_sdk.init(
    dsn=settings.GLITCHTIP_DSN,
    integrations=[FastApiIntegration(), SqlalchemyIntegration()],
    environment=settings.ENVIRONMENT,
    release=settings.VERSION,
    traces_sample_rate=0.1,
)
```

---

### 6. CI/CD — GitHub Actions

| Technology | Purpose | Why Recommended |
|------------|---------|-----------------|
| GitHub Actions | Lint + type-check + test + Docker build on push/PR | Zero infrastructure; 2,000 free minutes/month; native GitHub integration; project already on GitHub; no customer data touches CI |

**Why NOT Woodpecker CI:**
- Woodpecker requires a dedicated CI server (VPS/mini-PC) to run agents — adds infrastructure cost and maintenance.
- GitHub Actions 2,000 min/month = ~400 full pipeline runs/month at ~5 min/run — sufficient.
- Self-hosting constraint applies to the product (customer data sovereignty). CI/CD tooling that never touches customer data has no privacy requirement to self-host.

**Minimum viable pipeline:**
```yaml
# .github/workflows/ci.yml
name: CI
on: [push, pull_request]

jobs:
  backend:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_PASSWORD: test
          POSTGRES_DB: aictx_test
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv sync --dev
        working-directory: fastapi
      - run: uv run ruff check .
        working-directory: fastapi
      - run: uv run mypy .
        working-directory: fastapi
      - run: uv run pytest tests/ -x --tb=short
        working-directory: fastapi
        env:
          DATABASE_URL: postgresql+asyncpg://postgres:test@localhost:5432/aictx_test

  frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: '20'
      - run: corepack enable && pnpm install
        working-directory: widget
      - run: pnpm type-check
        working-directory: widget
      - run: pnpm build
        working-directory: widget

  docker-build:
    runs-on: ubuntu-latest
    needs: [backend, frontend]
    if: github.ref == 'refs/heads/main'
    steps:
      - uses: actions/checkout@v4
      - uses: docker/build-push-action@v6
        with:
          context: ./fastapi
          push: false
          tags: aictx:${{ github.sha }}
```

---

### 7. API Security — No Separate API Gateway

**Decision: Traefik middleware + FastAPI middleware. Skip Kong, KrakenD, and Tyk.**

| Concern | Solution | Layer |
|---------|----------|-------|
| Rate limiting | Traefik `ratelimit` middleware | Proxy (per-route, per-IP) |
| Security headers | Traefik `headers` middleware | Proxy (applied globally) |
| TLS termination | Traefik ACME (Let's Encrypt) | Proxy |
| CORS | FastAPI `CORSMiddleware` | Application |
| Authentication | FastAPI `Depends(require_auth)` | Application |
| Request size limits | Traefik `buffering` middleware + uvicorn `--limit-concurrency` | Both |

**Why NOT Kong:**
- Kong requires its own PostgreSQL instance (or YAML config management for DB-less mode) and consumes ~280MB RAM at startup.
- Kong + Traefik in series is two API gateways. Everything Kong does, Traefik already does via middleware.

**Why NOT KrakenD:**
- KrakenD excels at API aggregation and orchestration gateway patterns (combining multiple backends into one response). This project has one backend (FastAPI). KrakenD adds config complexity without benefit.

---

## New Docker Compose Services Summary

| Service | Image | RAM Estimate | Replaces |
|---------|-------|--------------|---------|
| Traefik | `traefik:v3.6` | ~50MB | Nginx (removed) |
| Supabase Auth | `supabase/auth:v2.184.0` | ~100MB | (new) |
| Prometheus | `prom/prometheus:v3.10.0` | ~200MB | (new) |
| Loki | `grafana/loki:3.6.7` | ~200MB | (new) |
| Grafana | `grafana/grafana:12.4.0` | ~300MB | (new) |
| Alloy | `grafana/alloy:latest` | ~100MB | (new) |
| GlitchTip | `glitchtip/glitchtip:latest` | ~256MB | (new) |

**Net: +7 containers, -1 (Nginx removed) = +6 containers.** Total moves from 9 to 15 containers.

---

## Supporting Library Additions

### Python (uv add)

| Library | Version | Purpose |
|---------|---------|---------|
| `pyjwt[crypto]` | 2.12.1 | Supabase JWT validation (RS256 + HS256); `[crypto]` extra needed for RS256 |
| `structlog` | 25.5.0 | Structured JSON logging |
| `sentry-sdk` | 2.x latest | Error capture to GlitchTip DSN |
| `prometheus-fastapi-instrumentator` | 7.x latest | Auto Prometheus metrics for all FastAPI routes |
| `opentelemetry-instrumentation-fastapi` | 0.61b0 | OTel traces (Phase 3 — defer for v2.0 if tracing not in scope) |
| `opentelemetry-exporter-otlp-proto-grpc` | 1.40.0 | Export OTel traces to Alloy (Phase 3) |

```bash
# From fastapi/ directory
uv add "pyjwt[crypto]" structlog sentry-sdk prometheus-fastapi-instrumentator
# Optional (traces, defer to Phase 3):
uv add opentelemetry-instrumentation-fastapi opentelemetry-exporter-otlp-proto-grpc
```

### Node (pnpm add)

| Package | Version | Purpose |
|---------|---------|---------|
| `@supabase/ssr` | 0.x latest | Next.js 15 App Router auth client (cookie-based sessions, Server Components) |
| `@supabase/supabase-js` | 2.x latest | Supabase base client (required by @supabase/ssr) |

```bash
# From widget/ directory
pnpm add @supabase/ssr @supabase/supabase-js
```

---

## Alternatives Considered

| Category | Recommended | Alternative | Why Not |
|----------|-------------|-------------|---------|
| Auth | Supabase Auth (GoTrue) | Keycloak | Keycloak requires 512MB+ RAM, Java runtime, heavy XML/OIDC configuration; GoTrue is 100MB, JWT-native |
| Auth | Supabase Auth (GoTrue) | Custom JWT middleware | GoTrue eliminates password reset, token refresh, OAuth, MFA — ~1,000 lines of custom code |
| Reverse Proxy | Traefik v3 | Caddy | Caddy has no built-in rate limiting; requires custom Docker image with `caddy-ratelimit` plugin |
| Reverse Proxy | Traefik v3 | Nginx (keep existing) | No auto-TLS; no Docker service discovery; no composable middleware pipeline |
| Observability | PLG (Prometheus+Loki+Grafana+Alloy) | SigNoz | SigNoz: 4 containers, ClickHouse + ZooKeeper, 4GB RAM minimum |
| Observability | PLG | Full LGTM (adds Tempo+Mimir) | Tempo/Mimir are Phase 3+ additions; not MVP for enterprise foundation |
| Error Tracking | GlitchTip | Sentry self-hosted | Sentry self-hosted: 15+ containers, Kafka, ClickHouse, 32GB RAM recommended |
| Error Tracking | GlitchTip | Rollbar/Bugsnag SaaS | Self-hosted constraint; customer conversation data must not leave infrastructure |
| CI/CD | GitHub Actions | Woodpecker CI | Woodpecker requires dedicated CI server infrastructure; free tier covers this project |
| API Security | Traefik middleware only | Kong Gateway | Kong needs dedicated PostgreSQL + ~280MB RAM; duplicate of Traefik |
| API Security | Traefik middleware only | KrakenD | KrakenD is for API aggregation; irrelevant for single-backend project |
| Logging | structlog | loguru | loguru lacks OTel trace ID injection; stdlib bridge loses async context |
| JWT library | PyJWT | python-jose | python-jose: last release 2022, CVE-2022-29217, effectively abandoned |

---

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| `@supabase/auth-helpers-nextjs` | Deprecated; breaks Next.js 15 Server Components | `@supabase/ssr` |
| `python-jose` | Last release 2022; CVE-2022-29217; abandoned | `pyjwt[crypto]` v2.12.1 |
| Full Supabase stack (Kong + PostgREST + Studio + Realtime + Storage) | 13 containers for features we don't need | Only `supabase/auth` container |
| Sentry self-hosted | 32GB RAM, 15+ containers, Kafka + ClickHouse | GlitchTip (256MB, 1 container) |
| Woodpecker CI | Requires dedicated CI server infrastructure | GitHub Actions (free tier sufficient) |
| Kong / KrakenD / Tyk | Duplicate Traefik functionality in an extra container | Traefik middleware + FastAPI `Depends()` |
| Nginx (keep existing) | No auto-TLS; no Docker service discovery; manual cert management | Traefik v3.6 |
| Mimir / Tempo (v2.0 scope) | Over-engineering for single-tenant; defer to Phase 3+ | Prometheus + Loki — deferred tracing |
| `grafana/promtail` | Officially deprecated by Grafana Labs in 2024 | `grafana/alloy` (OTel-native replacement) |
| `grafana/agent` | Also deprecated; Alloy is the replacement | `grafana/alloy` |

---

## Version Compatibility

| Package | Compatible With | Notes |
|---------|-----------------|-------|
| `supabase/auth:v2.184.0` | PostgreSQL 14-16 | Creates `auth` schema; does not conflict with `public` schema. Requires `pgjwt` extension and specific roles (see setup steps above). |
| `pyjwt[crypto]:2.12.1` | Python 3.9+ | `[crypto]` extra installs `cryptography` package required for RS256. |
| `structlog:25.5.0` | Python 3.8+; asyncio | Compatible with FastAPI async request handlers; wraps stdlib logging for third-party lib compatibility. |
| `traefik:v3.6` | Docker Engine 20.10+ | v3.x breaking change from v2.x: `pilot` token removed; middleware label syntax unchanged. |
| `prometheus-fastapi-instrumentator` | FastAPI 0.63+; Prometheus 2.x/3.x | Auto-discovers all routes at startup; exposes `/metrics` endpoint. |
| `opentelemetry-instrumentation-fastapi:0.61b0` | FastAPI 0.63+; Python 3.9+ | Pre-release label is OTel convention — library is production-stable. |
| `@supabase/ssr` | Next.js 13+; App Router | NOT compatible with Pages Router without adaptation. |
| `grafana/loki:3.6.7` | Grafana 12.x (Loki datasource) | Alloy replaces Promtail for log collection; Loki datasource in Grafana requires v3.x plugin. |
| `grafana/alloy:latest` | Loki 3.x; OTel Collector protocol | Replaces deprecated `grafana/agent` and `grafana/promtail`; alloy config uses `.alloy` HCL format (not YAML). |
| `glitchtip/glitchtip:latest` | PostgreSQL 14+ | GlitchTip v6 requires `>=PostgreSQL 14`; our PostgreSQL 16 is compatible. |
| `prom/prometheus:v3.10.0` | Prometheus scrape targets | v3.x is a major release with new PromQL functions; `prom/prometheus:latest` tag currently points to 2.x, not 3.x (see GitHub issue #16805) — pin `v3.10.0` explicitly. |

---

## Critical Integration Notes

### Supabase Auth — Same Database, Separate Schema

Using a single PostgreSQL 16 instance for application data AND GoTrue auth is supported but has documented rough edges in self-hosted configurations:

1. **Schema isolation**: GoTrue writes ONLY to the `auth` schema. Application uses `public` schema. No table name conflicts.
2. **Role creation is manual**: Stock PostgreSQL 16 doesn't have Supabase's pre-created roles. Run role creation SQL (see setup steps above) before starting GoTrue container. If roles are missing, GoTrue container exits immediately.
3. **pgjwt extension requirement**: GoTrue's auth functions use `pgjwt` for JWT signing within PostgreSQL. If using stock PostgreSQL 16 (not Supabase's custom postgres image), install `pgjwt` from source or `postgresql-16-pgjwt` package. Missing pgjwt causes GoTrue to fail silently on JWT operations.
4. **Connection pool accounting**: GoTrue maintains its own pool (default: 5 connections via `GOTRUE_DB_MAX_POOL_SIZE`). Total connections = asyncpg pool + procrastinate pool + gotrue pool. Default `max_connections=100` in PostgreSQL is sufficient.
5. **Migration ordering**: Run Alembic application migrations before GoTrue init scripts. GoTrue only touches `auth` schema so ordering is not technically critical but ensures clean state.
6. **Community-confirmed, not officially documented**: External PostgreSQL for Supabase self-hosted works but is not in official docs. The path is established through GitHub discussion #33843 and community articles. Budget time for troubleshooting role permissions during setup.

### GlitchTip — Separate Database

GlitchTip MUST use a separate `glitchtip` database (not the `aictx` database):
- GlitchTip's schema complexity makes it unsafe to share the application database
- Separate database enables independent `pg_dump` for backup/restore
- Create: `CREATE DATABASE glitchtip; CREATE USER glitchtip WITH PASSWORD '...'; GRANT ALL ON DATABASE glitchtip TO glitchtip;`

### Traefik — Migration from Nginx

Existing Nginx routes to: FastAPI (port 8000), Next.js (port 3000), Langflow (port 7860).

Nginx is removed; Traefik takes over ALL routing. Each Docker Compose service gets Traefik labels defining its routing rule. The Nginx container is deleted from `docker-compose.yml`.

### Prometheus — Pin v3.10.0 Explicitly

The `prom/prometheus:latest` Docker tag currently resolves to v2.x, not v3.x (GitHub issue #16805). Always pin `prom/prometheus:v3.10.0` to get Prometheus 3.

---

## Sources

- [Supabase JWT Docs](https://supabase.com/docs/guides/auth/jwts) — JWT structure, JWKS endpoint, RS256 vs HS256 (HIGH confidence)
- [Supabase Self-Hosting Docker](https://supabase.com/docs/guides/self-hosting/docker) — Service list, optional vs required services (HIGH confidence)
- [Supabase Auth GitHub](https://github.com/supabase/auth) — `DATABASE_URL`, `GOTRUE_DB_DRIVER` env vars (MEDIUM confidence — README)
- [External PostgreSQL discussion](https://github.com/orgs/supabase/discussions/33843) — Community-confirmed external PostgreSQL setup with role requirements (MEDIUM confidence — unofficial)
- [Self-hosted Supabase + External PostgreSQL article](https://dev.to/arthurkay/self-hosted-supabase-with-external-postgresql-apd) — Env var setup, pg_hba.conf requirements (MEDIUM confidence)
- [PyJWT PyPI](https://pypi.org/project/PyJWT/) — v2.12.1 released March 13, 2026; RS256/HS256 support (HIGH confidence)
- [structlog PyPI](https://pypi.org/project/structlog/) — v25.5.0 released October 2025; asyncio support (HIGH confidence)
- [Traefik official site](https://traefik.io/) — v3.6.10 current release confirmed (HIGH confidence)
- [Traefik rate limiting docs](https://doc.traefik.io/traefik/v3.0/middlewares/http/ratelimit/) — average/burst/sourceCriterion config (HIGH confidence)
- [SigNoz Docker install docs](https://signoz.io/docs/install/docker/) — 4 containers minimum, 4GB RAM (HIGH confidence)
- [Loki Docker install docs](https://grafana.com/docs/loki/latest/setup/install/docker/) — v3.6.x; single-binary mode confirmed (HIGH confidence)
- [Prometheus releases](https://github.com/prometheus/prometheus/releases) — v3.10.0 released February 24, 2026 (HIGH confidence)
- [Grafana What's New](https://grafana.com/docs/grafana/latest/whatsnew/) — v12.4 latest (HIGH confidence)
- [GlitchTip v6 release blog](https://glitchtip.com/blog/2026-02-03-glitchtip-6-released/) — 256MB all-in-one mode stable; PostgreSQL backend (HIGH confidence)
- [GlitchTip install docs](https://glitchtip.com/documentation/install/) — PostgreSQL 14+ required; minimal config (HIGH confidence)
- [OTel FastAPI PyPI](https://pypi.org/project/opentelemetry-instrumentation-fastapi/) — v0.61b0 released March 4, 2026 (HIGH confidence)
- [OTel OTLP gRPC exporter PyPI](https://pypi.org/project/opentelemetry-exporter-otlp-proto-grpc/) — v1.40.0 (HIGH confidence)
- [Grafana Alloy docs](https://grafana.com/docs/alloy/latest/set-up/install/docker/) — v1.13.x; official Promtail replacement (HIGH confidence)
- WebSearch: Traefik v3.6 Docker image tag — `traefik:v3.6` confirmed current, v3.6.10 latest patch (HIGH confidence)
- WebSearch: Traefik vs Caddy comparison 2026 — Caddy rate limiting plugin requirement confirmed (MEDIUM confidence)
- WebSearch: structlog vs loguru OTel integration — structlog native OTel, loguru requires bridge (MEDIUM confidence)
- WebSearch: GlitchTip vs Sentry self-hosted — resource requirements, features comparison (HIGH confidence — multiple sources agree)

---

*Stack research for: AI Context v2.0 — Enterprise Foundation (Auth, RBAC, Observability, CI/CD, TLS)*
*Researched: 2026-03-17*
