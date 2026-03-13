---
phase: 11-agent-workspace-dashboard
plan: "01"
subsystem: ui
tags: [react, nextjs, typescript, nginx, sse, hooks]

requires: []
provides:
  - "useAssistStream accepts optional string conversationId prop (controlled mode)"
  - "AssistState.conversationId typed as string | null"
  - "ConversationSummaryItem and ViewMode types in widget/lib/types.ts"
  - "basePath removed from Next.js config enabling multi-route support"
  - "nginx /dashboard and /widget routes to dashboard_app"
affects:
  - 11-agent-workspace-dashboard

tech-stack:
  added: []
  patterns:
    - "Controlled/uncontrolled hook pattern: useAssistStream(conversationId?) — undefined = postMessage mode, string = controlled mode"
    - "String ID boundary: String(conversation.id) cast in postMessage handler, all internal IDs string | null"
    - "nginx rewrite for prefix stripping: rewrite ^/widget(/.*)$ $1 break; removes /widget prefix before proxying"

key-files:
  created:
    - widget/__tests__/useAssistStream.controlled.test.ts
  modified:
    - widget/lib/types.ts
    - widget/hooks/useAssistStream.ts
    - widget/__tests__/useAssistStream.test.ts
    - widget/next.config.ts
    - nginx/nginx.conf

key-decisions:
  - "useAssistStream uses conversationId === undefined as gate for postMessage mode — null means 'no conversation selected', undefined means 'let postMessage decide'"
  - "String(conversation.id) cast at postMessage boundary — single conversion point, all downstream uses string"
  - "nginx /widget/ with trailing slash + rewrite strips prefix; bare /widget redirects 302 to /widget/ for normalisation"
  - "No _next static asset location block added — Next.js serves static assets from app root via /dashboard and /widget/ proxies"

patterns-established:
  - "Controlled/uncontrolled hook: conversationId === undefined triggers postMessage, any other value (including null) is controlled"
  - "String IDs throughout: all conversation ID types in widget code are string | null"

requirements-completed: [DASH-02, DASH-05]

duration: 4min
completed: "2026-03-13"
---

# Phase 11 Plan 01: Agent Workspace Dashboard Foundation Summary

**useAssistStream refactored to accept optional string conversationId prop with controlled/uncontrolled dual-mode, string-typed IDs throughout, basePath removed, and /dashboard nginx route added**

## Performance

- **Duration:** ~4 min
- **Started:** 2026-03-13T14:48:33Z
- **Completed:** 2026-03-13T14:52:27Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments

- Refactored `useAssistStream` to support controlled prop mode — dashboard components can now pass a `conversationId` string directly instead of relying on postMessage
- Updated all ID types from `number | null` to `string | null` in `AssistState`, `AssistAction`, and new dashboard types
- Added `ConversationSummaryItem` and `ViewMode` types to `widget/lib/types.ts` for downstream dashboard plans
- Removed `basePath: "/widget"` from Next.js config — app now serves both `/widget` and `/dashboard` routes natively
- Updated nginx with `/widget/` rewrite (strips prefix for backwards compat), `/widget` → `/widget/` redirect, and new `/dashboard` proxy

## Task Commits

1. **Task 1: Update types and refactor useAssistStream** - `5243988` (feat/test)
2. **Task 2: Remove basePath and add /dashboard nginx route** - `9563d65` (feat)

## Files Created/Modified

- `widget/lib/types.ts` — conversationId changed to string | null, ConversationSummaryItem and ViewMode added
- `widget/hooks/useAssistStream.ts` — signature changed to useAssistStream(conversationId?: string | null), Effect 1 guarded, Effect 2 (controlled) added
- `widget/__tests__/useAssistStream.test.ts` — conversationId assertion updated from 42 to "42"
- `widget/__tests__/useAssistStream.controlled.test.ts` — 6 new tests for controlled prop mode
- `widget/next.config.ts` — basePath: "/widget" removed
- `nginx/nginx.conf` — /widget/ rewrite, /widget redirect, /dashboard proxy added

## Decisions Made

- `conversationId === undefined` is the gate for postMessage mode. `null` means "no conversation selected" in controlled mode. This preserves exact semantics for existing Chatwoot iframe usage while enabling the dashboard to pass explicit IDs.
- `String(conversation.id)` cast at the postMessage boundary — single conversion point ensures all internal hook state is string.
- No `_next` static asset block added to nginx — Next.js handles its own static assets from the app root, covered by both `/dashboard` and `/widget/` proxy blocks.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- Root `.gitignore` has `lib/` pattern (Python packaging artifact), which caused `widget/lib/types.ts` to be ignored. Used `git add -f` to force-add the file. This is a pre-existing gitignore configuration issue — no fix applied per scope boundary rules.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- All downstream dashboard components can now use `useAssistStream("conv-id")` directly
- `/dashboard` URL path is routed through nginx to the Next.js app
- `ConversationSummaryItem` and `ViewMode` types are available for Plan 02 (conversation list sidebar)
- No blockers for Plans 02-04

---
*Phase: 11-agent-workspace-dashboard*
*Completed: 2026-03-13*
