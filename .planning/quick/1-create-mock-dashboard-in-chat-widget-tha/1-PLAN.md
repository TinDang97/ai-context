---
phase: quick
plan: 1
type: execute
wave: 1
depends_on: []
files_modified:
  - widget/lib/mock-data.ts
  - widget/components/MockDashboard.tsx
  - widget/components/EmotionJourney.tsx
  - widget/app/mock/page.tsx
autonomous: true
requirements: [QUICK-1]
must_haves:
  truths:
    - "Agent sees customer name, tier, and past issue summary at a glance"
    - "Agent sees an emotion journey showing sentiment progression over time"
    - "Agent sees suggested actions and responses in a compact, scannable layout"
    - "All three sections render inline in a chat-flow-aligned direction (not tabs)"
  artifacts:
    - path: "widget/lib/mock-data.ts"
      provides: "Hardcoded mock data for all dashboard sections"
    - path: "widget/components/EmotionJourney.tsx"
      provides: "Visual timeline of sentiment changes across conversation"
    - path: "widget/components/MockDashboard.tsx"
      provides: "Compact dashboard layout combining all three sections"
    - path: "widget/app/mock/page.tsx"
      provides: "Route to view the mock dashboard"
  key_links:
    - from: "widget/components/MockDashboard.tsx"
      to: "widget/lib/mock-data.ts"
      via: "import"
      pattern: "import.*mock-data"
    - from: "widget/app/mock/page.tsx"
      to: "widget/components/MockDashboard.tsx"
      via: "render"
      pattern: "<MockDashboard"
---

<objective>
Create a mock dashboard page in the chat widget that renders customer info, emotion journey, and suggested actions inline in a compact chat-flow-aligned layout — no tabs, no vertical scroll panel.

Purpose: Prototype a new UX where the agent sees all critical context at a glance alongside the conversation, instead of scrolling through stacked cards or switching tabs.
Output: A `/mock` route rendering the dashboard with hardcoded data.
</objective>

<execution_context>
@./.claude/get-shit-done/workflows/execute-plan.md
@./.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@widget/lib/types.ts
@widget/components/AssistPanel.tsx
@widget/components/ContextCard.tsx
@widget/components/SentimentBadge.tsx
@widget/components/NextBestActions.tsx
@widget/components/SuggestedResponses.tsx

<interfaces>
<!-- Existing types from widget/lib/types.ts — use these directly -->

From widget/lib/types.ts:
```typescript
export interface ContextCardResponse {
  name: string;
  channel_history: Array<{ channel: string; conversation_id: number; timestamp: string }>;
  inferred_tier: string; // "VIP" | "Returning" | "New"
  past_issue_summary: string;
}

export interface SentimentResult {
  label: "positive" | "neutral" | "negative" | "frustrated";
  intensity: number; // 0.0-1.0
  trend: "escalating" | "stable" | "improving";
}

export interface SuggestedResponse {
  text: string;
  tone: "empathetic" | "professional" | "casual";
  confidence: number;
}

export interface NextBestAction {
  action: string;
  reason: string;
  priority: "high" | "medium" | "low";
}
```
</interfaces>
</context>

<tasks>

<task type="auto">
  <name>Task 1: Create mock data and EmotionJourney component</name>
  <files>widget/lib/mock-data.ts, widget/components/EmotionJourney.tsx</files>
  <action>
1. Create `widget/lib/mock-data.ts` with hardcoded mock data:
   - A `ContextCardResponse` for a VIP customer "Sarah Chen" with 3 channel history entries and a past issue summary about billing disputes.
   - An array of 5 `SentimentResult` snapshots representing an emotion journey over a conversation (e.g., starts neutral, dips to frustrated, then improving). Add a `mockEmotionJourney` export: `Array<SentimentResult & { messageIndex: number }>` — each entry has a `messageIndex` (1-based) so the journey can be plotted chronologically.
   - 3 `SuggestedResponse` entries (empathetic, professional, casual tones).
   - 3 `NextBestAction` entries (one high, one medium, one low priority).

2. Create `widget/components/EmotionJourney.tsx`:
   - Accepts `journey: Array<SentimentResult & { messageIndex: number }>` prop.
   - Renders a horizontal timeline/track showing sentiment progression. Each point is a small colored dot (green=positive, yellow=neutral, orange=negative, red=frustrated) connected by a thin line. Below each dot, show the message index number. Above each dot, show the sentiment label (abbreviated: pos/neu/neg/fru).
   - Use the same color scheme as existing `SentimentBadge.tsx` (green-100/800, yellow-100/800, orange-100/800, red-100/800).
   - Use a `div` with flexbox, no external charting library. Dots are 12px circles with `rounded-full`. Connecting line is a 2px-tall div between dots.
   - Overall component wrapped in a shadcn Card with title "Emotion Journey".
  </action>
  <verify>
    <automated>cd /Users/tindang/workspaces/tts/ai-context && npx tsc --noEmit --project widget/tsconfig.json 2>&1 | head -30</automated>
  </verify>
  <done>mock-data.ts exports all mock data with correct types; EmotionJourney.tsx renders a horizontal dot timeline with colored sentiment indicators</done>
</task>

<task type="auto">
  <name>Task 2: Create MockDashboard layout and /mock route</name>
  <files>widget/components/MockDashboard.tsx, widget/app/mock/page.tsx</files>
  <action>
1. Create `widget/components/MockDashboard.tsx`:
   - Import all mock data from `@/lib/mock-data`.
   - Layout: A single compact panel (max-width 380px, matching typical Chatwoot sidebar width) that flows TOP-TO-BOTTOM but with COMPACT density — no large gaps, minimal padding (p-3), tight spacing (gap-2).
   - Three sections rendered inline (not as tabs):

   **Section 1 — Customer Info (compact):**
   - A shadcn Card with condensed layout: customer name (text-sm font-semibold) + tier Badge inline on the same row. Past issue summary as a single line of text-xs text-muted-foreground below. Channel history as a horizontal row of small badges (channel name only, no timestamps) to save vertical space.

   **Section 2 — Emotion Journey:**
   - Render `<EmotionJourney journey={mockEmotionJourney} />`.

   **Section 3 — Actions & Responses (combined):**
   - A shadcn Card titled "Suggested Actions". Show NextBestActions as compact list items: priority badge (small) + action text on one line, reason text below in text-xs. Then a thin separator (border-t), then suggested responses as clickable text blocks (text-xs) with tone badge, copy-on-click behavior.

   The overall feel: a dense, information-rich sidebar that an agent scans top-to-bottom without scrolling (or minimal scroll). Each section has a subtle heading but no large card chrome.

2. Create `widget/app/mock/page.tsx`:
   - Simple page component that centers `<MockDashboard />` on screen with a light gray background.
   - Add a small header: "Mock Dashboard Preview" in text-sm text-muted-foreground above the dashboard.
  </action>
  <verify>
    <automated>cd /Users/tindang/workspaces/tts/ai-context && npx tsc --noEmit --project widget/tsconfig.json 2>&1 | head -30 && echo "---" && cd widget && npx next build 2>&1 | tail -20</automated>
  </verify>
  <done>MockDashboard renders all three sections in a compact inline layout; /mock route loads and builds successfully; no tabs — everything flows in chat direction</done>
</task>

</tasks>

<verification>
- `cd widget && npx tsc --noEmit` passes with no type errors
- `cd widget && npx next build` succeeds
- Navigating to `http://localhost:3000/mock` shows the mock dashboard with all three sections visible
</verification>

<success_criteria>
- Mock dashboard renders customer info, emotion journey, and actions/responses in a compact, chat-flow-aligned layout
- No tabs — all sections visible inline
- Uses existing type interfaces from lib/types.ts
- Uses shadcn/ui components (Card, Badge) and Tailwind for styling
- Page accessible at /mock route
- TypeScript compiles cleanly
</success_criteria>

<output>
After completion, create `.planning/quick/1-create-mock-dashboard-in-chat-widget-tha/1-SUMMARY.md`
</output>
