---
phase: 18-navigation-design-foundation
plan: "01"
subsystem: widget/navigation
tags: [navigation, app-router, nextjs, shadcn, sidebar, route-based]
dependency_graph:
  requires: []
  provides: [NAV-01, /dashboard route, /dashboard/manager route, ManagerSidebar, route-based-NavBar]
  affects: [widget/app/dashboard, widget/components/NavBar, widget/lib/types]
tech_stack:
  added: [shadcn/ui sidebar, shadcn/ui separator, @base-ui/react, lucide-react LayoutDashboard]
  patterns: [Next.js App Router nested routes, SidebarProvider scoped to manager layout]
key_files:
  created:
    - widget/app/dashboard/manager/layout.tsx
    - widget/app/dashboard/manager/page.tsx
    - widget/components/manager/ManagerSidebar.tsx
    - widget/components/ui/sidebar.tsx
    - widget/components/ui/separator.tsx
    - widget/components/ui/input.tsx
    - widget/components/ui/sheet.tsx
    - widget/components/ui/tooltip.tsx
    - widget/hooks/use-mobile.ts
    - widget/__tests__/ManagerLayout.test.tsx
  modified:
    - widget/app/dashboard/page.tsx
    - widget/components/NavBar.tsx
    - widget/lib/types.ts
    - widget/__tests__/NavBar.test.tsx
    - widget/__tests__/DashboardPage.test.tsx
decisions:
  - "SidebarProvider scoped to manager/layout.tsx — not root app/layout.tsx — to avoid global sidebar state"
  - "SidebarMenuButton uses render prop pattern (base-ui) instead of asChild (Radix) — shadcn version uses @base-ui/react/use-render"
  - "ManagerAnalytics preserved in manager/page.tsx as placeholder — Phase 19 will replace with proper sub-pages"
  - "NavBar takes zero props — route detection via usePathname, navigation via router.push"
metrics:
  duration: "~4 minutes"
  completed_date: "2026-03-16"
  tasks_completed: 2
  files_changed: 15
---

# Phase 18 Plan 01: Navigation & Route-Based Dashboard Summary

Route-based dashboard navigation using Next.js App Router nested routes — `/dashboard` for agent workspace, `/dashboard/manager` for manager shell with ManagerSidebar using shadcn/ui sidebar.

## What Was Built

### Route Architecture
- `/dashboard` — Agent workspace: ConversationList + AssistPanel. No ManagerAnalytics, no ViewMode toggle.
- `/dashboard/manager` — Manager shell: SidebarProvider + ManagerSidebar persistent sidebar + ManagerAnalytics (placeholder until Phase 19).

### NavBar Migration
`NavBar` now accepts zero props. Route detection via `usePathname().startsWith("/dashboard/manager")`. Navigation via `router.push("/dashboard")` / `router.push("/dashboard/manager")`. `aria-selected` driven by pathname.

### ManagerSidebar
New component using shadcn/ui sidebar with single nav item "Overview" (`/dashboard/manager`). Active state via `isActive={pathname === item.href}`. Uses `render` prop pattern (base-ui) rather than `asChild` (Radix).

### Type Cleanup
`ViewMode = "agent" | "manager"` deleted from `widget/lib/types.ts`. No source files reference it.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] SidebarMenuButton asChild prop not supported**
- **Found during:** Task 1 (pnpm build)
- **Issue:** The plan specified `asChild` prop on `SidebarMenuButton`, but the installed shadcn sidebar uses `@base-ui/react/use-render` instead of Radix UI — `asChild` does not exist on this component.
- **Fix:** Used `render={<Link href={item.href}>...</Link>}` prop pattern instead (base-ui polymorphism API).
- **Files modified:** widget/components/manager/ManagerSidebar.tsx
- **Commit:** d2b423e

## Test Results

All 116 tests pass (13 test files):
- NavBar: 6 tests — route-based assertions (router.push calls, pathname-based aria-selected)
- DashboardPage: 5 tests — no ViewMode toggle test, added no-ManagerAnalytics assertion
- ManagerLayout: 3 tests — sidebar renders "Manager" header and "Overview" link, children rendering, ManagerAnalytics placeholder in ManagerPage
- Lint: 0 errors, 1 pre-existing warning in useAnalytics.test.ts (unrelated)

## Self-Check: PASSED

Files verified:
- widget/app/dashboard/manager/layout.tsx — FOUND
- widget/app/dashboard/manager/page.tsx — FOUND
- widget/components/manager/ManagerSidebar.tsx — FOUND
- widget/components/NavBar.tsx — FOUND (zero props)
- widget/lib/types.ts — FOUND (ViewMode deleted)
- widget/__tests__/ManagerLayout.test.tsx — FOUND

Commits verified:
- d2b423e — feat(18-01): convert dashboard to App Router nested routes
- dad36dc — test(18-01): migrate tests to route-based navigation, add ManagerLayout tests
