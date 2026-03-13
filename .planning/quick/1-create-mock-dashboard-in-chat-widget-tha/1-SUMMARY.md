---
phase: quick
plan: 1
subsystem: widget
tags: [mock, dashboard, ux-prototype, emotion-journey, next-js]
dependency_graph:
  requires: []
  provides: [mock-dashboard-route, emotion-journey-component, mock-data-fixtures]
  affects: [widget/app/mock, widget/components, widget/lib]
tech_stack:
  added: []
  patterns: [shadcn-card, shadcn-badge, tailwind-flexbox, copy-to-clipboard]
key_files:
  created:
    - widget/lib/mock-data.ts
    - widget/components/EmotionJourney.tsx
    - widget/components/MockDashboard.tsx
    - widget/app/mock/page.tsx
  modified: []
decisions:
  - Used `git add -f` for widget/lib/mock-data.ts because root .gitignore has a bare `lib/` rule, but widget/lib is a partially-tracked path
  - EmotionJourney uses pure flexbox div layout (no charting library) per spec — dots + connecting lines via inline divs
  - MockDashboard wraps all three sections in a single column at max-w-[380px] matching Chatwoot sidebar width
metrics:
  duration_seconds: 117
  completed_date: "2026-03-13"
  tasks_completed: 2
  files_created: 4
  files_modified: 0
---

# Quick Task 1: Create Mock Dashboard in Chat Widget — Summary

**One-liner:** Compact 380px mock dashboard at `/mock` with inline customer info, horizontal sentiment dot-timeline, and copy-able action/response cards — all rendered without tabs.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Create mock data and EmotionJourney component | 4bd91be | widget/lib/mock-data.ts, widget/components/EmotionJourney.tsx |
| 2 | Create MockDashboard layout and /mock route | 9d33d93 | widget/components/MockDashboard.tsx, widget/app/mock/page.tsx |

## What Was Built

**`widget/lib/mock-data.ts`** — Exports four typed fixtures:
- `mockContextCard`: VIP customer "Sarah Chen" with 3-channel history and billing dispute summary
- `mockEmotionJourney`: 5-point arc (`neutral → negative → frustrated → negative → positive`) with `messageIndex` for chronological plotting
- `mockSuggestedResponses`: 3 responses at empathetic/professional/casual tones
- `mockNextBestActions`: 3 actions at high/medium/low priority

**`widget/components/EmotionJourney.tsx`** — Pure flexbox horizontal timeline. Each sentiment snapshot renders as a 12px colored dot (`rounded-full`) with abbreviated label above and message index below. Dots are connected by 2px-tall `bg-muted-foreground/30` divs. Color scheme matches `SentimentBadge.tsx` (green/yellow/orange/red).

**`widget/components/MockDashboard.tsx`** — Three sections in a vertical `gap-2` flex column (max-width 380px):
1. Customer info: name + tier Badge on one row, past issue summary as `text-xs`, channel history as compact outline badges
2. Emotion Journey: `<EmotionJourney journey={mockEmotionJourney} />`
3. Actions & Responses: next-best-actions as compact list with priority badges, then a `border-t` separator, then suggested responses as clickable blocks with copy-on-click feedback

**`widget/app/mock/page.tsx`** — `/mock` static route; centers `<MockDashboard />` on a `bg-gray-100` background with a "Mock Dashboard Preview" label.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Force-added widget/lib/mock-data.ts past root .gitignore**
- **Found during:** Task 1 commit
- **Issue:** Root `.gitignore` has a bare `lib/` rule that blocked staging `widget/lib/mock-data.ts`, even though `widget/lib/types.ts` and `widget/lib/utils.ts` are already tracked.
- **Fix:** Used `git add -f` to force-stage the new file in the already-tracked directory.
- **Files modified:** None (git operation only)
- **Commit:** Included in 4bd91be

## Verification

- `npx tsc --noEmit` — passes with no output (no errors)
- `npx next build` — succeeds; `/mock` prerendered as static content
- All four specified files exist and compile cleanly

## Self-Check: PASSED

Files verified:
- [x] widget/lib/mock-data.ts — exists
- [x] widget/components/EmotionJourney.tsx — exists
- [x] widget/components/MockDashboard.tsx — exists
- [x] widget/app/mock/page.tsx — exists

Commits verified:
- [x] 4bd91be — feat(quick-1): add mock data and EmotionJourney component
- [x] 9d33d93 — feat(quick-1): add MockDashboard layout and /mock route
