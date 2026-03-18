---
gsd_state_version: 1.0
milestone: v2.0
milestone_name: Enterprise Foundation
status: planning
stopped_at: null
last_updated: "2026-03-17T00:00:00.000Z"
last_activity: 2026-03-17 — Roadmap created for v2.0 (3 phases, 34 requirements)
progress:
  total_phases: 3
  completed_phases: 0
  total_plans: 8
  completed_plans: 0
  percent: 0
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-03-17)

**Core value:** An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — regardless of which omnichannel platform they use.
**Current focus:** v2.0 Enterprise Foundation — Phase 23 ready to plan

## Current Position

Phase: 23 of 25 (Infrastructure Foundation)
Plan: —
Status: Ready to plan
Last activity: 2026-03-17 — v2.0 roadmap created; Phase 23 is next

Progress: [░░░░░░░░░░] 0%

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

### Pending Todos

- Add Gemini as alternative local extraction backend (api) — from v1.3

### Blockers/Concerns

- [Phase 23]: Traefik v3.x has breaking changes from v2.x — verify against current nginx.conf before cutover
- [Phase 24]: GoTrue `postgres` role conflict — existing container uses POSTGRES_USER=postgres_admin; GoTrue migrations hardcode `postgres` role; must validate before Phase 24 task planning
- [Phase 24]: pgjwt extension availability in pgvector/pgvector:pg16 image is unverified — may require container customization or image switch

## Session Continuity

Last session: 2026-03-17T00:00:00.000Z
Stopped at: v2.0 roadmap created — Phases 23-25 defined, 34/34 requirements mapped
Resume: Run /gsd:plan-phase 23
