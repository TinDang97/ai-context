---
phase: 19-manager-analytics-conversation-intelligence
plan: 02
subsystem: ui
tags: [react, nextjs, recharts, shadcn, polling, analytics, charts]

# Dependency graph
requires:
  - phase: 19-01
    provides: FastAPI analytics/summary endpoint returning KPI + top_issues JSON
  - phase: 18-navigation-design-foundation
    provides: manager layout with SidebarProvider, /dashboard/manager route structure

provides:
  - useAnalyticsSummary hook with 30s polling and deep equality guard
  - TrendKpiRow component with 3 KPI cards (conversations today, frustrated, neg+frustrated %)
  - TopIssuesChart horizontal bar chart component with isAnimationActive={false}
  - Manager trends page at /dashboard/manager/trends composing all analytics UI
  - useAnalytics deep equality guard (dataRef reset on range change)

affects:
  - 19-03 (conversation drill-down — shares manager layout)
  - 20-xx (agent workspace — different route, no overlap)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Polling hook with cancelledRef + dataRef deep equality guard to prevent Recharts re-animation"
    - "Skeleton loading with gray rounded divs (not spinners) for all async components"
    - "isAnimationActive={false} mandatory on all Recharts Bar components in polling contexts"
    - "KPI zero-division guard: total > 0 ? compute : '---'"
    - "CSS variable colors via ChartContainer config for consistent theming across all charts"

key-files:
  created:
    - widget/hooks/useAnalyticsSummary.ts
    - widget/components/manager/trends/TrendKpiRow.tsx
    - widget/components/manager/trends/TopIssuesChart.tsx
    - widget/app/dashboard/manager/trends/page.tsx
  modified:
    - widget/lib/types.ts (added KpiSummary, TopIssue, SummaryData)
    - widget/hooks/useAnalytics.ts (added dataRef reset on range change)

key-decisions:
  - "dataRef.current reset to null on range change in useAnalytics — prevents stale equality comparisons after switching 7d/30d"
  - "TopIssuesChart height computed from issues.length (48px per row, min 120px) — avoids fixed height wasting space for small datasets"
  - "trends/page.tsx does not import ManagerAnalytics.tsx — extracts chart pattern inline with isAnimationActive fix applied"

patterns-established:
  - "cancelledRef + dataRef pattern: cancelledRef guards setState after unmount; dataRef prevents re-render when data unchanged"
  - "Trends page structure: KPI strip → range toggle → 2-col chart grid → full-width leaderboard"

requirements-completed: [MKPI-01, MKPI-02, MKPI-03, MKPI-04]

# Metrics
duration: 2min
completed: 2026-03-16
---

# Phase 19 Plan 02: Manager Analytics Trends Page Summary

**Recharts-powered manager trends page with KPI strip, stacked volume/sentiment charts, and AI-extracted top issues leaderboard — all with polling-safe deep equality guards**

## Performance

- **Duration:** 2 min
- **Started:** 2026-03-16T12:11:23Z
- **Completed:** 2026-03-16T12:13:30Z
- **Tasks:** 2
- **Files modified:** 6

## Accomplishments

- `useAnalyticsSummary` hook polls `/api/v1/analytics/summary` every 30s with `cancelledRef` cleanup and `dataRef` deep equality guard preventing unnecessary Recharts re-animation
- Manager trends page at `/dashboard/manager/trends` renders KPI strip (3 cards), volume + sentiment stacked bar charts in responsive 2-column grid, and top issues horizontal bar chart
- All 9 `Bar` components (8 in page, 1 in TopIssuesChart) have `isAnimationActive={false}` — charts do not re-animate on poll cycles when data is unchanged
- `useAnalytics` updated with `dataRef.current = null` reset on range change to prevent stale equality after switching between 7d/30d
- TrendKpiRow zero-division guard: `total > 0 ? ((neg / total) * 100).toFixed(1) + '%' : '---'`
- Next.js build passes with `/dashboard/manager/trends` route confirmed

## Task Commits

1. **Task 1: Create useAnalyticsSummary hook, TrendKpiRow, and TopIssuesChart components** - `17b90c6` (feat)
2. **Task 2: Build trends page composing KPI strip, upgraded charts, and top issues** - `baac21b` (feat)

## Files Created/Modified

- `widget/lib/types.ts` — Added `KpiSummary`, `TopIssue`, `SummaryData` interfaces
- `widget/hooks/useAnalyticsSummary.ts` — 30s polling hook with cancelledRef + dataRef equality guard
- `widget/components/manager/trends/TrendKpiRow.tsx` — 3-card KPI strip with skeleton loading
- `widget/components/manager/trends/TopIssuesChart.tsx` — Vertical-layout Recharts BarChart for issue frequencies
- `widget/app/dashboard/manager/trends/page.tsx` — Full trends page composing all components
- `widget/hooks/useAnalytics.ts` — Added dataRef reset on range change

## Decisions Made

- `dataRef.current` reset to `null` on range change so first fetch after switching ranges always updates state (avoids stale serialized value from previous range being compared against new data)
- `TopIssuesChart` computes height from `issues.length * 48px` with a 120px floor — avoids wasted whitespace for small datasets while scaling for larger ones
- Trends page does not import `ManagerAnalytics.tsx` directly — chart JSX extracted inline so `isAnimationActive={false}` can be applied cleanly

## Deviations from Plan

None - plan executed exactly as written. The trends page already existed from Phase 19-01 setup with correct imports and structure; `useAnalytics` already had the `dataRef` pattern partially applied (missing the range-change reset which was added as part of Task 2).

## Issues Encountered

- `widget/lib/types.ts` is covered by root `.gitignore` (`lib/` pattern from Python packaging), but the file was already tracked in git. Used `git add -f` to stage the modified tracked file.

## User Setup Required

None - no external service configuration required. Backend endpoint delivered in Phase 19-01.

## Next Phase Readiness

- Trends page fully functional and live-updating at `/dashboard/manager/trends`
- Manager layout with sidebar navigation from Phase 18 provides the shell
- Ready for Phase 19-03: conversation drill-down (shares manager layout, independent route)

---
*Phase: 19-manager-analytics-conversation-intelligence*
*Completed: 2026-03-16*
