---
phase: 23-infrastructure-foundation
plan: 01
subsystem: infra
tags: [traefik, nginx, docker-compose, cors, x-request-id, structlog, asgi-correlation-id, pydantic-settings, tls, acme, security-headers]

# Dependency graph
requires: []
provides:
  - "Traefik v3.6 reverse proxy replacing Nginx with ACME TLS and HTTP-to-HTTPS redirect"
  - "Security headers middleware (HSTS, X-Frame-Options, X-Content-Type-Options, CSP) on all routers"
  - "CORS middleware with CORS_ORIGINS env-var allowlist (never wildcard)"
  - "X-Request-ID correlation middleware via asgi-correlation-id + structlog contextvars binding"
  - "Routing equivalence: /api + /health + /spike to aictx:8000, /widget + /dashboard + /_next to dashboard:3000, catch-all to chatwoot:3000"
  - "9 infrastructure config validation tests in test_infrastructure.py"
affects:
  - "23-02-observability: structlog dependency installed; correlation_id middleware is prerequisite for request_id in log output"
  - "23-03-cicd-api: traefik routing labels are the production routing config CI validates"
  - "24-auth: CORS_ORIGINS must include the auth callback URL; Traefik is the TLS termination point"

# Tech tracking
tech-stack:
  added:
    - "structlog==25.5.0 — structured JSON logging with processor pipeline"
    - "asgi-correlation-id==4.3.4 — X-Request-Id generation/propagation middleware"
    - "pydantic-settings==2.13.1 — BaseSettings for env var validation (used in plan 23-03)"
  patterns:
    - "Traefik Docker label routing: service labels replace nginx.conf; each service owns its routing rules"
    - "Middleware definition on traefik service, referenced as sec-headers@docker by all routers"
    - "Catch-all router with priority=1 ensures Chatwoot never intercepts PathPrefix routes"
    - "CORS_ORIGINS from env var split on comma — explicit allowlist, never wildcard"
    - "CorrelationIdMiddleware(header_name='X-Request-Id') matches Traefik's injected header name"

key-files:
  created:
    - "fastapi/middleware/__init__.py — empty package init"
    - "fastapi/middleware/correlation.py — setup_correlation_middleware() with CorrelationIdMiddleware and structlog contextvars binding"
    - "fastapi/tests/test_infrastructure.py — 9 Traefik config validation tests (replaced nginx test)"
  modified:
    - "docker-compose.yml — Nginx removed, Traefik service added, routing labels on aictx/dashboard/chatwoot, letsencrypt volume"
    - "fastapi/main.py — CORSMiddleware with CORS_ORIGINS env var, setup_correlation_middleware(app)"
    - "fastapi/pyproject.toml — structlog, asgi-correlation-id, pydantic-settings added"
    - "aictx.env.example — DOMAIN, ACME_EMAIL, CORS_ORIGINS added"

key-decisions:
  - "Nginx fully removed (not kept alongside Traefik) — two reverse proxies on ports 80/443 would conflict"
  - "Security headers middleware defined on traefik service (not per-service) — single definition, referenced as sec-headers@docker by all routers"
  - "Chatwoot catch-all router set to priority=1 explicitly — Traefik default priority = rule length; longer PathPrefix rules win automatically, but explicit priority prevents future ambiguity"
  - "CorrelationIdMiddleware header_name='X-Request-Id' matches Traefik injection — Pitfall 8 from research avoided"
  - "Langflow direct port 7860:7860 unchanged — no requirement to route through Traefik in Phase 23"
  - "strip-widget middleware uses stripprefixregex (not stripprefix) to handle /widget and /widget/ uniformly"

patterns-established:
  - "Traefik label routing: every routable service owns its labels (traefik.enable=true, router rule, entrypoint, TLS, middleware, service port)"
  - "Middleware reuse: define once on any traefik.enable=true service, reference as name@docker from any router"
  - "CORS pattern: os.getenv('CORS_ORIGINS', 'http://localhost:3000').split(',') with strip() — comma-separated list from env"
  - "Infrastructure tests: parse docker-compose.yml with yaml.safe_load(); use Path.read_text() for text search in Python/config files"

requirements-completed: [INFRA-01, INFRA-02, INFRA-03, INFRA-04, INFRA-05]

# Metrics
duration: 4min
completed: 2026-03-18
---

# Phase 23 Plan 01: Infrastructure Foundation Summary

**Traefik v3.6 replaces Nginx as reverse proxy with ACME TLS auto-renewal, security headers middleware, CORS env-var allowlist, and X-Request-ID structlog correlation — equivalent routing for all three backend services preserved**

## Performance

- **Duration:** ~4 min
- **Started:** 2026-03-18T01:38:33Z
- **Completed:** 2026-03-18T01:42:02Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Replaced nginx service with Traefik v3.6 in docker-compose.yml — identical routing for aictx (/api, /health, /spike), dashboard (/widget, /dashboard, /_next), and Chatwoot (catch-all with priority=1)
- Added ACME HTTP challenge TLS with Let's Encrypt, HTTP-to-HTTPS permanent redirect, and `letsencrypt` named volume for certificate persistence
- Defined sec-headers middleware on traefik service (HSTS 31536000s, X-Frame-Options DENY, X-Content-Type-Options nosniff, CSP default-src 'self') applied to all three routers
- Added CORSMiddleware with explicit CORS_ORIGINS env-var allowlist and CorrelationIdMiddleware reading X-Request-Id header, binding to structlog contextvars
- Wrote 9 infrastructure config validation tests (replacing obsolete nginx test); all pass

## Task Commits

Each task was committed atomically:

1. **Task 1: Replace Nginx with Traefik, add CORS and X-Request-ID middleware** - `76eeef9` (feat)
2. **Task 2: Infrastructure tests for Traefik routing, ACME, security headers** - `d4bad59` (test)

**Plan metadata:** _(final docs commit — see below)_

## Files Created/Modified

- `docker-compose.yml` — Nginx service removed; Traefik service added with ACME config; routing labels on aictx, dashboard, chatwoot; letsencrypt volume
- `fastapi/main.py` — CORSMiddleware with CORS_ORIGINS env var, setup_correlation_middleware(app) after CORS
- `fastapi/middleware/__init__.py` — empty package init (new)
- `fastapi/middleware/correlation.py` — CorrelationIdMiddleware(header_name="X-Request-Id") + structlog contextvars binding (new)
- `fastapi/pyproject.toml` — structlog, asgi-correlation-id, pydantic-settings added to dependencies
- `fastapi/uv.lock` — updated lockfile
- `aictx.env.example` — DOMAIN=localhost, ACME_EMAIL=admin@example.com, CORS_ORIGINS added

## Decisions Made

- Nginx fully removed (not kept alongside Traefik) — two reverse proxies on ports 80/443 would conflict
- Security headers middleware defined on traefik service — single definition referenced as sec-headers@docker by all routers; more maintainable than per-service label duplication
- Chatwoot priority=1 explicit — avoids Pitfall 2 (catch-all intercepting before PathPrefix routes) from research
- `CorrelationIdMiddleware(header_name="X-Request-Id")` — avoids Pitfall 8; matches Traefik's default X-Request-Id injection (lowercase 'd')
- Langflow direct port 7860:7860 unchanged — not in Phase 23 scope; no Traefik labels added
- `stripprefixregex` used for strip-widget (not `stripprefix`) — handles both `/widget` and `/widget/` with single regex

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

- libpq not in default macOS dyld library path — `DYLD_LIBRARY_PATH=/opt/homebrew/opt/libpq/lib` required to run pytest (pre-existing environment constraint, unrelated to this plan). All 9 tests pass with the path set.

## User Setup Required

Before deploying to production, update `aictx.env` with:
- `DOMAIN=<your-production-domain>`
- `ACME_EMAIL=<email-for-letsencrypt-expiry-notifications>`
- `CORS_ORIGINS=<comma-separated-list-of-allowed-origins>`

No external service configuration required beyond these env vars.

## Next Phase Readiness

- Phase 23-02 (Observability): structlog dependency installed; CorrelationIdMiddleware binds request_id to structlog context vars — structlog configuration in 23-02 will pick this up automatically via merge_contextvars processor
- Phase 23-03 (CI/CD + API): pydantic-settings installed; Traefik routing is the production configuration CI validates
- Phase 24 (Auth): CORS_ORIGINS env var must include auth callback URLs; Traefik is TLS termination point for all HTTPS traffic

---
*Phase: 23-infrastructure-foundation*
*Completed: 2026-03-18*
