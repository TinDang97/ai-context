# Pitfalls Research

**Domain:** Customer Intelligence Platform — v1.3 UI/UX Redesign (Modern SaaS dashboard, conversation explorer, team monitoring, historical analytics, alert/escalation system)
**Researched:** 2026-03-16
**Confidence:** HIGH (codebase read directly; SSE/nginx buffering verified against official docs and community reports; PostgreSQL LISTEN/NOTIFY scaling verified against recall.ai post-mortem and asyncpg docs; Recharts performance verified against official docs and GitHub issues)

---

## Critical Pitfalls

### Pitfall 1: Adding New SSE Streams for Team Monitoring Breaks the Single PostgresListener Connection

**What goes wrong:**
The existing `PostgresListener` singleton holds ONE dedicated asyncpg connection and fans out to multiple `asyncio.Queue` instances per channel. This works correctly for the current pattern where each conversation has one channel (`assist_{conversation_id}`) and a small number of concurrent agents. Adding team monitoring (agent status, live queue depth, active conversation count) requires subscribing to new NOTIFY channels (e.g., `team_status`, `queue_metrics`). If the new monitoring views open a second `PostgresListener` instance — or if developers call `asyncpg.connect()` directly in a new service instead of reusing `app.state.pg_listener` — the system ends up with two separate asyncpg connections both issuing `LISTEN` on overlapping channels. The second connection never receives notifications sent on the first connection's `NOTIFY`, causing the monitoring dashboard to show stale data while appearing live (the SSE connection is open but events never arrive).

**Why it happens:**
Developers adding a new monitoring feature create a new service file and don't know `app.state.pg_listener` exists. They look at how SSE works in `assist.py` and replicate the pattern without checking that `pg_listener` is a singleton attached to `app.state`. A second `asyncpg.connect()` creates a separate connection pool slot and receives no fan-out from the existing listener.

**How to avoid:**
Always inject `pg_listener` from `request.app.state.pg_listener` for any new SSE endpoint. Never call `asyncpg.connect()` directly in a router or service for LISTEN purposes. The `PostgresListener` in `services/pg_notify.py` already supports multiple channels — add team monitoring by subscribing to new channel names (`team_status`, `queue_depth`) on the same singleton instance. Any new channels requiring NOTIFY must be sent via the singleton's `notify()` method or via raw `pg_notify()` from the worker process.

**Warning signs:**
- New monitoring SSE endpoint connects successfully but never receives events
- `pg_listener._queues` shows only `assist_*` channels, none for team monitoring
- Two asyncpg connections visible in `pg_stat_activity` where one is expected
- `assist_event_generator` receives events normally but team monitoring generator does not

**Phase to address:**
Phase 1 (Team Monitoring) — before writing any new SSE endpoint, verify the endpoint uses `app.state.pg_listener` and add a test asserting the new channel receives events from a NOTIFY on the same connection.

---

### Pitfall 2: Analytics Query Using `jsonb_array_elements` on `channel_history` Degrades as Customer Profiles Grow

**What goes wrong:**
The existing `/api/v1/analytics` endpoint runs `jsonb_array_elements(channel_history::jsonb)` on the `customer_profiles` table to unnest conversation history entries. For historical analytics covering 30 days or more, this query scans every row in `customer_profiles` that has entries within the date range. As the platform grows, `channel_history` JSONB arrays grow per customer (each conversation appends an entry). PostgreSQL's TOAST mechanism kicks in for JSONB values exceeding ~2KB, adding 2-10x query overhead per row. With 1,000+ customers, the 30-day analytics query can degrade from milliseconds to seconds. The new historical analytics dashboard (trends, resolution rates, top issues) will add 3-5 more queries with similar unnesting patterns, making the analytics page visibly slow.

**Why it happens:**
The current analytics endpoint was built for 7/30-day volume and sentiment — two queries that are acceptable at small scale. Adding more analytics screens (resolution rates, top issue categories, agent performance) multiplies the number of JSONB unnesting queries without addressing the underlying indexing or normalization gap.

**How to avoid:**
Add a GIN index on `channel_history::jsonb` for path queries: `CREATE INDEX CONCURRENTLY idx_customer_profiles_channel_history ON customer_profiles USING gin(channel_history::jsonb)`. More importantly, for the new analytics screens, avoid unnesting `channel_history` at query time — instead create a separate `conversation_events` table that stores one row per conversation event (conversation_id, contact_id, channel, timestamp, sentiment, resolution_status). Analytics queries join against this normalized table using standard indexes. This is a schema migration but prevents compounding JSONB performance issues. If not migrating immediately, at minimum add `EXPLAIN ANALYZE` baselines for each new analytics query before shipping the screen.

**Warning signs:**
- Analytics page takes >500ms on datasets with >500 customer profiles
- `EXPLAIN ANALYZE` shows `Seq Scan on customer_profiles` with high row count estimates
- Query time grows linearly with customer profile count (observable at >200 profiles)
- `customer_profiles` rows with large `channel_history` arrays triggering TOAST decompression

**Phase to address:**
Phase 2 (Historical Analytics Dashboard) — run `EXPLAIN ANALYZE` for every analytics query on a representative dataset before building the UI. If query time exceeds 200ms on test data, address the indexing or normalization before shipping. Do not build 4 analytics screens on top of a slow query foundation.

---

### Pitfall 3: New Polling Hooks for Conversation Explorer Don't Clean Up on Unmount, Causing Stale State Accumulation

**What goes wrong:**
The existing `useConversationList` hook polls every 5 seconds with correct `clearInterval` cleanup. The new conversation explorer adds search, filter, and sort state — each filter change triggers a new `useEffect` with a fresh `fetch`. If developers add multiple `useEffect` calls without corresponding cleanup or without a proper `cancelledRef` pattern (already used in `useAnalytics`), fetch responses that arrive after a filter change update stale state: the user types a search query, the previous query's response arrives 300ms later and overwrites the results from the newer query. At the same time, multiple concurrent polls for agent status (team monitoring), conversation list, and analytics all fire independently without any coordination, causing 3-5 simultaneous API calls every few seconds as the manager's view activates.

**Why it happens:**
Adding filter/search state to a polling hook is non-trivial. Developers add a new `useEffect` for the search query without cancelling in-flight requests from the previous query. The `cancelledRef` pattern from `useAnalytics` is correct but easy to miss or skip in new hooks. Without an `AbortController`, fetch calls from the previous render cannot be cancelled.

**How to avoid:**
Every fetch inside a `useEffect` must use `AbortController`: create `const controller = new AbortController()`, pass `{ signal: controller.signal }` to `fetch()`, and call `controller.abort()` in the cleanup function. The `cancelledRef` pattern (checking `if (cancelledRef.current) return` after `await`) is already present in `useAnalytics` — extend this pattern to all new hooks. For the conversation explorer with search/filter, debounce the search input with a 300ms delay before triggering a fetch so filter changes don't fire a fetch per keystroke. Coordinate poll timers: if the manager view has 3 polling hooks active simultaneously, stagger their intervals to avoid thundering herd (e.g., analytics every 30s, agent status every 15s, conversation list every 10s — offset start times by 3s each).

**Warning signs:**
- Search results flicker when typing (old results overwrite new results momentarily)
- Browser DevTools network tab shows simultaneous requests for analytics, agent status, and conversations firing at the same second
- Navigating away from the manager view and back causes a spike in API calls (intervals not cleaned up)
- `cancelledRef.current` never set to `true` in a hook's cleanup

**Phase to address:**
Phase 1 (UI Foundation) and every subsequent phase that adds a polling hook — establish the `AbortController` + `cancelledRef` pattern as a mandatory hook template before writing any new data-fetching logic.

---

### Pitfall 4: Redesigning Components In-Place Breaks the Existing Agent Workspace Without a Clear Rollback Point

**What goes wrong:**
The current dashboard has 12 functional components in `widget/components/`. A redesign that modifies these files directly — changing className strings, restructuring JSX trees, swapping card layouts — risks breaking the working agent assist flow (SSE stream rendering, sentiment badge display, degraded banner visibility) mid-refactor. If the visual redesign is mixed into the same commit as SSE hook changes or API schema changes, a bug in the SSE layer cannot be isolated from a visual regression in a new layout component. The result is a broken production deploy that requires reverting the entire visual overhaul to restore SSE functionality.

**Why it happens:**
Visual redesigns feel like "just CSS changes" but modern shadcn/ui + Tailwind patterns involve restructuring JSX hierarchies (wrapping in `<Card>`, adding `<CardHeader>/<CardContent>`, changing flex/grid layouts) in ways that can break conditional rendering logic. For example, wrapping `DegradedBanner` inside a new layout `<div>` with `overflow-hidden` silently hides the banner even though the condition is correct.

**How to avoid:**
Separate visual refactoring from functional refactoring using the strangler fig pattern: create new `-v2` component variants (e.g., `AssistPanelV2.tsx`) alongside the existing ones, switch the page to use the new variant after it passes a visual review, then delete the old variant. Never modify a component that is in the SSE rendering path (AssistPanel, ContextCard, SuggestedResponses, DegradedBanner) without first adding a visual regression baseline. Commit the design system tokens (CSS variables for the Modern SaaS palette) separately and first, verify existing components still render correctly, then proceed to individual component redesigns.

**Warning signs:**
- SSE `status` states (connecting, live, stale, degraded) not visually distinguishable after redesign
- `DegradedBanner` no longer visible because a parent container has `overflow-hidden` or `hidden` class
- Sentiment badges rendering but with wrong colors (CSS variable names changed but badge component uses hardcoded values)
- Linting passes but `npm run build` fails because JSX restructuring introduced TypeScript type errors

**Phase to address:**
Phase 1 (UI Foundation / Design System Tokens) — establish tokens and verify existing components render correctly before touching any component's internal structure.

---

### Pitfall 5: Manager Dashboard and Agent Workspace Sharing State Causes Cross-Role Data Leakage in the Same Session

**What goes wrong:**
The current `dashboard/page.tsx` uses a `view` state toggle (`"agent"` | `"manager"`) to switch between `AssistPanel` and `ManagerAnalytics`. The agent workspace maintains `selectedId` state (active conversation for SSE streaming). When the manager adds conversation explorer with its own `selectedId` for drill-down, both views share the same state in a single page component. An agent selects conversation 123 for SSE streaming, then switches to manager view — the manager's conversation explorer pre-selects conversation 123 because `selectedId` is still set. More seriously: if the new manager analytics queries include agent-level performance metrics, those metrics are visible to any user who toggles to the manager view, even if the intent is that only managers should see them. With no authentication on the dashboard (tech debt item carried from v1.1), the single-page toggle architecture means there is no enforcement boundary between roles.

**Why it happens:**
The current toggle is a quick architectural shortcut that works for two views with no shared state. Adding 4 manager screens (team overview, conversation explorer, trends, alerts) means shared state between views grows in complexity. Without explicit state scoping per view, React's single-component state makes all view-level state globally visible.

**How to avoid:**
Split the manager view into its own route (`/dashboard/manager`) with its own component tree and isolated state. The agent workspace stays at `/dashboard/agent`. Use Next.js App Router route groups to co-locate both under the dashboard layout. Each route manages its own `selectedId`, polling hooks, and SSE subscriptions. The `NavBar` becomes a navigation bar that routes between pages rather than a toggle button that swaps component trees. This also enables direct-linking to specific views and enables future per-role auth gates at the route level.

**Warning signs:**
- Switching from agent view to manager view pre-selects the agent's last active conversation in the explorer
- Manager analytics polls fire while user is in the agent view (useEffect not scoped to manager route)
- No way to direct-link to the manager view (URL always shows `/dashboard`)
- Agent performance metrics visible to any user who knows the toggle exists

**Phase to address:**
Phase 1 (Navigation Architecture) — route split must happen before any manager screen is built. Building 4 manager screens as component trees under a toggle creates unmigrateable state coupling.

---

### Pitfall 6: nginx Buffering Kills Real-Time SSE Events for New Team Monitoring Streams

**What goes wrong:**
The existing SSE stream at `GET /api/v1/assist/{conversation_id}/stream` correctly sets `X-Accel-Buffering: no` in the response headers (confirmed in `assist.py`). Any new SSE endpoints added for team monitoring (e.g., `GET /api/v1/team/status/stream`) or alert notifications will silently have nginx buffering enabled by default unless the developer explicitly adds the same header. With nginx proxy buffering active, SSE events are held in nginx's buffer (default 8KB) before being flushed to the browser. Team status updates appear delayed by several seconds or not at all until the buffer fills. The developer sees correct behavior in local development (no nginx proxy) but delayed events in Docker Compose.

**Why it happens:**
`X-Accel-Buffering: no` is not a standard HTTP header that developers add by default. It is a nginx-specific control header. New SSE endpoints copy the generator pattern from `sse_hub.py` without copying the headers from `assist.py`. The `EventSourceResponse` from `sse-starlette` does not add this header automatically.

**How to avoid:**
Create a wrapper function or constant in `services/sse_hub.py` that always returns an `EventSourceResponse` with the correct headers: `{"X-Accel-Buffering": "no", "Cache-Control": "no-cache"}`. All new SSE endpoints must use this wrapper instead of constructing `EventSourceResponse` directly. Add an infrastructure test that asserts the `X-Accel-Buffering: no` header is present on all SSE endpoint responses (parse the FastAPI route handlers programmatically in a test). Also verify nginx.conf has `proxy_buffering off` as a fallback in the location block for `/api/v1/`.

**Warning signs:**
- New SSE endpoint works in `localhost:3000` dev mode but events are delayed in Docker Compose (`http://localhost/api/v1/...`)
- SSE events arrive in bursts instead of one-at-a-time (buffer filling then flushing)
- `X-Accel-Buffering` header absent from new SSE endpoint responses (check with `curl -I`)
- nginx error log shows `upstream timed out` for SSE connections after 60 seconds (default `proxy_read_timeout`)

**Phase to address:**
Phase 1 (Team Monitoring SSE) — before any new SSE endpoint ships to Docker Compose, verify `X-Accel-Buffering: no` is present in the response headers with a curl test.

---

### Pitfall 7: Conversation Explorer Search/Filter Triggers N+1 Queries Against JSONB Fields

**What goes wrong:**
The conversation explorer allows managers to search conversations by customer name, filter by sentiment, filter by date range, and sort by last activity. A naive implementation queries `customer_profiles` with `WHERE sentiment = 'frustrated'` and then, for each result, fetches `ConversationMeta` records to get conversation IDs — one query per customer profile. With 100 customers and 5 conversations each, this is 101 queries per search. If search also requires fetching the latest extracted topic or resolution status (fields inside the JSONB `extraction_data` on `customer_profiles`), each result row requires a separate JSONB path extraction or a second query against a related table.

**Why it happens:**
The existing API endpoints (`/api/v1/conversations`) return flat lists already joined at the query level. The conversation explorer adds multi-dimensional filtering that wasn't needed before. Developers add filter parameters to the existing endpoint without reviewing the query plan, or they filter in Python after fetching all records (which is worse than N+1 — it's a full table scan before filtering).

**How to avoid:**
Build a single parameterized SQL query for the conversation explorer that joins `customer_profiles` with `conversation_meta` and applies all filters in the `WHERE` clause. Use `ILIKE` for name search (add a `pg_trgm` index if needed), use standard column equality for sentiment filter, and use `DATE()` range for date filter. Never filter in Python after fetching all rows. Add `EXPLAIN ANALYZE` for the worst case query (all filters active, 30-day range) during development. Implement cursor-based pagination from the start: the explorer must never return more than 50 rows without a "load more" control.

**Warning signs:**
- Conversation explorer search takes >1s even with few customers
- Database query count per page load visible in Langfuse traces exceeds 5 queries for a filtered list
- Filter state changes cause the Python `asyncio` event loop to block (sync queries or missing await)
- Developer uses `filter()` on a Python list of 500 profiles instead of a SQL `WHERE` clause

**Phase to address:**
Phase 2 (Conversation Explorer) — write and benchmark the SQL query before building the UI. Do not start frontend work until the API endpoint passes a query plan review.

---

### Pitfall 8: Real-Time Team Monitoring Adds Multiple asyncio.Queue Entries That Are Never Cleaned Up

**What goes wrong:**
Each connected browser tab that opens a team monitoring SSE stream calls `pg_listener.subscribe(channel)`, which appends a new `asyncio.Queue` to `_queues[channel]`. If the client disconnects without the server detecting the disconnect (browser tab closed, network interruption without a clean TCP close), the `asyncio.CancelledError` that triggers `pg_listener.unsubscribe()` may not fire. Over time, stale queues accumulate in `_queues["team_status"]`. Every `pg_notify("team_status", payload)` dispatches to all stale queues via `put_nowait()`. The queues fill up (unbounded `asyncio.Queue`) and are never drained, consuming memory proportional to the number of accumulated notifications times the number of stale queues.

**Why it happens:**
The existing `assist_event_generator` cleanup in `sse_hub.py` relies on `asyncio.CancelledError` being raised when the client disconnects. This works reliably when the HTTP connection is cleanly closed. Browser tab closes and some network proxies do not send a TCP FIN, so the server-side `asyncio` task never gets cancelled and `unsubscribe()` is never called.

**How to avoid:**
Add a bounded queue size: `asyncio.Queue(maxsize=50)` for each subscriber in `subscribe()`. When `put_nowait()` would overflow a full queue, catch `asyncio.QueueFull` in `_dispatch` and remove the stale queue: `self._queues[channel].remove(q)`. This converts silent memory accumulation into detectable stale queue removal. Also add a periodic cleanup task (in Procrastinate or a background asyncio task) that checks queue sizes and logs warnings when any queue exceeds 20 items without being drained. For the heartbeat, ensure the SSE `ping=15` parameter in `EventSourceResponse` is set for all new endpoints — this creates regular writes to the connection that will fail (raising `CancelledError`) when the client is gone.

**Warning signs:**
- `len(pg_listener._queues["team_status"])` grows over time without shrinking
- Memory usage of the FastAPI process increases linearly with the number of browser tab opens/closes
- `put_nowait()` raising `asyncio.QueueFull` exceptions in logs (if bounded queues are used — good, means detection is working)
- Server-side asyncio task count in `asyncio.all_tasks()` growing unboundedly

**Phase to address:**
Phase 1 (Team Monitoring SSE) — add bounded queues and `QueueFull` cleanup at the same time the first team monitoring channel is added, not as a follow-up.

---

### Pitfall 9: Recharts Chart Components Re-Render on Every Analytics Poll Cycle Due to New Array Reference

**What goes wrong:**
The `useAnalytics` hook creates new `VolumePoint[]` and `SentimentPoint[]` arrays on every `fetchAnalytics()` call, even when the underlying data has not changed (no new conversations in the last 30 seconds). Each new array reference triggers a React re-render on `ManagerAnalytics`, which re-renders both `BarChart` components with Recharts animation enabled by default. Every 30 seconds, both charts animate from zero — a jarring visual flicker that makes the dashboard feel broken. If the manager has 4 analytics screens open simultaneously (trends, volume, sentiment, resolution), 8 charts animate every 30 seconds.

**Why it happens:**
React uses referential equality for state updates. `setData(json)` creates a new object reference every time `fetchAnalytics()` resolves, even if `JSON.stringify(json) === JSON.stringify(previousData)`. Recharts detects `data` prop changes by reference, not deep equality, so it re-renders with animation on every poll cycle.

**How to avoid:**
In `useAnalytics`, use deep equality before updating state: compare `JSON.stringify(json) === JSON.stringify(data)` and skip `setData` if unchanged. Or use a comparison library like `fast-deep-equal`. Additionally, disable Recharts animations on charts used in auto-refreshing contexts: add `isAnimationActive={false}` to each `<Bar>` component when the data comes from a polling source. Reserve animations for user-triggered interactions (date range change). Wrap the chart components in `React.memo` to prevent re-renders when parent state changes unrelated to chart data.

**Warning signs:**
- Charts animate every 30 seconds on the manager analytics page
- React DevTools "Highlight Updates" shows the entire chart tree re-rendering on each poll cycle
- CPU usage spikes briefly every 30 seconds in the browser tab
- Recharts animation briefly shows bars growing from zero even when data has not changed

**Phase to address:**
Phase 2 (Historical Analytics Dashboard) — implement deep equality check in `useAnalytics` and set `isAnimationActive={false}` as part of the initial analytics chart implementation, before adding more charts.

---

### Pitfall 10: Alert/Escalation System Using NOTIFY Requires New Channels That Bypass the 8KB PostgreSQL NOTIFY Payload Limit

**What goes wrong:**
Alert and escalation events (e.g., "conversation escalated to tier 2", "SLA breach imminent") may need to carry context: conversation ID, customer name, severity, description, assigned agent. If the alert payload is serialized as JSON and passed directly to `pg_notify()`, it must stay under PostgreSQL's 8KB hard NOTIFY payload limit. The existing `assist_event_generator` correctly uses the INSERT-before-NOTIFY pattern (stores full payload in `AssistNotification` table, NOTIFY carries only the row ID). If a developer implementing alerts copies the SSE pattern but skips the INSERT step and passes the full alert JSON to NOTIFY directly, payloads over 8KB will be silently truncated by PostgreSQL — `asyncpg` will raise no error, but the browser receives a truncated JSON payload that fails to parse, causing the alert panel to silently fail to display any alerts.

**Why it happens:**
The INSERT-before-NOTIFY pattern in `sse_hub.py` is documented in comments but is easy to skip when creating a new "simpler" alert channel. The alert payload seems small (a few fields), so developers serialize it directly into the NOTIFY payload without checking the 8KB limit. Alert descriptions or customer message excerpts can easily exceed 8KB.

**How to avoid:**
Create an `AlertNotification` table (mirroring `AssistNotification`) as the mandatory storage layer for all alert events. The NOTIFY payload for alert channels must always be the row ID (integer as string), never the full alert JSON. The alert SSE generator (mirroring `assist_event_generator`) reads the full payload from the `AlertNotification` table using the row ID. Add a startup assertion that validates the NOTIFY payload is a numeric string (not JSON) for any channel using the INSERT-before-NOTIFY pattern. Document this as a hard constraint in a module-level comment on `pg_notify.py`.

**Warning signs:**
- Alert panel shows no alerts even though alerts are being generated (silent JSON parse failure)
- `asyncpg` logs no error but browser receives malformed SSE data
- NOTIFY payload in PostgreSQL logs exceeds 7000 characters (approaching 8KB limit)
- Alert payloads with long customer message excerpts work in development (short messages) but fail in production (real conversations)

**Phase to address:**
Phase 3 (Alert/Escalation System) — design the `AlertNotification` table and INSERT-before-NOTIFY flow before any alert channel code is written.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Modify existing components in-place during visual redesign | Fewer files to create | SSE rendering path breaks silently; no rollback point | Never — use parallel variants |
| Pass full alert JSON directly to `pg_notify()` instead of INSERT-before-NOTIFY | Skip creating AlertNotification table | Silent payload truncation at 8KB; alert panel silently fails | Never |
| Run analytics JSONB unnesting queries without benchmarking | Faster to ship analytics screens | Query degrades 10x as customer profiles grow; analytics page becomes unusable | Development only; always benchmark before shipping |
| Share `selectedId` state between agent and manager views via single page component | Simpler state management | Cross-role state leakage; no path to add per-route auth gates | Never past Phase 1 |
| Copy-paste SSE endpoint without `X-Accel-Buffering: no` header | Saves 2 lines | Events delayed or lost in Docker Compose nginx proxy; works in dev, breaks in staging | Never |
| Disable `isAnimationActive` only after user reports chart flickering | Defer optimization | Every poll cycle re-animates all charts; manager dashboard feels broken | Development only; never in shipped version |
| Add new asyncio.Queue subscriptions without bounded maxsize | Simpler code | Stale queues fill memory unboundedly; process needs restart after heavy browser tab usage | Never past Phase 1 |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| PostgresListener + new monitoring channels | Creating a second `PostgresListener` instance for team monitoring | Inject `app.state.pg_listener` into all new SSE routers; subscribe new channels on the singleton |
| Recharts + polling hooks | Default animations re-trigger on every data refresh | Set `isAnimationActive={false}` on Bar/Line/Area in auto-refreshing charts |
| nginx + new SSE endpoints | Missing `X-Accel-Buffering: no` on new SSE route handlers | Create a helper that wraps `EventSourceResponse` and always sets the header |
| PostgreSQL NOTIFY + alert payloads | Passing full JSON alert payload directly to `pg_notify()` | Use INSERT-before-NOTIFY: store full payload in `AlertNotification`, NOTIFY carries only row ID |
| Next.js App Router + SSE in route handlers | Next.js buffering the stream until the handler function returns | Return `ReadableStream` immediately; do not await before returning the `Response` |
| Recharts + polling | New array reference on every poll causes re-render + re-animation | Deep-compare data before calling `setData`; skip update if data is unchanged |
| Tailwind v4 + shadcn/ui CSS variables | Mixing `dark:` modifier classes with CSS-variable-based theming causes double application | Use CSS variables exclusively for theme values; remove `dark:` class modifiers from redesigned components |

---

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| JSONB `jsonb_array_elements` scan on `customer_profiles` | Analytics query takes >1s; grows linearly with profile count | Add GIN index; migrate to normalized `conversation_events` table | At >500 customer profiles |
| Multiple uncoordinated polling intervals on manager view | 3-5 API calls fired simultaneously every few seconds | Stagger poll intervals; use shared polling context if multiple hooks need same data | Always visible; becomes user-noticeable at 4+ active hooks |
| Unbounded `asyncio.Queue` for SSE subscribers | FastAPI process memory grows with browser tab opens/closes | Use `maxsize=50` queues; remove stale queues on `QueueFull` | At >50 browser sessions with reconnects |
| `useConversationList` polling every 5s with full list response | Network bandwidth consumed even when conversation list is static | Add `ETag` or `If-Modified-Since` caching; respond `304 Not Modified` when list unchanged | At >200 conversations in the list |
| Recharts SVG DOM with 30-day daily data (31 data points, 4 bar series = 124 SVG elements per chart) | Chart render lag on lower-end hardware | Disable animations; use `React.memo` on chart components | On hardware with <4 CPU cores |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Adding agent performance metrics to manager view without role check | Any user who clicks the manager toggle sees per-agent SLA data and performance rankings | Split into separate routes; add Nginx Basic Auth per route prefix (`/dashboard/manager`) once auth milestone arrives |
| Alert escalation endpoint with no rate limiting | Fabricated alert floods (any process on internal network can spam the alert endpoint) | Rate limit alert creation endpoint: max 10 alerts per conversation per minute |
| Conversation explorer API exposing full message content via search results | Customer PII (message content) returned in search result previews accessible to anyone who can call the endpoint | Truncate message content in list responses to 100 characters; full content only accessible per-conversation detail endpoint |
| SSE stream for team monitoring visible without auth (mirrors current assist stream exposure) | Live agent workload data (active conversations, queue depth) exposed to unauthenticated callers | Add auth gate at nginx level before any manager-facing endpoint ships (consistent with v1.1 Pitfall 7 mitigation) |

---

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Showing "live" indicator on team monitoring when SSE is connected but data is 30s old | Managers trust stale agent status as current; mis-route conversations | Show timestamp of last update next to each live metric; distinguish "connected" from "recently updated" |
| Conversation explorer with no pagination showing all 500 conversations | Manager view hangs on load; scroll performance degrades; filters feel slow | Implement virtual scrolling or cursor pagination from the first build; never fetch all conversations |
| Alert panel that auto-dismisses alerts before manager reads them | Managers miss critical escalations; no audit trail | Alerts must persist until explicitly acknowledged; auto-dismiss only for informational notifications |
| Analytics charts with no "no data" state for date ranges with zero conversations | Empty charts show no axes, no labels — manager assumes the chart is broken | Render zero-filled axes with a centered "No conversations in this period" message |
| Redesigned agent workspace breaking the iframe embedding context (Chatwoot Dashboard App) | Agents who use the widget embedded in Chatwoot lose the postMessage integration | Preserve `useAssistStream` postMessage mode (`conversationId === undefined` path); verify iframe embedding after any layout change |
| Adding chart loading skeletons that flash briefly even when data loads instantly | Visual noise makes dashboard feel slow | Use a minimum display time of 150ms for skeletons; suppress skeleton if data arrives within 100ms |

---

## "Looks Done But Isn't" Checklist

- [ ] **Team monitoring SSE endpoint:** SSE connection established — verify events arrive in real-time under Docker Compose (not just local dev), and `X-Accel-Buffering: no` header is present in the response
- [ ] **Team monitoring SSE:** New channel subscribed — verify `app.state.pg_listener._queues` contains the new channel key (not a second listener instance)
- [ ] **Analytics queries:** Query returns data — verify `EXPLAIN ANALYZE` shows no sequential scan on >500 rows; query completes in <200ms on representative data
- [ ] **Conversation explorer:** Filters return correct results — verify in-flight request cancellation: type quickly in search, confirm only the last query's results are shown (no stale overwrites)
- [ ] **Conversation explorer pagination:** List loads — verify the API never returns more than 50 rows without pagination parameters; confirm cursor pagination works on page 2+
- [ ] **Alert system:** Alert created — verify full JSON payload is stored in `AlertNotification` table and NOTIFY payload is only the row ID (not full JSON)
- [ ] **Alert system:** Alert appears in browser — verify payload is correctly read from `AlertNotification` table (not from NOTIFY payload directly)
- [ ] **Visual redesign:** Component renders correctly — verify all 5 `useAssistStream` status states (idle, connecting, live, stale, degraded) render visually distinctly in the redesigned `AssistPanel`
- [ ] **Visual redesign:** Iframe embedding preserved — verify `useAssistStream` postMessage mode still works by loading the widget in a Chatwoot Dashboard App iframe context
- [ ] **Recharts polls:** Charts display correctly — verify no animation re-trigger every 30 seconds by watching the chart for 2 poll cycles; bars should not animate unless date range changes
- [ ] **Route split:** Manager view accessible — verify `/dashboard/manager` route exists; verify `/dashboard/agent` route exists; verify navigating between routes does not carry over `selectedId` state

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Second PostgresListener instance created for monitoring | MEDIUM | Remove the second listener; register new channels on `app.state.pg_listener`; restart FastAPI; verify `_queues` has both assist and monitoring channels |
| Analytics query too slow for production data size | MEDIUM | Add GIN index with `CREATE INDEX CONCURRENTLY` (non-blocking); consider materialized view for 30-day aggregates; cache analytics response with 5-minute TTL in `kv_cache` |
| Alert NOTIFY payloads silently truncated | HIGH | Stop alert NOTIFY dispatch immediately; add `AlertNotification` table via Alembic migration; rewrite alert service to use INSERT-before-NOTIFY; replay missed alerts from source data if available |
| Stale SSE queues causing memory growth | MEDIUM | Deploy bounded queue change (`maxsize=50`); restart FastAPI process to clear accumulated queues; monitor queue sizes via `/api/v1/health` endpoint extension |
| Recharts charts flickering every 30s | LOW | Add `isAnimationActive={false}` to all `<Bar>` components; add deep equality check in `useAnalytics` before `setData`; deploy without service disruption |
| Agent workspace SSE broken by visual redesign | HIGH | Revert the specific component changes that broke SSE rendering; the -v2 parallel component approach prevents this if followed correctly |

---

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Second PostgresListener breaks team monitoring | Phase 1 (Team Monitoring) | Test: new monitoring channel receives events via `app.state.pg_listener`; only one asyncpg connection in `pg_stat_activity` |
| JSONB analytics query degrades at scale | Phase 2 (Historical Analytics) | EXPLAIN ANALYZE: no Seq Scan on customer_profiles; query time <200ms on 1000-row test dataset |
| Polling hooks not cleaning up on unmount | Phase 1 (UI Foundation) and every phase | Test: mount/unmount conversation explorer component; assert no pending intervals in cleanup; no stale state updates after unmount |
| Visual redesign breaks SSE rendering path | Phase 1 (UI Foundation) | E2E test: load agent workspace with SSE mock; assert DegradedBanner visible when status="degraded"; assert all 5 status states render |
| Manager/agent state coupling via shared page component | Phase 1 (Navigation Architecture) | Test: navigate from agent to manager route; assert manager `selectedId` is null (not inherited from agent view) |
| Missing X-Accel-Buffering on new SSE endpoints | Phase 1 (Team Monitoring) | Infrastructure test: all SSE route handlers respond with `X-Accel-Buffering: no` header (automated check in test_infrastructure.py) |
| N+1 queries in conversation explorer | Phase 2 (Conversation Explorer) | Test: conversation explorer API with all filters active returns in <200ms; SQL query log shows single query |
| Unbounded asyncio.Queue memory leak | Phase 1 (Team Monitoring) | Test: simulate 100 subscribe/unsubscribe cycles; assert `len(_queues[channel])` returns to 0 after all unsubscribes |
| Recharts re-render on every poll | Phase 2 (Historical Analytics) | Test: render analytics component; trigger 3 poll cycles with identical data; assert chart component does not re-render (React Testing Library `renderCount`) |
| Alert NOTIFY payload exceeds 8KB | Phase 3 (Alert/Escalation) | Test: create alert with 9KB description; assert `AlertNotification` row is created; assert NOTIFY payload is numeric string only |

---

## Sources

- Direct codebase analysis: `fastapi/services/pg_notify.py`, `fastapi/services/sse_hub.py`, `fastapi/routers/assist.py`, `fastapi/routers/analytics.py`, `widget/hooks/useAssistStream.ts`, `widget/hooks/useAnalytics.ts`, `widget/hooks/useConversationList.ts`, `widget/components/ManagerAnalytics.tsx`, `widget/app/dashboard/page.tsx`
- [Postgres LISTEN/NOTIFY Does Not Scale — recall.ai](https://www.recall.ai/blog/postgres-listen-notify-does-not-scale)
- [Postgres LISTEN/NOTIFY Does Not Scale — Hacker News discussion](https://news.ycombinator.com/item?id=44490510)
- [Real-time updates from postgres using notify/listen and SSE — tom.catshoek.dev](https://tom.catshoek.dev/posts/postgres-sse/)
- [Surviving SSE Behind Nginx Proxy Manager — Medium](https://medium.com/@dsherwin/surviving-sse-behind-nginx-proxy-manager-npm-a-real-world-deep-dive-69c5a6e8b8e5)
- [Fixing Slow SSE Streaming in Next.js and Vercel — Medium, January 2026](https://medium.com/@oyetoketoby80/fixing-slow-sse-server-sent-events-streaming-in-next-js-and-vercel-99f42fbdb996)
- [Setting up nginx to work with EventSource — Shane's blog](https://technicallyshane.com/2020/10/24/nginx-eventsource.html)
- [Recharts is slow with large data — GitHub Issue #1146](https://github.com/recharts/recharts/issues/1146)
- [Recharts Performance Guide — Official Docs](https://recharts.github.io/en-US/guide/performance/)
- [5mins of Postgres E3: JSONB TOAST performance cliff — pganalyze](https://pganalyze.com/blog/5mins-postgres-jsonb-toast)
- [Memory Leaks in React & Next.js: What Nobody Tells You — Medium, January 2026](https://medium.com/@essaadani.yo/memory-leaks-in-react-next-js-what-nobody-tells-you-91c72b53d84d)
- [UX Strategies for Real-Time Dashboards — Smashing Magazine, 2025](https://www.smashingmagazine.com/2025/09/ux-strategies-real-time-dashboards/)
- [Handling Breaking Changes in a Design System — zeroheight](https://zeroheight.com/blog/handling-breaking-changes-in-a-design-system-without-causing-chaos/)
- [Tailwind CSS v4 Dark Mode Migration Issues — tailwindlabs Discussion #16517](https://github.com/tailwindlabs/tailwindcss/discussions/16517)

---
*Pitfalls research for: AI Context Platform v1.3 — Modern SaaS UI/UX redesign, conversation explorer, team monitoring, historical analytics, alert/escalation system*
*Researched: 2026-03-16*
