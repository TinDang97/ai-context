# Requirements: AI Context — v2.0 Enterprise Foundation

**Defined:** 2026-03-17
**Core Value:** An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — regardless of which omnichannel platform they use.

## v2.0 Requirements

Requirements for enterprise foundation. Each maps to roadmap phases.

### Authentication

- [x] **AUTH-01**: User can sign up with email and password
- [x] **AUTH-02**: User can log in with email and password
- [x] **AUTH-03**: User can log out (JWT session destroyed)
- [x] **AUTH-04**: User session persists across browser refresh via refresh tokens
- [x] **AUTH-05**: User can reset password via email link
- [x] **AUTH-06**: User can log in via magic link (passwordless)
- [x] **AUTH-07**: User can enable MFA/TOTP on their account
- [x] **AUTH-08**: User can log in via OAuth provider (Google, GitHub)

### Auth UI

- [x] **AUTHUI-01**: Login page with email/password form matching design system
- [x] **AUTHUI-02**: Sign-up page with email/password registration
- [x] **AUTHUI-03**: Password reset request page
- [x] **AUTHUI-04**: MFA/TOTP enrollment and verification screen
- [x] **AUTHUI-05**: OAuth provider buttons (Google, GitHub) on login page

### Authorization

- [x] **RBAC-01**: JWT contains user role claim (agent, manager, admin) via custom access token hook
- [x] **RBAC-02**: FastAPI middleware validates Supabase JWT on all protected endpoints
- [x] **RBAC-03**: Manager API endpoints reject non-manager/admin JWTs with 403
- [x] **RBAC-04**: Next.js middleware redirects unauthenticated users to login page
- [x] **RBAC-05**: Next.js middleware restricts /dashboard/manager/* to manager/admin roles
- [x] **RBAC-06**: Webhook and Langflow callback endpoints exempt from JWT (existing HMAC/Bearer)
- [x] **RBAC-07**: SSE streaming endpoint authenticated via Supabase cookie (EventSource limitation)

### Infrastructure Security

- [x] **INFRA-01**: Traefik replaces Nginx as reverse proxy with equivalent routing
- [x] **INFRA-02**: Auto-TLS via Let's Encrypt (ACME) with certificate auto-renewal
- [x] **INFRA-03**: Security headers (CSP, HSTS, X-Frame-Options, X-Content-Type-Options) on all responses
- [x] **INFRA-04**: CORS middleware with explicit origin allowlist in FastAPI
- [x] **INFRA-05**: X-Request-ID propagated across all log entries for correlation

### Observability

- [x] **OBS-01**: FastAPI structured JSON logging via structlog
- [x] **OBS-02**: Loki + Alloy log aggregation for all Docker containers
- [x] **OBS-03**: Grafana dashboard for log search and filtering

### CI/CD

- [x] **CICD-01**: GitHub Actions: lint + type-check + test on pull request
- [x] **CICD-02**: GitHub Actions: Docker image build + push to GHCR on merge

### API Improvements

- [x] **API-01**: Pydantic BaseSettings validates all required env vars at startup (fail-fast)
- [x] **API-02**: Cursor-based pagination on /api/v1/conversations endpoint
- [x] **API-03**: Standardized error response envelope with error codes on all endpoints

### Design Polish

- [x] **DESIGN-01**: Dashboard typography switched to clean, readable font optimized for extended agent work sessions

## v2.1 Requirements

Deferred to future release. Tracked but not in current roadmap.

### Security Hardening

- **RLS-01**: PostgreSQL Row Level Security policies per table
- **RLS-02**: Three-role PostgreSQL separation (admin/service/user)
- **RLS-03**: Organization_id tenant isolation via RLS
- **RATE-01**: Rate limiting per endpoint via Traefik middleware
- **BACKUP-01**: WAL-G automated PostgreSQL backup with PITR
- **BACKUP-02**: Documented restore procedure and runbook

### Observability

- **METRICS-01**: Prometheus metrics + Grafana dashboards (request rate, error rate, p95)
- **ERROR-01**: GlitchTip error tracking (Sentry-compatible)
- **SCAN-01**: Trivy container vulnerability scanning in CI

### Accessibility

- **A11Y-01**: WCAG 2.1 AA compliance audit
- **A11Y-02**: Keyboard navigation enhancements
- **A11Y-03**: Screen reader testing

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature | Reason |
|---------|--------|
| Full Supabase stack (Kong, PostgREST, Realtime, Storage) | 11+ containers, 4GB+ RAM — GoTrue only sufficient |
| Kong API Gateway | Duplicates Traefik, adds 280MB RAM + own PostgreSQL |
| Sentry self-hosted | 15+ containers, 32GB RAM — GlitchTip is lighter alternative (v2.1) |
| ELK stack (Elasticsearch) | 1-4GB RAM — Loki achieves same at 200MB |
| SAML SSO | Requires Authentik/Keycloak, high complexity |
| WebAuthn/passkeys | Defer until enterprise customers request |
| SMS MFA | Twilio cost + GDPR complexity; TOTP is stronger and free |
| Account lockout | Not built into GoTrue; rate limiting covers same protection |
| Multi-tenancy at auth layer | Requires RLS first (v2.1) |
| Kubernetes | Docker Compose sufficient for self-hosted |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| AUTH-01 | Phase 24 | Complete |
| AUTH-02 | Phase 24 | Complete |
| AUTH-03 | Phase 24 | Complete |
| AUTH-04 | Phase 24 | Complete |
| AUTH-05 | Phase 24 | Complete |
| AUTH-06 | Phase 24 | Complete |
| AUTH-07 | Phase 24 | Complete |
| AUTH-08 | Phase 24 | Complete |
| AUTHUI-01 | Phase 24 | Complete |
| AUTHUI-02 | Phase 24 | Complete |
| AUTHUI-03 | Phase 24 | Complete |
| AUTHUI-04 | Phase 24 | Complete |
| AUTHUI-05 | Phase 24 | Complete |
| RBAC-01 | Phase 25 | Complete |
| RBAC-02 | Phase 25 | Complete |
| RBAC-03 | Phase 25 | Complete |
| RBAC-04 | Phase 25 | Complete |
| RBAC-05 | Phase 25 | Complete |
| RBAC-06 | Phase 25 | Complete |
| RBAC-07 | Phase 25 | Complete |
| INFRA-01 | Phase 23 | Complete |
| INFRA-02 | Phase 23 | Complete |
| INFRA-03 | Phase 23 | Complete |
| INFRA-04 | Phase 23 | Complete |
| INFRA-05 | Phase 23 | Complete |
| OBS-01 | Phase 23 | Complete |
| OBS-02 | Phase 23 | Complete |
| OBS-03 | Phase 23 | Complete |
| CICD-01 | Phase 23 | Complete |
| CICD-02 | Phase 23 | Complete |
| API-01 | Phase 23 | Complete |
| API-02 | Phase 23 | Complete |
| API-03 | Phase 23 | Complete |
| DESIGN-01 | Phase 23 | Complete |

**Coverage:**
- v2.0 requirements: 34 total
- Mapped to phases: 34
- Unmapped: 0

---
*Requirements defined: 2026-03-17*
*Last updated: 2026-03-17 — traceability complete after roadmap creation*
