---
phase: 20-agent-workspace-polish
plan: 03
subsystem: ui
tags: [react, nextjs, tailwind, design-tokens, sse, vitest]

# Dependency graph
requires:
  - phase: 20-agent-workspace-polish/20-01
    provides: ConnectionStatus chip, EmptyState component
  - phase: 20-agent-workspace-polish/20-02
    provides: SentimentBadgeV2, SuggestedResponsesV2, NextBestActionsV2, ConversationItemV2
provides:
  - AssistPanel upgraded with persistent ConnectionStatus header for all 5 SSE states
  - V2 components active in live render path (SentimentBadgeV2, SuggestedResponsesV2, NextBestActionsV2)
  - ConversationList using ConversationItemV2 with trend arrows
  - DegradedBanner retained only for degraded status as inline alert
  - AssistPanel idle state uses EmptyState (icon + title + guidance)
affects: [agent-workspace, widget, iframe-embed]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Persistent header outside overflow-y-auto to prevent clipping (Pitfall 1 avoidance)"
    - "DegradedBanner dual-presence: shown in both no-data and has-data branches for degraded status"
    - "Status-conditional rendering unified under single flex-col layout with shrink-0 header"

key-files:
  created: []
  modified:
    - widget/components/AssistPanel.tsx
    - widget/components/ConversationList.tsx
    - widget/__tests__/AssistPanel.test.tsx

key-decisions:
  - "DegradedBanner shown in both the no-data branch and the has-data branch when status===degraded — ensures the alert is always visible regardless of data availability"
  - "Header rendered outside the overflow-y-auto content div (shrink-0) to prevent header clipping on scroll"

patterns-established:
  - "V2 switch: originals replaced wholesale — no coexistence of V1 and V2 in live render path"
  - "ConnectionStatus header always present — 5-state distinction is visual-first via chip, not layout changes"

requirements-completed: [AGENT-01, AGENT-02, AGENT-03, AGENT-04, AGENT-05, AGENT-06, AGENT-07, AGENT-08]

# Metrics
duration: 15min
completed: 2026-03-16
---

# Phase 20 Plan 03: Agent Workspace Polish — V2 Integration Summary

**AssistPanel and ConversationList switched to V2 variants with persistent ConnectionStatus header; all 5 SSE states render visually distinct; 176 widget tests pass**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-03-16T19:10:00Z
- **Completed:** 2026-03-16T19:25:00Z
- **Tasks:** 2 of 2 (Task 2 human-verify approved)
- **Files modified:** 3

## Accomplishments

- AssistPanel now has a persistent header (shrink-0) showing "AI Assist" label + ConnectionStatus chip for all 5 states
- V2 components (SentimentBadgeV2, SuggestedResponsesV2, NextBestActionsV2) are now the live render path — V1 originals removed from imports
- ConversationList uses ConversationItemV2 with trend arrows instead of original ConversationItem
- DegradedBanner retained for degraded status in both no-data and has-data code paths
- AssistPanel idle state shows EmptyState with icon, title, and guidance description
- All 176 widget tests pass; build succeeds; 5 new test assertions added for ConnectionStatus chips

## Task Commits

Each task was committed atomically:

1. **Task 1: Switch AssistPanel/ConversationList to V2 + update tests** - `2da420f` (feat)
2. **Task 2: Visual verification of complete agent workspace redesign** - Human-approved (all 5 SSE states confirmed distinct)

**Plan metadata:** `a3359d7` (docs: complete plan summary and update planning state)

## Files Created/Modified

- `widget/components/AssistPanel.tsx` — Restructured with persistent header, V2 imports, EmptyState idle, DegradedBanner degraded-only
- `widget/components/ConversationList.tsx` — ConversationItem replaced with ConversationItemV2
- `widget/__tests__/AssistPanel.test.tsx` — DegradedBanner assertions replaced with ConnectionStatus text; 5 new tests added

## Decisions Made

- DegradedBanner appears in both the no-data branch AND the has-data branch when status is "degraded" — ensures the alert is visible whether or not assist data is available for the conversation
- Header is outside the `overflow-y-auto` div (uses `shrink-0`) to prevent it being scrolled out of view (Pitfall 1)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] DegradedBanner missing from no-data degraded branch**
- **Found during:** Task 1 (test run)
- **Issue:** Plan specified DegradedBanner for degraded status but the no-data branch (contextCard=null, assistData=null) did not include it — test for degraded no-data state failed
- **Fix:** Added `{status === "degraded" && <DegradedBanner status={status} />}` to the no-data branch
- **Files modified:** widget/components/AssistPanel.tsx
- **Verification:** 176 tests pass including degraded assertion
- **Committed in:** 2da420f (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - bug: missing DegradedBanner in no-data degraded path)
**Impact on plan:** Necessary for correctness — degraded state must always show the banner. No scope creep.

## Issues Encountered

- Pre-existing lint errors in `widget/__tests__/ConversationItem.test.tsx` (no-explicit-any) and `widget/__tests__/useAnalytics.test.ts` (no-unused-vars) are out of scope. Logged to `deferred-items.md`.

## Next Phase Readiness

- All V2 components active in live render path — visual redesign complete
- Phase 20 closes all 8 AGENT requirements — human approval received (all 5 SSE states confirmed visually distinct)

## Self-Check: PASSED

All created files exist. Task commit 2da420f verified in git log.

---
*Phase: 20-agent-workspace-polish*
*Completed: 2026-03-16*
