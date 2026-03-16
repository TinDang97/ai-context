# Phase 18: Navigation + Design Foundation - Research

**Researched:** 2026-03-16
**Domain:** Next.js App Router nested routing, CSS design token systems, shadcn/ui layout primitives
**Confidence:** HIGH

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| NAV-01 | Dashboard uses App Router nested routes (`/agent/*`, `/manager/*`) instead of view-mode toggle | Route architecture section documents the exact file structure, migration path from current toggle, and how to preserve existing tests while converting. |
| NAV-02 | Design token system defines spacing, typography, color palette, and border radius tokens used consistently across all components | Token system section documents what already exists in `globals.css`, what gaps remain, and how to extend without breaking existing components. |
</phase_requirements>

---

## Summary

Phase 18 is a pure frontend restructuring phase with no backend changes. The work divides cleanly into two tasks: (1) convert `dashboard/page.tsx`'s view-mode toggle into Next.js App Router nested routes, and (2) extend the existing CSS variable system with semantic spacing, typography, and component-level tokens.

The existing codebase already has the design token infrastructure half-built. `globals.css` defines OKLCH color variables, radius tokens, chart tokens, and sidebar tokens — the shadcn/ui `base-nova` style is fully in place. What is missing is a semantic spacing scale and typography tokens, plus per-component semantic aliases. Extending `globals.css` with 8-12 new CSS custom properties is all that is required for NAV-02.

The route migration is the larger task. The current `dashboard/page.tsx` holds `ViewMode` state and renders either `AssistPanel` or `ManagerAnalytics` based on a toggle. This must be replaced with three route files: `app/dashboard/page.tsx` (agent workspace), `app/dashboard/manager/layout.tsx` (manager shell), and `app/dashboard/manager/page.tsx` (redirects to the first manager sub-page in Phase 19). The `NavBar` component is replaced by navigation links. Eleven existing tests cover the toggle-based API; they must be migrated — not deleted — to cover the new routing behavior.

**Primary recommendation:** Create the route structure and token system as two sequential wave tasks. Route architecture first (state isolation is the dependency gate for Phases 19 and 20). Token extension second (no dependencies, but must complete before agent component upgrades in Phase 20).

---

## Standard Stack

### Core (no new packages required for Phase 18)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Next.js App Router | 16.1.6 (installed) | Nested route groups, layout files, code splitting | All routing patterns already supported; no upgrade needed |
| Tailwind CSS v4 | ^4 (installed) | CSS variable theming, utility classes | Design token system built on CSS custom properties exposed via `@theme inline` |
| shadcn/ui (base-nova) | via CLI | Layout primitives and sidebar | CLI installs `.tsx` source — no new npm entries |

### New shadcn/ui Components to Install (Phase 18 only)

Phase 18 requires only the `sidebar` component for the `ManagerSidebar` shell. All other shadcn/ui primitives (dialog, table, tabs, etc.) are needed by Phases 19 and 20 but not by Phase 18 itself. Install only what is needed now:

```bash
# From widget/ directory
pnpm dlx shadcn@latest add sidebar
pnpm dlx shadcn@latest add separator
```

`sidebar` provides: `SidebarProvider`, `Sidebar`, `SidebarContent`, `SidebarMenu`, `SidebarMenuItem`, `SidebarMenuButton` — all needed for `ManagerSidebar`. `separator` is used in sidebar layout.

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Next.js App Router nested routes | `react-router` or manual URL routing | App Router is the framework-native approach; react-router is not supported in this Next.js setup |
| CSS custom properties for tokens | JS-in-CSS (styled-components, emotion) | Project already uses Tailwind v4 + CSS variables; no justification to introduce a CSS-in-JS layer |
| shadcn/ui `sidebar` | Hand-rolled sidebar | shadcn/ui sidebar includes cookie state persistence, mobile sheet fallback, collapse behavior — 300+ lines of work avoided |

**Installation:**
```bash
# No new npm packages for Phase 18
pnpm dlx shadcn@latest add sidebar
pnpm dlx shadcn@latest add separator
```

---

## Architecture Patterns

### Recommended Route Structure

```
widget/app/
├── page.tsx                      # iframe/embed entry (unchanged — useAssistStream postMessage mode)
├── globals.css                   # EXTEND with spacing + typography tokens
├── layout.tsx                    # Root layout (unchanged)
└── dashboard/
    ├── page.tsx                  # Agent workspace (replace toggle logic with direct render)
    └── manager/
        ├── layout.tsx            # NEW: Manager shell — NavHeader + ManagerSidebar
        └── page.tsx              # NEW: Redirect to /dashboard/manager/... (Phase 19 adds sub-pages)
```

**Key decision:** The agent workspace stays at `/dashboard` (not `/dashboard/agent`). This preserves the existing URL used by Chatwoot Dashboard App iframe embedding and avoids breaking the `postMessage` integration in `app/page.tsx`.

### Pattern 1: Nested Route Layout for Manager Shell

**What:** `app/dashboard/manager/layout.tsx` wraps all manager pages with `ManagerSidebar`. The sidebar mounts once and persists across manager page navigations without re-mounting.

**When to use:** Any shared persistent UI (sidebar, header, breadcrumb) across a group of routes.

**Implementation:**
```typescript
// widget/app/dashboard/manager/layout.tsx
// Source: Next.js App Router docs — nested layouts

export default function ManagerLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <SidebarProvider>
      <div className="flex h-screen w-full overflow-hidden">
        <ManagerSidebar />
        <main className="flex-1 overflow-y-auto">
          {children}
        </main>
      </div>
    </SidebarProvider>
  );
}
```

The `SidebarProvider` must wrap the layout because `ManagerSidebar` uses `useSidebar()` internally. `SidebarProvider` persists sidebar open/closed state via a cookie so it survives refresh.

### Pattern 2: NavBar Converted to Navigation Links

**What:** Replace the `onViewChange` prop-based toggle with `useRouter().push()` calls. The NavBar becomes a navigation component that routes between `/dashboard` (agent) and `/dashboard/manager` (manager).

**When to use:** Any component that previously used `ViewMode` state to conditionally render sections.

**Implementation:**
```typescript
// widget/components/NavBar.tsx — simplified after route split
"use client";
import { useRouter, usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

export function NavBar() {
  const router = useRouter();
  const pathname = usePathname();
  const isManager = pathname.startsWith("/dashboard/manager");

  return (
    <header className="h-14 border-b border-border bg-card/80 backdrop-blur-sm flex items-center justify-between px-4 shrink-0">
      <span className="text-base font-semibold tracking-tight">AI Context</span>
      <nav role="tablist" className="bg-muted rounded-lg p-0.5 flex items-center gap-0.5">
        <button
          role="tab"
          aria-selected={!isManager}
          onClick={() => router.push("/dashboard")}
          className={cn(
            "px-4 py-1.5 rounded-md text-sm font-medium transition-all duration-150",
            !isManager
              ? "bg-card text-foreground shadow-sm ring-1 ring-border"
              : "text-muted-foreground hover:text-foreground"
          )}
        >
          Agent
        </button>
        <button
          role="tab"
          aria-selected={isManager}
          onClick={() => router.push("/dashboard/manager")}
          className={cn(
            "px-4 py-1.5 rounded-md text-sm font-medium transition-all duration-150",
            isManager
              ? "bg-card text-foreground shadow-sm ring-1 ring-border"
              : "text-muted-foreground hover:text-foreground"
          )}
        >
          Manager
        </button>
      </nav>
    </header>
  );
}
```

The `NavBar` now requires no props — it reads route state from `usePathname()`. The `ViewMode` type in `lib/types.ts` is removed (no longer needed).

### Pattern 3: Agent Workspace Route Cleanup

**What:** `app/dashboard/page.tsx` removes all `ViewMode` and `ManagerAnalytics` references. `selectedId` and `useAssistStream` stay in this component.

**Implementation:**
```typescript
// widget/app/dashboard/page.tsx — after route split
"use client";

import { useState } from "react";
import { useAssistStream } from "@/hooks/useAssistStream";
import { NavBar } from "@/components/NavBar";
import { ConversationList } from "@/components/ConversationList";
import { AssistPanel } from "@/components/AssistPanel";

export default function DashboardPage() {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const assistState = useAssistStream(selectedId);

  return (
    <div className="flex flex-col h-screen bg-background">
      <NavBar />
      <div className="flex flex-1 overflow-hidden">
        <ConversationList selectedId={selectedId} onSelect={setSelectedId} />
        <main className="flex-1 overflow-y-auto">
          <AssistPanel state={assistState} />
        </main>
      </div>
    </div>
  );
}
```

### Pattern 4: CSS Design Token Extension

**What:** Extend `globals.css` with semantic spacing, typography, and component-level tokens. All tokens are defined once in `:root` and referenced via `var()` in components. No hard-coded `px`/`rem` values in shared components.

**What already exists (do not recreate):**
- Full OKLCH color palette (`--primary`, `--secondary`, `--muted`, `--accent`, `--destructive`, `--border`, etc.)
- Radius scale (`--radius`, `--radius-sm` through `--radius-4xl`)
- Chart color tokens (`--chart-1` through `--chart-5`)
- Sidebar tokens (`--sidebar`, `--sidebar-foreground`, etc.)
- Font variables (`--font-geist-sans`, `--font-geist-mono`)
- `@theme inline` block bridging CSS variables to Tailwind utility classes

**What to add (NAV-02 gaps):**
```css
/* widget/app/globals.css — additions to :root */
:root {
  /* Spacing scale — semantic tokens */
  --space-1:  0.25rem;   /* 4px  — icon gap, tight padding */
  --space-2:  0.5rem;    /* 8px  — small gap */
  --space-3:  0.75rem;   /* 12px — component inner padding */
  --space-4:  1rem;      /* 16px — standard gap */
  --space-5:  1.25rem;   /* 20px — medium section gap */
  --space-6:  1.5rem;    /* 24px — page section gap */
  --space-8:  2rem;      /* 32px — large section gap */
  --space-10: 2.5rem;    /* 40px — hero spacing */

  /* Typography scale */
  --text-xs:   0.75rem;   /* 12px — labels, badges */
  --text-sm:   0.875rem;  /* 14px — body small, metadata */
  --text-base: 1rem;      /* 16px — body */
  --text-lg:   1.125rem;  /* 18px — card titles */
  --text-xl:   1.25rem;   /* 20px — section headers */
  --text-2xl:  1.5rem;    /* 24px — page headers */

  /* Font weight tokens */
  --font-normal:   400;
  --font-medium:   500;
  --font-semibold: 600;
  --font-bold:     700;

  /* Line height tokens */
  --leading-tight:  1.25;
  --leading-normal: 1.5;
  --leading-relaxed: 1.625;

  /* Semantic component tokens — reference color tokens */
  --surface-page:       var(--background);
  --surface-card:       var(--card);
  --surface-sidebar:    var(--sidebar);
  --surface-muted:      var(--muted);

  /* Sentiment color tokens — used in badges and indicators */
  --sentiment-positive:   oklch(0.65 0.16 175);   /* green — matches chart-2 */
  --sentiment-neutral:    oklch(0.63 0.01 260);    /* muted */
  --sentiment-negative:   oklch(0.68 0.14 30);     /* amber — matches chart-5 */
  --sentiment-frustrated: oklch(0.58 0.22 27);     /* red — matches destructive */
  --sentiment-improving:  oklch(0.65 0.16 175);
  --sentiment-escalating: oklch(0.58 0.22 27);
  --sentiment-stable:     oklch(0.63 0.01 260);

  /* Priority color tokens — used in NextBestActions */
  --priority-high:   oklch(0.58 0.22 27);    /* red */
  --priority-medium: oklch(0.68 0.14 30);    /* amber */
  --priority-low:    oklch(0.55 0.015 260);  /* muted */
}
```

The `@theme inline` block must be extended to expose new tokens to Tailwind utility generation:
```css
@theme inline {
  /* Add after existing theme entries */
  --spacing-1: var(--space-1);
  --spacing-2: var(--space-2);
  /* ... etc */
  --color-sentiment-positive:   var(--sentiment-positive);
  --color-sentiment-neutral:    var(--sentiment-neutral);
  --color-sentiment-negative:   var(--sentiment-negative);
  --color-sentiment-frustrated: var(--sentiment-frustrated);
  --color-priority-high:        var(--priority-high);
  --color-priority-medium:      var(--priority-medium);
  --color-priority-low:         var(--priority-low);
}
```

### Anti-Patterns to Avoid

- **Renaming the agent route to `/dashboard/agent`:** The iframe embed path (`app/page.tsx`) calls `useAssistStream()` directly — it is not affected. But the Chatwoot Dashboard App integration points at `/dashboard`. Any URL change to the agent route breaks external integration. Keep agent at `/dashboard`.
- **Keeping `ViewMode` in `lib/types.ts`:** Once the route split is complete, `ViewMode = "agent" | "manager"` is dead code. Remove it in the same PR to prevent future confusion.
- **Keeping `ManagerAnalytics` import in `dashboard/page.tsx`:** Remove the import entirely. The file should not reference manager components.
- **Adding `NuqsAdapter` in Phase 18:** `nuqs` is not needed until Phase 19 (conversation explorer filter state). Do not install it prematurely.
- **Adding multiple shadcn/ui components at once:** Phase 18 only needs `sidebar` and `separator`. Installing all 15 components now adds noise to the diff and may introduce unused code. Install progressively as needed.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Sidebar with mobile fallback, cookie persistence, collapse state | Custom sidebar component | `pnpm dlx shadcn@latest add sidebar` | shadcn/ui sidebar is 300+ lines handling mobile sheet fallback, cookie state via `SidebarProvider`, keyboard shortcuts — 1-2 days of work avoided |
| Route-based active state detection | Custom `isActive()` logic per link | `usePathname()` from `next/navigation` | Built-in hook; `pathname.startsWith("/dashboard/manager")` is sufficient |
| CSS variable theming system | Custom CSS-in-JS or theme object | Tailwind v4 `@theme inline` + CSS custom properties | Already in place in `globals.css`; extend, don't replace |

**Key insight:** The design token system is 80% already present in `globals.css`. Phase 18 is additive extension, not a rebuild.

---

## Common Pitfalls

### Pitfall 1: Breaking Existing Tests During NavBar Migration

**What goes wrong:** `NavBar.test.tsx` tests the component with `view` and `onViewChange` props. `DashboardPage.test.tsx` tests view switching via `fireEvent.click("Manager")`. Both tests will fail when NavBar is converted to prop-less navigation links.

**Why it happens:** Tests were written against the toggle API. The new API uses `useRouter` and `usePathname` from `next/navigation`.

**How to avoid:** Before modifying `NavBar.tsx`, update the tests first (red → then make it green). The new `NavBar.test.tsx` should mock `useRouter` and `usePathname`:
```typescript
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => "/dashboard",
}));
```
`DashboardPage.test.tsx` needs to be rewritten — the "switching to manager view shows ManagerAnalytics" test is no longer valid since manager view is a separate route. Replace it with a test that verifies clicking "Manager" calls `router.push("/dashboard/manager")`.

**Warning signs:** Any test that imports `NavBar` with props, or that tests `view === "manager"` conditional rendering in `DashboardPage`.

### Pitfall 2: Manager Layout Remounting on Navigation

**What goes wrong:** If `ManagerSidebar` is placed inside `manager/page.tsx` instead of `manager/layout.tsx`, it re-mounts on every manager sub-page navigation in Phase 19, causing flash of unstyled content and resetting sidebar state.

**Why it happens:** Next.js only preserves layout component instances when the layout wraps the route. Page components always re-mount.

**How to avoid:** All persistent shell UI (sidebar, nav header specific to manager) MUST be in `manager/layout.tsx`, not in any page file. Phase 18 creates the layout file even though Phase 19 has not added sub-pages yet. The layout file is the dependency gate.

### Pitfall 3: Route State Leakage via `selectedId`

**What goes wrong:** If `selectedId` is moved to a context or a layout level during the refactor, it becomes visible to manager routes. The `PITFALLS.md` documents this as a hard constraint: manager's selectedId must never inherit from agent's selectedId.

**How to avoid:** Keep `selectedId` as local `useState` in `app/dashboard/page.tsx`. It should never be lifted above that component. The manager layout has no `selectedId` concept — it will manage its own conversation selection in Phase 19 as local state in `manager/explorer/page.tsx`.

### Pitfall 4: Tailwind v4 `@theme inline` Spacing Conflicts

**What goes wrong:** Tailwind v4 has built-in spacing utilities (`p-4`, `m-6`, etc.) mapped to a fixed scale. Adding `--spacing-*` variables to `@theme inline` may conflict with the default scale if the variable names match Tailwind's internal scale names.

**Why it happens:** In Tailwind v4, `@theme inline` with `--spacing-{n}` keys overrides the default numeric spacing scale. This is intentional behavior but can cause existing `p-4` utilities to resolve to a different value than before.

**How to avoid:** Use a different prefix for semantic spacing tokens to avoid colliding with Tailwind's numeric scale. Options: `--sp-{n}` or `--gap-{n}`. Do NOT use `--spacing-{number}` directly unless intentionally overriding the default scale. Use the tokens via explicit `style={{ padding: 'var(--space-4)' }}` or custom utility classes for semantic spacing rather than through Tailwind's numeric spacing scale.

**Confirmed pattern:** The existing `globals.css` uses `--radius` (not `--radius-sm` as a Tailwind key) and then maps it via `@theme inline` as `--radius-sm: calc(var(--radius) * 0.6)`. Follow this same aliasing pattern for spacing.

### Pitfall 5: `SidebarProvider` Placement

**What goes wrong:** Placing `SidebarProvider` at the root `app/layout.tsx` level instead of `manager/layout.tsx` means the sidebar cookie state is shared between agent and manager routes, and the sidebar may render on the agent workspace.

**How to avoid:** `SidebarProvider` belongs in `app/dashboard/manager/layout.tsx` only. The agent workspace has no sidebar. Confirm `app/layout.tsx` has no `SidebarProvider` after installation.

---

## Code Examples

Verified patterns from official sources:

### Next.js Nested Layout (manager shell)
```typescript
// widget/app/dashboard/manager/layout.tsx
// Pattern: Next.js App Router nested layout
// Source: https://nextjs.org/docs/app/building-your-application/routing/pages-and-layouts

import { SidebarProvider } from "@/components/ui/sidebar";
import { ManagerSidebar } from "@/components/manager/ManagerSidebar";

export default function ManagerLayout({ children }: { children: React.ReactNode }) {
  return (
    <SidebarProvider>
      <div className="flex h-screen w-full overflow-hidden bg-background">
        <ManagerSidebar />
        <div className="flex flex-1 flex-col overflow-hidden">
          {children}
        </div>
      </div>
    </SidebarProvider>
  );
}
```

### shadcn/ui Sidebar for ManagerSidebar
```typescript
// widget/components/manager/ManagerSidebar.tsx
// Source: https://ui.shadcn.com/docs/components/sidebar
"use client";

import {
  Sidebar, SidebarContent, SidebarHeader,
  SidebarMenu, SidebarMenuItem, SidebarMenuButton,
} from "@/components/ui/sidebar";
import { usePathname } from "next/navigation";
import Link from "next/link";
import { LayoutDashboard } from "lucide-react";

const navItems = [
  { label: "Overview", href: "/dashboard/manager", icon: LayoutDashboard },
  // Phase 19 will add: Team, Explorer, Trends, Alerts
];

export function ManagerSidebar() {
  const pathname = usePathname();
  return (
    <Sidebar>
      <SidebarHeader>
        <span className="px-2 text-sm font-semibold text-muted-foreground">Manager</span>
      </SidebarHeader>
      <SidebarContent>
        <SidebarMenu>
          {navItems.map((item) => (
            <SidebarMenuItem key={item.href}>
              <SidebarMenuButton asChild isActive={pathname === item.href}>
                <Link href={item.href}>
                  <item.icon />
                  {item.label}
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
          ))}
        </SidebarMenu>
      </SidebarContent>
    </Sidebar>
  );
}
```

### Route-Based Active State Detection
```typescript
// Source: Next.js usePathname docs
// https://nextjs.org/docs/app/api-reference/functions/use-pathname
import { usePathname } from "next/navigation";

const pathname = usePathname();
const isManagerRoute = pathname.startsWith("/dashboard/manager");
const isAgentRoute = pathname === "/dashboard";
```

### Vitest Test Mocking for next/navigation
```typescript
// Source: vitest mocking pattern applied to Next.js navigation
// widget/__tests__/NavBar.test.tsx (new)
import { vi } from "vitest";

const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush }),
  usePathname: () => "/dashboard",
}));
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `ViewMode` toggle in single page component | Next.js App Router nested routes | Phase 18 | State isolation, deep-linkable URLs, code splitting per route |
| Hard-coded `px`/`rem` in component classes | CSS custom property tokens via `@theme inline` | Phase 18 | Single source of truth for visual decisions, consistent token reference |
| Inline color values in sentiment components | Semantic sentiment tokens (`--sentiment-positive`, etc.) | Phase 18 | Phase 20 can apply tokens without hunting for hex values |

**Existing in codebase (already current, do not change):**
- OKLCH color space for all color tokens — already in `globals.css`
- `@theme inline` pattern for Tailwind v4 CSS variable bridging — already in `globals.css`
- shadcn/ui `base-nova` style — already configured in `components.json`
- `@custom-variant dark` — already in `globals.css`

---

## Open Questions

1. **Manager landing route on Phase 18 delivery**
   - What we know: Phase 19 adds the actual manager sub-pages (Team, Explorer, Trends, Alerts). Phase 18 creates only the shell.
   - What's unclear: Should `app/dashboard/manager/page.tsx` redirect to `/dashboard/manager/team` (which doesn't exist yet) or render a placeholder?
   - Recommendation: Render a minimal placeholder page that shows "Manager dashboard coming soon" — avoid redirect to a non-existent route. Phase 19 replaces this with the team overview page.

2. **`ManagerAnalytics.tsx` disposal**
   - What we know: `ManagerAnalytics.tsx` is referenced in `DashboardPage.test.tsx` (line 100-101). The existing `ManagerAnalytics.test.tsx` tests its chart rendering.
   - What's unclear: Should `ManagerAnalytics.tsx` be deleted in Phase 18 or preserved until Phase 19 provides replacement screens?
   - Recommendation: Preserve `ManagerAnalytics.tsx` and its tests unchanged in Phase 18. The manager placeholder page can render it temporarily. Delete it only when Phase 19 ships its replacement screens. This avoids regressions.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | Vitest ^4.1.0 + @testing-library/react ^16.3.2 |
| Config file | `widget/vitest.config.mts` |
| Quick run command | `cd widget && pnpm test` |
| Full suite command | `cd widget && pnpm test` (all tests, no watch mode) |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| NAV-01 | `/dashboard` route renders agent workspace (ConversationList + AssistPanel, no ManagerAnalytics) | unit | `cd widget && pnpm test -- --reporter=verbose DashboardPage` | ✅ needs migration |
| NAV-01 | `/dashboard/manager` route renders manager shell with ManagerSidebar | unit | `cd widget && pnpm test -- --reporter=verbose ManagerLayout` | ❌ Wave 0 |
| NAV-01 | Navigating from agent to manager does not carry over `selectedId` | unit | `cd widget && pnpm test -- --reporter=verbose DashboardPage` | ❌ Wave 0 (add to DashboardPage.test.tsx) |
| NAV-01 | NavBar "Manager" click calls `router.push("/dashboard/manager")` | unit | `cd widget && pnpm test -- --reporter=verbose NavBar` | ✅ needs migration |
| NAV-01 | NavBar "Agent" click calls `router.push("/dashboard")` | unit | `cd widget && pnpm test -- --reporter=verbose NavBar` | ✅ needs migration |
| NAV-02 | CSS custom properties for sentiment tokens defined in `:root` | unit | `cd widget && pnpm test -- --reporter=verbose tokens` | ❌ Wave 0 |
| NAV-02 | No hard-coded color values in shared components (lint rule or snapshot) | lint | `cd widget && pnpm lint` | existing lint config |

### Sampling Rate

- **Per task commit:** `cd widget && pnpm test`
- **Per wave merge:** `cd widget && pnpm test && pnpm lint && pnpm build`
- **Phase gate:** Full suite green + `pnpm build` succeeds before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `widget/__tests__/ManagerLayout.test.tsx` — covers NAV-01 (manager shell renders ManagerSidebar; children render without sidebar remount)
- [ ] Migrate `widget/__tests__/NavBar.test.tsx` — replace prop-based tests with `useRouter`/`usePathname` mock pattern
- [ ] Migrate `widget/__tests__/DashboardPage.test.tsx` — remove toggle test (line 97-103), add route isolation test (selectedId not shared)
- [ ] `widget/__tests__/tokens.test.ts` — CSS variable existence assertions for new NAV-02 tokens (if using jsdom's `getComputedStyle`)

---

## Sources

### Primary (HIGH confidence)

- Direct codebase inspection — `widget/app/dashboard/page.tsx`, `widget/components/NavBar.tsx`, `widget/app/globals.css`, `widget/components.json`, `widget/lib/types.ts`, `widget/package.json`, `widget/vitest.config.mts`, `widget/__tests__/` (all 11 test files)
- `.planning/research/STACK.md` — verified stack baseline and shadcn/ui component list (2026-03-16)
- `.planning/research/ARCHITECTURE.md` — route structure design, NavBar migration path, ManagerSidebar component spec
- `.planning/research/PITFALLS.md` — Pitfall 4 (visual redesign), Pitfall 5 (state coupling)
- `.planning/research/SUMMARY.md` — Phase 1 rationale and build order constraints

### Secondary (MEDIUM confidence)

- Next.js App Router nested layouts docs: https://nextjs.org/docs/app/building-your-application/routing/pages-and-layouts
- shadcn/ui sidebar docs (verified 2026-03-16): https://ui.shadcn.com/docs/components/sidebar
- Tailwind CSS v4 `@theme` configuration: https://tailwindcss.com/docs/v4-upgrade

### Tertiary (LOW confidence)

- None. All findings sourced from direct codebase inspection or official framework/library docs.

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — All packages verified from installed `package.json`; shadcn/ui CLI install confirmed from `components.json`
- Architecture: HIGH — Route structure derived from official Next.js App Router docs; NavBar migration is mechanical; all integration points verified from source
- Pitfalls: HIGH — All pitfalls derived from existing test file analysis (showing what breaks) and direct inspection of current component props API

**Research date:** 2026-03-16
**Valid until:** 2026-04-16 (stable: Next.js App Router routing patterns and CSS variable design token system are stable; no fast-moving dependencies)
