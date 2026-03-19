---
gsd_state_version: 1.0
milestone: v2.0
milestone_name: Enterprise Foundation
status: executing
stopped_at: Completed 25-02-PLAN.md — JWT enforcement on conversations/assist/analytics, SSE cookie auth, Next.js manager route gate
last_updated: "2026-03-18T05:39:34.568Z"
last_activity: 2026-03-18 — 24-03 complete; Next.js middleware.ts + FastAPI get_optional_user + 37 auth tests
progress:
  total_phases: 3
  completed_phases: 3
  total_plans: 8
  completed_plans: 8
  percent: 100
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-03-17)

**Core value:** An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — regardless of which omnichannel platform they use.
**Current focus:** v2.0 Enterprise Foundation — Phase 24 complete (all 3 plans done)

## Current Position

Phase: 24 of 25 (Auth Surface Additive) — Complete
Plan: 3 of 3 in Phase 24 complete (24-01, 24-02, 24-03 all done)
Status: In progress
Last activity: 2026-03-19 - Completed quick task 260319-bx4: Add comprehensive charts to both agent and manager dashboard views

Progress: [██████████] 100%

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
- [23-03]: str() not isoformat() for cursor created_at — SQLite stores YYYY-MM-DD HH:MM:SS (space separator); isoformat() T separator causes all rows to satisfy less-than comparison
- [23-03]: Cursor sorts by ConversationMeta.created_at DESC, conversation_id DESC — creation time is stable sort key; message timestamps are mutable JSON fields
- [23-03]: Geist Sans fully removed — single --font-sans CSS variable used by globals.css Tailwind theme
- [Phase 24]: GoTrue direct routing via Traefik PathPrefix(/auth/v1) — no Kong needed without PostgREST
- [Phase 24]: postgres superuser alias role created via init SQL — GoTrue migrations hardcode postgres role; container uses POSTGRES_USER=postgres_admin
- [Phase 24]: pgjwt extension NOT required — GoTrue signs JWTs in Go; pgjwt only needed for PostgREST auth.jwt() which is not deployed
- [Phase 24]: supabase_jwt_secret defaults to empty string in Phase 24 — additive/non-enforcing; Phase 25 will enforce non-empty
- [Phase 24-auth-surface-additive]: Force-add widget/lib with git -f: root .gitignore has lib/ for Python artifacts, incorrectly blocks Next.js widget/lib directory
- [Phase 24-auth-surface-additive]: @supabase/ssr async cookies() pattern used in server.ts — Next.js 15 requires await cookies() in all server components
- [Phase 24]: get_optional_user uses HTTPBearer(auto_error=False) — FastAPI never auto-rejects missing Bearer tokens in Phase 24
- [Phase 24]: _decode_jwt returns None when supabase_jwt_secret is empty — zero-config backward compatibility for Phase 24
- [Phase 24]: middleware.ts uses getUser() not getSession() — server-side GoTrue validation, prevents forged cookie attacks
- [Phase 24]: vi.hoisted() required for vitest mock vars in vi.mock() factories — prevents ReferenceError on hoisted mock calls
- [Phase 25]: custom_access_token_hook in postgres/init-rbac.sql (not Alembic): SECURITY DEFINER functions and grants are infrastructure, not schema — separate init script survives re-deployments cleanly
- [Phase 25]: app_metadata.user_role JWT claim path (not top-level user_role): consistent with Phase 24 AuthenticatedUser contract reading from app_metadata.user_role
- [Phase 25]: supabase_jwt_secret fail-fast enforcement active in Phase 25 — empty secret rejected at startup; Phase 24 backward compat removed
- [Phase 25-02]: SSE inline auth: get_required_user_from_cookie(request) called before EventSourceResponse — Depends() cannot raise 401 before SSE stream starts
- [Phase 25-02]: autouse conftest fixture clears lru_cache on get_settings() per test — prevents stale Settings() from polluting auth-dependent test isolation
- [Phase 25-02]: Next.js middleware: isManagerRoute check after RBAC-04 unauthenticated redirect, before auth-route redirect — correct RBAC-04 then RBAC-05 precedence

### Pending Todos

- Add Gemini as alternative local extraction backend (api) — from v1.3

### Blockers/Concerns

- [Phase 23-01 resolved]: Traefik v3.x breaking changes verified — routing equivalence confirmed against nginx.conf; cutover complete
- [Phase 24-01 resolved]: GoTrue postgres role conflict — solved via idempotent postgres superuser alias in init-gotrue-roles.sql
- [Phase 24-01 resolved]: pgjwt extension NOT required for standalone GoTrue — confirmed via research; pgvector/pgvector:pg16 continues as-is

### Quick Tasks Completed

| # | Description | Date | Commit | Status | Directory |
|---|-------------|------|--------|--------|-----------|
| 260319-bx4 | Add comprehensive charts to both agent and manager dashboard views | 2026-03-19 | 1f37c0b | Verified | [260319-bx4-add-comprehensive-charts-to-both-agent-a](./quick/260319-bx4-add-comprehensive-charts-to-both-agent-a/) |

## Session Continuity

Last session: 2026-03-18T03:23:57.825Z
Stopped at: Completed 25-02-PLAN.md — JWT enforcement on conversations/assist/analytics, SSE cookie auth, Next.js manager route gate
Resume: Run /gsd:execute-phase 24 (Phase 24: GoTrue Auth Foundation)
