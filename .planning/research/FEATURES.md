# Feature Research

**Domain:** Enterprise Foundation — Auth, RBAC, Observability, API Security, CI/CD, TLS, Backup
**Researched:** 2026-03-17
**Confidence:** HIGH (Supabase official docs + GoTrue GitHub + multiple verified sources)

---

## Context: Adding Enterprise Layer to Existing Platform

The v1.3 platform is functional but has no auth, no formal RBAC enforcement, no observability, no TLS, and no CI/CD. This milestone adds all of that using Supabase (self-hosted) and open-source tooling. The goal is minimal custom code — leverage what each tool provides out of the box.

**Existing architecture to preserve:**
- FastAPI backend (aictx) with PostgreSQL sole data store
- Procrastinate task queue (PostgreSQL-native)
- PostgreSQL LISTEN/NOTIFY for SSE pub/sub
- Next.js 15 App Router dashboard with shadcn/ui + Tailwind
- Docker Compose deployment with Nginx reverse proxy

---

## Category 1: Supabase Auth (GoTrue)

### What GoTrue Provides Out of the Box

GoTrue is the auth service backing Supabase. All config via `GOTRUE_*` environment variables — no code changes needed.

**Authentication methods (all built-in, env-var enabled):**

| Method | Config Required | Notes |
|--------|-----------------|-------|
| Email + password | `GOTRUE_SMTP_*` vars | Default flow |
| Magic link | Same SMTP config | Email-based passwordless |
| OTP (one-time password) | Same SMTP config | 6-digit email code |
| OAuth: Google, GitHub, Apple, Azure, Discord, GitLab, Slack, Twitch | `GOTRUE_EXTERNAL_{PROVIDER}_ENABLED=true` + client ID/secret | PKCE flow supported |
| PKCE authorization flow | `GOTRUE_EXTERNAL_FLOW_STATE_EXPIRY_DURATION` (default 300s) | Required for SPA/mobile OAuth |

**MFA/2FA (all built-in, default disabled):**

| Method | Enable Vars | Notes |
|--------|-------------|-------|
| TOTP (authenticator apps) | `GOTRUE_MFA_TOTP_ENROLL_ENABLED=true`, `GOTRUE_MFA_TOTP_VERIFY_ENABLED=true` | Works self-hosted, no external dep |
| Phone/SMS OTP | `GOTRUE_MFA_PHONE_ENROLL_ENABLED=true` | Requires Twilio or similar |
| WebAuthn (passkeys) | `GOTRUE_MFA_WEB_AUTHN_ENROLL_ENABLED=true` | Available, less tested self-hosted |
| Max enrolled factors | `GOTRUE_MFA_MAX_ENROLLED_FACTORS=10` | Configurable cap |
| Challenge expiry | `GOTRUE_MFA_CHALLENGE_EXPIRY_DURATION=300` | 5 min default |

**Password policies (built-in via env vars):**

| Policy | Variable | Notes |
|--------|----------|-------|
| Minimum length | `GOTRUE_PASSWORD_MIN_LENGTH=8` | Default is 6 — must override |
| Required character sets | `GOTRUE_PASSWORD_REQUIRED_CHARACTERS` | Colon-separated sets e.g. `a-z:A-Z:0-9` |
| Breach detection | `GOTRUE_PASSWORD_HIBP_ENABLED=true` | Checks HaveIBeenPwned API |
| Fail closed on HIBP unavailable | `GOTRUE_PASSWORD_HIBP_FAIL_CLOSED=true` | Reject if HIBP unreachable |

**Session management (built-in):**

| Feature | Variable | Notes |
|---------|----------|-------|
| Token lifetime | `GOTRUE_JWT_EXP=3600` | Seconds, max 604800 (1 week) |
| Inactivity timeout | `GOTRUE_SESSIONS_INACTIVITY_TIMEOUT` | Terminate idle sessions |
| Absolute session lifetime | `GOTRUE_SESSIONS_TIMEBOX` | Max session regardless of activity |
| Single session per user | `GOTRUE_SESSIONS_SINGLE_PER_USER=true` | Force logout on new login |
| Refresh token rotation | `GOTRUE_SECURITY_REFRESH_TOKEN_ROTATION_ENABLED=true` | Default true — malicious reuse detection |
| Reuse grace window | `GOTRUE_SECURITY_REFRESH_TOKEN_REUSE_INTERVAL` | Seconds for concurrent refresh tolerance |

**Rate limiting (built-in, no code required):**

| Endpoint | Variable | Default |
|----------|----------|---------|
| Email sends | `GOTRUE_RATE_LIMIT_EMAIL_SENT` | 30/hour |
| SMS sends | `GOTRUE_RATE_LIMIT_SMS_SENT` | 30/hour |
| Token refresh | `GOTRUE_RATE_LIMIT_TOKEN_REFRESH` | 150/hour |
| Verification | `GOTRUE_RATE_LIMIT_VERIFY` | 30/hour |
| Rate limit source header | `GOTRUE_RATE_LIMIT_HEADER=X-Forwarded-For` | Must set for proxy deployments |

**Signup controls:**

| Feature | Variable | Notes |
|---------|----------|-------|
| Disable public signup | `GOTRUE_DISABLE_SIGNUP=true` | Invite-only mode |
| Captcha protection | `GOTRUE_SECURITY_CAPTCHA_ENABLED=true` | Protects signup/recovery endpoints |
| Require reauthentication for password change | `GOTRUE_SECURITY_UPDATE_PASSWORD_REQUIRE_REAUTHENTICATION=true` | Security best practice |

**What needs custom code:**
- Account lockout after N failed attempts — NOT built into GoTrue; requires custom middleware or external service
- IP-based blocking — NOT built in; needs gateway (Traefik/Nginx) or custom middleware
- Audit log of auth events — NOT built in; requires subscribing to GoTrue events or custom logging

**Self-hosted vs cloud parity:** In self-hosted mode, you configure everything through docker-compose.yml environment variables. Dashboard-based auth configuration (Supabase cloud UI) is NOT available. Feature parity is HIGH for core auth — all methods including MFA and OAuth work self-hosted.

**Confidence:** HIGH — verified via GoTrue GitHub README and DeepWiki environment variable reference.

---

## Category 2: Supabase RLS and RBAC

### The Pattern: Custom Claims via Auth Hook

Supabase RBAC uses an **Auth Hook** — a PostgreSQL function that runs before each JWT is issued, injecting role information as a custom claim in the token.

**Recommended pattern (Supabase official docs):**

```
users table (GoTrue managed)
    └── user_roles table (maps user_id → role)
            └── role_permissions table (maps role → permission)
                    └── authorize() function (queries permission from JWT claim)
                            └── RLS policies (reference authorize())
```

**Three approaches compared:**

| Approach | How | Pros | Cons |
|----------|-----|------|------|
| JWT custom claims (recommended) | Auth Hook injects `user_role` claim; RLS uses `auth.jwt() ->> 'user_role'` | No DB lookup per query — claim is in JWT; HIGH scalability | Role change requires new token |
| `app_metadata` only | Store role in `raw_app_meta_data`; accessible in JWT | Simple, no extra tables | `user_metadata` is user-editable — security risk if confused; role changes require reissue |
| Separate roles table (DB lookup per query) | RLS calls `SELECT role FROM user_roles WHERE id = auth.uid()` | Real-time role changes take effect immediately | One DB query per RLS check — HIGH performance cost at scale |

**Recommended for this project:** JWT custom claims via Auth Hook. Rationale: roles (agent/manager/admin) are stable — they don't change mid-session. The scalability benefit of zero DB calls per RLS check outweighs the complexity of the hook.

**FastAPI → PostgreSQL JWT context injection:**

The critical pattern for external backends (FastAPI) to enforce RLS:

```python
# In FastAPI database connection context:
await conn.execute(
    "SELECT set_config('request.jwt.claims', $1, true), "
    "       set_config('role', 'authenticated', true)",
    [json.dumps(jwt_claims)]
)
# Now auth.uid() and auth.jwt() work in RLS policies
```

JWT claims are available via `current_setting('request.jwt.claims', true)` in PostgreSQL. The `auth.uid()` helper reads `(current_setting('request.jwt.claims', true)::json ->> 'sub')::uuid`.

**What this means for existing FastAPI code:** Every database connection that should enforce RLS needs the set_config calls before executing queries. Service role connections (admin operations) bypass RLS entirely — use with care.

**RLS policy example for this project's agent/manager/admin roles:**

```sql
-- Agents can only see their assigned conversations
CREATE POLICY agent_conversation_access ON conversations
    FOR SELECT TO authenticated
    USING (
        (SELECT authorize('conversations.read'))
        AND (
            current_setting('request.jwt.claims', true)::json ->> 'user_role' = 'admin'
            OR assigned_agent_id = auth.uid()
        )
    );
```

**Confidence:** HIGH — verified via official Supabase RBAC docs, JWT fields reference, and community implementation discussions.

---

## Category 3: Auth UI

### What Exists and What Works

**Option A: `@supabase/auth-ui-react`**
- Pre-built React component with multiple themes
- Supports email/password, magic link, OAuth buttons
- Works with self-hosted Supabase (just point to self-hosted URL)
- Customizable via `appearance` prop (CSS variables, class names)
- **Limitation:** Theming is limited; matching an existing shadcn/ui design system requires significant CSS overrides

**Option B: Supabase UI Library (NEW — 2025)**
- Official Supabase library built ON TOP of shadcn/ui
- Provides password-based auth block + social auth block
- 100% shadcn/ui compatible — installs via shadcn registry command
- Supports Next.js, React, Vue, Nuxt
- Components are copy-paste, not an npm dependency
- **This is the recommended path** for projects already using shadcn/ui

**Option C: Custom shadcn/ui components**
- Build login/signup forms using shadcn/ui `Form`, `Input`, `Button` primitives
- Call Supabase JS client directly (`supabase.auth.signInWithPassword()`)
- Full design system control — guaranteed match with existing dashboard
- Slightly more initial code, but trivial for a project already using shadcn/ui

**Recommendation for this project:** Option B (Supabase UI Library) if components match existing design tokens; Option C (custom shadcn/ui) if tighter control needed. Option A is the legacy path — skip it.

**Confidence:** MEDIUM — Supabase UI Library verified via official blog and supabase.com/ui; Option C is standard pattern with HIGH confidence.

---

## Category 4: API Gateway

### What a Gateway Provides vs FastAPI Middleware

| Capability | FastAPI Middleware | API Gateway (Traefik) | Notes |
|------------|-------------------|----------------------|-------|
| Rate limiting | Yes (slowapi, in-process) | Yes (token bucket, configurable) | Gateway enforces before request hits app — more reliable for DDoS |
| Multi-instance rate limit sync | No (in-memory per process) | Yes (distributed counters) | Critical if running multiple FastAPI replicas |
| TLS termination | No | Yes (automatic Let's Encrypt) | Gateway handles TLS — app speaks plain HTTP internally |
| Security headers | Yes (secure, Secweb libs) | Yes (middleware config) | Either works; gateway is cleaner separation |
| Request size limits | Yes (Starlette body limit) | Yes (config per route) | Either works |
| Circuit breaking | No (need external lib) | Yes (Traefik Hub feature) | Note: circuit breaking in Traefik requires Hub (paid) or plugin |
| API key management | Custom code | Limited in Traefik OSS; full in Kong | Kong is better for API key use cases |
| mTLS | No | Yes (Traefik supports) | Not needed for single-service setup |
| Request validation | Yes (FastAPI/Pydantic) | Partial (schema validation in Kong/paid) | FastAPI's Pydantic validation is superior |
| Load balancing | No | Yes | Not needed for single-instance |
| Access logs | Partial | Yes (structured) | Gateway provides request-level access logs independent of app |
| Auth proxy (forward auth) | No | Yes (Traefik forwardAuth) | Can delegate auth decision to external service |

**What Traefik provides out of the box (Docker Compose mode):**
- Automatic TLS via Let's Encrypt ACME (HTTP-01 or DNS-01 challenge)
- Automatic certificate renewal (before 90-day expiry)
- Rate limiting middleware (token bucket, per-IP or per-header)
- Security headers middleware (HSTS, X-Frame-Options, etc.)
- Access logging (JSON format)
- Basic auth middleware
- Service discovery from Docker labels
- HTTP → HTTPS redirect

**What Traefik does NOT provide for free (OSS vs Hub):**
- Distributed rate limiting across replicas (Hub feature)
- Circuit breaking (Hub feature or plugin)
- Advanced API management (API key catalogs, developer portal)

**Recommendation:** Use Traefik (not Kong) for this project. Rationale: single-instance Docker Compose deployment — distributed rate limiting is not needed. Kong adds significant complexity (requires Cassandra or PostgreSQL, admin API, etc.) for features this project doesn't need. Traefik Docker labels integration is 5 lines of config.

**Confidence:** HIGH — verified via official Traefik docs and Zuplo comparison article.

---

## Category 5: Observability

### Minimum Viable Observability Stack

**The three pillars and minimum viable implementation:**

| Pillar | Minimum Viable | Full Stack | Recommendation |
|--------|---------------|------------|----------------|
| Logs | Structured JSON to stdout + Loki | Loki + log parsing + alerting | Loki + Grafana (structured logs queryable) |
| Metrics | Prometheus `/metrics` endpoint + Grafana | Mimir for long-term storage | Prometheus + Grafana (scrape every 15s) |
| Traces | OpenTelemetry auto-instrumentation → file export | Tempo + Grafana trace viewer | Defer unless debugging distributed issues |

**LGTM stack (Loki, Grafana, Tempo, Mimir) — the "production-ready FOSS" answer:**
- Grafana: visualization (dashboards, alerting)
- Loki: log aggregation (label-indexed, low cost vs Elasticsearch)
- Prometheus: metrics collection (pull-based, time-series)
- Tempo: distributed tracing (optional for this project)

**Docker Compose resource reality:**
- Grafana: ~200MB RAM
- Prometheus: ~200MB RAM
- Loki: ~200MB RAM + disk for log retention
- OpenTelemetry Collector: ~50MB RAM
- Total observability overhead: ~650MB RAM minimum

**What's table stakes vs differentiator:**

Table stakes (can't go to production without):
- Structured JSON logs with request IDs (fastapi middleware, 1 hour of work)
- Health check endpoint `GET /health` returning service status
- Basic Prometheus metrics (`/metrics` endpoint via `prometheus-fastapi-instrumentator`)
- Error rate alerting (Grafana alert rule on HTTP 5xx rate)
- Grafana dashboard with request rate, error rate, p95 latency

Differentiators (production polish):
- Distributed tracing with correlation IDs linking log entries to traces
- Per-endpoint SLO tracking (p99 latency budget)
- Anomaly detection on conversation extraction pipeline performance
- LLM cost/latency metrics (track Gemini vs Ollama usage rates)

**Existing observability (Langfuse):** Already integrated for LLM tracing. This milestone adds infrastructure observability (HTTP layer + system metrics), not LLM-layer tracing.

**Recommendation:** Start with Prometheus + Grafana + Loki. Add Tempo only if distributed tracing becomes a debugging pain point. Use `grafana/otel-lgtm` single-container bundle for development; split services for production.

**Confidence:** MEDIUM — stack composition verified; specific memory footprints are approximations from community benchmarks.

---

## Category 6: CI/CD Pipeline

### Minimum Viable Pipeline

**The non-negotiable stages (every PR must pass):**

| Stage | Tool | Runs On | Time Target |
|-------|------|---------|-------------|
| Python lint | ruff | PR | <30s |
| Python type check | mypy | PR | <60s |
| Python tests | pytest + coverage | PR | <120s |
| Next.js lint | ESLint | PR | <30s |
| Next.js type check | tsc --noEmit | PR | <30s |
| Next.js tests | vitest/jest | PR | <60s |
| Docker build (validate) | docker build --no-cache | PR | <180s |

**Security scanning — what's table stakes for enterprise:**

| Scan | Tool | Trigger | Severity Threshold |
|------|------|---------|-------------------|
| Container vulnerability scan | Trivy | On image build | CRITICAL block, HIGH warn |
| Python dependency audit | `uv audit` or `safety check` | PR | CRITICAL block |
| Secrets detection | truffleHog or gitleaks | PR | Any secret = block |
| SAST (static analysis) | Semgrep | PR or scheduled | HIGH block |

**What's differentiator (run weekly, not on every PR):**
- Full SBOM generation (CycloneDX via Trivy)
- License compliance check
- Performance regression tests
- Infrastructure drift detection (compare docker-compose vs deployed state)

**GitHub Actions vs GitLab CI:**
- Project uses GitHub (inferred from git status showing `main` branch pattern)
- GitHub Actions: free for public repos, 2000 min/month for private
- Trivy has first-class GitHub Actions integration
- `uv` handles Python deps without Docker layer cache issues

**Minimum pipeline structure:**
```
PR → lint (parallel: python + nextjs)
   → test (parallel: python + nextjs)
   → build (sequential: after tests pass)
   → security scan (parallel with build: trivy on built image)
   → deploy (manual approval gate for production)
```

**Confidence:** MEDIUM — standard practices verified; specific tool versions change frequently.

---

## Category 7: TLS / Certificate Management

### Auto-Renewal vs Manual

**The standard for self-hosted (2025+): Traefik + Let's Encrypt ACME**

How it works:
1. Traefik reads Docker labels to discover services
2. On first HTTPS request, Traefik requests cert from Let's Encrypt via ACME HTTP-01 challenge
3. Cert stored in `acme.json` volume (persist across container restarts)
4. Traefik automatically renews 30 days before expiry (cert lifetime = 90 days)
5. Zero manual intervention required

**Challenge types:**
- HTTP-01: Server must be reachable on port 80 from internet — works for public-facing deployments
- DNS-01: Works for internal deployments, wildcard certs — requires DNS provider API key
- TLS-ALPN-01: Less common, port 443 only

**Self-hosted enterprise reality:**
- Public-facing server → HTTP-01 challenge → Traefik handles everything
- Internal/air-gapped → DNS-01 challenge OR private CA (Smallstep, CFSSL)
- Development → mkcert for local dev certs

**Caddy vs Traefik:**
- Caddy: simpler config, automatic HTTPS by default, good for simple setups
- Traefik: better Docker service discovery, more middleware options, standard for complex Docker Compose
- Recommendation: Traefik because project already has Nginx (swap Nginx for Traefik); Docker label-based config avoids separate config files

**What needs custom code:** Nothing — TLS is pure infrastructure config.

**Confidence:** HIGH — both Traefik and Caddy official documentation confirm automatic ACME support.

---

## Category 8: Backup & Recovery

### PostgreSQL Backup Options Compared

| Tool | Complexity | Backup Type | Docker Friendly | Recommended For |
|------|------------|-------------|-----------------|-----------------|
| pg_dump cron | LOW | Logical (SQL) | Yes | Dev/staging, small DBs |
| WAL-G | MEDIUM | Physical + WAL archiving | Yes (env vars, no daemon) | Cloud-native, S3/GCS target |
| pgBackRest | HIGH | Physical + incremental | Possible (needs daemon) | Large DBs (>500GB), HA clusters |
| Barman | HIGH | Physical, centralized | No (separate server) | Multi-instance enterprise |
| pgmoneta | MEDIUM | Physical + incremental | Yes (C daemon, low overhead) | Single-instance, low footprint |

**For this project (single-instance, Docker Compose, data sovereignty):**

**Recommendation: WAL-G + cron**

Rationale:
- Go binary, no daemon — runs as a Docker container on a schedule
- Env-var configuration — no INI files or separate config management
- Supports S3-compatible storage (MinIO for self-hosted, any S3 for cloud)
- Continuous WAL archiving enables point-in-time recovery (PITR)
- Lighter operational overhead than pgBackRest for single-instance
- Command pattern: `wal-g backup-push $PGDATA` (base) + `archive_command` for WAL

**Minimum viable backup policy:**
- Full backup: daily (cron `0 2 * * *`)
- WAL archiving: continuous (via `archive_command` in postgresql.conf)
- Retention: 7 daily + 4 weekly backups
- Test restore: weekly automated restore-to-dev test

**What pg_dump is NOT sufficient for:**
- Large databases (logical dump can take hours, blocks table access)
- Point-in-time recovery (pg_dump is snapshot only)
- Production data that changes frequently

**Confidence:** MEDIUM — WAL-G recommendation from multiple 2025 sources; Docker-specific testing not verified.

---

## Feature Landscape

### Table Stakes (Must Have for Enterprise Label)

| Feature | Why Expected | Complexity | Supabase OOB? | Notes |
|---------|--------------|------------|---------------|-------|
| Email/password login | Every SaaS has it | LOW | YES | GoTrue built-in, env vars only |
| TOTP MFA | Enterprise security requirement | LOW | YES | `GOTRUE_MFA_TOTP_ENROLL_ENABLED=true` |
| JWT session management | Stateless auth standard | LOW | YES | GoTrue built-in |
| Password minimum length + complexity | Security policy | LOW | YES | `GOTRUE_PASSWORD_MIN_LENGTH` + `GOTRUE_PASSWORD_REQUIRED_CHARACTERS` |
| HTTPS/TLS on all endpoints | Data in transit protection | LOW | NO (Traefik) | Traefik ACME = zero code |
| Role-based access (agent/manager/admin) | Multi-role product | MEDIUM | PARTIAL | GoTrue issues JWT; RLS + custom claims hook = custom SQL |
| Structured request logging | Debugging + audit | LOW | NO (custom) | `structlog` or `python-json-logger` in FastAPI middleware |
| Health check endpoint | Ops monitoring | LOW | NO (custom) | FastAPI `GET /health` returning DB + queue status |
| Basic metrics (request rate, error rate) | Ops monitoring | LOW | NO (custom) | `prometheus-fastapi-instrumentator` |
| Automated CI tests on PR | Code quality gate | MEDIUM | NO (GitHub Actions) | Standard GitHub Actions workflow |
| Rate limiting on auth endpoints | Brute force protection | LOW | YES (GoTrue built-in) | `GOTRUE_RATE_LIMIT_*` vars |
| CORS configuration | Browser security | LOW | NO (FastAPI built-in) | Already in FastAPI; tighten origins |
| Security headers (HSTS, CSP, X-Frame-Options) | Browser security | LOW | NO (Traefik or FastAPI) | Traefik middleware or `secure` library |
| Database backups | Data recovery | MEDIUM | NO | WAL-G + cron |

### Differentiators (Enterprise Polish)

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| PKCE OAuth flow | Secure OAuth for SPA without client secret exposure | LOW | GoTrue supports it; client-side config only |
| HaveIBeenPwned password check | Detects compromised passwords proactively | LOW | `GOTRUE_PASSWORD_HIBP_ENABLED=true` |
| Distributed tracing (OpenTelemetry) | Correlate log entries across FastAPI + Procrastinate tasks | MEDIUM | Add after basic metrics are working |
| Grafana dashboard with SLO tracking | Visualize p95 latency, error budgets | MEDIUM | Template dashboards exist for FastAPI + Postgres |
| Trivy container scanning in CI | Catch CVEs before deployment | LOW | One GitHub Actions step |
| Secrets detection in CI (gitleaks) | Prevent credential commits | LOW | One GitHub Actions step |
| WebAuthn/passkeys | Passwordless enterprise auth | MEDIUM | GoTrue supports it; UX design needed |
| Point-in-time recovery | Restore to any second, not just backup snapshots | MEDIUM | WAL archiving needed (part of WAL-G recommendation) |
| Invite-only signup | Controlled user onboarding | LOW | `GOTRUE_DISABLE_SIGNUP=true` — existing users only |
| Single session per user | Prevent shared accounts | LOW | `GOTRUE_SESSIONS_SINGLE_PER_USER=true` |
| Require reauthentication for password change | Security best practice | LOW | `GOTRUE_SECURITY_UPDATE_PASSWORD_REQUIRE_REAUTHENTICATION=true` |
| Grafana alerting (error rate threshold) | Proactive incident detection | LOW | Grafana alert rule, no code required |

### Anti-Features (Commonly Requested, Avoid)

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Account lockout (GoTrue native) | Brute force protection | GoTrue does NOT have built-in lockout; adding custom lockout to GoTrue requires fork or middleware | Use GoTrue's built-in rate limiting on auth endpoints (`GOTRUE_RATE_LIMIT_VERIFY`) + Traefik IP-based rate limiting |
| SMS MFA for all users | Seems like stronger 2FA | Requires Twilio account, ongoing costs, phone number collection, GDPR implications | TOTP is stronger, free, and works offline |
| Kong API Gateway | "Enterprise API management" | Kong requires its own PostgreSQL/Cassandra database, admin API service, developer portal — massive operational overhead for single-instance app | Traefik provides all needed features (TLS, rate limiting, routing) with zero extra services |
| ELK Stack (Elasticsearch + Logstash + Kibana) | "Full log management" | Elasticsearch alone requires 1-4GB RAM minimum, complex JVM tuning | Grafana Loki uses 200MB RAM, same query interface, fraction of the cost |
| Full Barman backup server | "Enterprise backup" | Requires dedicated backup server, network-based streaming, complex DBA skills | WAL-G achieves same PITR capability in a single Docker container |
| Real-time role changes (no reissue) | Instant revocation | Requires DB lookup on EVERY query for RLS; eliminates scalability benefit of JWT claims | Accept: role changes take effect on next token refresh (minutes) — sufficient for support platform |
| Distributed tracing from day one | "Full observability" | Adds 3+ services (collector, Tempo, etc.) before you know what to trace | Add structured logging + metrics first; add tracing when you identify specific latency mysteries |
| mTLS between internal services | "Zero trust" | Internal Docker network is already isolated; mTLS requires PKI infrastructure, cert rotation | Docker network isolation is sufficient for single-host deployment |
| Custom SAML SSO | Enterprise SSO | High complexity, requires SAML library, IdP setup — Supabase doesn't support it in GoTrue | For teams needing SAML, deploy Authentik/Keycloak as IdP and use GoTrue's OIDC provider support |

---

## Feature Dependencies

```
Supabase GoTrue (auth service)
    └──required by──> RLS enforcement
                          └──required by──> Role-based API access
                                                └──enhances──> Agent/manager separation

Supabase GoTrue
    └──required by──> JWT in dashboard (Next.js)
                          └──required by──> Secure SSE streaming (pass token)

FastAPI JWT middleware
    └──required by──> set_config(request.jwt.claims) in DB connections
                          └──required by──> RLS policies enforce correctly

Traefik (reverse proxy)
    └──required by──> TLS termination
    └──provides──> Rate limiting (supplement GoTrue's auth-endpoint limits)
    └──replaces──> Nginx reverse proxy

Prometheus scraping
    └──required by──> Grafana metrics dashboard
    └──required by──> Grafana alerting rules

WAL-G
    └──required by──> archive_command in postgresql.conf
    └──provides──> Point-in-time recovery capability

GitHub Actions CI
    └──required by──> Automated quality gates on PR
    └──enhances──> Trivy scanning (catches CVEs before merge)
```

### Dependency Notes

- **RLS requires GoTrue:** FastAPI must validate GoTrue JWTs and pass claims to PostgreSQL via `set_config`. Without this plumbing, RLS policies don't enforce. This is the highest-complexity integration in the milestone.
- **Traefik replaces Nginx:** Not an additive change — Nginx config migrates to Traefik labels. Sequence matters: migrate routing first, then add TLS, then add security middleware.
- **Metrics requires instrumentation before dashboards:** Must add `prometheus-fastapi-instrumentator` to FastAPI and expose `/metrics` before Grafana can display anything.
- **WAL-G requires postgresql.conf change:** `archive_command` and `wal_level=replica` must be set before WAL-G can archive. This touches the database container configuration.

---

## MVP Definition

### v2.0 Launch With (Table Stakes Only)

- [ ] GoTrue deployed (self-hosted) with email/password + TOTP MFA — core auth
- [ ] JWT validation middleware in FastAPI — all endpoints protected
- [ ] RLS enabled on key tables + JWT context injection — role enforcement
- [ ] Supabase UI Library login page — matches existing shadcn/ui design system
- [ ] Traefik replaces Nginx with automatic TLS (Let's Encrypt) — HTTPS everywhere
- [ ] Rate limiting on auth endpoints (GoTrue built-in) — brute force protection
- [ ] Security headers (HSTS, X-Frame-Options, CSP) via Traefik middleware — browser security
- [ ] Structured JSON logging in FastAPI — request IDs, error context
- [ ] Health check endpoint with DB + queue status — ops readiness
- [ ] Prometheus metrics + basic Grafana dashboard — request rate + error rate visible
- [ ] GitHub Actions CI: lint + typecheck + test + Docker build — quality gates on PR
- [ ] Trivy container scan in CI — CVE catch before deploy
- [ ] WAL-G daily backup — data recovery capability

### Add After Validation (v2.x)

- [ ] WebAuthn/passkeys — when enterprise customers request passwordless
- [ ] Grafana alerting rules (error rate, p95 latency) — when on-call rotation established
- [ ] Distributed tracing with OpenTelemetry — when latency mysteries require correlation
- [ ] PITR restore automation testing — when backup SLA is formally defined
- [ ] HaveIBeenPwned password checks — if compliance requirements emerge
- [ ] OAuth providers (Google, GitHub) — when external user onboarding needed
- [ ] Invite-only signup mode — when multi-tenant onboarding is designed

### Future Consideration (v3+)

- [ ] SAML SSO (via Authentik/Keycloak) — enterprise SSO customers
- [ ] Multi-tenancy at auth layer — separate tenant JWT spaces
- [ ] Compliance logging (SOC2/ISO27001 audit trail) — enterprise certification

---

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Email/password auth via GoTrue | HIGH | LOW (env vars + docker service) | P1 |
| JWT middleware in FastAPI | HIGH | LOW (middleware + dependency) | P1 |
| RLS + custom claims hook | HIGH | MEDIUM (SQL functions + DB plumbing) | P1 |
| Traefik + auto TLS | HIGH | LOW (docker-compose labels) | P1 |
| Security headers | MEDIUM | LOW (Traefik middleware) | P1 |
| Structured logging | MEDIUM | LOW (logging config + middleware) | P1 |
| Health check endpoint | HIGH | LOW (FastAPI route) | P1 |
| Prometheus + Grafana | MEDIUM | MEDIUM (new services + instrumentation) | P1 |
| GitHub Actions CI | HIGH | MEDIUM (workflow files) | P1 |
| Trivy scanning | MEDIUM | LOW (one CI step) | P1 |
| WAL-G backup | HIGH | MEDIUM (WAL config + cron) | P1 |
| TOTP MFA | MEDIUM | LOW (GoTrue env vars + UI enrollment) | P2 |
| PKCE OAuth flow | LOW | LOW (GoTrue supports it) | P2 |
| Grafana alerting | MEDIUM | LOW | P2 |
| Distributed tracing | LOW | HIGH | P3 |
| SAML SSO | LOW | HIGH | P3 |

---

## Sources

- [Supabase Auth Docs](https://supabase.com/docs/guides/auth)
- [GoTrue GitHub README + auth repo](https://github.com/supabase/auth)
- [GoTrue Environment Variables Reference via DeepWiki](https://deepwiki.com/supabase/auth/2.1-environment-variables-reference)
- [Supabase Custom Claims & RBAC Guide](https://supabase.com/docs/guides/database/postgres/custom-claims-and-role-based-access-control-rbac)
- [Supabase JWT Fields Reference](https://supabase.com/docs/guides/auth/jwt-fields)
- [Supabase UI Library](https://supabase.com/ui)
- [Zuplo API Gateway Comparison (Kong vs Traefik vs Tyk)](https://zuplo.com/learning-center/choosing-an-api-gateway)
- [Traefik Rate Limiting Docs](https://doc.traefik.io/traefik/middlewares/http/ratelimit/)
- [Grafana LGTM Stack Documentation](https://grafana.com/)
- [Top PostgreSQL Backup Solutions 2026 — Bytebase](https://www.bytebase.com/blog/top-open-source-postgres-backup-solution/)
- [pgBackRest vs Barman — Severalnines](https://severalnines.com/blog/automating-backups-and-disaster-recovery-in-postgresql-at-scale-pgbackrest-vs-barman/)
- [Trivy GitLab CI Integration](https://trivy.dev/docs/latest/tutorials/integrations/gitlab-ci/)
- [OWASP Secure Headers Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html)
- [FastAPI CORS Documentation](https://fastapi.tiangolo.com/tutorial/cors/)
- [Secweb FastAPI security middleware](https://github.com/tmotagam/Secweb)

---
*Feature research for: Enterprise Foundation (auth, RBAC, observability, API security, CI/CD, TLS, backup)*
*Researched: 2026-03-17*
