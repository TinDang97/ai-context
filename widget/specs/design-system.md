# AI Context Dashboard -- Design System Specification

**Version**: 1.0.0
**Date**: 2026-03-14
**Status**: Proposed

---

## 1. Design Brief

AI Context is an AI-powered customer intelligence dashboard used by enterprise support agents and managers. The redesign transforms it from a default-styled prototype into a premium internal tool on the level of Linear, Vercel Dashboard, or Intercom's agent workspace. The design must communicate **trust**, **clarity**, and **speed** -- the three things a support agent needs from their tools during high-pressure interactions.

---

## 2. Persona Summary

### Primary: Support Agent ("Alex")
- **Role**: Tier 1-2 customer support agent handling 40-60 conversations/day
- **Environment**: Desktop, typically 1440px+ display, often dual-monitor, 8-hour shifts
- **Goals**: Resolve tickets fast, sound knowledgeable, reduce cognitive load between conversations
- **Pain points**: Too many tabs, slow context switching, copy-paste friction, information overload
- **Tech comfort**: Moderate -- uses Intercom/Zendesk daily, not a developer
- **Emotional needs**: Feel confident and supported by AI, not overwhelmed or surveilled

### Secondary: Support Manager ("Morgan")
- **Role**: Team lead reviewing team performance and sentiment trends
- **Environment**: Desktop, brief 5-10 minute check-ins, weekly deep dives
- **Goals**: Spot escalations early, understand sentiment trends, allocate resources
- **Pain points**: Stale data, charts that don't communicate quickly
- **Emotional needs**: Feel in control, informed at a glance

---

## 3. Mood & Personality Profile

### Brand Personality Spectrum

| Axis                    | Rating | Direction         |
|-------------------------|--------|-------------------|
| Playful -- Serious      | 7/10   | Serious           |
| Minimal -- Rich         | 3/10   | Minimal           |
| Warm -- Cool            | 4/10   | Slightly cool     |
| Organic -- Geometric    | 7/10   | Geometric         |
| Bold -- Subtle          | 4/10   | Slightly subtle   |
| Modern -- Classic       | 8/10   | Modern            |
| Energetic -- Calm       | 6/10   | Slightly calm     |

### Emotional Keywords
**Focused, Trustworthy, Efficient, Intelligent, Calm**

### Design References
- **Linear**: Dense information, keyboard-first, monochrome with accent, minimal chrome
- **Vercel Dashboard**: Clean cards, generous whitespace, data-forward, excellent dark mode
- **Raycast**: Compact panels, high contrast, utility-focused
- **Intercom Inbox**: Sidebar+main split, conversation-centric, real-time updates

---

## 4. Design Tokens

### 4.1 Color System

The palette uses a refined indigo-blue as the primary accent -- conveying intelligence and trust without the coldness of pure blue or the aggression of saturated indigo. All tokens are expressed in OKLCH for perceptual uniformity (matching shadcn v4 conventions).

#### Light Mode

```css
:root {
  /* --- Backgrounds --- */
  --background: oklch(0.99 0.002 260);          /* #FAFBFE - faint blue-white */
  --foreground: oklch(0.13 0.02 260);           /* Near-black with blue undertone */

  /* --- Cards & Surfaces --- */
  --card: oklch(1 0 0);                         /* Pure white cards */
  --card-foreground: oklch(0.13 0.02 260);
  --popover: oklch(1 0 0);
  --popover-foreground: oklch(0.13 0.02 260);

  /* --- Primary: Indigo-600 --- */
  --primary: oklch(0.51 0.18 264);              /* #4F46E5 -- trust, intelligence */
  --primary-foreground: oklch(0.99 0 0);        /* White on primary */

  /* --- Secondary: Slate-100 --- */
  --secondary: oklch(0.96 0.005 260);           /* Light blue-gray surfaces */
  --secondary-foreground: oklch(0.30 0.02 260);

  /* --- Muted: Slate-50/400 --- */
  --muted: oklch(0.96 0.005 260);
  --muted-foreground: oklch(0.55 0.015 260);    /* De-emphasized text */

  /* --- Accent: Very light indigo tint --- */
  --accent: oklch(0.95 0.025 264);              /* Indigo-50 for hover/selected states */
  --accent-foreground: oklch(0.30 0.06 264);

  /* --- Destructive --- */
  --destructive: oklch(0.58 0.22 27);           /* Red-600 */

  /* --- Borders & Inputs --- */
  --border: oklch(0.91 0.008 260);              /* Subtle blue-gray border */
  --input: oklch(0.91 0.008 260);
  --ring: oklch(0.51 0.18 264);                 /* Matches primary for focus rings */

  /* --- Semantic Colors (custom additions) --- */
  --success: oklch(0.60 0.16 145);              /* Green-600 */
  --success-foreground: oklch(0.99 0 0);
  --warning: oklch(0.75 0.16 75);               /* Amber-500 */
  --warning-foreground: oklch(0.25 0.05 75);
  --info: oklch(0.60 0.14 240);                 /* Blue-600 */
  --info-foreground: oklch(0.99 0 0);

  /* --- Sentiment-specific (semantic, used in badges & dots) --- */
  --sentiment-positive: oklch(0.60 0.16 145);   /* Green-600 */
  --sentiment-neutral: oklch(0.75 0.16 85);     /* Yellow-600 */
  --sentiment-negative: oklch(0.65 0.18 45);    /* Orange-600 */
  --sentiment-frustrated: oklch(0.58 0.22 27);  /* Red-600 */

  /* --- Chart Colors (5-color palette, perceptually distinct) --- */
  --chart-1: oklch(0.51 0.18 264);              /* Indigo (primary) */
  --chart-2: oklch(0.65 0.16 175);              /* Teal */
  --chart-3: oklch(0.75 0.15 85);               /* Amber */
  --chart-4: oklch(0.60 0.18 320);              /* Violet */
  --chart-5: oklch(0.55 0.14 30);               /* Coral */

  /* --- Radius --- */
  --radius: 0.5rem;                             /* 8px base, yielding 6px cards, 4.8px sm */

  /* --- Sidebar --- */
  --sidebar: oklch(0.98 0.004 260);             /* Slightly tinted background */
  --sidebar-foreground: oklch(0.13 0.02 260);
  --sidebar-primary: oklch(0.51 0.18 264);
  --sidebar-primary-foreground: oklch(0.99 0 0);
  --sidebar-accent: oklch(0.95 0.025 264);
  --sidebar-accent-foreground: oklch(0.30 0.06 264);
  --sidebar-border: oklch(0.91 0.008 260);
  --sidebar-ring: oklch(0.51 0.18 264);
}
```

#### Dark Mode

```css
.dark {
  --background: oklch(0.14 0.015 260);          /* Deep blue-black */
  --foreground: oklch(0.96 0.005 260);

  --card: oklch(0.18 0.015 260);                /* Elevated surface */
  --card-foreground: oklch(0.96 0.005 260);
  --popover: oklch(0.18 0.015 260);
  --popover-foreground: oklch(0.96 0.005 260);

  --primary: oklch(0.70 0.15 264);              /* Lighter indigo for dark bg */
  --primary-foreground: oklch(0.14 0.015 260);

  --secondary: oklch(0.22 0.015 260);
  --secondary-foreground: oklch(0.96 0.005 260);

  --muted: oklch(0.22 0.015 260);
  --muted-foreground: oklch(0.63 0.01 260);

  --accent: oklch(0.24 0.03 264);
  --accent-foreground: oklch(0.90 0.08 264);

  --destructive: oklch(0.70 0.19 22);

  --border: oklch(0.27 0.015 260);
  --input: oklch(0.27 0.015 260);
  --ring: oklch(0.70 0.15 264);

  --success: oklch(0.72 0.15 145);
  --warning: oklch(0.80 0.14 75);
  --warning-foreground: oklch(0.20 0.04 75);
  --info: oklch(0.72 0.14 240);

  --sentiment-positive: oklch(0.72 0.15 145);
  --sentiment-neutral: oklch(0.80 0.14 85);
  --sentiment-negative: oklch(0.72 0.16 45);
  --sentiment-frustrated: oklch(0.70 0.19 22);

  --chart-1: oklch(0.70 0.15 264);
  --chart-2: oklch(0.72 0.14 175);
  --chart-3: oklch(0.80 0.14 85);
  --chart-4: oklch(0.72 0.15 320);
  --chart-5: oklch(0.68 0.14 30);

  --sidebar: oklch(0.16 0.015 260);
  --sidebar-foreground: oklch(0.96 0.005 260);
  --sidebar-primary: oklch(0.70 0.15 264);
  --sidebar-primary-foreground: oklch(0.14 0.015 260);
  --sidebar-accent: oklch(0.24 0.03 264);
  --sidebar-accent-foreground: oklch(0.90 0.08 264);
  --sidebar-border: oklch(0.27 0.015 260);
  --sidebar-ring: oklch(0.70 0.15 264);
}
```

#### Color Rationale

| Token | Rationale |
|-------|-----------|
| `--primary` (indigo) | Indigo conveys intelligence, trust, and sophistication. It differentiates from the typical SaaS blue while maintaining professionalism. |
| `--background` (blue-white) | A barely-perceptible blue tint reduces sterility of pure white, making extended use more comfortable. |
| `--border` (blue-gray) | Consistent blue undertone unifies the palette; borders fade into background rather than fighting for attention. |
| Sentiment colors | Traffic-light convention (green/yellow/orange/red) is universal and requires zero learning. |
| Chart palette | Five perceptually distinct hues spaced across the OKLCH hue wheel, usable by colorblind users (lightness differentiation). |

### 4.2 Typography System

Keep the existing Geist font family -- it is a premium, engineering-grade sans-serif from Vercel with excellent legibility at small sizes (critical for dense agent UIs). Geist Mono for code/IDs.

```css
/* Already configured in layout.tsx */
--font-sans: 'Geist', system-ui, -apple-system, sans-serif;
--font-mono: 'Geist Mono', 'SF Mono', 'Fira Code', monospace;
```

#### Type Scale (modular, 1.2 ratio base)

| Token          | Size   | Weight | Line Height | Letter Spacing | Usage |
|----------------|--------|--------|-------------|----------------|-------|
| `text-2xl`     | 24px   | 700    | 1.25        | -0.025em       | Page titles (rare) |
| `text-xl`      | 20px   | 600    | 1.3         | -0.02em        | Section headers |
| `text-lg`      | 18px   | 600    | 1.35        | -0.015em       | Card titles |
| `text-base`    | 16px   | 400    | 1.5         | -0.01em        | Body text (analytics descriptions) |
| `text-sm`      | 14px   | 400    | 1.5         | -0.006em       | Primary UI text (agent panel) |
| `text-xs`      | 12px   | 400/500| 1.5         | 0              | Captions, timestamps, metadata |
| `text-[11px]`  | 11px   | 500    | 1.4         | 0.01em         | Badges, overlines, micro-labels |

**Key decisions**:
- `text-sm` (14px) is the **default reading size** for the agent panel. Support agents scan dozens of suggestions per hour; 14px is the optimal balance of density and readability.
- Negative letter-spacing on headings tightens Geist's natural spacing for a polished, modern feel.
- Body line-height of 1.5 ensures comfortable reading of AI-generated suggestion text (variable length).

### 4.3 Spacing & Layout

#### Base Grid: 4px

All spacing values are multiples of 4px. Tailwind's default scale maps naturally (1 = 4px, 2 = 8px, etc.).

#### Spacing Scale

| Token | Value | Usage |
|-------|-------|-------|
| `gap-1` / `p-1` | 4px | Tight internal spacing (badge padding, icon gaps) |
| `gap-1.5` | 6px | Badge-to-text gap |
| `gap-2` / `p-2` | 8px | Compact card internal padding, list item gaps |
| `gap-3` / `p-3` | 12px | Card body padding (compact cards) |
| `gap-4` / `p-4` | 16px | Standard card padding, section gaps |
| `gap-5` / `p-5` | 20px | Panel padding |
| `gap-6` / `p-6` | 24px | Section-to-section spacing |
| `gap-8` / `p-8` | 32px | Major layout sections |

#### Layout Grid

```
+------------------+-------------------------------------------+
|  Conversation    |          Main Content Area                |
|  List (sidebar)  |                                           |
|  w-80 (320px)    |  flex-1 (fills remaining)                |
|  fixed width     |                                           |
|  border-r        |  p-5 inner padding                        |
|                  |  max-w-3xl for agent panel content         |
|                  |  full-width for manager analytics          |
+------------------+-------------------------------------------+
```

- **Conversation sidebar**: Fixed `w-80` (320px) -- wide enough for contact name + preview, narrow enough to not dominate
- **NavBar**: Fixed `h-14` (56px) -- current height is correct
- **Agent panel content**: `max-w-3xl` (768px) centered -- prevents uncomfortable line lengths in suggested responses
- **Manager analytics**: Full width with `max-w-6xl` (1152px) for charts

#### Border Radius Tokens

| Token | Value | Usage |
|-------|-------|-------|
| `rounded-sm` | 4.8px | Small badges |
| `rounded-md` | 6.4px | Buttons, inputs |
| `rounded-lg` | 8px | Cards, panels |
| `rounded-xl` | 11.2px | Modals, overlays |
| `rounded-full` | 9999px | Sentiment dots, pill badges, avatars |

---

## 5. Component Specifications

### 5.1 NavBar

**Current issues**: Plain text logo, bare `<button>` elements for view toggle, no visual hierarchy.

**Redesigned structure**:

```
[Logo Mark] AI Context          [Agent | Manager]  [? Help] [Avatar]
```

- **Container**: `h-14 border-b border-border bg-card/80 backdrop-blur-sm` -- frosted glass effect anchors the header as a persistent UI layer
- **Logo**: `text-base font-semibold tracking-tight` with a small 20x20 SVG mark (geometric brain/circuit icon)
- **View Toggle**: Use shadcn `Tabs` component (from @base-ui or custom) with `TabsList` styling:
  - Container: `bg-muted rounded-lg p-0.5`
  - Active tab: `bg-card text-foreground shadow-sm rounded-md`
  - Inactive tab: `text-muted-foreground hover:text-foreground`
  - This replaces the current bare buttons with a proper segmented control pattern
- **Right section**: Ghost icon buttons for help/settings, user avatar (circle, 32px)

**shadcn components**: Custom `Tabs`-style toggle (build with `<div role="tablist">` + `aria-selected`), `Button` (ghost variant), `Avatar` (future)

### 5.2 Conversation List (Sidebar)

**Current issues**: No visual differentiation between items beyond basic text, no header, no search.

**Redesigned structure**:

```
+------------------------------+
| Conversations          [24]  |  <-- Header with count badge
| [Search input.............]  |  <-- Filter/search
|------------------------------|
| [#] Jane Doe          2:34p |  <-- Selected row (accent bg)
|     "Thanks for the help..." |
|------------------------------|
| [#] Bob Smith     [!]  1:12p|  <-- Frustrated sentiment = red dot
|     "This is the third..."   |
+------------------------------+
```

- **Container**: `w-80 h-full border-r border-border bg-card flex flex-col`
- **Header**: `px-4 py-3 border-b border-border` with "Conversations" label + Badge showing count
- **Search** (future): `Input` with search icon, `mx-3 my-2`
- **List items**: Restyle `ConversationItem`:
  - Default: `px-3 py-2.5 hover:bg-accent/50 transition-colors duration-100`
  - Selected: `bg-accent border-l-2 border-l-primary` -- left accent border is a strong affordance used by Linear/Slack
  - Remove bottom border between items; use spacing instead (`gap-0.5` between items or subtle separator `border-b border-border/50`)
  - Contact name: `text-sm font-medium text-foreground`
  - Preview: `text-xs text-muted-foreground truncate`
  - Timestamp: `text-[11px] text-muted-foreground tabular-nums` -- right-aligned
  - Sentiment dot: Keep, but use `--sentiment-*` tokens

**shadcn components**: `Badge` (for count), `Input` (for search, future)

### 5.3 AssistPanel (Agent View)

**Current issues**: All cards stacked vertically with equal visual weight. No section labels. No clear information hierarchy. Everything competes for attention.

**Redesigned structure** (information hierarchy, top to bottom):

```
+-------------------------------------------------+
| [DegradedBanner -- if applicable]               |
|-------------------------------------------------|
| CUSTOMER CONTEXT                                |  <-- Section label
| +-----------+----------------------------------+|
| | JD (avatar) | Jane Doe        [VIP Badge]   ||  <-- ContextCard
| |             | 3 previous interactions         ||
| |             | "Billing dispute from Jan..."   ||
| +-----------+----------------------------------+|
|-------------------------------------------------|
| CURRENT SENTIMENT                               |
| [Positive ^improving] -- [Emotion Journey dots] |
|-------------------------------------------------|
| SUGGESTED RESPONSES                   3 options |
| +----------------------------------------------+|
| | "I understand your frustration..."    [Copy] ||  <-- Hover reveals copy
| | empathetic | confidence: 92%                 ||
| +----------------------------------------------+|
| +----------------------------------------------+|
| | "Let me check your account..."        [Copy] ||
| | professional | confidence: 88%               ||
| +----------------------------------------------+|
|-------------------------------------------------|
| RECOMMENDED ACTIONS                             |
| [!] Escalate to billing team          [high]   |
|     Customer has waited >48hrs                  |
| [ ] Send follow-up survey             [low]    |
|-------------------------------------------------|
| CONVERSATION SUMMARY                            |
| * Customer reported billing discrepancy         |
| * Agent verified charges were correct           |
| * Customer requesting manager callback          |
+-------------------------------------------------+
```

**Key changes**:
1. **Section labels**: Add uppercase tracking-wide section labels (`text-[11px] font-semibold uppercase tracking-wider text-muted-foreground mb-2`) above each logical group
2. **Content width constraint**: `max-w-3xl mx-auto` on the scrollable content area
3. **Padding**: `p-5` for breathing room (up from `p-4`)
4. **Section spacing**: `gap-6` between major sections (up from `gap-4`)
5. **Scroll area**: The panel should scroll independently from the sidebar

**shadcn components**: `Card`, `Badge`, `Skeleton`, `Button` (for copy actions)

### 5.4 ContextCard

**Current issues**: Generic card styling, no avatar placeholder, channel history is a plain list.

**Redesigned specifications**:

- **Container**: `Card` with default shadow (`shadow-sm`)
- **Header row**: Flex with initials avatar (40px circle, `bg-primary/10 text-primary`), name (`text-base font-semibold`), and tier badge
- **Tier badge colors**:
  - VIP: `bg-primary/10 text-primary border-primary/20` (indigo tint)
  - Returning: `bg-secondary text-secondary-foreground`
  - New: `border border-border text-muted-foreground` (outline)
- **Past issue summary**: `text-sm text-muted-foreground leading-relaxed` -- limit to 2 lines with `line-clamp-2`
- **Channel history**: Horizontal row of small badges (`text-[11px]`) or omit from the main view and show in a tooltip/expandable section to reduce noise
- **Stale state**: `opacity-60` stays, but add a small `(stale)` text indicator beside the card title rather than a separate badge

### 5.5 SentimentBadge

**Current issues**: Hardcoded Tailwind colors (green-100, etc.) that don't respond to dark mode.

**Redesigned specifications**:

- Use `--sentiment-*` CSS custom properties defined above
- Badge structure: `inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium`
- Background: 10% opacity of the sentiment color (use `bg-[oklch(var(--sentiment-X)_/_0.1)]` pattern or define explicit bg tokens)
- Practical approach for Tailwind: Define explicit classes:
  ```
  positive: bg-green-50 text-green-700 dark:bg-green-500/10 dark:text-green-400
  neutral:  bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-400
  negative: bg-orange-50 text-orange-700 dark:bg-orange-500/10 dark:text-orange-400
  frustrated: bg-red-50 text-red-700 dark:bg-red-500/10 dark:text-red-400
  ```
- Trend arrow: Use Lucide icons (`TrendingUp`, `Minus`, `TrendingDown`) instead of text arrows
- Add a subtle pulse animation for "escalating" trend: `animate-pulse` on the trend icon only

### 5.6 SuggestedResponses

**Current issues**: Cards are click-to-copy but this isn't discoverable. No confidence indicator. Equal visual weight for all suggestions.

**Redesigned specifications**:

- **Container**: Replace individual `Card` wrappers with a single section card containing response rows
- **Section header**: "Suggested Responses" with count badge
- **Response row**: `rounded-lg border border-border p-3 hover:bg-accent/50 hover:border-primary/20 transition-all duration-150 cursor-pointer group`
- **Response text**: `text-sm leading-relaxed`
- **Tone badge**: Small pill badge with tone-specific colors:
  - empathetic: `bg-violet-50 text-violet-700 dark:bg-violet-500/10 dark:text-violet-400`
  - professional: `bg-blue-50 text-blue-700 dark:bg-blue-500/10 dark:text-blue-400`
  - casual: `bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-400`
- **Copy button**: Hidden by default, appears on hover: `opacity-0 group-hover:opacity-100 transition-opacity`
  - Use shadcn `Button` ghost variant with `Copy` / `Check` icon (Lucide)
  - Copied state: Show `Check` icon with `text-success` for 1.5s
- **Confidence indicator**: Thin progress bar below each response (`h-0.5 bg-primary/20` with fill `bg-primary`) or omit if too noisy -- confidence is more useful for sorting (show highest first)
- **First response**: Optionally add a subtle `ring-1 ring-primary/20` to indicate the AI's top pick

### 5.7 NextBestActions

**Current issues**: Decent structure, but priority badges use destructive red for "high" which creates false alarm fatigue.

**Redesigned specifications**:

- **Priority badges**:
  - high: `bg-orange-50 text-orange-700 border-orange-200` (urgent but not destructive)
  - medium: `bg-blue-50 text-blue-700 border-blue-200`
  - low: `bg-muted text-muted-foreground`
- **Action text**: `text-sm font-medium`
- **Reason text**: `text-xs text-muted-foreground mt-0.5`
- **Layout**: Each action item gets a left-side priority indicator (colored dot or bar) instead of badge to save horizontal space:
  - `before:content-[''] before:absolute before:left-0 before:top-2 before:h-2 before:w-2 before:rounded-full` with priority color

### 5.8 ConversationSummary

**Current issues**: Plain bullet list lacks scannability.

**Redesigned specifications**:

- Keep the bullet list pattern (it works)
- Replace custom CSS dots with Lucide `Minus` or `ChevronRight` icons (`h-3 w-3 text-muted-foreground mt-1`)
- Add alternating subtle background on every other item for scannability: `even:bg-muted/30 rounded-sm px-2 py-1`
- Or keep simple bullets but add `text-sm leading-relaxed` for comfortable reading

### 5.9 ManagerAnalytics

**Current issues**: Bare buttons for range selection, charts lack visual container, no KPI summary cards.

**Redesigned structure**:

```
+-------+-------+-------+-------+
| Total |  Avg  | Top   | Escal.|  <-- KPI summary cards (future)
| Convos| CSAT  | Chan. | Rate  |
+-------+-------+-------+-------+

[Last 7 days] [Last 30 days]        <-- Segmented control (matches NavBar)

+-----------------------------------+
| Conversation Volume by Channel    |  <-- Card-wrapped chart
| [stacked bar chart]               |
+-----------------------------------+

+-----------------------------------+
| Sentiment Trend                   |
| [stacked bar chart]               |
+-----------------------------------+
```

- **Range selector**: Same segmented control pattern as NavBar view toggle
- **Chart containers**: Wrap each chart in a `Card` with `CardHeader` (title) + `CardContent` (chart)
- **Chart colors**: Use the `--chart-*` tokens defined above
- **Chart styling**: Remove grid lines (`CartesianGrid` vertical=false is good, consider removing horizontal too for cleaner look), use rounded bar corners
- **KPI cards** (future): 4-column grid of `Card` components showing key metrics

### 5.10 DegradedBanner

**Current issues**: Hardcoded amber colors.

**Redesigned specifications**:

- Use `--warning` token: `bg-warning/10 border-warning/30 text-warning-foreground`
- Practical Tailwind: `bg-amber-50 border border-amber-200 text-amber-800 dark:bg-amber-500/10 dark:border-amber-500/20 dark:text-amber-300`
- Add icon: `AlertTriangle` (Lucide) before the message
- Add dismiss button for non-critical states
- **Connecting state**: Use a different pattern -- a thin indeterminate progress bar at the top of the panel instead of a banner, so it's non-intrusive

### 5.11 SkeletonPanel

**Current issues**: Looks fine functionally but uses `ring-1 ring-foreground/10` instead of shadcn card border pattern.

**Redesigned specifications**:

- Replace `ring-1 ring-foreground/10` containers with actual `Card` components for consistency
- Add subtle `animate-pulse` to the entire panel (already present via Skeleton component)
- Match the exact layout of the real AssistPanel so the skeleton-to-content transition is seamless

### 5.12 EmotionJourney

**Current issues**: Tiny dots with abbreviated labels are hard to read. Connecting lines are too subtle.

**Redesigned specifications**:

- Increase dot size to `w-3.5 h-3.5` (14px)
- Use `--sentiment-*` colors for dots
- Labels: Full labels on hover (tooltip), abbreviations at rest
- Connecting lines: `h-0.5 w-8 bg-border` (wider, use border color)
- Consider making this a horizontal scrollable strip if there are many data points
- Wrap in a section with "Emotion Journey" label, not its own card (reduce card nesting)

---

## 6. Layout Architecture

### 6.1 Shell Layout (Dashboard Page)

```
+------------------------------------------------------------------+
| NavBar (h-14, sticky top, border-b, backdrop-blur)               |
+------------------+-----------------------------------------------+
| Sidebar          | Main Content                                  |
| w-80             | flex-1                                        |
| bg-card          | bg-background                                 |
| border-r         |                                               |
| overflow-y-auto  | overflow-y-auto                               |
| shrink-0         |                                               |
|                  | Agent: p-5, max-w-3xl, mx-auto                |
|                  | Manager: p-6, max-w-6xl, mx-auto              |
+------------------+-----------------------------------------------+
```

**Key structural changes**:
1. Sidebar should be `bg-card` (white/elevated) to differentiate from `bg-background` (blue-tint) main area
2. Main content area scrolls independently (`overflow-y-auto`)
3. Agent panel content is width-constrained to prevent overly wide text
4. Manager view uses wider constraint for charts

### 6.2 Responsive Behavior

| Breakpoint | Sidebar | NavBar | Content |
|------------|---------|--------|---------|
| >= 1280px  | w-80, visible | Full | max-w-3xl / max-w-6xl |
| 1024-1279  | w-72, visible | Full | Fills remaining |
| 768-1023   | Collapsible (hamburger toggle) | Compact | Full width |
| < 768      | Hidden (modal overlay when opened) | Mobile bar | Full width, p-4 |

This dashboard is primarily desktop, so mobile is a secondary concern. The sidebar should never disappear entirely on tablet -- use a collapsible pattern.

---

## 7. Motion & Animation

| Property | Duration | Easing | Usage |
|----------|----------|--------|-------|
| Color transitions | 100ms | `ease-out` | Hover states on list items, buttons |
| Background transitions | 150ms | `ease-out` | Card hover, selected states |
| Opacity transitions | 200ms | `ease-in-out` | Stale state, copy feedback |
| Panel content swap | 200ms | `ease-in-out` | Agent <-> Manager view transition |
| Skeleton shimmer | 1500ms | `ease-in-out` | Loading states (built into shadcn Skeleton) |
| Copy feedback | 1500ms | `ease-out` | Checkmark appears, then fades |

**Principles**:
- Use `motion-safe:transition-*` prefix for all animations (respect prefers-reduced-motion)
- Never animate layout properties (width, height) -- only opacity, color, transform
- Skeleton-to-content transition: Fade in real content with `animate-in fade-in-0 duration-300`

---

## 8. Accessibility Annotations

### Focus Management
- All interactive elements must have visible focus rings: `focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2`
- Tab order: NavBar toggle -> Sidebar items -> Main content (top to bottom)
- Conversation list items: `role="option"` within a `role="listbox"` container, with `aria-selected`
- Copy action: Announce "Copied to clipboard" via `aria-live="polite"` region

### Color Contrast
- All text passes WCAG AA (4.5:1 for body text, 3:1 for large text)
- `--muted-foreground` at `oklch(0.55 0.015 260)` against `--background` at `oklch(0.99 0.002 260)` = ~4.6:1 (passes AA)
- Sentiment badge text against badge background must pass 4.5:1 -- verified by using 700-shade text on 50-shade backgrounds

### Touch Targets
- All clickable conversation items: minimum 44px height (`py-2.5` + text = ~52px)
- All buttons: minimum 44x44px (`h-10 px-4` for standard buttons)
- Copy buttons in suggested responses: 36x36px minimum (smaller OK since not primary action)

### Screen Reader
- NavBar view toggle: `role="tablist"` with `aria-selected`
- Sentiment badge: Include full description in `aria-label` (e.g., "Sentiment: positive, improving, moderate intensity")
- Conversation summary bullets: Use semantic `<ul>` (already correct)

---

## 9. Implementation Guide

### 9.1 CSS Changes (globals.css)

Replace the entire `:root` and `.dark` blocks with the tokens from Section 4.1. Add the custom semantic tokens (`--success`, `--warning`, `--info`, `--sentiment-*`) as new additions below the shadcn defaults.

Add to the `@theme inline` block:
```css
--color-success: var(--success);
--color-warning: var(--warning);
--color-info: var(--info);
--color-sentiment-positive: var(--sentiment-positive);
--color-sentiment-neutral: var(--sentiment-neutral);
--color-sentiment-negative: var(--sentiment-negative);
--color-sentiment-frustrated: var(--sentiment-frustrated);
```

### 9.2 Component Migration Priority

| Priority | Component | Effort | Impact |
|----------|-----------|--------|--------|
| P0 | globals.css (tokens) | Small | Foundation for everything |
| P0 | NavBar (segmented control) | Small | Immediate polish |
| P1 | ConversationList + ConversationItem | Medium | Most-viewed component |
| P1 | AssistPanel (section labels, layout) | Medium | Core agent experience |
| P1 | SentimentBadge (dark mode fix) | Small | Bug fix |
| P2 | SuggestedResponses (hover copy) | Medium | Interaction improvement |
| P2 | ContextCard (avatar, tier badges) | Small | Visual polish |
| P2 | ManagerAnalytics (card wrapping) | Medium | Manager experience |
| P3 | DegradedBanner (icons, dismiss) | Small | Edge case |
| P3 | EmotionJourney (sizing, tooltips) | Small | Detail polish |
| P3 | SkeletonPanel (card consistency) | Small | Loading state |

### 9.3 Additional shadcn Components to Install

```bash
pnpm dlx shadcn@latest add tooltip
pnpm dlx shadcn@latest add avatar
pnpm dlx shadcn@latest add separator
pnpm dlx shadcn@latest add tabs
pnpm dlx shadcn@latest add scroll-area
pnpm dlx shadcn@latest add progress
```

### 9.4 New Utility Classes

Add these to globals.css for repeated patterns:

```css
@layer components {
  .section-label {
    @apply text-[11px] font-semibold uppercase tracking-wider text-muted-foreground mb-2;
  }

  .panel-section {
    @apply space-y-2;
  }
}
```

### 9.5 Font Configuration

No changes needed to `layout.tsx`. Geist + Geist Mono are already configured and appropriate.

### 9.6 Dark Mode Toggle

The current codebase has dark mode tokens defined but no toggle mechanism. Implementation recommendation:
- Add a theme toggle button in the NavBar (Moon/Sun icon, shadcn `Button` ghost variant)
- Use `next-themes` package for SSR-safe theme switching
- Or defer dark mode toggle to a later phase and ship light mode first

---

## 10. Design Alternatives Considered

### Color Palette Alternative: Teal Primary

Instead of indigo `oklch(0.51 0.18 264)`, a teal primary `oklch(0.55 0.15 175)` would:
- **Pro**: Feel more calming, better for extended agent use, distinctive from typical SaaS
- **Con**: Less authoritative, could feel like a health/wellness app, less contrast with success-green
- **Verdict**: Indigo chosen for its stronger association with intelligence/AI tooling and clearer differentiation from semantic colors

### Typography Alternative: Inter

Inter is the other strong candidate for this type of UI:
- **Pro**: Slightly more readable at 12px, more geometric/neutral, massive adoption
- **Con**: Generic (used everywhere), Geist has better character at small sizes, already configured
- **Verdict**: Keep Geist. It signals "built by engineers, for professionals" and avoids the "every-SaaS-looks-the-same" trap

---

## 11. What NOT to Change

These aspects of the current implementation are already well-done:

1. **Component decomposition** -- Clean separation of concerns across files
2. **State management** -- Reducer pattern in `useAssistStream` is solid
3. **Type safety** -- Comprehensive TypeScript interfaces
4. **shadcn card/badge primitives** -- Already using the right abstractions
5. **Graceful degradation states** -- `idle/connecting/live/stale/degraded` state machine is thorough
6. **Copy-to-clipboard** -- Core interaction pattern is correct, just needs discoverability improvement
7. **Recharts integration** -- ChartContainer + ChartConfig pattern from shadcn is the right approach
