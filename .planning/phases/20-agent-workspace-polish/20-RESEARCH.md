# Phase 20: Agent Workspace Polish — Research

**Researched:** 2026-03-16
**Domain:** React/Next.js component visual redesign — Tailwind v4 design tokens, SSE-safe refactoring, Browser Clipboard API, sentiment/tone/priority visual treatments
**Confidence:** HIGH

---

<phase_requirements>

## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| AGENT-01 | All agent workspace components use consistent design tokens (spacing, typography, colors) matching Modern SaaS aesthetic | Design token system is already present in `globals.css` as CSS custom properties. Phase 18 establishes/finalizes these tokens; Phase 20 applies them uniformly across every component. |
| AGENT-02 | Sentiment badge displays intensity bar (0-1) and trend direction arrow (improving/stable/escalating) | `SentimentBadge` already shows label + trend icon + intensity word ("Mild/Moderate/Strong"). Upgrade adds a numeric progress bar (CSS `<progress>` or `<div style="width: {intensity*100}%">`). All data exists in `kv_cache.sentiment.intensity` and `sentiment.trend`. |
| AGENT-03 | Suggested responses show tone label (empathetic/professional/casual) and copy-to-clipboard button | `SuggestedResponses` already has tone badge and copy-to-clipboard via Browser Clipboard API. Token-system alignment is the primary work. |
| AGENT-04 | Next best actions display priority-based visual treatment (high=prominent, medium=standard, low=muted) | `NextBestActions` already uses priority dot colors and priority badge. Upgrade requires bolder treatment for high: e.g. left border accent or stronger background. |
| AGENT-05 | Conversation list rows show sentiment trend chip (improving/stable/escalating arrow) | `ConversationItem` has a `SentimentDot` (color only). Requires adding a trend arrow icon. Data: `kv_cache.sentiment.trend` must be exposed via `ConversationSummaryItem` type + API. |
| AGENT-06 | Persistent connection status indicator in assist panel header (Live/Stale/Degraded) | `DegradedBanner` only renders when status is not "live" or "idle". Requirement is a persistent chip that shows green "Live", amber "Stale", red "Degraded" at all times in the `AssistPanel` header. |
| AGENT-07 | All views have descriptive empty states with icon and guidance text | `ConversationList` has plain text empty state. `AssistPanel` idle state is plain text. Both need icon + guidance upgrade. No backend changes. |
| AGENT-08 | All async-loaded components have proper skeleton loading states (no spinners or blank spaces) | `SkeletonPanel` exists and covers the assist data region. `ConversationList` uses a spinner on initial load. Spinner must be replaced by a skeleton. All async sections audited. |

</phase_requirements>

---

## Summary

Phase 20 is a pure frontend visual polish phase. No backend changes, no new API endpoints, no schema migrations, no new npm packages. All data required by AGENT-02 through AGENT-05 already exists in `kv_cache` and flows through the existing `useAssistStream` hook — the only gap is that `ConversationSummaryItem` does not currently expose `sentiment_trend`, which requires a one-field API extension and type update.

The codebase audit reveals the agent workspace components are already partially upgraded from earlier milestones:

- `SentimentBadge` shows label, trend icon, and intensity word — AGENT-02 needs only the intensity progress bar added
- `SuggestedResponses` already has tone badge and copy-to-clipboard — AGENT-03 is alignment + polish only
- `NextBestActions` has priority colors — AGENT-04 needs bolder high-priority treatment
- `ConversationItem` has a sentiment dot — AGENT-05 needs a trend arrow added alongside it
- `SkeletonPanel` exists — AGENT-08 needs `ConversationList` spinner converted to skeleton

The most significant new work is AGENT-06 (persistent status chip) and ensuring all SSE-rendering components are refactored using the parallel `-v2` variant pattern to avoid silently breaking the `useAssistStream` rendering path.

**Primary recommendation:** Build in two waves. Wave 1: design token audit + connection status chip + empty state upgrades + skeleton coverage (no SSE risk). Wave 2: parallel `-v2` variants for `SentimentBadge`, `SuggestedResponses`, `NextBestActions`, `ConversationItem`, `AssistPanel` — switch after visual review, delete old variants. All 5 `useAssistStream` status states must be verified visually distinct after the switch.

---

## Standard Stack

### Core (all already installed — zero new packages)

| Library | Version | Purpose | Relevance to Phase 20 |
|---------|---------|---------|----------------------|
| Next.js | 16.1.6 | App router, page rendering | Component files live in `widget/components/` |
| React | 19.2.3 | Component model | All components are React Client Components (`"use client"`) |
| Tailwind CSS | v4 (via `@import "tailwindcss"`) | Utility classes, token consumption | All visual tokens consumed as `@theme inline` variables and `bg-*`/`text-*` utilities |
| shadcn/ui | v4.0.5 (via `shadcn` npm) | Card, Badge, Skeleton primitives | Already installed: `Badge`, `Card`, `Skeleton`, `CardHeader`, `CardContent` |
| lucide-react | 0.577.0 | Icons | `TrendingUp`, `Minus`, `TrendingDown`, `AlertTriangle`, `Loader2` already used |
| tw-animate-css | 1.4.0 | CSS keyframe animations | Already imported — use for pulse/spin on status dots |
| vitest + @testing-library/react | 4.1.0 / 16.3.2 | Unit tests | All component changes must have test coverage |

### Design Token System (from globals.css — HIGH confidence, verified from source)

The token system is already present in `widget/app/globals.css` as OKLCH CSS custom properties. Phase 18 may extend these; Phase 20 consumes them:

| Token | Value | Use |
|-------|-------|-----|
| `--primary` | `oklch(0.51 0.18 264)` (indigo) | Focus ring, live status, primary actions |
| `--destructive` | `oklch(0.58 0.22 27)` (red) | High-priority, degraded, frustrated |
| `--muted-foreground` | `oklch(0.55 0.015 260)` | Low-priority, placeholder text |
| `--accent` | `oklch(0.95 0.025 264)` | Hover states, selected rows |
| `--border` | `oklch(0.91 0.008 260)` | All card borders |
| `--radius` | `0.5rem` | All border radius |

**Tailwind v4 + dark: modifier caveat (Pitfall from PITFALLS.md):** Do NOT mix `dark:` class modifiers with CSS-variable-based theming. The existing components already use `dark:bg-*` and `dark:text-*` hardcoded values — these must be replaced with semantic token classes (`bg-muted`, `text-muted-foreground`) during the visual token alignment pass.

### Alternatives Considered

| Standard Approach | Alternative | Why Standard Wins |
|-------------------|-------------|-------------------|
| CSS custom property tokens | Hardcoded color classes (`bg-red-500`) | Tokens survive theme changes; hardcoded values cause drift |
| Parallel `-v2` variant during redesign | In-place modification | In-place modification can silently break SSE rendering path (documented pitfall) |
| Browser Clipboard API (`navigator.clipboard.writeText`) | Third-party clipboard library | Already in use in `SuggestedResponses`; zero new dependency |
| `<div>` progress bar with `style={{ width }}` | HTML `<progress>` element | More flexible styling with tokens; avoids browser default `<progress>` appearance resets |

**Installation:** No new packages required.

---

## Architecture Patterns

### Recommended Component File Structure (Phase 20 changes only)

```
widget/
├── components/
│   ├── AssistPanel.tsx              # Modified: add persistent status chip in header
│   ├── AssistPanelV2.tsx            # Parallel variant during redesign; replaces after review
│   ├── SentimentBadge.tsx           # Modified: add intensity progress bar
│   ├── SentimentBadgeV2.tsx         # Parallel variant
│   ├── SuggestedResponses.tsx       # Token alignment only (already functional)
│   ├── SuggestedResponsesV2.tsx     # Parallel variant if JSX restructuring needed
│   ├── NextBestActions.tsx          # Modified: bolder high-priority treatment
│   ├── NextBestActionsV2.tsx        # Parallel variant
│   ├── ConversationItem.tsx         # Modified: add trend arrow chip
│   ├── ConversationItemV2.tsx       # Parallel variant
│   ├── ConversationList.tsx         # Modified: skeleton on load, descriptive empty state
│   ├── DegradedBanner.tsx           # REPLACED by persistent ConnectionStatus chip
│   └── ConnectionStatus.tsx         # NEW: persistent Live/Stale/Degraded chip
├── lib/
│   └── types.ts                     # Add sentiment_trend to ConversationSummaryItem
└── __tests__/
    ├── AssistPanel.test.tsx          # Extended: verify all 5 status states render distinctly
    ├── SentimentBadge.test.tsx       # NEW: verify intensity bar renders
    ├── ConnectionStatus.test.tsx     # NEW: verify all 3 status states render
    ├── ConversationItem.test.tsx     # NEW: verify trend chip renders
    └── ConversationList.test.tsx     # Extended: verify skeleton on load
```

### Pattern 1: Parallel -v2 Component Variant (SSE-safe redesign)

**What:** Never modify a component in the SSE rendering path in-place. Create a `ComponentV2.tsx` alongside the existing file. Switch `AssistPanel` to import from V2 only after visual review. Delete the old file after the switch is verified.

**When to use:** Any component that `AssistPanel` renders inside the `assistData ? ... : <SkeletonPanel />` branch — specifically: `SentimentBadge`, `SuggestedResponses`, `NextBestActions`, `ConversationSummary`. Also applies to `AssistPanel` itself when adding the header status chip.

**Why:** Wrapping a component in a new container `<div>` with `overflow-hidden` can silently clip the `DegradedBanner` or status chip. The V2 approach gives a clean rollback point.

**Example:**
```typescript
// AssistPanelV2.tsx — new file, not a modification of AssistPanel.tsx
"use client";

import type { AssistState } from "@/lib/types";
import { ConnectionStatus } from "@/components/ConnectionStatus";  // NEW
import { ContextCard } from "@/components/ContextCard";
import { SentimentBadgeV2 } from "@/components/SentimentBadgeV2";  // switched to V2
// ... rest of imports

export function AssistPanelV2({ state }: { state: AssistState }) {
  const { status, contextCard, assistData } = state;

  return (
    <div className="flex flex-col h-full">
      {/* Persistent header — always visible regardless of status */}
      <div className="flex items-center justify-between px-5 py-3 border-b border-border shrink-0">
        <span className="text-sm font-semibold">AI Assist</span>
        <ConnectionStatus status={status} />
      </div>
      {/* Scrollable content area */}
      <div className="flex-1 overflow-y-auto">
        {/* ... content by status */}
      </div>
    </div>
  );
}
```

### Pattern 2: Intensity Progress Bar (AGENT-02)

**What:** A visual 0–1 scale bar showing sentiment intensity beside the label badge. Uses CSS width driven by the `intensity` float value.

**When to use:** `SentimentBadgeV2` component only.

**Example:**
```typescript
// Source: direct codebase analysis — sentiment.intensity is 0.0–1.0 float
function IntensityBar({ intensity }: { intensity: number }) {
  const widthPct = Math.round(intensity * 100);
  const colorClass =
    intensity > 0.7 ? "bg-destructive/70" :
    intensity >= 0.4 ? "bg-amber-500/70" :
    "bg-muted-foreground/40";

  return (
    <div className="flex items-center gap-1.5">
      <div className="h-1.5 w-16 rounded-full bg-muted overflow-hidden">
        <div
          className={cn("h-full rounded-full transition-all duration-300", colorClass)}
          style={{ width: `${widthPct}%` }}
          aria-label={`Intensity ${widthPct}%`}
        />
      </div>
      <span className="text-[10px] tabular-nums text-muted-foreground">{widthPct}%</span>
    </div>
  );
}
```

### Pattern 3: Persistent Connection Status Chip (AGENT-06)

**What:** A small pill in the `AssistPanel` header that shows the current SSE status at all times. Replaces the conditional `DegradedBanner` (which shows nothing when "live").

**Key constraint:** Must render for ALL 5 `useAssistStream` states: `idle`, `connecting`, `live`, `stale`, `degraded`.

**Example:**
```typescript
// Source: AssistStatus type in widget/lib/types.ts
import type { AssistStatus } from "@/lib/types";

const statusConfig: Record<AssistStatus, { label: string; dotClass: string; textClass: string }> = {
  idle:       { label: "Idle",      dotClass: "bg-muted-foreground/40", textClass: "text-muted-foreground" },
  connecting: { label: "Connecting", dotClass: "bg-amber-500 animate-pulse", textClass: "text-amber-600" },
  live:       { label: "Live",      dotClass: "bg-green-500",           textClass: "text-green-600" },
  stale:      { label: "Stale",     dotClass: "bg-amber-500",           textClass: "text-amber-600" },
  degraded:   { label: "Degraded",  dotClass: "bg-destructive",         textClass: "text-destructive" },
};

export function ConnectionStatus({ status }: { status: AssistStatus }) {
  const { label, dotClass, textClass } = statusConfig[status];
  return (
    <div className="inline-flex items-center gap-1.5 text-xs font-medium">
      <span className={cn("h-2 w-2 rounded-full shrink-0", dotClass)} />
      <span className={textClass}>{label}</span>
    </div>
  );
}
```

### Pattern 4: Trend Chip in ConversationItem (AGENT-05)

**What:** Add a trend arrow icon + label chip to each row in the conversation list. Uses the same `TrendingUp`/`Minus`/`TrendingDown` icons already imported by `SentimentBadge`.

**Data gap:** `ConversationSummaryItem` (in `lib/types.ts`) currently has `sentiment_label: string | null` but no `sentiment_trend`. This field must be added to: (1) `lib/types.ts`, (2) the FastAPI `GET /api/v1/conversations` response shape, (3) the `useConversationList` hook. All data is already in `kv_cache.sentiment.trend` per conversation — the API just doesn't expose it yet.

**One-field API change required.** No schema migration, no new endpoint.

```typescript
// ConversationItemV2.tsx — adds trend chip
import { TrendingUp, Minus, TrendingDown } from "lucide-react";

function TrendChip({ trend }: { trend: string | null }) {
  if (!trend) return null;
  const config = {
    escalating: { Icon: TrendingUp,   cls: "text-destructive" },
    stable:     { Icon: Minus,         cls: "text-muted-foreground" },
    improving:  { Icon: TrendingDown,  cls: "text-green-600" },
  }[trend] ?? null;
  if (!config) return null;
  const { Icon, cls } = config;
  return <Icon className={cn("h-3 w-3 shrink-0", cls)} aria-label={trend} />;
}
```

### Pattern 5: Descriptive Empty States (AGENT-07)

**What:** Replace plain text empty states with icon + heading + guidance text.

```typescript
// EmptyState: reusable component for AGENT-07
function EmptyState({ icon: Icon, title, description }: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-12 px-6 text-center">
      <div className="rounded-full bg-muted p-3">
        <Icon className="h-6 w-6 text-muted-foreground" />
      </div>
      <div>
        <p className="text-sm font-medium">{title}</p>
        <p className="text-xs text-muted-foreground mt-1">{description}</p>
      </div>
    </div>
  );
}
```

### Pattern 6: Skeleton on Conversation List Load (AGENT-08)

**What:** `ConversationList` currently shows a spinner (`border-t-transparent animate-spin`) while loading. Replace with skeleton rows matching `ConversationItem` shape.

```typescript
// ConversationListSkeleton — 5 placeholder rows
function ConversationListSkeleton() {
  return (
    <div className="space-y-0">
      {Array.from({ length: 5 }).map((_, i) => (
        <div key={i} className="flex items-start gap-2 px-3 py-2 border-b border-border">
          <Skeleton className="h-4 w-4 rounded-sm shrink-0 mt-0.5" />
          <div className="flex-1 space-y-1.5">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="h-3 w-full" />
          </div>
        </div>
      ))}
    </div>
  );
}
```

### Anti-Patterns to Avoid

- **Modifying SSE-rendering components in-place:** `AssistPanel`, `SentimentBadge`, `SuggestedResponses`, `NextBestActions` are all in the SSE render path. Modify via `-v2` parallel variant only. (PITFALLS.md Pitfall 4)
- **Hardcoded color classes alongside token classes:** `dark:bg-red-500/10` next to `bg-destructive` — pick one system. Token system wins.
- **Removing `DegradedBanner` without verifying all 5 states:** The new `ConnectionStatus` chip replaces `DegradedBanner`. Existing tests in `AssistPanel.test.tsx` assert `DegradedBanner` text — those tests must be updated to assert `ConnectionStatus` content instead.
- **Adding `sentiment_trend` to API without updating `ConversationSummaryItem` TypeScript type:** TypeScript will not catch the mismatch at runtime. Update `lib/types.ts` and the FastAPI response model simultaneously.
- **Priority treatment via only color:** Color alone fails accessibility. High priority must also have a structural difference (e.g., stronger font weight, left accent border) — not just a different dot color.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Copy to clipboard | Custom `document.execCommand('copy')` | `navigator.clipboard.writeText()` | Already in use in `SuggestedResponses`; modern, async, no DOM manipulation |
| Skeleton primitives | Custom `<div>` shimmer CSS | `<Skeleton>` from `@/components/ui/skeleton` | Already installed, consistent pulse animation |
| Icon set | Custom SVGs | `lucide-react` 0.577.0 | Already installed; `TrendingUp`, `Minus`, `TrendingDown`, `MessageCircle`, `AlertTriangle` all available |
| Badge primitives | Custom styled `<span>` | `<Badge>` from `@/components/ui/badge` | Already in use across all components |
| Progress bar animation | CSS `@keyframes` animation | CSS `transition-all duration-300` + `style={{ width }}` | Tailwind v4 + tw-animate-css is simpler; no custom animation needed |

**Key insight:** This phase is entirely visual. The risk is not missing a library — it is breaking what already works by restructuring JSX incorrectly.

---

## Common Pitfalls

### Pitfall 1: In-place JSX restructuring breaks DegradedBanner visibility

**What goes wrong:** Adding a wrapping `<div className="overflow-hidden">` around the content area silently clips the `DegradedBanner` / new `ConnectionStatus` chip if it's placed inside the scrollable region.

**Why it happens:** The developer restructures `AssistPanel` to add a sticky header by wrapping everything in flex-col, but forgets that the existing `DegradedBanner` is rendered inside the content area (not the header).

**How to avoid:** The new `ConnectionStatus` chip goes in the header `<div>` that is outside the scrollable `overflow-y-auto` region. The `DegradedBanner` can be retained as a secondary inline alert within the content for severe degraded status, or removed once `ConnectionStatus` provides persistent visibility. Use the `-v2` variant approach and verify all 5 states render visually before switching.

**Warning signs:** `DegradedBanner` text not visible in Vitest `screen.getByText` query after JSX restructuring.

### Pitfall 2: sentiment_trend field missing from ConversationSummaryItem

**What goes wrong:** `ConversationItem` renders correctly in static Storybook/test but trend chip is always `null` in production because the API doesn't return `sentiment_trend`.

**Why it happens:** Developer adds the TypeScript field and updates the component but forgets to extend the FastAPI `GET /api/v1/conversations` response to include `sentiment_trend` from `kv_cache`.

**How to avoid:** Update in this order: (1) FastAPI router — add `sentiment_trend` to the query joining `kv_cache`; (2) `lib/types.ts` — add `sentiment_trend: string | null`; (3) component. Test with a real conversation that has `kv_cache` data populated.

**Warning signs:** Trend chip never renders in `ConversationItem` despite component logic being correct; `console.log(item)` shows `sentiment_trend: undefined`.

### Pitfall 3: Existing AssistPanel tests fail after replacing DegradedBanner

**What goes wrong:** `AssistPanel.test.tsx` has assertions like `expect(screen.getByText("AI assist temporarily unavailable")).toBeInTheDocument()` for stale/degraded states. After replacing `DegradedBanner` with `ConnectionStatus`, these tests break.

**Why it happens:** Tests assert on the DegradedBanner's exact text string.

**How to avoid:** Update `AssistPanel.test.tsx` in the same PR as the `AssistPanelV2` switch. New assertions: `expect(screen.getByText("Stale")).toBeInTheDocument()` and `expect(screen.getByText("Degraded")).toBeInTheDocument()`.

**Warning signs:** `pnpm test` fails with "Unable to find an element with the text: AI assist temporarily unavailable".

### Pitfall 4: Tailwind v4 dark: modifier conflicts with CSS variable tokens

**What goes wrong:** Existing components use both `dark:bg-red-500/10` (hardcoded dark mode class) and `bg-destructive` (token-based). In Tailwind v4 with the `@custom-variant dark` setup in `globals.css`, these can conflict — the hardcoded dark class may override the token value.

**How to avoid:** During token alignment pass, remove all `dark:` modifier hardcoded color classes. Replace with semantic tokens: `bg-destructive/10`, `text-destructive`, `bg-muted`, `text-muted-foreground`. The `@custom-variant dark (&:is(.dark *))` in `globals.css` already handles dark mode for token-based classes.

**Warning signs:** Component looks correct in light mode but colors are wrong in dark mode; two conflicting color values applied to the same element in DevTools.

### Pitfall 5: Iframe/postMessage embedding broken by AssistPanel layout restructuring

**What goes wrong:** The widget is embedded in Chatwoot as an iframe Dashboard App. The `useAssistStream` hook has two modes: postMessage mode (`conversationId === undefined`) and controlled prop mode. If `AssistPanelV2` changes the layout dimensions or adds a fixed header that overflows the iframe viewport, the Chatwoot embedding context breaks.

**How to avoid:** After switching to `AssistPanelV2`, verify the widget still functions in iframe mode. The postMessage path (`window.addEventListener("message", handleMessage)` in Effect 1 of `useAssistStream`) must not be touched. Verify by loading `widget/app/page.tsx` (the iframe entry point, not `dashboard/page.tsx`) in a test context.

**Warning signs:** Widget shows blank or layout overflow in Chatwoot iframe; `screen.getByTestId("sentiment-badge")` passes in unit tests but widget doesn't render in Chatwoot Dashboard App context.

---

## Code Examples

### Current SentimentBadge (what exists — do not modify in-place)

```typescript
// Source: widget/components/SentimentBadge.tsx (verified from source)
// Currently: shows label + trend icon + intensity word ("Mild/Moderate/Strong")
// AGENT-02 upgrade needed: add numeric intensity progress bar
export function SentimentBadge({ sentiment, stale }: SentimentBadgeProps) {
  // ... renders badge with label, Icon, intensityLabel(sentiment.intensity)
  // Missing: visual 0-1 intensity bar
}
```

### SentimentBadgeV2 target pattern (what to build)

```typescript
// Source: based on direct codebase analysis of existing component + types.ts
export function SentimentBadgeV2({ sentiment, stale }: SentimentBadgeProps) {
  const colorClass = labelColors[sentiment.label];
  const Icon = TrendIcon[sentiment.trend];

  return (
    <div className={cn("flex flex-col gap-1.5", stale && "opacity-60")} data-testid="sentiment-badge">
      <div className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium",
        colorClass
      )}>
        <span className="capitalize">{sentiment.label}</span>
        <Icon className={cn("h-3 w-3", sentiment.trend === "escalating" && "animate-pulse")} />
      </div>
      {/* AGENT-02: intensity bar */}
      <div className="flex items-center gap-1.5 pl-1">
        <div className="h-1.5 w-20 rounded-full bg-muted overflow-hidden">
          <div
            className="h-full rounded-full bg-primary/60 transition-all duration-500"
            style={{ width: `${Math.round(sentiment.intensity * 100)}%` }}
          />
        </div>
        <span className="text-[10px] tabular-nums text-muted-foreground">
          {Math.round(sentiment.intensity * 100)}%
        </span>
      </div>
    </div>
  );
}
```

### ConversationSummaryItem type extension (AGENT-05 prerequisite)

```typescript
// Source: widget/lib/types.ts — current definition
export interface ConversationSummaryItem {
  conversation_id: string;
  contact_name: string;
  channel: string;
  sentiment_label: string | null;
  last_message_preview: string;
  last_activity: string;
  // ADD:
  sentiment_trend: "escalating" | "stable" | "improving" | null;  // from kv_cache
}
```

### High-priority NextBestAction visual treatment (AGENT-04)

```typescript
// Source: widget/components/NextBestActions.tsx — current: dot color only
// Upgrade: high priority gets accent left border + stronger background
const priorityCardStyles: Record<NextBestAction["priority"], string> = {
  high: "border-l-4 border-l-destructive bg-destructive/5",   // prominent
  medium: "border-l-4 border-l-amber-500 bg-transparent",    // standard
  low: "border-l border-muted-foreground/30 bg-transparent opacity-70",  // muted
};
```

---

## State of the Art

| Old Approach | Current Approach | Impact for Phase 20 |
|--------------|------------------|---------------------|
| `DegradedBanner` hidden when "live" | Persistent `ConnectionStatus` chip (always visible) | Replaces `DegradedBanner`; requires test updates |
| `SentimentDot` color-only in ConversationItem | Trend chip with directional arrow + color | `ConversationSummaryItem` type extension needed |
| Intensity shown as word ("Mild/Moderate/Strong") | Numeric bar 0–100% + word label | Additive: no breaking change to badge shape |
| Spinner on ConversationList load | Skeleton rows matching ConversationItem shape | Replace loading branch in `ConversationList` |
| Plain text empty states | Icon + heading + guidance text | `EmptyState` shared component |

**Deprecated patterns to remove:**
- `dark:bg-*` hardcoded color classes in components: replaced by semantic token utilities
- `intensityLabel()` word function in `SentimentBadge`: keep alongside bar, or replace with numeric % — product decision; keep both for now
- Spinner (`border-t-transparent animate-spin`) in `ConversationList`: remove, replace with skeleton

---

## Open Questions

1. **Does DegradedBanner stay or get fully removed?**
   - What we know: `DegradedBanner` currently renders only for `connecting`, `stale`, `degraded`. The new `ConnectionStatus` chip covers those states persistently.
   - What's unclear: Should `DegradedBanner` remain as a secondary inline alert for `degraded` state specifically (more visible warning), or should `ConnectionStatus` alone suffice?
   - Recommendation: Retain `DegradedBanner` for `degraded` state only (it's a more prominent alert). `ConnectionStatus` provides persistent ambient status. Update tests accordingly.

2. **Does Phase 18 add new tokens before Phase 20 runs?**
   - What we know: Phase 18 establishes the design token system and manager shell. The token variables already exist in `globals.css` from an earlier phase. Phase 18 may add agent-workspace-specific tokens.
   - What's unclear: Whether Phase 18 adds new CSS variables that Phase 20 components should consume.
   - Recommendation: Phase 20 planning should treat the current `globals.css` tokens as the baseline and note that Phase 18 output may extend this file. Phase 20 tasks should read `globals.css` at start of implementation to pick up any new tokens from Phase 18.

3. **One-field API extension for sentiment_trend in conversation list**
   - What we know: `kv_cache` stores `sentiment.trend` per conversation. `GET /api/v1/conversations` does not expose it.
   - What's unclear: Does the FastAPI router join `kv_cache` already, or is it a separate query?
   - Recommendation: Phase 20 Wave 1 task should investigate `fastapi/routers/conversations.py` and determine the minimal change to expose `sentiment_trend`. This is backend work within Phase 20 — one field, no schema change.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | vitest 4.1.0 + @testing-library/react 16.3.2 |
| Config file | `widget/vitest.config.mts` |
| Quick run command | `cd widget && pnpm test -- --reporter=verbose` |
| Full suite command | `cd widget && pnpm test` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| AGENT-01 | Design tokens applied — no hardcoded color classes in redesigned components | unit (snapshot or className assertion) | `pnpm test -- --reporter=verbose` | ❌ Wave 0 — add to component tests |
| AGENT-02 | Intensity bar renders with correct width % | unit | `pnpm test` | ❌ Wave 0 — `SentimentBadge.test.tsx` |
| AGENT-02 | Trend arrow icon present in SentimentBadge | unit | `pnpm test` | ✅ implicit in `AssistPanel.test.tsx` via data-testid |
| AGENT-03 | Tone badge rendered for each response | unit | `pnpm test` | ✅ `SuggestedResponses.test.tsx` exists (partial) |
| AGENT-03 | Copy-to-clipboard triggers navigator.clipboard.writeText | unit | `pnpm test` | ✅ `SuggestedResponses.test.tsx` |
| AGENT-04 | High priority card has distinct CSS class (border-l-4 or bg-destructive/5) | unit | `pnpm test` | ❌ Wave 0 — `NextBestActions.test.tsx` |
| AGENT-05 | Trend chip renders in ConversationItem when sentiment_trend provided | unit | `pnpm test` | ❌ Wave 0 — `ConversationItem.test.tsx` |
| AGENT-06 | ConnectionStatus renders "Live" text when status="live" | unit | `pnpm test` | ❌ Wave 0 — `ConnectionStatus.test.tsx` |
| AGENT-06 | ConnectionStatus renders "Stale" text when status="stale" | unit | `pnpm test` | ❌ Wave 0 — `ConnectionStatus.test.tsx` |
| AGENT-06 | ConnectionStatus renders "Degraded" text when status="degraded" | unit | `pnpm test` | ❌ Wave 0 — `ConnectionStatus.test.tsx` |
| AGENT-06 | AssistPanel header shows ConnectionStatus at all times (all 5 states) | unit | `pnpm test` | ❌ Wave 0 — extend `AssistPanel.test.tsx` |
| AGENT-07 | ConversationList shows icon + title text when empty | unit | `pnpm test` | ✅ `ConversationList.test.tsx` (text assertion — needs icon assertion added) |
| AGENT-07 | AssistPanel idle state shows icon + guidance | unit | `pnpm test` | ✅ `AssistPanel.test.tsx` (text "Select a conversation" — needs icon assertion) |
| AGENT-08 | ConversationList shows skeleton (not spinner) during loading | unit | `pnpm test` | ✅ `ConversationList.test.tsx` — spinner assertion must be flipped to skeleton |
| AGENT-08 | AssistPanel connecting state shows SkeletonPanel | unit | `pnpm test` | ✅ `AssistPanel.test.tsx` (skeleton-panel data-testid) |

### Sampling Rate

- **Per task commit:** `cd /Users/tindang/workspaces/tts/ai-context/widget && pnpm test`
- **Per wave merge:** `cd /Users/tindang/workspaces/tts/ai-context/widget && pnpm test && pnpm lint && pnpm build`
- **Phase gate:** Full suite green + no TypeScript errors (`pnpm build`) before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `widget/__tests__/SentimentBadge.test.tsx` — covers AGENT-02 (intensity bar render, width %, trend icon)
- [ ] `widget/__tests__/ConnectionStatus.test.tsx` — covers AGENT-06 (all 5 status states render correct text + dot)
- [ ] `widget/__tests__/NextBestActions.test.tsx` — covers AGENT-04 (high priority card class distinction)
- [ ] `widget/__tests__/ConversationItem.test.tsx` — covers AGENT-05 (trend chip render when `sentiment_trend` provided)
- [ ] Update `widget/__tests__/AssistPanel.test.tsx` — replace `DegradedBanner` text assertions with `ConnectionStatus` text assertions; add test for all 5 status states showing ConnectionStatus
- [ ] Update `widget/__tests__/ConversationList.test.tsx` — flip spinner assertion to skeleton assertion for loading state

---

## Sources

### Primary (HIGH confidence)

- Direct codebase inspection — all agent workspace components read from source:
  - `widget/components/SentimentBadge.tsx` — intensity word shown, bar missing
  - `widget/components/SuggestedResponses.tsx` — tone + copy already implemented
  - `widget/components/NextBestActions.tsx` — priority dot colors only, no structural differentiation
  - `widget/components/ConversationItem.tsx` — `SentimentDot` exists, trend arrow absent
  - `widget/components/AssistPanel.tsx` — `DegradedBanner` conditional, no persistent status chip
  - `widget/components/ConversationList.tsx` — spinner on load, plain text empty state
  - `widget/components/DegradedBanner.tsx` — renders only for non-live/non-idle states
  - `widget/components/SkeletonPanel.tsx` — covers assist data region only
  - `widget/hooks/useAssistStream.ts` — 5 states: idle, connecting, live, stale, degraded confirmed
  - `widget/lib/types.ts` — `AssistStatus`, `SentimentResult`, `ConversationSummaryItem` verified
  - `widget/app/globals.css` — full token system verified, OKLCH variables, sidebar tokens
  - `widget/__tests__/AssistPanel.test.tsx` — existing test assertions documented
  - `widget/vitest.config.mts` — test framework confirmed: vitest 4.1.0 + jsdom
  - `widget/package.json` — all installed dependencies verified
- `.planning/research/PITFALLS.md` — Pitfall 4 (parallel -v2 variants), Pitfall 6 (dark: modifier conflict) cited
- `.planning/research/SUMMARY.md` — Phase 5 (agent polish) rationale and pitfall references
- `.planning/research/FEATURES.md` — agent workspace feature dependency graph verified
- `.planning/REQUIREMENTS.md` — AGENT-01 through AGENT-08 definitions

### Secondary (MEDIUM confidence)

- `.planning/research/ARCHITECTURE.md` — agent workspace "visual polish only; no structural changes" confirmed; no backend changes noted for Phase 20 except one-field API extension for sentiment_trend
- Tailwind v4 `dark:` modifier conflict (PITFALLS.md citing tailwindlabs/tailwindcss discussion #16517)

---

## Metadata

**Confidence breakdown:**

- Standard stack: HIGH — verified from `package.json`, `globals.css`, all component source files
- Architecture patterns: HIGH — derived from direct source inspection + existing pitfall documentation
- Pitfalls: HIGH — two pitfalls (Pitfall 4, Pitfall 6 from PITFALLS.md) are directly documented; remainder derived from component source analysis
- Test infrastructure: HIGH — `vitest.config.mts` and all `__tests__/` files verified from source

**Research date:** 2026-03-16
**Valid until:** 2026-04-16 (stable stack; no fast-moving dependencies)

**Critical implementation constraint from STATE.md:**
> Phase 20: SSE-rendering components must use parallel -v2 variants during visual redesign — never modify in-place
> Phase 20: All 5 useAssistStream states (idle, connecting, live, stale, degraded) must render visually distinctly after redesign
