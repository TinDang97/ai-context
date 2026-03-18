---
gsd_state_version: 1.0
milestone: v2.0
milestone_name: Enterprise Foundation
status: executing
stopped_at: Completed 23-02-PLAN.md
last_updated: "2026-03-18T01:51:12.630Z"
last_activity: 2026-03-18 — 23-01 complete; Traefik replaces Nginx, CORS + X-Request-ID middleware added
progress:
  total_phases: 3
  completed_phases: 0
  total_plans: 3
  completed_plans: 2
  percent: 12
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-03-17)

**Core value:** An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — regardless of which omnichannel platform they use.
**Current focus:** v2.0 Enterprise Foundation — Phase 23 plan 23-02 complete, 23-03 next

## Current Position

Phase: 23 of 25 (Infrastructure Foundation)
Plan: 2 of 3 in Phase 23 complete
Status: In progress
Last activity: 2026-03-18 — 23-02 complete; structlog JSON logging, Loki + Alloy + Grafana observability stack

Progress: [██████████] 97%

## Shipped Milestones

| Version | Name | Phases | Plans | Shipped |
|---------|------|--------|-------|---------|
| v1.0 | MVP | 1-8 | 20 | 2026-03-13 |
| v1.1 | Platform-Agnostic Dashboard | 9-13 | 10 | 2026-03-14 |
| v1.2 | Redis Elimination | 14-17 | 10 | 2026-03-14 |
| v1.3 | UI/UX Redesign | 18-22 | 12 | 2026-03-17 |

## Accumulated Context

### Decisions

- [v2.0 roadmap]: 3-phase structure — infrastructure first (zero auth change), additive auth second (non-breaking), enforcement third
- [v2.0 roadmap]: GoTrue only — no Kong, PostgREST, Studio, Realtime, Storage. Full Supabase stack = OOM risk on 16GB host
- [v2.0 roadmap]: PyJWT (not python-jose) — python-jose has CVE-2022-29217 and is abandoned
- [v2.0 roadmap]: SSE auth via Supabase session cookie (SameSite=Lax) — EventSource cannot send Authorization headers (W3C spec)
- [v2.0 roadmap]: Alembic must restrict to public schema BEFORE GoTrue starts — prevents autogenerate dropping auth.* tables
- [v2.0 roadmap]: RLS deferred to v2.1 — app-layer RBAC via Depends() is sufficient; RLS requires SET LOCAL plumbing + exhaustive testing
- [v2.0 roadmap]: @supabase/ssr (not @supabase/auth-helpers-nextjs) — legacy package deprecated, breaks Server Components
- [23-01]: Nginx fully removed (not kept alongside Traefik) — two reverse proxies on ports 80/443 conflict
- [23-01]: sec-headers middleware defined on traefik service — single definition referenced as sec-headers@docker by all routers
- [23-01]: Chatwoot priority=1 explicit — prevents catch-all intercepting PathPrefix routes (Traefik priority = rule length by default)
- [23-01]: CorrelationIdMiddleware(header_name="X-Request-Id") matches Traefik's injected header name (lowercase 'd')
- [23-01]: Langflow direct port 7860:7860 unchanged — not in Phase 23 scope
- [Phase 23-02]: drop add_logger_name processor — PrintLogger has no .name attribute; incompatible with PrintLoggerFactory
- [Phase 23-02]: force=True in logging.basicConfig — prevents no-op on second call in test suite
- [Phase 23-02]: gitignore updated to track config YAML in data/ while ignoring runtime data dirs

### Pending Todos

- Add Gemini as alternative local extraction backend (api) — from v1.3

### Blockers/Concerns

- [Phase 23-01 resolved]: Traefik v3.x breaking changes verified — routing equivalence confirmed against nginx.conf; cutover complete
- [Phase 24]: GoTrue `postgres` role conflict — existing container uses POSTGRES_USER=postgres_admin; GoTrue migrations hardcode `postgres` role; must validate before Phase 24 task planning
- [Phase 24]: pgjwt extension availability in pgvector/pgvector:pg16 image is unverified — may require container customization or image switch

## Session Continuity

Last session: 2026-03-18T01:51:12.628Z
Stopped at: Completed 23-02-PLAN.md
Resume: Run /gsd:execute-phase 23 (next plan: 23-03 CI/CD + API improvements)
