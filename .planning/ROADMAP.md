# Roadmap: AI Context — Customer Intelligence Platform

## Milestones

- ✅ **v1.0 MVP** — Phases 1-8 (shipped 2026-03-13)
- ✅ **v1.1 Platform-Agnostic Dashboard** — Phases 9-13 (shipped 2026-03-14)
- ✅ **v1.2 Redis Elimination** — Phases 14-17 (shipped 2026-03-14)
- ✅ **v1.3 UI/UX Redesign** — Phases 18-22 (shipped 2026-03-17)
- 🚧 **v2.0 Enterprise Foundation** — Phases 23-25 (in progress)

## Phases

<details>
<summary>✅ v1.0 MVP (Phases 1-8) — SHIPPED 2026-03-13</summary>

- [x] Phase 1: Infrastructure (3/3 plans) — completed 2026-03-12
- [x] Phase 2: Ingestion Pipeline (4/4 plans) — completed 2026-03-12
- [x] Phase 3: Agent Assist Pipeline (3/3 plans) — completed 2026-03-12
- [x] Phase 4: Agent Widget (2/2 plans) — completed 2026-03-12
- [x] Phase 5: CRM Enrichment (2/2 plans) — completed 2026-03-13
- [x] Phase 6: Project Proposal (4/4 plans) — completed 2026-03-13
- [x] Phase 7: Integration Bug Fixes (1/1 plan) — completed 2026-03-13
- [x] Phase 8: Verification & Metadata (1/1 plan) — completed 2026-03-13

Full details: `milestones/v1.0-ROADMAP.md`

</details>

<details>
<summary>✅ v1.1 Platform-Agnostic Dashboard (Phases 9-13) — SHIPPED 2026-03-14</summary>

- [x] Phase 9: Rename (1/1 plan) — completed 2026-03-13
- [x] Phase 10: Generic Webhook + Langflow Integration (3/3 plans) — completed 2026-03-13
- [x] Phase 11: Agent Workspace Dashboard (3/3 plans) — completed 2026-03-13
- [x] Phase 12: Manager Analytics (2/2 plans) — completed 2026-03-13
- [x] Phase 13: Nginx & Integration Fixes (1/1 plan) — completed 2026-03-14

Full details: `milestones/v1.1-ROADMAP.md`

</details>

<details>
<summary>✅ v1.2 Redis Elimination (Phases 14-17) — SHIPPED 2026-03-14</summary>

- [x] Phase 14: PostgreSQL Data Stores (4/4 plans) — completed 2026-03-14
- [x] Phase 15: Pub/Sub Migration (2/2 plans) — completed 2026-03-14
- [x] Phase 16: Task Queue Migration (2/2 plans) — completed 2026-03-14
- [x] Phase 17: Cleanup + Validation (2/2 plans) — completed 2026-03-14

Full details: `milestones/v1.2-ROADMAP.md`

</details>

<details>
<summary>✅ v1.3 UI/UX Redesign (Phases 18-22) — SHIPPED 2026-03-17</summary>

- [x] Phase 18: Navigation + Design Foundation (2/2 plans) — completed 2026-03-16
- [x] Phase 19: Manager Analytics + Conversation Intelligence (3/3 plans) — completed 2026-03-16
- [x] Phase 20: Agent Workspace Polish (3/3 plans) — completed 2026-03-16
- [x] Phase 21: Local LLM Extraction (2/2 plans) — completed 2026-03-16
- [x] Phase 22: Pipeline Hardening + Test Coverage (2/2 plans) — completed 2026-03-17

Full details: `milestones/v1.3-ROADMAP.md`

</details>

### v2.0 Enterprise Foundation (In Progress)

**Milestone Goal:** Transform AI Context from self-hosted prototype to enterprise-deployable product — Supabase GoTrue auth, Traefik TLS, structured observability, CI/CD pipeline, API hardening, and auth UI.

- ✅ **Phase 23: Infrastructure Foundation** — Traefik + TLS, observability stack, CI/CD pipeline, API improvements, design polish (zero auth behavior change) — 3/3 plans complete (2026-03-18)
- [x] **Phase 24: Auth Surface — Additive** — GoTrue PostgreSQL prerequisites, auth UI pages, non-enforcing JWT plumbing end-to-end (completed 2026-03-18)
- [x] **Phase 25: Auth Enforcement + RBAC** — Mandatory JWT on all dashboard endpoints, role claims, SSE cookie auth, route-level role enforcement (completed 2026-03-18)

## Phase Details

### Phase 23: Infrastructure Foundation
**Goal**: Platform serves HTTPS with security headers, all containers emit structured logs to Grafana, CI validates every PR, and API hardening ships — with zero change to existing auth behavior or user workflows
**Depends on**: Nothing (first phase of v2.0)
**Requirements**: INFRA-01, INFRA-02, INFRA-03, INFRA-04, INFRA-05, OBS-01, OBS-02, OBS-03, CICD-01, CICD-02, API-01, API-02, API-03, DESIGN-01
**Success Criteria** (what must be TRUE):
  1. All existing endpoints respond identically through Traefik as they did through Nginx — no SSE buffering regression, no routing gaps
  2. HTTPS with a valid certificate resolves at the configured domain; HTTP redirects to HTTPS automatically
  3. Security headers (HSTS, X-Frame-Options, X-Content-Type-Options, CSP) appear on every response visible in browser DevTools
  4. Grafana shows live log streams from all Docker containers; a test log entry in FastAPI appears in Grafana within 30 seconds
  5. A pull request to the GitHub repository triggers the CI pipeline and fails if lint, type-check, or tests fail
**Plans**: 3 plans

Plans:
- [x] 23-01-PLAN.md — Traefik replaces Nginx: routing equivalence, TLS, security headers, CORS, X-Request-ID (2026-03-18)
- [x] 23-02-PLAN.md — Observability stack: structlog, Loki + Alloy, Grafana log dashboard (2026-03-18)
- [x] 23-03-PLAN.md — CI/CD pipeline, API improvements (BaseSettings, pagination, error envelope), typography update (2026-03-18)

### Phase 24: Auth Surface — Additive
**Goal**: Users can sign up, log in, and manage their accounts via dedicated auth UI pages — GoTrue issues valid JWTs and the Next.js middleware reads them, but no existing API endpoint rejects unauthenticated requests yet
**Depends on**: Phase 23
**Requirements**: AUTH-01, AUTH-02, AUTH-03, AUTH-04, AUTH-05, AUTH-06, AUTH-07, AUTH-08, AUTHUI-01, AUTHUI-02, AUTHUI-03, AUTHUI-04, AUTHUI-05
**Success Criteria** (what must be TRUE):
  1. A new user can sign up with email and password, receive a confirmation email, and land on the dashboard — all via the sign-up page matching the design system
  2. A returning user can log in with email/password, stay logged in after browser refresh, and log out from any page
  3. A user who forgot their password can request a reset link via the password reset page and set a new password
  4. A user can enroll TOTP MFA via the MFA screen, scan the QR code in an authenticator app, and complete login with the one-time code
  5. A user can initiate OAuth login via Google or GitHub buttons and complete the OAuth flow to land on the dashboard
**Plans**: 3 plans

Plans:
- [ ] 24-01-PLAN.md — GoTrue PostgreSQL prerequisites, Docker Compose service, Alembic schema restriction, PyJWT dependency, Settings update
- [ ] 24-02-PLAN.md — Supabase client helpers, auth UI pages (login, sign-up, password reset, MFA enrollment), OAuth callback routes
- [ ] 24-03-PLAN.md — Next.js @supabase/ssr middleware, FastAPI get_optional_user + get_optional_user_from_cookie JWT dependency

### Phase 25: Auth Enforcement + RBAC
**Goal**: All dashboard endpoints require a valid Supabase JWT; users without a session are redirected to login; managers cannot be impersonated by agents; webhook and Langflow callback endpoints continue working unchanged
**Depends on**: Phase 24
**Requirements**: RBAC-01, RBAC-02, RBAC-03, RBAC-04, RBAC-05, RBAC-06, RBAC-07
**Success Criteria** (what must be TRUE):
  1. An unauthenticated browser request to `/dashboard/*` redirects to the login page instead of loading the dashboard
  2. An API request to any conversation, assist, or analytics endpoint without a JWT returns 401; a request with an expired JWT returns 401
  3. An agent's JWT returns 403 when calling a manager-only API endpoint; a manager's JWT succeeds on the same endpoint
  4. The SSE streaming endpoint authenticates via the Supabase session cookie — the browser EventSource connects without any JavaScript Authorization header
  5. Webhook ingestion and Langflow callback endpoints continue accepting their existing HMAC/Bearer credentials without any JWT requirement
**Plans**: 2 plans

Plans:
- [ ] 25-01-PLAN.md — RBAC foundation: user_roles table, custom_access_token_hook, GoTrue hook registration, Settings enforcement, get_required_user + require_manager dependencies
- [ ] 25-02-PLAN.md — Route enforcement: JWT on conversations/assist/analytics, SSE cookie auth, manager role gate, webhook/callback exemption, Next.js middleware role gate

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. Infrastructure | v1.0 | 3/3 | Complete | 2026-03-12 |
| 2. Ingestion Pipeline | v1.0 | 4/4 | Complete | 2026-03-12 |
| 3. Agent Assist Pipeline | v1.0 | 3/3 | Complete | 2026-03-12 |
| 4. Agent Widget | v1.0 | 2/2 | Complete | 2026-03-12 |
| 5. CRM Enrichment | v1.0 | 2/2 | Complete | 2026-03-13 |
| 6. Project Proposal | v1.0 | 4/4 | Complete | 2026-03-13 |
| 7. Integration Bug Fixes | v1.0 | 1/1 | Complete | 2026-03-13 |
| 8. Verification & Metadata | v1.0 | 1/1 | Complete | 2026-03-13 |
| 9. Rename | v1.1 | 1/1 | Complete | 2026-03-13 |
| 10. Generic Webhook + Langflow | v1.1 | 3/3 | Complete | 2026-03-13 |
| 11. Agent Workspace Dashboard | v1.1 | 3/3 | Complete | 2026-03-13 |
| 12. Manager Analytics | v1.1 | 2/2 | Complete | 2026-03-13 |
| 13. Nginx & Integration Fixes | v1.1 | 1/1 | Complete | 2026-03-14 |
| 14. PostgreSQL Data Stores | v1.2 | 4/4 | Complete | 2026-03-14 |
| 15. Pub/Sub Migration | v1.2 | 2/2 | Complete | 2026-03-14 |
| 16. Task Queue Migration | v1.2 | 2/2 | Complete | 2026-03-14 |
| 17. Cleanup + Validation | v1.2 | 2/2 | Complete | 2026-03-14 |
| 18. Navigation + Design Foundation | v1.3 | 2/2 | Complete | 2026-03-16 |
| 19. Manager Analytics + Conversation Intelligence | v1.3 | 3/3 | Complete | 2026-03-16 |
| 20. Agent Workspace Polish | v1.3 | 3/3 | Complete | 2026-03-16 |
| 21. Local LLM Extraction | v1.3 | 2/2 | Complete | 2026-03-16 |
| 22. Pipeline Hardening + Test Coverage | v1.3 | 2/2 | Complete | 2026-03-17 |
| 23. Infrastructure Foundation | v2.0 | Complete    | 2026-03-18 | 2026-03-18 |
| 24. Auth Surface — Additive | 3/3 | Complete    | 2026-03-18 | - |
| 25. Auth Enforcement + RBAC | 2/2 | Complete    | 2026-03-18 | - |
