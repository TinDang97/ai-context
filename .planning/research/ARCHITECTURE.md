# Architecture Research

**Domain:** AI Customer Intelligence Platform — v1.3 Manager Command Center / UI-UX Redesign
**Researched:** 2026-03-16
**Confidence:** HIGH (based on direct codebase inspection of all routers, services, models, hooks; all integration points verified against running source)

> **Scope note:** This document covers the v1.3 milestone only — adding manager command center
> features (team overview, conversation explorer, trends dashboard, alerts/escalations) plus
> agent workspace visual polish. The existing v1.2 architecture is documented as baseline and
> then extended — not replaced.

---

## Existing Architecture Baseline (v1.2 — verified from source)

### System Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          Nginx Reverse Proxy :80                         │
│  /api/v1/*  → aictx:8000   /dashboard → dashboard:3000   / → chatwoot  │
└──────────┬──────────────────────────┬────────────────────────────────────┘
           │                          │
    ┌──────▼──────┐            ┌──────▼──────┐
    │  aictx      │            │  dashboard  │
    │  FastAPI    │            │  Next.js 15 │
    │  :8000      │            │  :3000      │
    │             │            │             │
    │  Routers:   │            │  /dashboard │
    │  webhooks   │◄───REST────│  /widget    │
    │  assist     │────SSE────►│             │
    │  analytics  │            │  Views:     │
    │  convs      │            │  Agent WS   │
    │  langflow_  │            │  Manager    │
    │  callback   │            │  Analytics  │
    └──────┬──────┘            └─────────────┘
           │
    ┌──────▼──────────────────────────────────────┐
    │               PostgreSQL                     │
    │                                              │
    │  Durable tables:                             │
    │    customer_profiles, failed_extractions     │
    │    langflow_correlation, langflow_result     │
    │                                              │
    │  UNLOGGED (ephemeral/cache):                 │
    │    conversation_buffer, conversation_meta    │
    │    kv_cache, webhook_dedup                   │
    │    assist_notification                       │
    │                                              │
    │  Procrastinate job tables (task queue)       │
    └──────────────────────────────────────────────┘
```

### Existing API Surface (verified from routers/)

| Endpoint | Method | Router | Purpose |
|----------|--------|--------|---------|
| `/api/v1/assist/{id}/context` | GET | assist.py | Context card (cached 60s in kv_cache) |
| `/api/v1/assist/{id}/stream` | GET | assist.py | SSE stream — subscribes to `assist_{id}` PG channel |
| `/api/v1/conversations` | GET | conversations.py | Active conversation list from conversation_meta + buffer |
| `/api/v1/analytics` | GET | analytics.py | Volume + sentiment aggregates (7d/30d) |
| `/api/v1/webhooks/ingest` | POST | webhooks.py | Generic webhook ingestion |
| `/api/v1/langflow/callback` | POST | langflow_callback.py | Langflow result callback |
| `/health` | GET | main.py | Health check |

### Existing SSE Channel Design

```
PostgresListener (singleton asyncpg connection — separate from SQLAlchemy pool)
  ├── assist_{conversation_id}   (one channel per active conversation)
  │     └── payload = AssistNotification row_id (avoids 8KB PG NOTIFY limit)
  └── [no broadcast channels currently]

Fan-out pattern: multiple SSE clients subscribe via asyncio.Queue.
Each subscribe() appends a new Queue; _dispatch puts_nowait into all queues.
```

### Existing Frontend Structure (verified from widget/)

```
widget/
├── app/
│   ├── page.tsx              # Root: iframe/widget embed mode (postMessage)
│   └── dashboard/page.tsx    # Dashboard: full agent+manager views
├── components/
│   ├── NavBar.tsx            # Agent/Manager toggle (ViewMode = "agent"|"manager")
│   ├── ConversationList.tsx  # Left pane, polls useConversationList
│   ├── AssistPanel.tsx       # Right pane (agent view)
│   ├── ManagerAnalytics.tsx  # Right pane (manager view) — single flat component
│   └── [assist sub-components...]
├── hooks/
│   ├── useAssistStream.ts    # SSE + context card fetch, reducer state machine
│   ├── useConversationList.ts # Polls /api/v1/conversations every N seconds
│   └── useAnalytics.ts       # Polls /api/v1/analytics every 30s
└── lib/types.ts              # TypeScript interfaces mirroring FastAPI Pydantic models
```

---

## v1.3 Integration Architecture

### What Changes vs What is New

| Component | Status | Change |
|-----------|--------|--------|
| `NavBar.tsx` | Modified | Replace single toggle with manager section navigation |
| `ManagerAnalytics.tsx` | Replaced | Split into 4 discrete manager page components |
| `ConversationList.tsx` | Modified | Add agent status indicators for team overview mode |
| `/api/v1/analytics` | Modified | Extend with additional query parameters + new response fields |
| All agent workspace components | Modified | Visual polish only — no data model changes |
| `PostgresListener` | Extended (no code change) | New broadcast channels subscribed via existing subscribe() API |
| `conversation_meta` UNLOGGED table | Extended | Add `agent_id`, `agent_name`, `status` columns via migration |
| `assist_notification` UNLOGGED table | Reused | Broadcast channel payloads stored here (same INSERT-before-NOTIFY pattern) |
| `conversation_alerts` table | New (durable) | Alert history |
| PostgreSQL views | New | `v_conversation_detail`, `v_top_issues` |
| New API routers | New | `/api/v1/team/`, `/api/v1/alerts/` |
| ingest Procrastinate task | Extended | Populate `agent_id`/`agent_name`/`status` on assignment events |
| assist Procrastinate task | Extended | Auto-escalation logic triggers alert INSERT + NOTIFY |

---

## New API Endpoints (FastAPI)

### Team Overview — Agent Status

```
GET /api/v1/team/agents
```

Returns current agent workload snapshot. Source: `conversation_meta` (UNLOGGED, real-time) joined to `customer_profiles` for sentiment breakdown. Suitable for initial page hydration.

Response shape:
```json
{
  "agents": [
    {
      "agent_id": "str",
      "agent_name": "str",
      "status": "online|busy|away",
      "active_conversations": 3,
      "sentiment_breakdown": { "positive": 1, "neutral": 1, "negative": 1 },
      "oldest_open_minutes": 14
    }
  ],
  "total_active": 12,
  "unassigned": 2
}
```

```
GET /api/v1/team/agents/stream
```

SSE endpoint. Subscribes to `team_updates` broadcast channel on `PostgresListener`. Delivers same shape as REST snapshot when agent workload changes (conversation assigned, status changed, conversation closed). Used by team overview live panel.

### Conversation Explorer — Search and Drill-down

```
GET /api/v1/conversations/search
  ?q=<text>           # search: contact name, issue_category, key_facts text
  &channel=<str>      # filter: chat|email|voice|all
  &sentiment=<str>    # filter: positive|neutral|negative|frustrated|all
  &from=<ISO date>
  &to=<ISO date>
  &page=<int>         # 1-indexed
  &page_size=<int>    # default 25, max 100
```

Source: `customer_profiles` + `conversation_meta` via `v_conversation_detail` view. Full-text search via PostgreSQL `ilike` on `name`, `issue_category`, `key_facts` cast to text.

```
GET /api/v1/conversations/{conversation_id}/detail
```

Returns full conversation drill-down: all buffer messages, extracted profile, final assist analysis, sentiment arc. Source: `conversation_buffer` + `customer_profiles` + `kv_cache` (assist card). Replaces multiple individual fetches with a single comprehensive payload.

Response shape:
```json
{
  "conversation_id": "str",
  "contact": { "name": "str", "tier": "VIP|Returning|New", "email": "str" },
  "channel": "str",
  "started_at": "ISO datetime",
  "message_count": 12,
  "messages": [
    { "role": "agent|customer", "content": "str", "timestamp": "ISO datetime" }
  ],
  "analysis": {
    "final_sentiment": "str",
    "sentiment_arc": ["positive", "neutral", "frustrated"],
    "conversation_summary": ["bullet 1", "bullet 2"],
    "issue_category": "str",
    "resolution_status": "resolved|open|escalated"
  }
}
```

### Trends Dashboard — Historical Analytics

```
GET /api/v1/analytics/trends
  ?range=7d|30d|90d
  &metric=volume|sentiment|resolution|topics
```

Extends existing `/api/v1/analytics` (which returns `volume` + `sentiment`). Trends adds:
- `resolution`: resolved vs open vs escalated counts per day (from `conversation_meta.status`)
- `topics`: top 10 issue categories by frequency for the date range (from `customer_profiles.issue_category`)

Source: `customer_profiles` + `conversation_meta` only. No new AI analysis passes needed.

```
GET /api/v1/analytics/summary
```

Aggregate KPIs for the trends header row: total conversations, average sentiment score, resolution rate, average handle time (derived from `conversation_buffer` timestamps). Single-row summary, no date breakdown.

### Alerts and Escalations

```
GET /api/v1/alerts
  ?status=open|resolved|all
  &severity=critical|high|medium|all
  &page=<int>
```

```
POST /api/v1/alerts
```

Creates alert manually (manager flags a conversation).

```
PATCH /api/v1/alerts/{alert_id}
```

Updates alert status (resolve, escalate, acknowledge).

```
GET /api/v1/alerts/stream
```

SSE endpoint. Subscribes to `alert_updates` broadcast channel on `PostgresListener`. Delivers new alert events in real-time when auto-escalation criteria trigger (frustrated + escalating sentiment for N consecutive messages, configurable via env var).

---

## New and Modified Database Tables / Views

### Modified Table: `conversation_meta` (UNLOGGED — additive migration)

Add columns via Alembic migration. All nullable — backward-compatible with existing rows:

```sql
ALTER TABLE conversation_meta ADD COLUMN agent_id   TEXT;
ALTER TABLE conversation_meta ADD COLUMN agent_name TEXT;
ALTER TABLE conversation_meta ADD COLUMN status     TEXT DEFAULT 'open';
-- status values: open|resolved|escalated
```

Population: the ingest Procrastinate task writes these fields when processing `conversation_assigned` and `conversation_resolved` event types from the generic webhook envelope. The `GenericWebhookEvent.event_type` field already carries these values from the Chatwoot adapter.

### New Table: `conversation_alerts` (durable — not UNLOGGED)

Alert history must survive crashes. This is a regular durable table:

```sql
CREATE TABLE conversation_alerts (
    id              BIGSERIAL PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    contact_id      TEXT NOT NULL,
    severity        TEXT NOT NULL,   -- critical|high|medium
    reason          TEXT NOT NULL,   -- auto-generated description or manager note
    status          TEXT NOT NULL DEFAULT 'open',  -- open|acknowledged|resolved|escalated
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    resolved_at     TIMESTAMPTZ
);
CREATE INDEX conversation_alerts_status_severity ON conversation_alerts (status, severity);
CREATE INDEX conversation_alerts_conversation_id ON conversation_alerts (conversation_id);
```

### New View: `v_conversation_detail`

Used by conversation explorer list query. Materializes the `conversation_meta` + `customer_profiles` join to avoid repeating it across multiple endpoints:

```sql
CREATE VIEW v_conversation_detail AS
SELECT
    cm.conversation_id,
    cm.contact_id,
    cm.channel,
    cm.name         AS contact_name,
    cm.agent_id,
    cm.agent_name,
    cm.status       AS conversation_status,
    cm.created_at   AS started_at,
    cp.sentiment,
    cp.intent,
    cp.issue_category,
    cp.key_facts,
    cp.conversation_count,
    (SELECT COUNT(*) FROM conversation_buffer cb
     WHERE cb.conversation_id = cm.conversation_id) AS message_count
FROM conversation_meta cm
LEFT JOIN customer_profiles cp
    ON cp.chatwoot_contact_id = cm.contact_id;
```

Note: the `conversation_meta` table is UNLOGGED. The view inherits that characteristic — joins against UNLOGGED tables are safe for reads but the view is itself not durable.

### New View: `v_top_issues`

Used by `GET /api/v1/analytics/trends?metric=topics`:

```sql
CREATE VIEW v_top_issues AS
SELECT
    issue_category,
    COUNT(*)        AS frequency,
    AVG(CASE sentiment
        WHEN 'frustrated' THEN -2
        WHEN 'negative'   THEN -1
        WHEN 'neutral'    THEN  0
        WHEN 'positive'   THEN  1
        ELSE 0 END) AS avg_sentiment_score
FROM customer_profiles
WHERE issue_category IS NOT NULL
  AND last_seen >= NOW() - INTERVAL '30 days'
GROUP BY issue_category
ORDER BY frequency DESC;
```

---

## Frontend Component Architecture

### Manager View Routing

The current `ViewMode = "agent" | "manager"` single toggle renders either `AssistPanel` or `ManagerAnalytics` in the same layout. This is insufficient for four discrete manager screens. The correct approach for Next.js App Router is URL-based nested routing — gives deep-linkable URLs, browser back/forward, and automatic code splitting.

**Proposed route structure:**

```
widget/app/
├── page.tsx                         # Iframe/embed entry (unchanged)
└── dashboard/
    ├── page.tsx                     # Agent workspace (default view — unchanged layout)
    └── manager/
        ├── layout.tsx               # Manager shell: NavBar + ManagerSidebar
        ├── team/page.tsx            # Team Overview (live agent status)
        ├── explorer/page.tsx        # Conversation Explorer (search + list)
        ├── explorer/[id]/page.tsx   # Conversation Detail drill-down
        ├── trends/page.tsx          # Trends Dashboard (historical analytics)
        └── alerts/page.tsx          # Alerts & Escalations
```

The `NavBar` toggle changes behavior: clicking "Manager" navigates to `/dashboard/manager/team` (default manager landing). Clicking "Agent" navigates back to `/dashboard`.

### Manager Layout Shell

```
widget/app/dashboard/manager/layout.tsx
```

```
┌─────────────────────────────────────────────────────────────────┐
│  NavBar (top)  [AI Context]                  [Agent | Manager]   │
├──────────────┬──────────────────────────────────────────────────┤
│  Manager     │                                                    │
│  Sidebar     │           Page Content Area                        │
│              │                                                    │
│  Team        │   team/page.tsx     → TeamGrid                    │
│  Explorer    │   explorer/page.tsx → ConversationSearchBar +     │
│  Trends      │                       ConversationTable           │
│  Alerts  [3] │   trends/page.tsx   → TrendKpiRow + charts       │
│              │   alerts/page.tsx   → AlertList                   │
│              │                                                    │
└──────────────┴──────────────────────────────────────────────────┘
```

The `ManagerSidebar` is a new shared component. Alert badge count is derived from a `useAlerts` hook (open alert count only) that runs in the layout so the badge persists across all manager pages.

### New Frontend Components

**Manager Shell:**

| Component | Location | Responsibility |
|-----------|----------|---------------|
| `ManagerSidebar` | `components/manager/ManagerSidebar.tsx` | Navigation links for all 4 manager screens + live alert badge count |

**Team Overview:**

| Component | Location | Responsibility |
|-----------|----------|---------------|
| `AgentCard` | `components/manager/team/AgentCard.tsx` | Single agent tile: status indicator, conversation count, sentiment breakdown |
| `TeamGrid` | `components/manager/team/TeamGrid.tsx` | Grid of `AgentCard` components + unassigned queue counter |

**Conversation Explorer:**

| Component | Location | Responsibility |
|-----------|----------|---------------|
| `ConversationSearchBar` | `components/manager/explorer/ConversationSearchBar.tsx` | Search input + filter dropdowns (channel, sentiment, date range) |
| `ConversationTable` | `components/manager/explorer/ConversationTable.tsx` | Paginated sortable table of search results |
| `SentimentArc` | `components/manager/explorer/SentimentArc.tsx` | Visual arc of sentiment progression across conversation messages |
| `ConversationDetailPanel` | `components/manager/explorer/ConversationDetailPanel.tsx` | Full transcript + AI analysis (summary bullets, issue category, sentiment arc) |

**Trends Dashboard:**

| Component | Location | Responsibility |
|-----------|----------|---------------|
| `TrendKpiRow` | `components/manager/trends/TrendKpiRow.tsx` | Summary KPI cards: total conversations, avg sentiment, resolution rate |
| `TopIssuesChart` | `components/manager/trends/TopIssuesChart.tsx` | Horizontal bar chart of top issue categories (Recharts, reuses existing chart pattern) |
| `ResolutionChart` | `components/manager/trends/ResolutionChart.tsx` | Stacked bar: resolved/open/escalated per day |

**Alerts:**

| Component | Location | Responsibility |
|-----------|----------|---------------|
| `AlertList` | `components/manager/alerts/AlertList.tsx` | Filterable list of alerts |
| `AlertItem` | `components/manager/alerts/AlertItem.tsx` | Single alert row: severity badge, reason, actions (resolve/escalate/acknowledge) |

Existing agent workspace components (`ContextCard`, `SentimentBadge`, `SuggestedResponses`, `NextBestActions`, `ConversationSummary`, `AssistPanel`, `ConversationList`, `ConversationItem`) receive visual polish only — no structural changes.

### New Frontend Hooks

| Hook | API Source | Pattern | Used By |
|------|-----------|---------|---------|
| `useTeamStatus` | GET /api/v1/team/agents + GET /api/v1/team/agents/stream | REST hydrate + SSE live updates | `team/page.tsx` |
| `useConversationSearch` | GET /api/v1/conversations/search | Debounced fetch (300ms) on filter change | `explorer/page.tsx` |
| `useConversationDetail` | GET /api/v1/conversations/{id}/detail | Fetch on route navigation | `explorer/[id]/page.tsx` |
| `useTrends` | GET /api/v1/analytics/trends | 30s polling | `trends/page.tsx` |
| `useAnalyticsSummary` | GET /api/v1/analytics/summary | 30s polling | `trends/page.tsx` |
| `useAlerts` | GET /api/v1/alerts + GET /api/v1/alerts/stream | 30s polling + SSE merge | `alerts/page.tsx`, `ManagerSidebar` badge |

`useAnalytics` (existing) is retained — `useTrends` is purely additive.

---

## Data Flow

### Team Overview Live Data Flow

```
Chatwoot webhook (event_type: conversation_assigned or conversation_resolved)
    ↓
POST /api/v1/webhooks/ingest
    ↓
ingest Procrastinate task
    → UPDATE conversation_meta SET agent_id, agent_name, status
    → INSERT assist_notification (conversation_id='__team__', payload=json.dumps(snapshot))
    → await pg_listener.notify("team_updates", str(row.id))
    ↓
PostgresListener._dispatch → asyncio.Queue.put_nowait() fan-out
    ↓
GET /api/v1/team/agents/stream  ← browser EventSource (manager browser tab)
    → fetch AssistNotification row by id
    → yield ServerSentEvent(data=snapshot, event="team_update")
    ↓
useTeamStatus hook → dispatch React state update
    ↓
TeamGrid re-renders with current agent workload
```

For initial page load: browser fires `GET /api/v1/team/agents` (REST) immediately before SSE delivers first event. Avoids empty state on page open. Same REST-hydrate + SSE-update pattern as existing assist panel.

### Conversation Explorer Data Flow

```
Manager types in search bar (debounced 300ms, AbortController for in-flight cancellation)
    ↓
useConversationSearch → GET /api/v1/conversations/search?q=...&filters
    ↓
FastAPI router → SELECT from v_conversation_detail WHERE name ILIKE '%q%' ...
    ↓
Returns paginated ConversationSummary[]
    ↓
ConversationTable renders results
    ↓
Manager clicks row → Next.js router.push('/dashboard/manager/explorer/{id}')
    ↓
useConversationDetail → GET /api/v1/conversations/{id}/detail
    ↓
FastAPI router:
    - SELECT * FROM conversation_buffer WHERE conversation_id = id ORDER BY id
    - SELECT * FROM customer_profiles WHERE chatwoot_contact_id = contact_id
    - cache_get(session, f"assist:card:{id}")  [kv_cache]
    ↓
ConversationDetailPanel renders transcript + AI analysis
```

No SSE for explorer — historical read is not real-time. Fetch-on-demand is correct.

### Alerts Auto-Escalation Data Flow

```
assist Procrastinate task receives AssistResponse from Claude
    ↓
IF sentiment.label == 'frustrated' AND sentiment.trend == 'escalating':
    INSERT conversation_alerts (severity='high', reason='Auto: frustrated + escalating')
    INSERT assist_notification (conversation_id=conv_id, payload=json.dumps(alert_payload))
    → await session.flush()
    → await pg_listener.notify("alert_updates", str(notification_row.id))
    ↓
PostgresListener fan-out → all subscribed SSE clients for "alert_updates"
    ↓
GET /api/v1/alerts/stream  ← manager browser EventSource
    → fetch AssistNotification row by id
    → yield ServerSentEvent(data=alert_payload, event="alert_update")
    ↓
useAlerts hook → prepend new alert to state
    ↓
AlertList shows new alert, ManagerSidebar badge increments
```

### Trends Historical Data Flow

```
Manager opens Trends page
    ↓
useTrends + useAnalyticsSummary → parallel fetch on mount
    ↓
GET /api/v1/analytics/trends?range=30d&metric=volume,sentiment,resolution,topics
    ↓
FastAPI router executes 4 SQL aggregations against customer_profiles + conversation_meta
    (all data already present from Gemini extraction — zero new AI passes)
    ↓
Returns TrendsResponse { volume[], sentiment[], resolution[], topics[] }
    ↓
Recharts components render (reuses existing chart pattern from ManagerAnalytics)
    ↓
30s interval polling refreshes (same as existing useAnalytics)
```

---

## SSE Channel Design for v1.3

The existing `PostgresListener` handles arbitrary channel names. v1.3 adds two new broadcast channels. These differ from the per-conversation `assist_{id}` channels: they are global (all manager browser tabs subscribe to one channel name).

| Channel | Pattern | Subscribers | Trigger |
|---------|---------|-------------|---------|
| `assist_{conv_id}` | Per-conversation | Agent browser tab viewing that conversation | assist Procrastinate task |
| `team_updates` | Broadcast | All connected manager browsers on team page | ingest task on assignment/resolution events |
| `alert_updates` | Broadcast | All connected manager browsers on alerts page + sidebar | assist task auto-escalation |

Both broadcast channels use the same INSERT-before-NOTIFY pattern to respect the 8KB PostgreSQL NOTIFY payload limit. The `assist_notification` table is reused (it already exists for this purpose). The `conversation_id` column value for broadcast events can use a sentinel like `'__broadcast__'` to distinguish from conversation-scoped notifications.

**No changes to `PostgresListener` code are required.** The `subscribe("team_updates")` and `subscribe("alert_updates")` calls use the existing `subscribe()` / `unsubscribe()` API. The singleton connection handles fan-out transparently.

---

## Suggested Build Order

### Phase 1: Backend Data Foundation

All frontend screens depend on this. Build first.

1. Alembic migration: add `agent_id`, `agent_name`, `status` to `conversation_meta`
2. Alembic migration: create `conversation_alerts` table
3. Create PostgreSQL views: `v_conversation_detail`, `v_top_issues`
4. Extend ingest task: populate `agent_id`/`agent_name`/`status` from `conversation_assigned` events
5. Implement `GET /api/v1/team/agents` (REST snapshot endpoint)
6. Implement `GET /api/v1/conversations/search` (paginated full-text search)
7. Implement `GET /api/v1/conversations/{id}/detail` (full drill-down payload)
8. Implement `GET /api/v1/analytics/trends` and `GET /api/v1/analytics/summary`
9. Implement alerts CRUD: `GET`, `POST`, `PATCH /api/v1/alerts`

### Phase 2: Real-Time Channels

Depends on Phase 1 (tables must exist before NOTIFY writers).

1. Add `team_updates` NOTIFY in ingest task (after conversation_meta UPDATE)
2. Implement `GET /api/v1/team/agents/stream` SSE endpoint
3. Add `alert_updates` NOTIFY in assist task (after alert INSERT)
4. Implement `GET /api/v1/alerts/stream` SSE endpoint
5. Add Nginx location blocks for `/api/v1/team/` and `/api/v1/alerts/`

### Phase 3: Frontend Manager Shell and Routing

Can begin in parallel with Phase 2 once Phase 1 endpoints exist (mock data acceptable during development).

1. Create `widget/app/dashboard/manager/layout.tsx` (shell with sidebar)
2. Create `ManagerSidebar` component with navigation links
3. Update `NavBar.tsx` to route between agent workspace and manager section
4. Wire `useAlerts` (REST only at this stage) for sidebar badge count

### Phase 4: Manager Feature Pages

Can be built in parallel once Phase 3 shell exists. Each page is independent of the others.

**Team Overview (team/page.tsx):**
1. `useTeamStatus` hook (REST hydrate + SSE live update)
2. `AgentCard`, `TeamGrid` components

**Conversation Explorer (explorer/page.tsx + explorer/[id]/page.tsx):**
1. `useConversationSearch` hook (debounced, AbortController)
2. `ConversationSearchBar`, `ConversationTable` components
3. `useConversationDetail` hook
4. `SentimentArc`, `ConversationDetailPanel` components

**Trends Dashboard (trends/page.tsx):**
1. `useTrends` + `useAnalyticsSummary` hooks
2. `TrendKpiRow`, `TopIssuesChart`, `ResolutionChart` components

**Alerts (alerts/page.tsx):**
1. `useAlerts` hook (REST polling + SSE merge)
2. `AlertList`, `AlertItem` components with resolve/escalate actions

### Phase 5: Agent Workspace Visual Polish

Independent of all manager phases. Pure CSS/Tailwind token changes — no API or data model changes.

1. Design token audit: establish consistent spacing, color, typography system
2. Polish `AssistPanel`, `ContextCard`, `SentimentBadge`, `SuggestedResponses`, `NextBestActions`
3. Polish `ConversationList`, `ConversationItem`, `NavBar`
4. Visual consistency pass across agent and manager views

---

## Architectural Patterns

### Pattern 1: REST Hydrate + SSE Update (existing, extended)

**What:** On page load, fire a REST request immediately for current state. Simultaneously open an SSE `EventSource`. SSE delivers live updates; REST provides the instant initial snapshot so the page does not wait for the next `NOTIFY`.

**When to use:** Team overview and alerts — screens where data changes infrequently but must reflect changes within seconds.

**Why:** Without the REST hydrate, the page is empty until the next event fires on the SSE channel. With it, the page loads immediately and then switches to live mode. The existing `useAssistStream` follows this pattern exactly — extend it to new hooks.

**Example (`useTeamStatus`):**
```typescript
useEffect(() => {
  fetch("/api/v1/team/agents").then(r => r.json()).then(setTeamData);
  const es = new EventSource("/api/v1/team/agents/stream");
  es.addEventListener("team_update", e => setTeamData(JSON.parse(e.data)));
  return () => es.close();
}, []);
```

### Pattern 2: Debounced Fetch for Search

**What:** Wrap search input with a 300ms debounce before firing the API call. Use `AbortController` to cancel in-flight requests when a new keystroke supersedes them.

**When to use:** Conversation explorer search. The query is non-trivial (ILIKE over profile rows) and the manager types continuously.

**Trade-offs:** 300ms debounce is imperceptible but eliminates the majority of redundant queries. `AbortController` prevents stale responses from landing out of order.

### Pattern 3: INSERT-before-NOTIFY (existing, extended to new channels)

**What:** Before `pg_notify(channel, payload)`, INSERT the full JSON payload into `assist_notification`. The NOTIFY carries only the integer row_id as payload. The SSE consumer fetches the row by ID and reads the full payload from there.

**When to use:** All new NOTIFY senders (`team_updates`, `alert_updates`) must follow this pattern. The 8KB PostgreSQL NOTIFY payload limit is a hard constraint — broadcast team snapshots or alert payloads can easily exceed it.

**Example (team_updates sender):**
```python
row = AssistNotification(
    conversation_id="__broadcast__",
    payload=json.dumps(team_snapshot)
)
session.add(row)
await session.flush()
await pg_listener.notify("team_updates", str(row.id))
```

### Pattern 4: PostgreSQL Views for Read-Heavy Join Queries

**What:** Materialize repeated JOIN logic as a non-materialized view. Query the view from the router.

**When to use:** Conversation explorer list (joins `conversation_meta` + `customer_profiles` on every search query). Views avoid duplicating JOIN boilerplate across multiple endpoints and make the router SQL readable.

**Trade-offs:** Non-materialized views are not automatically indexed — the underlying table indexes must cover the join keys. `chatwoot_contact_id` is already indexed on `customer_profiles`. Add an index on `conversation_meta.contact_id` if not present.

---

## Anti-Patterns to Avoid

### Anti-Pattern 1: Per-Agent N+1 Queries in Team Overview

**What people do:** `for agent in agents: SELECT FROM conversation_meta WHERE agent_id = agent.id`

**Why it's wrong:** If 20 agents are online, this is 20 sequential queries per team overview page load. Under concurrent manager sessions, this multiplies.

**Do this instead:** Single aggregation query: `SELECT agent_id, agent_name, COUNT(*) AS active, MAX(created_at) AS oldest FROM conversation_meta WHERE status='open' GROUP BY agent_id, agent_name`. Extend with LEFT JOIN to `customer_profiles` for sentiment breakdown in one pass.

### Anti-Pattern 2: Inline JSON Payload in pg_notify for Broadcast Channels

**What people do:** `await pg_listener.notify("team_updates", json.dumps(large_snapshot))`

**Why it's wrong:** PostgreSQL NOTIFY has a hard 8KB payload limit. A team snapshot with 20 agents each having multiple conversations can approach or exceed this. Silent truncation does not error — it delivers garbage JSON to SSE clients.

**Do this instead:** INSERT-before-NOTIFY. `assist_notification` table is already designed for this. NOTIFY carries only the integer row_id.

### Anti-Pattern 3: Client-Side View State for Four Manager Screens

**What people do:** Add `view: "team" | "explorer" | "trends" | "alerts"` to React `useState` and render all four screens via conditional rendering in one component.

**Why it's wrong:** No deep-linkable URLs (cannot link directly to Alerts page), no browser back/forward, no code splitting (all four pages load upfront), one massive component.

**Do this instead:** Next.js App Router nested routes under `app/dashboard/manager/`. Each screen is a separate page file. Code-splits automatically by route.

### Anti-Pattern 4: Polling at 5s Intervals for Escalation Alerts

**What people do:** `setInterval(() => fetchAlerts(), 5000)` because "managers need fast alert notification."

**Why it's wrong:** 5s polling against `conversation_alerts` table across multiple concurrent manager browser tabs creates unnecessary DB load. Self-hosted single-tenant workloads have limited headroom.

**Do this instead:** `alert_updates` SSE channel delivers the alert within milliseconds of insertion. Use 30s polling only as a fallback sync mechanism (same approach as `useAnalytics`). SSE handles the real-time requirement; polling handles reconnect recovery.

### Anti-Pattern 5: Modifying `PostgresListener` for Broadcast vs Per-Conversation Channels

**What people do:** Add a special `broadcast_subscribe()` method to `PostgresListener` or change the `_dispatch` logic to differentiate broadcast from per-conversation channels.

**Why it's wrong:** The existing fan-out design already handles all channel types uniformly. `subscribe("team_updates")` works identically to `subscribe("assist_123")` — the channel name is just a string.

**Do this instead:** Use the existing `subscribe()` / `unsubscribe()` / `notify()` API. No changes to `PostgresListener` required.

---

## Integration Points

### Existing Services — No Code Changes Required

| Service | Interaction | Notes |
|---------|-------------|-------|
| `PostgresListener` | New channels subscribed | Existing `subscribe()`/`unsubscribe()` API handles new channel names transparently |
| `kv_cache` / `pg_cache.py` | Reused unchanged | Context card cache for `assist:card:{id}` read in conversation detail endpoint |
| `assist_notification` table | Reused for broadcast payloads | `conversation_id='__broadcast__'` sentinel distinguishes from conversation-scoped rows |
| `services/assist_service.py` | Extended only | Add auto-escalation conditional INSERT after existing AssistResponse assembly |
| `tasks/ingest.py` | Extended only | Add agent field writes on `conversation_assigned` event type |

### New Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| `assist task → conversation_alerts` | Direct INSERT via AsyncSession | Same pattern as existing `AssistNotification` INSERT |
| `ingest task → conversation_meta` (agent fields) | UPDATE via AsyncSession | Requires `conversation_assigned` event_type dispatch in ingest task |
| `manager/alerts/page → alert_updates SSE` | EventSource → `/api/v1/alerts/stream` | Reuses PostgresListener fan-out |
| `manager/team/page → team_updates SSE` | EventSource → `/api/v1/team/agents/stream` | Reuses PostgresListener fan-out |
| `manager/explorer/[id] → conversation detail REST` | Fetch → `/api/v1/conversations/{id}/detail` | New endpoint, no SSE |

### Nginx Changes Required

Add location blocks for new API prefixes:

```nginx
location /api/v1/team/ {
    proxy_pass http://aictx_app;
}

location /api/v1/alerts {
    proxy_pass http://aictx_app;
}
```

SSE endpoints under these prefixes inherit the existing SSE headers from aictx (`X-Accel-Buffering: no`). No additional Nginx SSE configuration needed.

---

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| Current (self-hosted, 1-10 agents) | All patterns above are correct. Single `PostgresListener` connection, synchronous views, 30s polling. |
| 10-50 agents | `v_conversation_detail` query may become slow as `conversation_meta` grows. Add partial index: `CREATE INDEX ON conversation_meta (status) WHERE status = 'open'`. Consider MATERIALIZED VIEW with 60s refresh for `v_top_issues` if `customer_profiles` grows large. |
| 50+ agents | Single asyncpg `PostgresListener` connection becomes a fan-out bottleneck. Multiple concurrent manager SSE subscribers each holding a queue adds memory pressure. Out of scope for self-hosted v1.3. |

---

## Sources

- Direct codebase inspection (HIGH confidence — primary source):
  - `fastapi/routers/analytics.py`, `assist.py`, `conversations.py`
  - `fastapi/services/sse_hub.py`, `pg_notify.py`, `pg_cache.py`, `assist_schemas.py`
  - `fastapi/db/models.py` (all table definitions)
  - `fastapi/main.py` (lifespan, router registration)
  - `widget/app/dashboard/page.tsx`, `widget/components/NavBar.tsx`
  - `widget/hooks/useAssistStream.ts`, `useAnalytics.ts`
  - `widget/lib/types.ts`
  - `nginx/nginx.conf`
  - `.planning/PROJECT.md` (v1.3 goals, constraints, key decisions)
- PostgreSQL NOTIFY 8KB payload limit: documented behavior, confirmed by existing INSERT-before-NOTIFY design decision recorded in `PROJECT.md` Key Decisions table
- Next.js 15 App Router nested layouts: standard framework feature, no external source needed

---

*Architecture research for: v1.3 Manager Command Center / UI-UX Redesign*
*Researched: 2026-03-16*
