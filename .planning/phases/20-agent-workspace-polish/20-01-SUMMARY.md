---
phase: 20-agent-workspace-polish
plan: 01
subsystem: ui
tags: [react, tailwind, shadcn, lucide-react, vitest, next.js]

# Dependency graph
requires:
  - phase: 18-navigation-design-foundation
    provides: Tailwind design tokens (bg-muted, bg-destructive, text-muted-foreground) and shadcn/ui Skeleton component
provides:
  - ConnectionStatus chip component for all 5 AssistStatus states (idle/connecting/live/stale/degraded)
  - EmptyState reusable component accepting icon, title, description props
  - ConversationList skeleton loading (5 Skeleton rows, no spinner)
  - ConversationList empty state with EmptyState + MessageCircle icon + guidance text
affects:
  - 20-agent-workspace-polish (Plan 02: V2 component variants)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - statusConfig record pattern: maps AssistStatus values to label+dotClass+textClass objects; avoids switch statements
    - EmptyState composition: icon passed as ComponentType prop, rendered inside muted circle; reusable across any empty view
    - TDD RED/GREEN: tests written before implementation, verified to fail before component creation

key-files:
  created:
    - widget/components/ConnectionStatus.tsx
    - widget/components/EmptyState.tsx
    - widget/__tests__/ConnectionStatus.test.tsx
    - widget/__tests__/EmptyState.test.tsx
  modified:
    - widget/components/ConversationList.tsx
    - widget/__tests__/ConversationList.test.tsx

key-decisions:
  - "statusConfig record used instead of switch/if-else for AssistStatus mapping — extensible, type-safe, no fallthrough risk"
  - "EmptyState icon prop typed as React.ComponentType<{className?: string}> — works with any lucide-react icon without JSX conversion"
  - "ConversationListSkeleton is internal component (not exported) — encapsulates layout details; only ConversationList consumer needs skeleton"
  - "Skeleton rows use animate-pulse class from shadcn/ui Skeleton — enables test assertions via querySelector(.animate-pulse)"

patterns-established:
  - "StatusConfig record: use Record<StatusType, {label, dotClass, textClass}> for any multi-state UI chips"
  - "EmptyState: icon+title+description props for all empty views — consistent centered layout across the app"

requirements-completed: [AGENT-06, AGENT-07, AGENT-08]

# Metrics
duration: 2min
completed: 2026-03-16
---

# Phase 20 Plan 01: Agent Workspace Polish — Foundational UI Components Summary

**ConnectionStatus 5-state chip, reusable EmptyState component, and ConversationList skeleton/empty-state upgrades using shadcn/ui Skeleton and TDD**

## Performance

- **Duration:** 2 min
- **Started:** 2026-03-16T19:03:38Z
- **Completed:** 2026-03-16T19:05:35Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments
- ConnectionStatus chip renders all 5 AssistStatus states (idle/connecting/live/stale/degraded) with semantically distinct dots and text using design tokens
- EmptyState is a fully reusable component accepting any lucide-react icon, title, and description — usable across all empty views in the app
- ConversationList loading state now shows 5 skeleton rows matching ConversationItem layout instead of a spinner
- ConversationList empty state uses EmptyState with MessageCircle icon and guidance text instead of plain text

## Task Commits

Each task was committed atomically:

1. **Task 1: Create ConnectionStatus and EmptyState components with tests** - `39b8777` (feat)
2. **Task 2: Upgrade ConversationList with skeleton loading and descriptive empty state** - `e81e913` (feat)

**Plan metadata:** TBD (docs: complete plan)

_Note: TDD tasks had RED (tests written first, confirmed failing) then GREEN (implementation) cycle_

## Files Created/Modified
- `widget/components/ConnectionStatus.tsx` - 5-state status chip using statusConfig record pattern
- `widget/components/EmptyState.tsx` - Reusable centered empty state with icon, title, description
- `widget/__tests__/ConnectionStatus.test.tsx` - 11 tests covering all 5 states + dot styling
- `widget/__tests__/EmptyState.test.tsx` - 5 tests covering rendering and layout
- `widget/components/ConversationList.tsx` - Updated loading (skeleton rows) and empty state (EmptyState component)
- `widget/__tests__/ConversationList.test.tsx` - Updated with 3 new tests (guidance text, skeleton present, spinner absent)

## Decisions Made
- Used `statusConfig` record instead of switch/if-else for AssistStatus mapping — type-safe, zero fallthrough risk, easy to extend
- `EmptyState` icon prop typed as `React.ComponentType<{ className?: string }>` — compatible with any lucide-react icon without extra wrapping
- `ConversationListSkeleton` is an internal (non-exported) component — skeleton layout details are encapsulated within ConversationList
- Skeleton assertions use `querySelector(".animate-pulse")` since shadcn/ui Skeleton always emits this class — reliable test hook

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
- Pre-existing test failures in `SentimentBadge.test.tsx` (imports `SentimentBadgeV2` which doesn't exist yet) and `ConversationItem.test.tsx` — both are out of scope for this plan and deferred to Plan 02 which creates V2 variants.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- ConnectionStatus and EmptyState are ready for use in Plan 02 V2 component variants
- SSE-rendering components (AssistPanel, SuggestedResponses etc.) must use parallel -v2 variants per pitfall docs — do NOT modify in-place
- All 23 tests for new components pass; build succeeds with no TypeScript errors

## Self-Check: PASSED

- FOUND: widget/components/ConnectionStatus.tsx
- FOUND: widget/components/EmptyState.tsx
- FOUND: widget/__tests__/ConnectionStatus.test.tsx
- FOUND: widget/__tests__/EmptyState.test.tsx
- FOUND: commit 39b8777 (feat(20-01): add ConnectionStatus and EmptyState components with tests)
- FOUND: commit e81e913 (feat(20-01): upgrade ConversationList with skeleton loading and descriptive empty state)

---
*Phase: 20-agent-workspace-polish*
*Completed: 2026-03-16*
