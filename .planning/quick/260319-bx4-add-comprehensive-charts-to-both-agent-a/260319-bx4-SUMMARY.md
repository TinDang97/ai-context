---
phase: quick-260319-bx4
plan: 01
subsystem: widget/charts
tags: [charts, recharts, visualization, manager-dashboard, sentiment, emotion-journey]
dependency_graph:
  requires: [widget/components/ui/chart.tsx, widget/lib/types.ts, recharts@2.15.4]
  provides: [SentimentAreaTimeline, SentimentDistributionPie, ChannelBreakdownDonut]
  affects: [widget/app/dashboard/manager/trends/page.tsx, widget/components/manager/conversations/ConversationDetailPanel.tsx]
tech_stack:
  added: []
  patterns:
    - Recharts AreaChart + Area for per-conversation emotion journey
    - Recharts PieChart + Pie (innerRadius=0) for sentiment distribution pie
    - Recharts PieChart + Pie (innerRadius="50%") for channel breakdown donut
    - ChartContainer/ChartConfig design token integration via --sentiment-* and --chart-* CSS variables
    - React fragment wrapper for multiple sibling children in && conditional rendering
key_files:
  created:
    - widget/components/charts/SentimentAreaTimeline.tsx
    - widget/components/charts/SentimentDistributionPie.tsx
    - widget/components/charts/ChannelBreakdownDonut.tsx
    - widget/components/charts/index.ts
    - widget/__tests__/charts.test.tsx
  modified:
    - widget/app/dashboard/manager/trends/page.tsx
    - widget/components/manager/conversations/ConversationDetailPanel.tsx
decisions:
  - "SentimentAreaTimeline derives Area color from LAST journey point's sentiment label, not per-point — single-series area chart"
  - "Sentiment BarChart replaced with AreaChart (stacked, type=monotone) for smoother trend visualization"
  - "Distribution charts placed inside the analyticsData conditional block inside a React fragment — avoids rendering empty shells when data unavailable"
  - "Pre-existing lint errors in ConversationItem.test.tsx and middleware.test.ts (no-explicit-any) are out of scope; not introduced by this task"
metrics:
  duration_minutes: 4
  completed_date: "2026-03-19"
  tasks_completed: 3
  tasks_total: 3
  files_created: 5
  files_modified: 2
---

# Quick Task 260319-bx4: Add Comprehensive Charts to Both Agent and Manager Dashboard Views

**One-liner:** Three Recharts chart components (SentimentAreaTimeline area chart, SentimentDistributionPie, ChannelBreakdownDonut) integrated into the manager trends page and conversation detail panel with full test coverage.

## Tasks Completed

| # | Task | Commit | Files |
|---|------|--------|-------|
| 1 | Create chart components | `5fcea5a` | widget/components/charts/{SentimentAreaTimeline,SentimentDistributionPie,ChannelBreakdownDonut}.tsx, index.ts |
| 2 | Integrate charts into manager trends page and conversation detail panel | `7385572` | widget/app/dashboard/manager/trends/page.tsx, widget/components/manager/conversations/ConversationDetailPanel.tsx |
| 3 | Add unit tests for chart components | `231fbd7` | widget/__tests__/charts.test.tsx |

## What Was Built

**SentimentAreaTimeline** (`widget/components/charts/SentimentAreaTimeline.tsx`): Per-conversation emotion journey rendered as a Recharts AreaChart. Props match the existing EmotionJourney component (drop-in replacement). Color is derived from the final journey point's sentiment label using `--sentiment-*` CSS tokens. Handles empty journey with "No emotion data" message.

**SentimentDistributionPie** (`widget/components/charts/SentimentDistributionPie.tsx`): Aggregate sentiment distribution across a date range, displayed as a full pie chart (innerRadius=0). Sums positive/neutral/negative/frustrated across all SentimentPoint[] entries. Uses `--sentiment-*` CSS tokens via ChartConfig. Handles all-zero or empty data.

**ChannelBreakdownDonut** (`widget/components/charts/ChannelBreakdownDonut.tsx`): Aggregate channel breakdown across a date range, displayed as a donut chart (innerRadius="50%"). Sums chat/email/voice/other across all VolumePoint[] entries. Uses `--chart-1` through `--chart-4` tokens matching the existing volumeConfig. Handles all-zero or empty data.

**Manager trends page updates**: Replaced sentiment BarChart with stacked AreaChart. Added a new 2-column grid row with SentimentDistributionPie and ChannelBreakdownDonut placed between the existing charts grid and TopIssuesChart. Wrapped the conditional analytics block in a React fragment to support multiple sibling grid elements.

**ConversationDetailPanel update**: Replaced `EmotionJourney` import and usage with `SentimentAreaTimeline`. EmotionJourney.tsx file retained.

## Verification

- Type-check: passes (no errors)
- Lint: passes on all changed files (2 pre-existing no-explicit-any errors in unrelated test files, deferred)
- Tests: 235/235 pass including 12 new chart component tests

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] React fragment needed for multiple children in && conditional**
- **Found during:** Task 2
- **Issue:** The `{!analyticsLoading && !analyticsError && analyticsData && (` expression originally wrapped a single `<div>` grid. Adding the second distribution chart grid as a sibling child caused TypeScript to report "')' expected" at the second element.
- **Fix:** Wrapped both grid elements in a `<>...</>` React fragment inside the conditional expression.
- **Files modified:** `widget/app/dashboard/manager/trends/page.tsx`
- **Commit:** `7385572`

## Deferred Items

- Pre-existing lint errors in `widget/__tests__/ConversationItem.test.tsx` (no-explicit-any at line 19) and `widget/__tests__/middleware.test.ts` (no-explicit-any at line 52) — unrelated to this task.

## Self-Check: PASSED
