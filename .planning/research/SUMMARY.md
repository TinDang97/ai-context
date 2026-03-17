# Project Research Summary

**Project:** AI Context (aictx) — v2.0 Enterprise Foundation
**Domain:** Enterprise auth, RBAC, observability, API security, CI/CD, TLS — layered onto existing FastAPI/Next.js/PostgreSQL platform
**Researched:** 2026-03-17
**Confidence:** MEDIUM-HIGH (JWT/RLS/Traefik patterns HIGH; Supabase self-hosted external-DB path MEDIUM due to community-only documentation)

## Executive Summary

This milestone adds the enterprise security and observability layer to a working v1.3 platform. The platform already has FastAPI, PostgreSQL 16, Procrastinate, Next.js 15, and a 9-container Docker Compose stack — all production-validated. v2.0 does not change any of that. It surgically adds: Supabase Auth (GoTrue only — one container), Traefik replacing Nginx (one swap), a 4-container PLG observability stack (Prometheus + Loki + Grafana + Alloy), GlitchTip for error tracking, and a GitHub Actions CI pipeline. Net result: 9 containers grow to 15. Total estimated idle RAM added: ~1.2GB on top of existing usage.

The recommended approach is minimal Supabase — deploy only the `supabase/auth` GoTrue container against the existing PostgreSQL 16 instance. Skip Kong, PostgREST, Studio, Realtime, Storage, and all analytics containers. Full Supabase self-hosted adds 11 containers and consumes 4+ GB RAM at idle — an immediate OOM risk on a 16GB host also running Chatwoot, Langflow, and Ollama. JWT validation in FastAPI via PyJWT (not python-jose, which has CVEs and is abandoned) with application-layer RBAC via `Depends()` is the correct approach for v2.0. RLS is a phase-4 hardening option, not an MVP requirement, because it requires non-trivial plumbing (`SET LOCAL` per transaction, three-role separation, `FORCE ROW LEVEL SECURITY`) that must be tested exhaustively before enabling on production tables.

The critical risks are: (1) GoTrue requires specific PostgreSQL roles and the `pgjwt` extension — missing these cause GoTrue to exit immediately with cryptic errors; (2) the `SET LOCAL` vs `SET` distinction for RLS context injection is a silent data-leak footgun if implemented incorrectly; (3) the native `EventSource` API cannot send `Authorization` headers — SSE auth must use cookie-based auth or short-lived one-time tickets, never tokens in URL query parameters; (4) Alembic must be restricted to the `public` schema before GoTrue starts, or `--autogenerate` will attempt to drop GoTrue-managed `auth.*` tables. All four risks are addressed through a 5-step incremental migration sequence: infrastructure swap first, additive auth second, enforcement third, RLS fourth, hardening fifth.

## Key Findings

### Recommended Stack

The v2.0 stack adds 7 new containers and removes 1 (Nginx), resulting in 15 total. Every component was selected for minimal resource footprint and maximum reuse of existing infrastructure. The guiding principle: no component duplicates what another component already provides.

**Core technologies:**
- `supabase/auth:v2.184.0` (GoTrue): JWT issuance, session management, TOTP MFA — eliminates all custom auth code; connects to existing PostgreSQL 16 via `DATABASE_URL`; creates its own `auth` schema without touching `public`; ~100MB RAM
- `traefik:v3.6`: Replaces Nginx; provides auto-TLS via Let's Encrypt ACME, built-in rate limiting middleware, security headers middleware, and Docker label-based service discovery; ~50MB RAM — Caddy rejected (no built-in rate limiting, requires custom image build)
- `prom/prometheus:v3.10.0` + `grafana/loki:3.6.7` + `grafana/grafana:12.4.0` + `grafana/alloy:latest`: PLG observability stack at ~600MB combined — SigNoz rejected (ClickHouse + 4GB RAM minimum), full LGTM rejected (Tempo/Mimir is over-engineering for single-tenant)
- `glitchtip/glitchtip:latest`: Sentry-SDK-compatible error tracking at 256MB in all-in-one mode using existing PostgreSQL — Sentry self-hosted rejected (15+ containers, Kafka, 32GB RAM)
- `pyjwt[crypto]:2.12.1`: JWT validation in FastAPI — `python-jose` rejected (CVE-2022-29217, abandoned since 2022)
- `structlog:25.5.0`: Structured JSON logging with native OTel trace ID injection — loguru rejected (no first-class OTel support, loses async context propagation)
- `@supabase/ssr`: Next.js 15 App Router auth client — legacy `@supabase/auth-helpers-nextjs` is deprecated and breaks Server Components

**Version pin critical:** `prom/prometheus:latest` currently resolves to v2.x, not v3.x. Always pin `v3.10.0` explicitly.

See `.planning/research/STACK.md` for full rationale, Docker Compose snippets, and version compatibility table.

### Expected Features

**Must have (table stakes for enterprise label):**
- Email/password login with TOTP MFA — GoTrue built-in, env vars only, zero custom code
- JWT session management with automatic refresh token rotation — GoTrue built-in
- Password minimum length + complexity policy — `GOTRUE_PASSWORD_MIN_LENGTH` + `GOTRUE_PASSWORD_REQUIRED_CHARACTERS`
- HTTPS/TLS on all endpoints — Traefik ACME, zero code
- Role-based access enforcement (agent/manager/admin) — JWT custom claims via Auth Hook + FastAPI `Depends()`
- Structured request logging with request IDs — structlog in FastAPI middleware
- Health check endpoint with DB + queue status — single FastAPI route
- Prometheus metrics + Grafana dashboard (request rate, error rate, p95 latency)
- GitHub Actions CI: lint + typecheck + test + Docker build on PR
- Trivy container vulnerability scan in CI
- WAL-G daily backup with continuous WAL archiving (enables PITR)
- Rate limiting on auth endpoints — GoTrue built-in `GOTRUE_RATE_LIMIT_*`
- Security headers (HSTS, X-Frame-Options, CSP) — Traefik middleware

**Should have (enterprise polish — add after v2.0 validation):**
- HaveIBeenPwned password breach detection — `GOTRUE_PASSWORD_HIBP_ENABLED=true`, one env var
- Grafana alerting rules (error rate threshold, p95 latency budget)
- Distributed tracing with OpenTelemetry — defer until specific latency mysteries require correlation
- PKCE OAuth flow for future external provider support
- Point-in-time recovery automation testing (WAL-G restore verification)

**Defer to v2.x/v3+:**
- WebAuthn/passkeys — when enterprise customers explicitly request passwordless
- SAML SSO — requires Authentik/Keycloak as IdP, high complexity
- Multi-tenancy at auth layer
- OAuth social providers (Google, GitHub) — when external user onboarding is designed
- Compliance logging (SOC2/ISO27001 audit trail)

**Anti-features (commonly requested, reject explicitly):**
- Account lockout via GoTrue — not built in; GoTrue rate limiting on auth endpoints achieves the same result without custom code
- SMS MFA for all users — Twilio cost + GDPR complexity; TOTP is stronger, free, works offline
- Kong API Gateway — requires own PostgreSQL + 280MB RAM, duplicates everything Traefik already provides
- ELK Stack — Elasticsearch needs 1-4GB RAM; Loki achieves the same result at 200MB
- Full Supabase stack (Kong + PostgREST + Studio + Realtime + Storage + Analytics) — 11 extra containers, 4GB RAM, immediate OOM risk

See `.planning/research/FEATURES.md` for full feature dependency graph and prioritization matrix.

### Architecture Approach

The v2.0 architecture is an integration exercise, not greenfield design. Nginx is swapped for Traefik (identical routing, adds TLS and middleware). GoTrue is added as a standalone container routing through Traefik at `/auth/v1/*`. The existing PostgreSQL 16 instance gains an `auth` schema (GoTrue-managed) and three new application roles (`aictx_admin` for migrations, `aictx_service` for workers, `aictx_user` for request handlers). FastAPI gains PyJWT dependency and selective `Depends(get_current_user)` on dashboard endpoints — webhooks and Langflow callbacks retain their existing auth (HMAC and static bearer respectively). SSE authentication uses the Supabase session cookie (SameSite=Lax, same-origin), which browsers send automatically with `EventSource` without any JavaScript changes.

**Major components:**
1. **GoTrue:9999** — JWT issuance and session management; runs its own migrations against `auth` schema at startup; routes through Traefik at `/auth/v1/*`; requires `postgres` superuser role and `pgjwt` extension on existing PostgreSQL
2. **Traefik:443** — TLS termination via Let's Encrypt ACME; rate limiting and security headers as composable middleware per-service via Docker labels; Docker label routing replaces nginx.conf entirely
3. **FastAPI (modified)** — PyJWT `Depends(get_current_user)` on all dashboard endpoints; `Depends(get_optional_user)` on endpoints during migration window; `SET LOCAL "request.jwt.claims"` injection via `rls_session` context manager for Phase 4 RLS
4. **Next.js 15 (modified)** — `@supabase/ssr` middleware.ts protecting `/dashboard/*` routes; session cookie set on login; Bearer token forwarded to FastAPI on all API calls; same-origin SSE auth via session cookie
5. **PLG Observability** — Alloy scrapes Docker stdout/stderr via Docker socket → Loki; FastAPI `/metrics` → Prometheus; Grafana dashboards both sources; all containers on internal network only
6. **GlitchTip** — Sentry-SDK error capture pointing to separate `glitchtip` database on existing PostgreSQL; `sentry-sdk` with `FastApiIntegration` + `SqlalchemyIntegration`
7. **GitHub Actions CI** — parallel lint/typecheck/test jobs + Trivy scan + Docker build validation; uses GitHub-hosted runners (free tier sufficient, no customer data in CI)

**Key patterns to follow:**
- 5-step incremental auth migration: infrastructure swap → additive auth → enforcement → RLS → hardening
- `SET LOCAL` (not `SET`) for all RLS claims injection — implemented via SQLAlchemy `after_begin` event listener
- Route templates (not resolved paths) as Prometheus label values
- Structural labels only in Loki (not conversation IDs or user IDs)
- GoTrue version pinned in docker-compose (not `latest`), tested before upgrade

See `.planning/research/ARCHITECTURE.md` for complete data flow diagrams, endpoint protection matrix, and migration sequence.

### Critical Pitfalls

1. **Full Supabase stack OOM** — Deploy only `supabase/auth` container. Skip Kong, PostgREST, Studio, Realtime, Storage, Analytics, Vector. Full stack = 4GB RAM at idle. Add Docker `deploy.resources.limits` to every container before first deployment.

2. **GoTrue PostgreSQL setup prerequisites** — Stock PostgreSQL 16 needs 5 roles created (`supabase_auth_admin`, `authenticator`, `anon`, `authenticated`, `service_role`) and the `pgjwt` extension installed before GoTrue starts. GoTrue exits immediately without them. The existing `POSTGRES_USER=postgres_admin` conflicts with GoTrue migration files that hardcode the `postgres` role — create a `postgres` superuser role as the fix.

3. **RLS `SET` vs `SET LOCAL` silent data leak** — `SET "request.jwt.claims"` (session-scoped) poisons the connection pool. The next user on the same connection inherits the previous user's claims. Always use `SET LOCAL` inside a transaction via SQLAlchemy `after_begin` event listener. Add integration test: two concurrent users must never see each other's rows.

4. **JWT middleware big-bang breakage** — Adding JWT middleware globally breaks Langflow callbacks (static bearer) and Chatwoot webhooks (HMAC-only) simultaneously on deploy. Use `AUTH_REQUIRED=false` permissive mode first, then migrate callers incrementally, then enable enforcement. Maintain an explicit `AUTH_EXEMPT_PATHS` list throughout.

5. **SSE `EventSource` cannot send `Authorization` headers** — Hard W3C spec constraint. Use the Supabase session cookie (SameSite=Lax) which browsers send automatically for same-origin `EventSource`. Never put JWT tokens in SSE URL query parameters — they persist in access logs, browser history, and proxy logs indefinitely.

6. **Alembic + GoTrue schema conflict** — GoTrue manages the `auth.*` schema via its own internal migrations. Alembic `--autogenerate` will detect `auth.*` tables and generate DROP TABLE statements. Restrict Alembic's schema scan to `['public']` in `env.py` before GoTrue first starts.

7. **Prometheus label cardinality explosion** — Never use conversation IDs, user IDs, or request IDs as Prometheus label values. Use route templates not resolved paths. Same applies to Loki — structural labels only; dynamic IDs go in log message body.

See `.planning/research/PITFALLS.md` for the full 12-pitfall catalog with recovery strategies, warning signs, and a "looks done but isn't" verification checklist.

## Implications for Roadmap

A 5-phase incremental approach is the only safe path. The incremental structure is dictated by the big-bang breakage risk (PITFALLS Pitfall 7) and the dependency chain where auth must exist before RLS, and RLS before hardening. Attempting to deploy auth + RLS + observability simultaneously guarantees a production outage on a platform with existing active callers.

### Phase 1: Infrastructure Foundation (Zero Behavior Change)
**Rationale:** All infrastructure changes that produce zero behavior change to existing users. Establishes the base every subsequent phase depends on. If Traefik breaks something, nginx config can be restored with a single docker-compose revert. This is the right time to discover the GoTrue PostgreSQL prerequisite issues (Pitfall 2) because auth enforcement is not yet enabled.
**Delivers:** Traefik replacing Nginx (identical routing + automatic TLS), GoTrue container running and issuing JWTs, PostgreSQL roles and `auth` schema created, PLG observability stack (Prometheus + Loki + Grafana + Alloy) collecting data, GlitchTip receiving errors, GitHub Actions CI pipeline running on PRs
**Addresses:** All table-stakes observability features, TLS requirement, CI requirement
**Avoids:** Container bloat (Pitfall 1), GoTrue PostgreSQL prerequisites (Pitfall 2), Alembic schema conflict must be addressed here (Pitfall 6), SSE buffering regression when swapping Nginx (Pitfall 10)

### Phase 2: Auth Surface — Additive (Non-Breaking)
**Rationale:** Additive-only changes. Existing callers (Langflow, Chatwoot) continue working unchanged. New auth plumbing is deployed but not enforced. Provides the validation window to confirm the JWT flow works end-to-end before any enforcement gate is applied.
**Delivers:** Login page in Next.js (Supabase UI Library or custom shadcn/ui), `@supabase/ssr` middleware.ts protecting `/dashboard/*` routes, `get_optional_user` dependency on dashboard FastAPI endpoints (logs but does not reject missing tokens), Bearer token forwarded from Next.js to FastAPI, session cookie set after login
**Uses:** `@supabase/ssr`, PyJWT, structlog
**Implements:** GoTrue JWT flow end-to-end; session cookie established for subsequent SSE auth
**Avoids:** Big-bang breakage (Pitfall 7), CORS wildcard + credentials conflict (Pitfall 12)

### Phase 3: Auth Enforcement
**Rationale:** Switch optional JWT to mandatory on all dashboard endpoints. Migrate Langflow callback to service JWT. Confirm webhook exemptions hold. Must be preceded by verified Phase 2 success.
**Delivers:** Mandatory JWT on `GET /api/v1/assist/*`, `GET /api/v1/conversations/*`, `GET /api/v1/analytics*`; SSE auth via Supabase session cookie; `user_roles` table + `custom_access_token_hook` PostgreSQL function for role claims (agent/manager/admin); role enforcement at application layer via `require_manager` dependency pattern
**Implements:** `AuthenticatedUser` dependency, SSE cookie auth, `custom_access_token_hook`
**Avoids:** JWT async event loop blocking — implement JWKS caching at startup (Pitfall 5), SSE token-in-URL exposure (Pitfall 6)

### Phase 4: RLS Hardening (Table-by-Table)
**Rationale:** RLS is optional for v2.0 MVP — application-layer RBAC via `Depends()` already enforces roles. RLS is defense-in-depth at the database layer. Must be enabled one table at a time with verification at each step. Three-role separation (`aictx_admin`/`aictx_service`/`aictx_user`) and `FORCE ROW LEVEL SECURITY` must be established before the first table is RLS-enabled.
**Delivers:** Three-role PostgreSQL separation, `rls_session` context manager with `SET LOCAL` claims injection, RLS policies on `customer_profiles` and `conversation_meta` with org isolation, Alembic migration credentials switched to `aictx_admin`, Procrastinate workers confirmed on `aictx_service` (BYPASSRLS)
**Implements:** RLS architecture from ARCHITECTURE.md Decision 5
**Avoids:** `SET` vs `SET LOCAL` data leak (Pitfall 3), RLS locking out Alembic and workers (Pitfall 4), superuser bypass via missing `FORCE ROW LEVEL SECURITY`

### Phase 5: Security Hardening + Backup
**Rationale:** Security posture refinements and data recovery capability. Can partially overlap Phase 4 for non-RLS items.
**Delivers:** WAL-G daily backup + WAL archiving for PITR capability, Traefik rate limiting tuned per-route, CORS restricted to explicit origin list from environment variable, security headers CSP policy finalized, API key rotation for Langflow callback, gitleaks secrets detection in CI pipeline
**Addresses:** All remaining table-stakes security features
**Avoids:** CORS wildcard + credentials conflict (Pitfall 12)

### Phase Ordering Rationale

- **Phase 1 before everything:** Traefik must be verified against existing SSE endpoints before GoTrue starts. SSE buffering regression (Pitfall 10) found in Phase 1 costs hours to fix; found in Phase 3 during auth enforcement costs days. GoTrue PostgreSQL prerequisites (Pitfall 2) must be resolved while no auth enforcement is active.
- **Phase 2 before Phase 3:** Opt-in auth provides a validation window. Skipping it means jumping directly to enforcement without confirming the JWT flow is correct — any bug causes an immediate platform outage.
- **Phase 3 before Phase 4:** Application-layer RBAC must be verified working before adding database-layer RLS. Enabling RLS on a table where `SET LOCAL` is not injected causes all queries to silently return zero rows.
- **Phase 4 can overlap Phase 5** for non-RLS hardening items (WAL-G backup, CORS, CI scanning), since backup and CI hardening have no dependency on RLS being live.

### Research Flags

Phases likely needing deeper research during planning:
- **Phase 4 (RLS):** Complex multi-step database schema migration with role separation. Needs task-level research to define the exact migration sequence, org_id backfill strategy for existing data, and RLS policy definitions for all affected tables. Error recovery from partial RLS rollout needs explicit planning before work begins.
- **Phase 1 (GoTrue + existing PostgreSQL):** The external-PostgreSQL path for GoTrue is community-documented, not officially documented. The `postgres` role conflict with `postgres_admin` container username and the `pgjwt` extension availability in `pgvector/pgvector:pg16` are both unverified in this specific environment. Budget investigation time in Phase 1 planning.

Phases with standard patterns (skip research-phase):
- **Phase 2 (Auth Surface):** `@supabase/ssr` with Next.js 15 App Router is the official current pattern. PyJWT HS256 validation is straightforward. Custom shadcn/ui login form is trivial for a project already using shadcn/ui.
- **Phase 3 (Auth Enforcement):** SSE cookie auth decision is made. Custom access token hook SQL is well-documented in official Supabase RBAC guide. Route-level dependency injection follows established FastAPI patterns.
- **Phase 5 (Hardening + Backup):** WAL-G + cron is a solved problem with documented Docker patterns. Traefik middleware configuration is fully documented. GitHub Actions CI pipeline patterns are standard.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Core library choices verified against official docs and PyPI. GoTrue container image and env vars verified via GitHub README. Version numbers verified (PyJWT 2.12.1 released March 13 2026; structlog 25.5.0; Traefik v3.6.10; Prometheus v3.10.0; GlitchTip v6.0.10). One caveat: Traefik v3.x breaking changes from v2.x need verification against current nginx config before cutover. |
| Features | HIGH | GoTrue feature set verified via official docs and DeepWiki env var reference. Feature matrix cross-validated against multiple sources. Anti-features list is specific and well-evidenced. MVP definition is opinionated and actionable. |
| Architecture | MEDIUM | JWT validation, RLS patterns, Traefik routing, observability integration: HIGH confidence from official docs. GoTrue + external PostgreSQL on same instance: MEDIUM confidence — community-confirmed via GitHub discussion #33843 but not in official Supabase docs. SSE cookie auth verified via W3C spec and architecture analysis. |
| Pitfalls | HIGH | 12 pitfalls identified with verified warning signs and recovery strategies. Critical pitfalls (container bloat, SET vs SET LOCAL, big-bang auth, SSE auth, Alembic conflict) all verified via official docs, PostgreSQL documentation, or GitHub community discussions. |

**Overall confidence:** MEDIUM-HIGH

### Gaps to Address

- **GoTrue `postgres` role conflict:** The existing PostgreSQL container uses `POSTGRES_USER=postgres_admin`. GoTrue migrations hardcode the `postgres` role. Creating a `postgres` superuser role is the recommended fix but must be validated against the actual running database before Phase 1 task planning. This is the highest-risk unknown.

- **`pgjwt` extension in `pgvector/pgvector:pg16`:** GoTrue requires the `pgjwt` PostgreSQL extension. Whether it is included in the `pgvector/pgvector:pg16` image (used by this project) is unverified. If absent, the options are: install from `postgresql-16-pgjwt` package (requires container customization) or switch to `supabase/postgres` image (requires migration). Must be verified in Phase 1 planning before GoTrue starts.

- **Alloy vs Promtail discrepancy:** STACK.md recommends `grafana/alloy` (official Promtail replacement). ARCHITECTURE.md still references Promtail in some diagrams. Implementation should use Alloy throughout. Alloy config format is HCL (`.alloy` files), not YAML — any Promtail-style YAML configs need to be rewritten.

- **`auth.jwt()` function availability:** ARCHITECTURE.md explicitly notes that `auth.jwt()` is NOT available without the full Supabase stack. RLS policies in Phase 4 must use `current_setting('request.jwt.claims', true)` instead. All Phase 4 task planning must use this function, not `auth.jwt()`.

- **WAL-G Docker validation:** FEATURES.md rates the WAL-G recommendation as MEDIUM confidence because Docker-specific testing was not verified. Phase 5 should explicitly allocate time to validate the `archive_command` setup in the Docker Compose PostgreSQL configuration before claiming backup coverage.

## Sources

### Primary (HIGH confidence)
- [Supabase Auth Docs](https://supabase.com/docs/guides/auth) — GoTrue features, JWT structure, RBAC patterns
- [GoTrue GitHub README](https://github.com/supabase/auth) — `DATABASE_URL`, `GOTRUE_DB_DRIVER`, env vars
- [GoTrue Environment Variables — DeepWiki](https://deepwiki.com/supabase/auth/2.1-environment-variables-reference) — Complete env var reference
- [Supabase Custom Claims & RBAC Guide](https://supabase.com/docs/guides/database/postgres/custom-claims-and-role-based-access-control-rbac) — Auth hook pattern, JWT claims structure
- [Supabase Self-Hosting Docker](https://supabase.com/docs/guides/self-hosting/docker) — Service list, optional vs required
- [PyJWT PyPI](https://pypi.org/project/PyJWT/) — v2.12.1 released March 13 2026
- [Traefik official docs](https://doc.traefik.io/traefik/) — v3.6.10, rate limiting, security headers, ACME
- [Prometheus releases](https://github.com/prometheus/prometheus/releases) — v3.10.0 released February 24 2026
- [GlitchTip v6 release blog](https://glitchtip.com/blog/2026-02-03-glitchtip-6-released/) — 256MB all-in-one mode, PostgreSQL 14+
- [Grafana Alloy docs](https://grafana.com/docs/alloy/latest/) — official Promtail replacement, HCL config format
- [Common Postgres RLS footguns — bytebase.com](https://www.bytebase.com/blog/postgres-row-level-security-footguns/) — SET vs SET LOCAL, FORCE ROW LEVEL SECURITY
- [FastAPI CORS docs](https://fastapi.tiangolo.com/tutorial/cors/) — Wildcard + credentials incompatibility

### Secondary (MEDIUM confidence)
- [External PostgreSQL for GoTrue — GitHub discussion #33843](https://github.com/orgs/supabase/discussions/33843) — Community-confirmed external PostgreSQL setup, role requirements
- [Supabase self-hosted community feedback — GitHub discussion #39820](https://github.com/orgs/supabase/discussions/39820) — Analytics container resource issues, OOM reports
- [Self-hosted Supabase + External PostgreSQL — dev.to](https://dev.to/arthurkay/self-hosted-supabase-with-external-postgresql-apd) — Env var setup, pg_hba.conf requirements
- [Top PostgreSQL Backup Solutions 2026 — Bytebase](https://www.bytebase.com/blog/top-open-source-postgres-backup-solution/) — WAL-G recommendation rationale
- [Traefik SSE community forum](https://community.traefik.io/t/help-with-proxying-a-server-sent-event/25812) — SSE buffering configuration for real-time streams
- [Grafana high cardinality metrics guide](https://grafana.com/blog/2022/10/20/how-to-manage-high-cardinality-metrics-in-prometheus-and-kubernetes/) — Label cardinality best practices
- [GitHub Actions self-hosted runner pitfalls — warpbuild.com](https://www.warpbuild.com/blog/self-hosting-github-actions) — DinD security and socket mounting

---
*Research completed: 2026-03-17*
*Ready for roadmap: yes*
