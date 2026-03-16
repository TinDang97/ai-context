# Stack Research

**Domain:** Modern SaaS Dashboard UI/UX — Customer Support Command Center (v1.3)
**Researched:** 2026-03-16
**Confidence:** HIGH (core stack) / MEDIUM (TanStack Virtual, nuqs — verified but limited production data in this specific context)

> This file covers ONLY stack additions/changes required for the v1.3 UI/UX Redesign milestone.
> The existing validated stack is unchanged:
> Next.js 15 (currently installed as 16.1.6), React 19, shadcn/ui (base-nova style), Tailwind CSS v4,
> Recharts 2.15.4, date-fns, SWR, TypeScript 5, Lucide icons, tw-animate-css, Vitest.
> Do not re-introduce or alter those decisions.

---

## Existing Stack Baseline (v1.2)

```
Next.js 16.1.6 (App Router, standalone Docker build)
React 19.2.3
shadcn/ui — style: base-nova, Tailwind CSS v4, CSS variables (oklch color space)
Recharts 2.15.4 (chart.tsx already in components/ui/)
@base-ui/react ^1.3.0
lucide-react ^0.577.0
date-fns (present per v1.1 STACK.md)
SWR ^2.x (present per v1.1 STACK.md)
tw-animate-css ^1.4.0
tailwind-merge ^3.5.0
class-variance-authority ^0.7.1
clsx ^2.1.1
```

Current shadcn/ui components installed: badge, button, card, chart, skeleton.

---

## Required Stack Additions for v1.3

### 1. shadcn/ui Layout Components (via CLI — zero new npm packages)

These are copy-paste components installed via the shadcn CLI. They add no new
npm dependencies — they install `.tsx` source files into `components/ui/`.

**Install via CLI:**
```bash
pnpm dlx shadcn@latest add sidebar
pnpm dlx shadcn@latest add command
pnpm dlx shadcn@latest add sonner
pnpm dlx shadcn@latest add dialog
pnpm dlx shadcn@latest add sheet
pnpm dlx shadcn@latest add tabs
pnpm dlx shadcn@latest add table
pnpm dlx shadcn@latest add dropdown-menu
pnpm dlx shadcn@latest add select
pnpm dlx shadcn@latest add input
pnpm dlx shadcn@latest add tooltip
pnpm dlx shadcn@latest add separator
pnpm dlx shadcn@latest add avatar
pnpm dlx shadcn@latest add progress
pnpm dlx shadcn@latest add alert
```

**Why these specifically:**
- `sidebar`: Linear/Vercel-style collapsible navigation. State persisted via
  cookie via `SidebarProvider` in `app/layout.tsx`. Mobile sheet fallback
  built-in. This is the architectural spine of the command center layout.
  **Confidence: HIGH** — Verified at ui.shadcn.com/docs/components/sidebar.
- `command`: `cmdk`-powered command palette (same engine as Linear's ⌘K).
  Enables global keyboard navigation across the dashboard. The shadcn Command
  component is a styled wrapper around `cmdk` — no separate npm package.
  **Confidence: HIGH** — Verified at ui.shadcn.com/docs/components/command.
- `sonner`: shadcn's officially adopted toast library (Sonner v2.x under the
  hood). Required for alert notifications and system feedback.
  **Confidence: HIGH** — Sonner is the official shadcn toast component since 2024.
- `dialog`, `sheet`, `tabs`, `table`, `dropdown-menu`, `select`, `input`,
  `tooltip`, `separator`, `avatar`, `progress`, `alert`: Standard layout
  primitives required for conversation explorer, alerts panel, and team
  overview. All are shadcn copy-paste — zero npm additions.

**Net npm additions: NONE** (shadcn CLI copies .tsx files, no new package.json entries).

---

### 2. @tanstack/react-table ^8.21.3

**Purpose:** Headless table logic for the Conversation Explorer — sortable
columns, multi-column filtering, pagination, row click navigation.

**Why not the shadcn Table primitive alone:** shadcn's `<Table>` is a styled
HTML table — no built-in sorting, filtering, or pagination logic. TanStack Table
provides the headless state machine (sort direction, filter predicates,
pagination offsets) and the shadcn Table renders the cells. This is the
documented pattern at ui.shadcn.com/docs/components/data-table.

**Why not a grid library (AG Grid, react-data-grid):** Both are overweight for
this use case. AG Grid has its own CSS system that conflicts with Tailwind v4.
TanStack Table is headless — Tailwind styles apply directly to `<td>/<th>`.
**Confidence: HIGH** — TanStack Table v8 is the explicit shadcn/ui data table
recommendation. Version 8.21.3 confirmed on npm as of March 2026.

```bash
pnpm add @tanstack/react-table
```

---

### 3. @tanstack/react-virtual ^3.13.22

**Purpose:** Virtual scrolling for the Conversation Explorer list when handling
1,000+ conversations. Without virtualization, rendering 500+ rows in a React
table causes visible jank on scroll.

**When to apply:** Only in the conversation list component, not the analytics
charts. Apply row virtualization via `useVirtualizer` when the conversation
count exceeds ~200 rows.

**Why not pagination alone:** Pagination forces page-reload UX. Virtual scroll
gives the Linear-style infinite scroll feel while maintaining DOM performance.
Can co-exist with TanStack Table (the two TanStack libraries are independent).

**Confidence: MEDIUM** — Version 3.13.22 confirmed on npm March 2026. Pattern
is well-documented in TanStack Virtual docs. Specific integration with shadcn
Table requires implementation care (fixed row height or dynamic measurement).

```bash
pnpm add @tanstack/react-virtual
```

---

### 4. nuqs ^2.8.9

**Purpose:** Type-safe URL search params as React state for the Conversation
Explorer's filter/sort state: `?status=open&channel=chat&sort=sentiment&page=2`.

**Why:** URL-persisted filter state means:
1. Filters survive page refresh.
2. Managers can share a filtered view by copying the URL.
3. Browser back/forward works naturally for navigation between filter states.

**Why not useState + manual URLSearchParams:** `useSearchParams()` from Next.js
requires `Suspense` boundaries and manual serialization/deserialization. nuqs
provides `useQueryState` (a drop-in for `useState`) with automatic URL sync,
type coercion, and batch updates. The library is 6 kB gzipped.

**Why not Zustand for filter state:** Zustand state is ephemeral (lost on
refresh). Global state store for transient UI filter state adds complexity
without the shareability benefit of URL state.

**Compatibility note:** nuqs 2.x supports Next.js >=14.2.0, App Router and
Pages Router, React 19. Requires `NuqsAdapter` wrapping in `app/layout.tsx`.
**Confidence: HIGH** — nuqs 2.8.9 confirmed on npm March 2026, active
maintenance (published 14 days ago per npm), official Next.js App Router support.

```bash
pnpm add nuqs
```

---

### 5. Recharts — No Version Change Needed

The existing `recharts@2.15.4` covers all chart types required for v1.3:
- `<AreaChart>` — sentiment timeline over time (area with gradient fill)
- `<ComposedChart>` — volume bars + sentiment line overlay
- `<BarChart>` — top issues by frequency, resolution rate by channel
- `<RadarChart>` — team agent performance overview (optional)

The `chart.tsx` shadcn wrapper (already in `components/ui/chart.tsx`) handles
CSS variable theming, tooltips, and legends. Build directly on this wrapper.

**Do NOT add Tremor, nivo, Victory, or Visx for this milestone.** Recharts via
shadcn's `chart.tsx` covers all required chart types and integrates with the
existing OKLCH color token system. Adding a second charting library would split
the visual language.

**Recharts v3 note:** shadcn is tracking a Recharts v3 migration (GitHub issue
#7669). As of March 2026, v3 is not released. Continue using v2.15.4.
**Confidence: HIGH** — Verified on shadcn/ui charts page and Recharts npm.

---

### 6. SWR — Already Present, Extend Usage

SWR is already in the stack for manager analytics polling (added in v1.1).
Extend its usage for:
- Team overview metrics (30s refresh interval)
- Alerts panel (30s refresh)
- Conversation list (30s refresh for new conversations, with SSE for active ones)

The existing `useAssistStream` hook (native `EventSource`) handles SSE for the
agent workspace — do not replace with SWR or any SSE library. Extend the same
pattern for team-level SSE (new conversation arrivals, real-time alert events).

**No version change needed.** SWR ^2.3.x is current.
**Confidence: HIGH** — Pattern validated in v1.1.

---

## What NOT to Add

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| Tremor | Built on Recharts (same engine); conflicts with shadcn/ui's OKLCH tokens; redundant | Recharts via `chart.tsx` |
| AG Grid / react-data-grid | Own CSS system conflicts with Tailwind v4; overkill for conversation table | TanStack Table + shadcn Table |
| Framer Motion | 43 kB gzipped for animations; overkill for this scope; `tw-animate-css` (already installed) covers transitions and entry animations | tw-animate-css + Tailwind CSS transitions |
| Zustand / Jotai | Filter/sort state belongs in URL (nuqs); view state is local; no cross-component shared state patterns identified | nuqs (URL state), useState (local) |
| React Query / TanStack Query | SWR is already present and sufficient; TanStack Query adds 48 kB and cache invalidation complexity not needed | SWR |
| D3.js | Raw D3 requires ~500 lines of boilerplate for charts Recharts already provides | Recharts via shadcn `chart.tsx` |
| react-window / react-virtualized | Deprecated in favor of TanStack Virtual; react-window has no active maintainer | @tanstack/react-virtual |
| Nivo | SSR not compatible with Next.js App Router without `"use client"` wrapper per chart; bundle is larger (D3 base + Nivo = ~100 kB); no advantage over Recharts for these chart types | Recharts |
| Redux Toolkit | Enterprise-scale state management for a single-tenant dashboard; Context + nuqs covers all state needs | nuqs + useState |
| React Hot Toast | shadcn has adopted Sonner as its official toast; mixing two toast systems creates visual inconsistency | Sonner via `pnpm dlx shadcn@latest add sonner` |
| next-themes | The existing design system uses OKLCH CSS variables; dark mode is handled via Tailwind's `dark:` variant and the `@custom-variant dark` in `globals.css`. Adding next-themes is appropriate IF a theme toggle is a v1.3 requirement — but flag it as a deferred decision |  CSS variable toggle if needed |

---

## Stack Patterns by Feature Area

**Team Overview (manager command center):**
- Layout: shadcn `Sidebar` + route groups `(manager)/`
- Data: SWR at 30s interval hitting `/api/v1/metrics/team`
- Visualization: Recharts `<BarChart>` for volume, `<AreaChart>` for trend
- Status indicators: shadcn `Badge` + `Avatar` (existing components)

**Conversation Explorer:**
- Layout: Full-width with shadcn `Tabs` (All / Open / Resolved / Escalated)
- Table: TanStack Table + shadcn `<Table>` + TanStack Virtual for virtualized rows
- Filters: nuqs `useQueryState` for status, channel, sentiment, date range
- Date filtering: date-fns `isWithinInterval` + `parseISO` (already in stack)

**Trends Dashboard:**
- Visualization: Recharts `<ComposedChart>` (bar+line), `<AreaChart>` (stacked)
- Data: SWR at 30s interval
- Time range selection: nuqs for `?range=7d|30d|90d` persistence

**Alerts & Escalations:**
- Notifications: Sonner (via shadcn `sonner` component) for real-time toast alerts
- SSE for incoming alerts: extend `useAssistStream` pattern (native `EventSource`)
- Alert list: shadcn `Alert` + `Table` + `Badge`

**Agent Workspace Polish:**
- No new libraries — pure CSS/Tailwind v4 refinement of existing components
- Sidebar navigation replaces current `NavBar` toggle
- Command palette (shadcn `Command`) for keyboard-first navigation

---

## Version Compatibility

| Package | Version | Compatible With | Notes |
|---------|---------|-----------------|-------|
| @tanstack/react-table | ^8.21.3 | React 19, TypeScript 5 | Headless — no CSS conflicts with Tailwind v4 |
| @tanstack/react-virtual | ^3.13.22 | React 19, TypeScript 5 | Independent of react-table — optional additive |
| nuqs | ^2.8.9 | Next.js >=14.2.0, React 19, App Router | Requires `NuqsAdapter` in `app/layout.tsx` |
| shadcn sidebar | via CLI (latest) | Next.js 15/16, Tailwind v4, React 19 | Cookie state requires `cookies()` import in layout |
| sonner | via shadcn CLI (v2.x underlying) | React 18/19, Next.js App Router | `<Toaster />` in root layout as `"use client"` |
| Recharts | 2.15.4 (existing) | React 19 | v3 not yet released; do not upgrade speculatively |
| SWR | ^2.x (existing) | Next.js App Router | Client components only — `"use client"` required |

---

## Installation Commands

```bash
# From widget/ directory

# New npm packages
pnpm add @tanstack/react-table @tanstack/react-virtual nuqs

# shadcn CLI installs (copies .tsx files, no new npm entries in package.json)
pnpm dlx shadcn@latest add sidebar
pnpm dlx shadcn@latest add command
pnpm dlx shadcn@latest add sonner
pnpm dlx shadcn@latest add dialog
pnpm dlx shadcn@latest add sheet
pnpm dlx shadcn@latest add tabs
pnpm dlx shadcn@latest add table
pnpm dlx shadcn@latest add dropdown-menu
pnpm dlx shadcn@latest add select
pnpm dlx shadcn@latest add input
pnpm dlx shadcn@latest add tooltip
pnpm dlx shadcn@latest add separator
pnpm dlx shadcn@latest add avatar
pnpm dlx shadcn@latest add progress
pnpm dlx shadcn@latest add alert
```

**Net new production dependencies in package.json: 3**
(`@tanstack/react-table`, `@tanstack/react-virtual`, `nuqs`)

---

## Sources

- shadcn/ui sidebar docs (verified 2026-03-16): https://ui.shadcn.com/docs/components/sidebar
- shadcn/ui command docs: https://ui.shadcn.com/docs/components/command
- shadcn/ui data table docs: https://ui.shadcn.com/docs/components/data-table
- shadcn/ui charts (Recharts base): https://ui.shadcn.com/charts
- shadcn/ui sonner docs: https://ui.shadcn.com/docs/components/sonner
- @tanstack/react-table v8.21.3 on npm: https://www.npmjs.com/package/@tanstack/react-table
- @tanstack/react-virtual v3.13.22 on npm: https://www.npmjs.com/package/@tanstack/react-virtual
- nuqs v2.8.9 on npm / nuqs.dev: https://nuqs.dev
- nuqs Next.js App Router support: https://github.com/47ng/nuqs
- Sonner v2.x on npm: https://www.npmjs.com/package/sonner
- shadcn sidebar cookie persistence (GitHub issue): https://github.com/shadcn-ui/ui/issues/8176
- TanStack Virtual + shadcn table virtualization discussion: https://github.com/shadcn-ui/ui/discussions/3048

---

*Stack research for: AI Context v1.3 — Modern SaaS UI/UX Redesign (command center)*
*Researched: 2026-03-16*
