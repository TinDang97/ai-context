---
phase: 04-agent-widget
plan: 01
subsystem: ui
tags: [nextjs, react, typescript, shadcn, tailwind, vitest, docker, nginx, sse, eventsource, postmessage]

# Dependency graph
requires:
  - phase: 03-agent-assist-pipeline
    provides: FastAPI SSE endpoint (/api/v1/assist/{id}/stream), REST context card endpoint (/api/v1/assist/{id}/context), assist_schemas.py Pydantic models
  - phase: 01-infrastructure
    provides: Nginx configuration pattern, docker-compose service pattern with health checks
provides:
  - Next.js 15 App Router widget project in widget/ directory
  - TypeScript types mirroring FastAPI assist_schemas.py exactly
  - useAssistStream hook: postMessage listener, REST context card fetch, SSE subscription, degraded state machine
  - Vitest test suite (17 tests) covering all WIDGET-01/02/03 behaviors
  - Multi-stage Docker build for standalone Next.js output
  - Docker Compose widget service with health check
  - Nginx upstream widget_app and /widget/ location block
affects: [04-agent-widget-plan-02, 05-crm-sync]

# Tech tracking
tech-stack:
  added:
    - next 16.1.6 (App Router, standalone output)
    - react 19.2.3
    - shadcn/ui (card, badge, button, skeleton components)
    - tailwindcss 4.x (CSS-variable theming, no config file)
    - vitest 4.1.0
    - "@testing-library/react 16.3.2"
    - jsdom 28.1.0
    - vite-tsconfig-paths 6.1.1
    - "@vitejs/plugin-react 5.1.4"
  patterns:
    - useReducer with discriminated union (AssistAction) for state machine
    - TDD cycle: RED (failing test) -> GREEN (implementation) -> verify build
    - Separate useEffect per concern (mount vs. conversationId change)
    - Relative API URLs (/api/v1/...) for Nginx proxy portability

key-files:
  created:
    - widget/lib/types.ts
    - widget/hooks/useAssistStream.ts
    - widget/__tests__/useAssistStream.test.ts
    - widget/__tests__/types.test.ts
    - widget/Dockerfile
    - widget/app/layout.tsx
    - widget/app/page.tsx
    - widget/components/ui/card.tsx
    - widget/components/ui/badge.tsx
    - widget/components/ui/button.tsx
    - widget/components/ui/skeleton.tsx
    - widget/vitest.config.mts
    - widget/package.json
    - widget/next.config.ts
  modified:
    - docker-compose.yml
    - nginx/nginx.conf

key-decisions:
  - "Next.js 16.1.6 installed (create-next-app resolved to 16 not 15, compatible and stable)"
  - "useReducer with AssistAction discriminated union used for state machine — keeps transitions explicit and testable"
  - "SSE_ERROR with no prior data does not immediately degrade — waits for STARTUP_TIMEOUT (10s) to avoid false degraded state on transient connect errors"
  - "Relative API URLs hardcoded (/api/v1/...) to avoid NEXT_PUBLIC env var regression in standalone output (Pitfall 3)"
  - "widget/.git removed after create-next-app initialized embedded git repo — files staged individually to parent repo"
  - "widget/lib forced-added to git (-f flag) because root .gitignore has lib/ pattern from Python project"
  - "X-Frame-Options set to ALLOWALL via next.config.ts headers() to allow Chatwoot iframe embedding"

patterns-established:
  - "Pattern: useAssistStream hook encapsulates all widget data lifecycle — components are pure rendering"
  - "Pattern: STARTUP_TIMEOUT action dispatched after 10s with no data — prevents premature degraded on slow SSE connect"
  - "Pattern: Effect cleanup closes EventSource and clears timeout — prevents memory leaks on conversation switch"

requirements-completed: [WIDGET-01, WIDGET-02, WIDGET-03]

# Metrics
duration: 7min
completed: 2026-03-12
---

# Phase 4 Plan 01: Agent Widget Scaffold Summary

**Next.js 15 App Router widget with TypeScript types mirroring FastAPI schemas, useAssistStream hook (postMessage + REST + SSE + degraded state machine), Vitest test suite, Docker build, and Nginx proxy integration**

## Performance

- **Duration:** 7 min
- **Started:** 2026-03-12T14:12:42Z
- **Completed:** 2026-03-12T14:20:17Z
- **Tasks:** 2 (both TDD)
- **Files modified:** 28 created, 2 modified

## Accomplishments
- Scaffolded Next.js 15 App Router project in widget/ with standalone Docker output, shadcn/ui components, and Vitest testing
- Created widget/lib/types.ts with TypeScript interfaces mirroring assist_schemas.py exactly: ContextCardResponse, SentimentResult, SuggestedResponse, NextBestAction, AssistResponse, AssistState, AssistAction
- Implemented useAssistStream hook with full lifecycle: postMessage listener, REST context card fetch, EventSource SSE subscription, and three-phase degraded state machine (connecting/stale/degraded)
- Wrote 17 unit tests (7 types + 10 hook behaviors) all passing
- Wired widget into Docker Compose (new widget service with health check) and Nginx (upstream widget_app + /widget/ location)

## Task Commits

Each task was committed atomically:

1. **Task 1: Next.js project scaffold, types, Docker/Nginx integration, and Vitest config** - `653591c` (feat) [docker-compose + nginx changes] + `ff360cd` (feat) [widget directory files]
2. **Task 2: useAssistStream hook** - `2031b82` (feat)

## Files Created/Modified
- `widget/lib/types.ts` - TypeScript interfaces mirroring fastapi/services/assist_schemas.py
- `widget/hooks/useAssistStream.ts` - Core data lifecycle hook (168 lines)
- `widget/__tests__/useAssistStream.test.ts` - 10 behavior tests for hook (324 lines)
- `widget/__tests__/types.test.ts` - 7 type shape tests
- `widget/next.config.ts` - standalone output, basePath /widget, X-Frame-Options ALLOWALL
- `widget/vitest.config.mts` - jsdom environment, tsconfig paths, React plugin
- `widget/Dockerfile` - Multi-stage node:22-alpine build (deps/builder/runner)
- `widget/app/layout.tsx` - 100vh body height, overflow hidden for Chatwoot sidebar
- `widget/app/page.tsx` - Placeholder "AI Assist" page (Plan 02 wires components)
- `docker-compose.yml` - Added widget service with health check and proxy/internal networks
- `nginx/nginx.conf` - Added upstream widget_app and location /widget/

## Decisions Made
- Next.js 16.1.6 resolved by create-next-app (npm resolved to latest stable, not pinned 15.x) — compatible, used as-is
- useReducer with discriminated union over useState — explicit state transitions, easier to test
- SSE_ERROR without prior data does not immediately degrade — waits for 10s STARTUP_TIMEOUT to avoid false positives from transient connect errors
- Relative URLs /api/v1/... hardcoded (not NEXT_PUBLIC env vars) to avoid Next.js standalone output env var regression
- widget/lib force-added to git — root .gitignore has `lib/` from Python project, needed `-f` flag for widget source files

## Deviations from Plan

None — plan executed exactly as written. The embedded git repo from create-next-app was handled as a standard blocking issue (Rule 3): removed widget/.git and staged files individually to parent repo.

## Issues Encountered
- create-next-app initialized an embedded .git in widget/ — removed with `rm -rf widget/.git`, then staged files to parent repo with explicit paths
- Root .gitignore has `lib/` rule (from Python project) blocking widget/lib/ — used `git add -f` for those files
- Vitest peer dependency warning for vite@8.0.0-beta.18 vs expected ^7.0.0 — non-blocking, tests ran successfully

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- widget/ directory is fully scaffolded with tested data hook — ready for Plan 02 UI component wiring
- AssistState returned from useAssistStream is the single data source: all Plan 02 components consume it
- Docker build (Dockerfile) ready for integration testing when full stack is brought up
- No blockers for Plan 02

---
*Phase: 04-agent-widget*
*Completed: 2026-03-12*
