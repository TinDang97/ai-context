# Project Research Summary

**Project:** AI Context Platform v1.3 — Modern SaaS UI/UX Redesign
**Domain:** Customer Support Command Center (manager oversight + agent workspace)
**Researched:** 2026-03-16
**Confidence:** HIGH

## Executive Summary

The v1.3 milestone is a UI/UX redesign over a fully operational v1.2 backend — no new AI processing, no schema overhaul, no infrastructure replacement. The entire feature set is buildable by querying data already captured in PostgreSQL via the existing Gemini extraction pipeline. The recommended approach is to extend the stack minimally (3 new npm packages: `@tanstack/react-table`, `@tanstack/react-virtual`, `nuqs`), install shadcn/ui layout primitives via CLI, and restructure navigation from a view-mode toggle into proper Next.js App Router nested routes. The core architectural decision that unlocks everything else is splitting the manager view into its own route subtree (`/dashboard/manager/*`) before building any manager screen.

The platform has a genuine competitive differentiator: automatic AI sentiment intensity, trend direction, per-response tone/confidence, and issue category extraction that Zendesk Explore and Intercom Reports cannot match without expensive add-ons. The four manager screens (Team Overview, Conversation Explorer, Trends Dashboard, Alerts) deliver these capabilities to managers in a format they expect. Three new FastAPI routers and two new SSE channels are required; all other features are frontend-only or extend existing endpoints. The agent workspace upgrade is entirely visual — no backend changes — and is independent of manager screen work.

The highest-risk areas are the two new SSE broadcast channels (`team_updates`, `alert_updates`) and the analytics query layer. Both require adherence to established patterns already present in the codebase: the INSERT-before-NOTIFY pattern for NOTIFY payloads (8KB hard limit) and the REST-hydrate + SSE-update pattern for real-time data. The agent workspace visual redesign carries its own risk: modifying SSE-rendering components in-place (without parallel `-v2` variants) can silently break the assist stream while appearing visually correct. The build sequence must be: route architecture first, design tokens second, component redesigns third.

## Key Findings

### Recommended Stack

The existing v1.2 stack (Next.js 16.1.6, React 19, shadcn/ui, Tailwind v4, Recharts 2.15.4, SWR, TypeScript 5) requires no changes. Three new npm packages are added: `@tanstack/react-table` for headless sort/filter/pagination logic on the Conversation Explorer, `@tanstack/react-virtual` for virtualized row rendering at 200+ conversations, and `nuqs` for URL-persisted filter state (survives refresh, enables shareable filtered views). Fifteen shadcn/ui component files are installed via CLI, adding zero npm entries. No second charting library, no global state manager, no animation library — the existing stack covers all requirements.

**Core technologies (additions only):**
- `@tanstack/react-table ^8.21.3`: headless table state machine for Conversation Explorer — the explicit shadcn/ui data table recommendation; no CSS conflict with Tailwind v4
- `@tanstack/react-virtual ^3.13.22`: row virtualization for 200+ conversation lists — prevents scroll jank, co-exists with TanStack Table
- `nuqs ^2.8.9`: type-safe URL search params as React state — filter state survives refresh, enables URL sharing; requires `NuqsAdapter` in `app/layout.tsx`
- shadcn/ui `sidebar`, `command`, `sonner`, and 12 layout primitives: installed via CLI, zero npm additions

**Explicitly excluded:** Framer Motion (tw-animate-css covers transitions), Zustand/Jotai (nuqs covers filter state, useState covers local), TanStack Query (SWR is sufficient), AG Grid (CSS system conflicts with Tailwind v4), Tremor (duplicates Recharts), React Hot Toast (Sonner is shadcn's official toast since 2024).

See `.planning/research/STACK.md` for full rationale and version compatibility table.

### Expected Features

All v1.3 features derive from data already in PostgreSQL. No new AI pipeline work is required.

**Must have — Manager command center (table stakes):**
- KPI summary strip (today's volume, frustrated count, negative+frustrated %) — requires new `GET /api/v1/analytics/summary`
- Conversation explorer with channel + sentiment filter — unfiltered list unusable beyond 20 conversations; requires extending `GET /api/v1/conversations` with query params
- Conversation drill-down view — AI analysis per conversation for manager auditing; requires new `GET /api/v1/conversations/{id}/detail`; gates the escalation feed
- Frustration escalation feed — real-time list sorted by sentiment intensity, links to drill-down; requires new `GET /api/v1/analytics/escalations`
- Volume + sentiment charts (visual upgrade only) — existing charts need polish, not replacement

**Must have — Agent workspace (table stakes):**
- Design token system applied to all components — foundation for all agent component upgrades; must ship first in this workstream
- Sentiment badge with intensity bar + trend arrow — data already in `kv_cache.sentiment.intensity` and `kv_cache.sentiment.trend`
- Suggested responses with tone labels + copy-to-clipboard — tone and confidence already in `kv_cache`; copy-to-clipboard is a basic usability gap
- Next best actions with priority-based visual treatment — priority already in `kv_cache.next_best_actions[].priority`
- Persistent connection status chip — agents need live/stale/degraded indicator at all times

**Should have — Manager differentiators (v1.3.x after core screens validated):**
- AI top issues leaderboard — automatic `issue_category` aggregation unavailable in Zendesk/Intercom without manual tag taxonomy setup
- Sentiment intensity by channel — 0.0–1.0 intensity per channel, not binary positive/negative
- Customer tier distribution chart — low complexity, add when bandwidth allows

**Defer to v2+:**
- Per-agent performance metrics (requires agent identity milestone — no `assignee_agent_id` in current data model)
- CSAT collection system (requires separate outbound infrastructure)
- SLA breach alerts (requires SLA policy model)
- Customizable dashboard layout (after core value proven)
- Push notifications via email/Slack/webhook (separate infrastructure milestone)

See `.planning/research/FEATURES.md` for full feature dependency graph and competitor analysis table.

### Architecture Approach

The v1.3 architecture extends v1.2 without structural replacement. The key change is converting the single-page view-mode toggle into Next.js App Router nested routes under `app/dashboard/manager/`, with five discrete page files (team, explorer, explorer/[id], trends, alerts). The manager layout shell provides a persistent `ManagerSidebar` with a live alert badge count. Two new SSE broadcast channels (`team_updates`, `alert_updates`) reuse the existing `PostgresListener` singleton without any code changes to it — new channels subscribe via the existing `subscribe()` API. All real-time data follows the REST-hydrate + SSE-update pattern established in v1.2.

**Major components:**
1. `app/dashboard/manager/layout.tsx` — manager shell with `ManagerSidebar`; navigation and alert badge live here
2. `GET /api/v1/team/agents` + `GET /api/v1/team/agents/stream` — REST snapshot + SSE for live agent workload
3. `GET /api/v1/conversations/search` + `GET /api/v1/conversations/{id}/detail` — paginated explorer with full AI drill-down
4. `GET /api/v1/analytics/trends` + `GET /api/v1/analytics/summary` — historical aggregates extending existing analytics endpoint
5. `GET|POST|PATCH /api/v1/alerts` + `GET /api/v1/alerts/stream` — alert CRUD + SSE delivery for auto-escalations
6. `conversation_alerts` table (new durable) + `conversation_meta` migration (add `agent_id`, `agent_name`, `status`)
7. `v_conversation_detail` + `v_top_issues` PostgreSQL views — materialize join logic for read-heavy queries
8. Agent workspace components — visual polish only; no structural or data changes

**Key patterns to follow:**
- REST-hydrate + SSE-update: page loads with REST snapshot, SSE delivers live changes (existing pattern from `useAssistStream`)
- INSERT-before-NOTIFY: all NOTIFY payloads carry only integer row IDs — never full JSON (8KB PostgreSQL limit)
- Debounced fetch + AbortController: conversation search uses 300ms debounce and cancels in-flight requests on filter change
- Bounded `asyncio.Queue(maxsize=50)`: prevents stale SSE subscriber memory accumulation
- Parallel `-v2` component variants: visual redesign never modifies SSE-rendering components in-place

See `.planning/research/ARCHITECTURE.md` for full data flow diagrams, SQL schemas, and anti-patterns.

### Critical Pitfalls

1. **Creating a second PostgresListener for new SSE channels** — always inject `request.app.state.pg_listener`; never call `asyncpg.connect()` in a router. The singleton handles all channel names uniformly via its existing `subscribe()` API.

2. **Passing full JSON to `pg_notify()` for alert or team payloads** — PostgreSQL NOTIFY has an 8KB hard limit; silent truncation delivers garbage JSON to SSE clients with no error. Use INSERT-before-NOTIFY: store full payload in `assist_notification`, NOTIFY carries only the integer row ID.

3. **Modifying SSE-rendering components in-place during visual redesign** — create `-v2` parallel variants, switch after visual review, delete old variant. Wrapping `DegradedBanner` in a new container with `overflow-hidden` silently hides it while appearing visually correct in a static render.

4. **Sharing view state between agent and manager in a single page component** — the route split to `/dashboard/manager/*` must happen before any manager screen is built. Shared `selectedId` state causes cross-role data leakage and permanently blocks future per-route auth gating.

5. **Analytics JSONB unnesting without query benchmarking** — `jsonb_array_elements(channel_history)` degrades to sequential scan at 500+ customer profiles. Run `EXPLAIN ANALYZE` for every new analytics query; add GIN index or normalize to a `conversation_events` table if query exceeds 200ms.

6. **Missing `X-Accel-Buffering: no` on new SSE endpoints** — nginx buffers SSE by default; events are delayed or batched instead of streaming. Create a helper wrapping `EventSourceResponse` with this header so it cannot be omitted on new endpoints.

7. **Recharts re-animating on every 30s poll cycle** — set `isAnimationActive={false}` on Bar/Line/Area in auto-refreshing charts; deep-compare data before calling `setData` to skip referentially new but semantically unchanged payloads.

See `.planning/research/PITFALLS.md` for the full catalog including recovery strategies and a "looks done but isn't" verification checklist.

## Implications for Roadmap

The build order is driven by three hard dependencies: (1) route architecture must precede all manager screens to achieve state isolation; (2) backend endpoints must exist before frontend screens can render real data and query plans can be validated; (3) design tokens must precede individual agent component upgrades so components are built on a consistent foundation.

### Phase 1: Foundation — Navigation Architecture and Design System

**Rationale:** The route split (`/dashboard/manager/*`) is a prerequisite for all manager screens. Shared view state between agent and manager views becomes unmigrateable once 4 manager screens are built on top of the toggle. The design token system is equally foundational — all agent component upgrades depend on consistent color/spacing/typography. Neither can be retrofitted cheaply later.

**Delivers:** Next.js App Router nested route structure for all manager screens; `ManagerSidebar` shell component; `NavBar` routing behavior changed from toggle to navigation; design token system (CSS variables) applied to existing components with no visual regressions verified; `NuqsAdapter` and all shadcn/ui component library primitives installed.

**Features addressed:** Navigation architecture, design token foundation, shadcn/ui component installs.

**Pitfalls to avoid:** Manager/agent state coupling (Pitfall 5), visual redesign breaking SSE rendering path (Pitfall 4), Tailwind v4 + CSS variable theming conflicts.

**Research flag:** Standard patterns — skip research-phase. Next.js App Router nested layouts and shadcn/ui sidebar are fully documented.

---

### Phase 2: Backend Data Foundation

**Rationale:** All four manager screens depend on API endpoints that do not yet exist. Building frontend screens against real endpoints validates query performance and response shapes before the UI is built. The `EXPLAIN ANALYZE` requirement on analytics queries means the query layer must be validated before frontend charts are built on top of it.

**Delivers:** Alembic migration for `conversation_meta` (add `agent_id`, `agent_name`, `status` columns); Alembic migration for `conversation_alerts` durable table; PostgreSQL views `v_conversation_detail` and `v_top_issues`; ingest task extended to populate agent fields on `conversation_assigned` events; six new API endpoints: `GET /api/v1/team/agents`, `GET /api/v1/conversations/search`, `GET /api/v1/conversations/{id}/detail`, `GET /api/v1/analytics/trends`, `GET /api/v1/analytics/summary`, `GET/POST/PATCH /api/v1/alerts`.

**Pitfalls to avoid:** JSONB analytics query degradation (Pitfall 2), N+1 queries in conversation explorer (Pitfall 7). Verification gate: every new analytics query must pass `EXPLAIN ANALYZE` at <200ms on a representative dataset before Phase 4 begins.

**Research flag:** `EXPLAIN ANALYZE` validation required during implementation before proceeding to Phase 4.

---

### Phase 3: Real-Time Channels (SSE)

**Rationale:** The two new broadcast SSE channels (`team_updates`, `alert_updates`) depend on the tables from Phase 2 (NOTIFY writers INSERT into those tables before firing NOTIFY). SSE channels are isolated infrastructure work; pages can render with REST-only data and gain live updates once channels are wired.

**Delivers:** `team_updates` SSE endpoint + NOTIFY writer in ingest task; `alert_updates` SSE endpoint + NOTIFY writer in assist task (auto-escalation on frustrated + escalating); bounded `asyncio.Queue(maxsize=50)` for all SSE subscribers with `QueueFull` stale-queue cleanup; `EventSourceResponse` wrapper utility enforcing `X-Accel-Buffering: no`; Nginx location blocks for `/api/v1/team/` and `/api/v1/alerts/`.

**Pitfalls to avoid:** Second PostgresListener instance (Pitfall 1), INSERT-before-NOTIFY for 8KB limit (Pitfall 10), unbounded asyncio.Queue memory leak (Pitfall 8), missing nginx SSE header (Pitfall 6).

**Research flag:** Standard patterns — existing `PostgresListener.subscribe()` API handles new channel names unchanged. Verification: infrastructure test asserting `X-Accel-Buffering: no` header on all SSE endpoint responses; only one asyncpg connection visible in `pg_stat_activity`.

---

### Phase 4: Manager Feature Pages

**Rationale:** With route shell (Phase 1), backend endpoints (Phase 2), and SSE channels (Phase 3) in place, the four manager pages can be built. Each page is independent of the others — they share only the `ManagerSidebar` layout shell.

**Delivers four parallel workstreams:**

- **Team Overview:** `useTeamStatus` hook (REST hydrate + SSE live updates), `AgentCard`, `TeamGrid` components
- **Conversation Explorer:** `useConversationSearch` (debounced 300ms + AbortController), `ConversationTable` (TanStack Table + shadcn Table + TanStack Virtual for 200+ rows), nuqs `useQueryState` for filter state, `ConversationDetailPanel`, `SentimentArc`; cursor-based pagination required from day one
- **Trends Dashboard:** `useTrends` + `useAnalyticsSummary` hooks with 30s polling, `TrendKpiRow`, `TopIssuesChart` (Recharts horizontal bar), `ResolutionChart` (stacked bar); `isAnimationActive={false}` on all poll-driven charts
- **Alerts:** `useAlerts` (REST polling + SSE merge), `AlertList`, `AlertItem` with resolve/escalate/acknowledge actions, sidebar badge count

**Pitfalls to avoid:** Polling hook cleanup on unmount / AbortController pattern (Pitfall 3), Recharts re-animation on poll cycle (Pitfall 9), conversation explorer full-table fetch without pagination.

**Research flag:** TanStack Table + shadcn Table integration is documented at ui.shadcn.com/docs/components/data-table. TanStack Virtual integration requires implementation care for row height (fixed or dynamic measurement) — verify with realistic data volumes during development.

---

### Phase 5: Agent Workspace Visual Polish

**Rationale:** Agent workspace polish is independent of all manager phases — pure CSS/Tailwind token changes, no API or data model changes. It requires only Phase 1 (design tokens established). It can be parallelized with Phases 2–4 as a separate workstream.

**Delivers:** Visual upgrade of `AssistPanel`, `ContextCard`, `SentimentBadge` (intensity bar + trend arrow), `SuggestedResponses` (tone labels + copy-to-clipboard via Browser Clipboard API), `NextBestActions` (priority visual treatment: high = red dot + bold, medium = amber, low = muted), `ConversationItem` (sentiment trend chip), persistent connection status chip in assist panel header; Chatwoot iframe embedding verified preserved.

**Pitfalls to avoid:** Parallel `-v2` component variants required for any SSE-rendering component (Pitfall 4). Verification gate: all 5 `useAssistStream` status states (idle, connecting, live, stale, degraded) must render visually distinctly in the redesigned `AssistPanel`; postMessage iframe mode verified in Chatwoot Dashboard App context.

**Research flag:** Standard patterns. Pure Tailwind v4 + shadcn/ui token work — no new stack elements.

---

### Phase 6: Differentiator Analytics (Post-Validation)

**Rationale:** AI Top Issues Leaderboard, Sentiment Intensity by Channel, and Customer Tier Distribution are v1.3.x additions — ship only after core manager screens are proven valuable in use.

**Delivers:** `GET /api/v1/analytics/issues` endpoint (GROUP BY `issue_category`); horizontal ranked bar chart component; channel intensity aggregation endpoint; customer tier distribution chart.

**Research flag:** Standard patterns. All data available from existing `customer_profiles` + `kv_cache`.

---

### Phase Ordering Rationale

- **Foundation before screens:** Route architecture and design tokens are cross-cutting. Building manager screens before the route split creates unmigrateable state coupling. Building agent component upgrades before design tokens creates visual inconsistency.
- **Backend before frontend:** Three new endpoints are hard dependencies for manager screens. PITFALLS.md requires query performance validation before frontend analytics work begins.
- **SSE parallel with backend:** SSE channels share the same INSERT/NOTIFY infrastructure as Phase 2 tables. They are separated as Phase 3 for clarity but can overlap.
- **Manager pages in parallel:** ARCHITECTURE.md Phase 4 build order explicitly notes all four manager pages are independent of each other once the shell exists.
- **Agent polish independent:** FEATURES.md dependency graph confirms agent workspace is the only workstream with no dependency on backend or manager work beyond design tokens from Phase 1.
- **Differentiators last:** Validates core value before adding analytics depth. Prevents over-building features managers may not use.

### Research Flags

**Phases needing validation during execution:**
- **Phase 2 (Backend):** `EXPLAIN ANALYZE` required for every new analytics query on representative data before proceeding to Phase 4. If query time exceeds 200ms, address with GIN index or `conversation_events` normalization table.
- **Phase 3 (SSE):** Infrastructure test required asserting `X-Accel-Buffering: no` header on all new SSE routes before Docker Compose deployment. Verify only one asyncpg connection in `pg_stat_activity`.
- **Phase 4 (Conversation Explorer):** TanStack Virtual row height approach (fixed vs dynamic measurement) must be prototyped before building the full table — STACK.md rates this MEDIUM confidence for the specific shadcn integration.

**Phases with established patterns (no additional research needed):**
- **Phase 1:** shadcn/ui sidebar and Next.js App Router nested layouts are fully documented.
- **Phase 5:** Tailwind v4 token system and shadcn/ui component polish follow established codebase patterns.
- **Phase 6:** All data available; query patterns follow Phase 2 analytics endpoint structure.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Existing stack verified from installed packages; 3 new packages confirmed on npm March 2026; shadcn/ui component list verified against official docs |
| Features | HIGH | Sourced from direct codebase analysis of data models + official Zendesk/Intercom docs; all data availability claims verified against `db/models.py` and `lib/types.ts` |
| Architecture | HIGH | Based on direct source inspection of all routers, services, models, and hooks; all integration points verified against running code |
| Pitfalls | HIGH | Codebase read directly; SSE/nginx buffering verified against official docs; PostgreSQL NOTIFY scaling verified against documented post-mortems and asyncpg docs |

**Overall confidence: HIGH**

### Gaps to Address

- **TanStack Virtual + shadcn Table row height:** STACK.md rates this MEDIUM confidence. The integration requires either fixed row height or dynamic measurement via `measureElement`. Prototype with realistic conversation data volumes during Phase 4 before building the full explorer.
- **`conversation_meta` UNLOGGED + agent fields durability:** Adding `agent_id`/`agent_name` to an UNLOGGED table means agent assignment data is ephemeral (lost on crash). If agent workload history is needed beyond point-in-time snapshot, a separate durable `agent_workload_log` table may be required. Validate with stakeholders before Phase 2 migration.
- **Alert auto-escalation threshold:** ARCHITECTURE.md mentions "frustrated + escalating sentiment for N consecutive messages, configurable via env var" but does not specify the default N or the env var name. Requires a product decision before Phase 3 ships.
- **Nginx `proxy_read_timeout` for long-lived SSE connections:** Default is 60s. Long-lived team monitoring and alert SSE connections will be disconnected without a keepalive. The SSE `ping=15` parameter in `EventSourceResponse` should prevent this but must be confirmed in Docker Compose.

## Sources

### Primary (HIGH confidence)
- Direct codebase inspection — `fastapi/routers/`, `fastapi/services/`, `fastapi/db/models.py`, `widget/hooks/`, `widget/components/`, `widget/lib/types.ts`, `.planning/PROJECT.md`
- shadcn/ui official docs — sidebar, command, data-table, sonner, charts (verified 2026-03-16): https://ui.shadcn.com/docs/components/
- @tanstack/react-table v8.21.3 on npm (verified March 2026): https://www.npmjs.com/package/@tanstack/react-table
- @tanstack/react-virtual v3.13.22 on npm (verified March 2026): https://www.npmjs.com/package/@tanstack/react-virtual
- nuqs v2.8.9 (verified March 2026): https://nuqs.dev
- Zendesk Explore official docs: https://support.zendesk.com/hc/en-us/articles/4408843771546
- Intercom Inbox official docs: https://www.intercom.com/help/en/articles/6258745-the-inbox-explained

### Secondary (MEDIUM confidence)
- Postgres LISTEN/NOTIFY scaling post-mortem (recall.ai): https://www.recall.ai/blog/postgres-listen-notify-does-not-scale
- nginx SSE buffering — surviving behind nginx proxy: https://medium.com/@dsherwin/surviving-sse-behind-nginx-proxy-manager-npm-a-real-world-deep-dive-69c5a6e8b8e5
- JSONB TOAST performance cliff (pganalyze): https://pganalyze.com/blog/5mins-postgres-jsonb-toast
- Recharts performance guide: https://recharts.github.io/en-US/guide/performance/
- Memory leaks in React/Next.js: https://medium.com/@essaadani.yo/memory-leaks-in-react-next-js-what-nobody-tells-you-91c72b53d84d

### Tertiary (LOW confidence)
- SaaS dashboard design anatomy 2026 (industry blog, corroborated by higher-confidence sources): https://www.saasframe.io/blog/the-anatomy-of-high-performance-saas-dashboard-design-2026-trends-patterns
- Modern SaaS dashboard design trends (industry blog): https://uitop.design/blog/design/top-dashboard-design-trends/

---
*Research completed: 2026-03-16*
*Ready for roadmap: yes*
