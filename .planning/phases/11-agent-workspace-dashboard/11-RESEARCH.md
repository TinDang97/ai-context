# Phase 11: Agent Workspace Dashboard - Research

**Researched:** 2026-03-13
**Domain:** Next.js 16 app router, SSE streaming, Redis pub/sub, FastAPI conversation list API
**Confidence:** HIGH

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| DASH-01 | Agent workspace conversation list pane (active conversations with channel badge, sentiment indicator, last message preview) | New FastAPI endpoint `GET /api/v1/conversations` reading Redis `conv:meta:*` keys; new Next.js ConversationList component |
| DASH-02 | Agent workspace assist panel (context card, sentiment, suggested responses, next-best-actions via SSE stream) | AssistPanel, DegradedBanner, useAssistStream already exist — need to be wired to standalone `/dashboard` route with selected conversation ID from state |
| DASH-04 | Role-based navigation (agent/manager view toggle in app navigation) | New NavBar component with React state; manager view placeholder page; no auth in v1.1 |
| DASH-05 | Graceful degradation indicator (stale banner when SSE drops, callback timeout detection) | DegradedBanner and useAssistStream stale/degraded logic already implemented — needs to survive in dashboard layout without postMessage parent dependency |
</phase_requirements>

---

## Summary

Phase 11 builds a standalone web dashboard at `/dashboard` that replaces the Chatwoot iframe widget with a full-page agent experience. The existing widget (`/widget` basePath) already contains all the AI assist UI components — `AssistPanel`, `DegradedBanner`, `ContextCard`, `SentimentBadge`, `SuggestedResponses`, `NextBestActions`, and the `useAssistStream` hook. However, that hook is currently hard-wired to receive conversation IDs via `window.postMessage` from a Chatwoot parent iframe. The dashboard must sever that dependency and instead let agents select conversations from a list pane.

The central new piece is a conversation list. The FastAPI backend currently has no endpoint that enumerates active conversations. Redis already stores per-conversation metadata at `conv:meta:{conversation_id}` (a hash with at minimum `contact_id`). A new `GET /api/v1/conversations` endpoint must scan those keys and return a list with channel badge, sentiment indicator, and last message preview. The dashboard page at `/dashboard` then presents a two-pane layout: conversation list on the left, assist panel on the right.

The `useAssistStream` hook must be extended to accept an explicit `conversationId` prop (in addition to or replacing the postMessage path) so the dashboard can drive it from user selection. The SSE and context card fetch logic is already correct and reusable as-is. The degraded-state machinery (`DegradedBanner`, stale/degraded status transitions) is also complete — it just needs to render in the new layout.

**Primary recommendation:** Add a `/dashboard` Next.js route that reuses existing components. Add one new FastAPI endpoint for the conversation list. Extend `useAssistStream` to accept a controlled `conversationId` prop. Add a navigation bar with agent/manager toggle.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Next.js | 16.1.6 (already in use) | App router, pages, server components | Already installed, `standalone` output configured |
| React | 19.2.3 (already in use) | UI components, hooks | Already installed |
| Tailwind CSS | 4 (already in use) | Utility-first styling | Already installed and configured |
| Lucide React | 0.577.0 (already in use) | Icons (channel badges, nav) | Already installed |
| FastAPI | current (already in use) | New conversation list endpoint | Already installed, patterns established |
| redis.asyncio | current (already in use) | Scan conv:meta keys | Already used in assist.py |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| @base-ui/react | 1.3.0 (already installed) | Accessible tabs/navigation | Role navigation toggle |
| vitest + @testing-library/react | current (already in use) | Component and hook tests | All new components |
| fakeredis.aioredis | current (already in use) | FastAPI tests without real Redis | New conversation list endpoint tests |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Redis key scan for conversation list | PostgreSQL query | Redis scan is O(N) keyspace but avoids a DB schema change; conv:meta keys are the source of truth for active conversations already |
| React state for view toggle | URL-based routing (/dashboard/agent, /dashboard/manager) | URL routing adds complexity; a simple state toggle is sufficient for v1.1 with no auth |

**Installation:**
No new packages required. All dependencies are already in `widget/package.json`.

---

## Architecture Patterns

### Recommended Project Structure

New files to add in `widget/`:
```
widget/
├── app/
│   └── dashboard/
│       └── page.tsx          # New: two-pane dashboard layout + view toggle
├── components/
│   ├── ConversationList.tsx  # New: conversation list pane (DASH-01)
│   ├── ConversationItem.tsx  # New: single row — channel badge, sentiment, preview
│   └── NavBar.tsx            # New: agent/manager view toggle (DASH-04)
├── hooks/
│   └── useConversationList.ts  # New: polling hook for GET /api/v1/conversations
└── lib/
    └── types.ts              # Extend: add ConversationSummary and ViewMode types
```

New files to add in `fastapi/`:
```
fastapi/
├── routers/
│   └── conversations.py      # New: GET /api/v1/conversations endpoint (DASH-01)
├── tests/
│   └── test_conversations_router.py  # New: tests for conversation list
```

### Pattern 1: Controlled conversationId in useAssistStream

The existing `useAssistStream` uses `window.postMessage` to receive the conversation ID. In the dashboard, the agent clicks a conversation row. The hook must support a controlled prop.

**What:** Refactor `useAssistStream` to accept an optional `conversationId` prop. When provided, the hook skips the postMessage listener and treats the prop as the source of truth. When the prop changes, the hook resets and reconnects exactly as it does today on `SET_CONVERSATION`.

**When to use:** Any render path where conversation selection is app-state-driven (dashboard), not iframe-postMessage-driven (Chatwoot widget).

**Example:**
```typescript
// Extend signature — backwards compatible
export function useAssistStream(conversationId?: string | null): AssistState {
  // If conversationId prop provided, skip postMessage effect entirely
  // Wire prop changes directly to SET_CONVERSATION dispatch
}
```

Important: the existing `conversationId` type in state is `number | null`. Phase 10 migrated IDs to TEXT strings throughout the backend. The `useAssistStream` hook still uses `number`. The dashboard implementation should use `string` for conversation IDs and update the types accordingly — this aligns with the `GenericWebhookEvent.conversation_id: str` schema.

### Pattern 2: Conversation List via Redis Key Scan

**What:** FastAPI endpoint scans `conv:meta:*` keys in Redis. Each key is a hash with at minimum `contact_id`. The endpoint also reads `conv:buffer:{id}` for the last message preview and `assist:card:{id}` for cached sentiment/name.

**When to use:** DASH-01 requires active conversation list with channel badge, sentiment, and last message preview.

**Example:**
```python
# fastapi/routers/conversations.py
@router.get("/api/v1/conversations")
async def list_conversations() -> list[ConversationItem]:
    # SCAN conv:meta:* keys
    # For each key: HGETALL for contact_id, channel
    # LINDEX conv:buffer:{id} -1 for last message preview
    # GET assist:card:{id} for cached sentiment
    pass
```

**Pitfall:** Redis `SCAN` with `MATCH conv:meta:*` is non-blocking and cursor-based, but returns a variable number of keys per call. Loop until cursor returns 0. Do not use `KEYS` — it blocks.

### Pattern 3: Two-Pane Dashboard Layout

**What:** CSS flexbox or grid two-column layout. Left pane: conversation list (fixed width ~300px, scrollable). Right pane: assist panel (fills remaining space). On conversation select, right pane shows AssistPanel driven by the selected conversation ID.

**Example:**
```typescript
// app/dashboard/page.tsx
export default function DashboardPage() {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [view, setView] = useState<"agent" | "manager">("agent");
  const assistState = useAssistStream(selectedId);

  return (
    <div className="h-screen flex flex-col">
      <NavBar view={view} onViewChange={setView} />
      <div className="flex flex-1 overflow-hidden">
        <ConversationList onSelect={setSelectedId} selectedId={selectedId} />
        {view === "agent" && <AssistPanel state={assistState} />}
        {view === "manager" && <ManagerPlaceholder />}
      </div>
    </div>
  );
}
```

### Pattern 4: Nginx Routing for /dashboard

The current nginx.conf routes `/widget` to `dashboard_app` (Next.js on port 3000). The dashboard needs to be reachable at `/dashboard`. The Next.js app currently has `basePath: "/widget"` in `next.config.ts`.

**Options:**
1. Add a second basePath — not possible in Next.js (one basePath per app).
2. Add a `/dashboard` nginx location pointing to the same `dashboard_app` upstream — works if the Next.js app removes or changes `basePath` to accommodate both paths.
3. Change `basePath` from `/widget` to empty and serve the app at both `/widget` and `/dashboard` via nginx rewrites.

**Recommended:** Change `basePath` to empty string (remove it). Update nginx to route both `/widget` and `/dashboard` to `dashboard_app`. The app's internal routes (`/`, `/dashboard`, `/mock`) remain unchanged. The Chatwoot iframe URL for the widget must be updated to remove the `/widget` prefix — or nginx can rewrite `/widget/` requests to `/`.

**Critical check from STATE.md:** "Phase 11: Nginx Basic Auth volume mount status unknown — inspect docker-compose.yml nginx volumes before implementing Basic Auth gate on /dashboard." Basic Auth is not in scope for v1.1 (AUTH-01 is deferred to v2), but the volume mount check is relevant for understanding nginx config mutability.

### Pattern 5: Polling for Conversation List (useConversationList)

The requirements do not specify real-time updates for the conversation list. A simple polling hook at 5-second intervals is sufficient for v1.1. SSE or WebSocket for the list is deferred per the Out of Scope table ("Real-time WebSocket metrics — 30s polling sufficient").

```typescript
// hooks/useConversationList.ts
export function useConversationList() {
  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  useEffect(() => {
    const poll = async () => { /* fetch /api/v1/conversations */ };
    poll(); // immediate first load
    const id = setInterval(poll, 5000);
    return () => clearInterval(id);
  }, []);
  return conversations;
}
```

### Anti-Patterns to Avoid

- **Keeping postMessage as the only conversation ID source:** The dashboard cannot use postMessage — there is no Chatwoot parent window. The hook must be refactored to accept controlled input.
- **Using Redis KEYS instead of SCAN:** `KEYS conv:meta:*` blocks the Redis server. Use cursor-based `SCAN` with `MATCH`.
- **Adding a new Next.js app for the dashboard:** The existing widget app already has all components. A separate app would duplicate the entire stack unnecessarily.
- **Integer conversation IDs in new code:** Phase 10 migrated to TEXT. All new dashboard code must use `string` for conversation IDs throughout, consistent with `GenericWebhookEvent.conversation_id: str`.
- **Removing the postMessage path from useAssistStream:** The Chatwoot widget iframe at `/widget` still uses postMessage. The refactor must be backwards-compatible — keep postMessage path when no prop is provided.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| SSE streaming to browser | Custom fetch-based SSE | Existing `useAssistStream` + EventSource API | Already handles reconnect, Last-Event-ID, stale/degraded state |
| Stale state UI | Custom timeout logic | Existing `DegradedBanner` + `assistReducer` states | Already covers connecting/live/stale/degraded transitions |
| Channel badge icons | Custom SVG icons | `lucide-react` (already installed) | MessageCircle, Mail, Phone icons cover Chat/Email/Phone |
| Component styling | Custom CSS | Tailwind + existing `cn()` utility | Consistent with existing components |
| Redis pub/sub subscription | Custom Redis client wrapper | Existing `assist_event_generator` in `sse_hub.py` | Already handles CancelledError, cleanup, reconnect replay |

---

## Common Pitfalls

### Pitfall 1: basePath Mismatch Between Next.js and nginx
**What goes wrong:** Next.js `basePath: "/widget"` means all internal `next/link` hrefs and `next/image` src are prefixed with `/widget`. If the dashboard is at `/dashboard`, internal links break.
**Why it happens:** Next.js applies basePath to all internal routing automatically.
**How to avoid:** Remove `basePath` from `next.config.ts`. Update nginx to serve the app at both `/widget` (for Chatwoot iframe compat) and `/dashboard`. Test that existing widget route `/widget` still works after the change.
**Warning signs:** 404 on JS/CSS assets loaded by the dashboard page; `Link` components navigating to wrong paths.

### Pitfall 2: conversation_id Type Inconsistency
**What goes wrong:** `useAssistStream` passes `conversationId` as `number` to fetch URLs. Redis keys use string IDs. The FastAPI `assist.py` router still has `conversation_id: int` in the path parameter. New dashboard code passing string IDs will work at runtime (URL coercion) but TypeScript types will mismatch.
**Why it happens:** Phase 10 migrated to TEXT but the existing assist router type annotations were not updated (noted in STATE.md as deferred cleanup).
**How to avoid:** In the dashboard, use `string` for all conversation IDs in new types and components. The fetch URL interpolation works regardless. Do not introduce a new `number` conversion.
**Warning signs:** TypeScript errors on `conversationId` type; `NaN` in Redis keys if conversion fails.

### Pitfall 3: postMessage Listener Conflict
**What goes wrong:** If `useAssistStream` keeps the postMessage listener active in the dashboard (no Chatwoot parent), it never fires. The hook starts in `idle` state and never transitions. The assist panel shows "Select a conversation" even after an agent clicks a row.
**Why it happens:** The existing hook effect fires `window.postMessage('chatwoot-dashboard-app:fetch-info', '*')` on mount and waits for `appContext` response. In the standalone dashboard, no parent iframe answers.
**How to avoid:** When `conversationId` prop is provided to the hook, skip the postMessage effect entirely. Only register the postMessage listener when the prop is `undefined` (Chatwoot iframe path).
**Warning signs:** Panel stays `idle` after conversation selection; console shows postMessage sent but no response.

### Pitfall 4: Redis SCAN Returns Empty on Cold Start
**What goes wrong:** `GET /api/v1/conversations` returns an empty list even when conversations are in progress, because `conv:meta:*` keys don't exist yet (messages haven't been ingested).
**Why it happens:** `conv:meta:{id}` is written by the ingest pipeline when a webhook fires. In development/demo, no real webhooks are firing.
**How to avoid:** Return empty list gracefully (not an error). Conversation list shows "No active conversations" state. Consider seeding mock data in development via the existing `seed_mock_data.py` script.
**Warning signs:** Empty list in production with active conversations; `404` or `500` instead of `[]`.

### Pitfall 5: SSE Reconnect After Conversation Switch
**What goes wrong:** Agent switches conversations quickly; the old SSE connection is still open and delivers stale events to the new panel.
**Why it happens:** EventSource is closed in the cleanup function of the `useEffect`, but if the component re-renders before the old generator yields its final event, both connections briefly coexist.
**How to avoid:** This is already handled correctly in `useAssistStream` via the `cancelled` flag pattern. Verify the new controlled-prop path also sets `cancelled = true` in the cleanup. No new logic required — just preserve the existing cleanup pattern.
**Warning signs:** Assist panel shows data for wrong conversation after switching.

---

## Code Examples

Verified patterns from existing codebase:

### Redis SCAN pattern (new conversations endpoint)
```python
# Source: Redis official docs — cursor-based SCAN
async def scan_conversation_meta_keys(redis_client) -> list[str]:
    keys = []
    cursor = 0
    while True:
        cursor, batch = await redis_client.scan(cursor, match="conv:meta:*", count=100)
        keys.extend(batch)
        if cursor == 0:
            break
    return [k.decode() if isinstance(k, bytes) else k for k in keys]
```

### Controlled conversationId prop pattern
```typescript
// Source: existing useAssistStream.ts — extend Effect 1 to be conditional
export function useAssistStream(conversationId?: string | null): AssistState {
  const [state, dispatch] = useReducer(assistReducer, initialState);

  // Effect 1: postMessage path — only when no prop provided (Chatwoot iframe mode)
  useEffect(() => {
    if (conversationId !== undefined) return; // controlled mode — skip postMessage
    // existing postMessage listener logic...
  }, [conversationId]);

  // Effect 2: controlled prop path — fires when prop changes
  useEffect(() => {
    if (conversationId === undefined) return; // uncontrolled mode — skip
    if (conversationId === null) {
      dispatch({ type: "RESET" });
      return;
    }
    dispatch({ type: "SET_CONVERSATION", payload: conversationId });
  }, [conversationId]);

  // Effect 3: existing SSE + fetch logic — keyed on state.conversationId (unchanged)
  // ...
}
```

### Next.js route: /dashboard
```typescript
// widget/app/dashboard/page.tsx
"use client";
import { useState } from "react";
import { ConversationList } from "@/components/ConversationList";
import { AssistPanel } from "@/components/AssistPanel";
import { NavBar } from "@/components/NavBar";
import { useAssistStream } from "@/hooks/useAssistStream";

export default function DashboardPage() {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [view, setView] = useState<"agent" | "manager">("agent");
  const assistState = useAssistStream(selectedId);

  return (
    <div className="h-screen flex flex-col">
      <NavBar view={view} onViewChange={setView} />
      <div className="flex flex-1 overflow-hidden">
        <ConversationList
          selectedId={selectedId}
          onSelect={setSelectedId}
        />
        <main className="flex-1 overflow-y-auto">
          {view === "agent" ? (
            <AssistPanel state={assistState} />
          ) : (
            <div className="p-4 text-sm text-muted-foreground">
              Manager analytics — Phase 12
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
```

### Existing stale/degraded state machine (reference — do not modify)
```typescript
// Source: widget/hooks/useAssistStream.ts (verified)
// Status transitions:
// idle → connecting (SET_CONVERSATION)
// connecting → live (ASSIST_UPDATE)
// live → stale (SSE_ERROR with data)
// connecting → degraded (STARTUP_TIMEOUT, no data after 10s)
// stale → live (ASSIST_UPDATE arrives)
// any → stale (SSE_CLOSED with data)
// any → degraded (SSE_CLOSED without data)
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Chatwoot iframe widget only | Standalone dashboard route | Phase 11 | Agents can use without Chatwoot |
| postMessage-only conv ID | Controlled prop + postMessage fallback | Phase 11 | Dashboard and iframe can share the hook |
| integer conversation IDs | TEXT (string) conversation IDs | Phase 10 | New dashboard components must use string type |
| /widget basePath | No basePath (serve at both /widget and /dashboard) | Phase 11 | Both URL paths work from same Next.js app |

**Deprecated/outdated:**
- `conversationId: number` in TypeScript types — migrated to `string` in dashboard path; existing widget code continues to work via runtime coercion but new code should use string
- postMessage-only `useAssistStream` — refactored to accept optional controlled prop while preserving backwards compatibility

---

## Open Questions

1. **What data is available in `conv:meta:*` hashes?**
   - What we know: `conv:meta:{conversation_id}` hash contains at least `contact_id` (used in `routers/assist.py`). The `buffer_message_task` writes channel and name to the buffer but it is unclear if channel is also written to `conv:meta`.
   - What's unclear: Whether `channel` and `last_message_preview` are stored in conv:meta or must be derived from `conv:buffer:*`.
   - Recommendation: Inspect `services/conversation_buffer.py` during plan execution. If channel is not in `conv:meta`, the conversation list endpoint reads `conv:buffer:{id}` last element for preview and derives channel from the message metadata stored there.

2. **nginx volume mount for /etc/nginx/conf.d/**
   - What we know: STATE.md flags "Nginx Basic Auth volume mount status unknown — inspect docker-compose.yml nginx volumes before implementing Basic Auth gate on /dashboard."
   - What's unclear: Whether the nginx config is mounted read-only or supports runtime reload.
   - Recommendation: Basic Auth is not in scope for v1.1. The planner should include a task to inspect docker-compose.yml nginx volumes and verify the `/dashboard` nginx location can be added without rebuild.

3. **`/widget` backwards compatibility after basePath removal**
   - What we know: Chatwoot is configured to load the widget iframe at some URL (presumably `http://host/widget`). Removing basePath changes how Next.js renders asset paths.
   - What's unclear: Whether any hardcoded `/widget` path references exist in Chatwoot configuration or browser state.
   - Recommendation: Add an nginx rewrite rule `location /widget { rewrite ^/widget(/.*)$ $1 break; proxy_pass http://dashboard_app; }` to maintain `/widget` URL while Next.js app serves from `/`. Test both `/widget` and `/dashboard` routes.

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework — FastAPI | pytest + pytest-asyncio + httpx + fakeredis |
| Framework — Next.js | vitest 4 + @testing-library/react + jsdom |
| Config file — FastAPI | `fastapi/pytest.ini` or `pyproject.toml` (existing) |
| Config file — Next.js | `widget/vitest.config.mts` (existing) |
| Quick run — FastAPI | `cd fastapi && uv run pytest tests/test_conversations_router.py -x` |
| Quick run — Next.js | `cd widget && pnpm test` |
| Full suite — FastAPI | `cd fastapi && uv run pytest` |
| Full suite — Next.js | `cd widget && pnpm test` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DASH-01 | GET /api/v1/conversations returns list with channel, sentiment, preview | unit | `cd fastapi && uv run pytest tests/test_conversations_router.py -x` | Wave 0 |
| DASH-01 | ConversationList renders items with channel badge and sentiment | unit | `cd widget && pnpm test -- --reporter=verbose` | Wave 0 |
| DASH-02 | Dashboard page renders AssistPanel wired to selected conversation | unit | `cd widget && pnpm test -- --reporter=verbose` | Wave 0 |
| DASH-02 | useAssistStream accepts controlled conversationId prop | unit | `cd widget && pnpm test -- --reporter=verbose` | ❌ Wave 0 |
| DASH-04 | NavBar renders agent/manager toggle; switching changes view | unit | `cd widget && pnpm test -- --reporter=verbose` | Wave 0 |
| DASH-05 | DegradedBanner shows stale banner on SSE drop (existing test coverage) | unit | `cd widget && pnpm test` | ✅ (existing `DegradedBanner.test.tsx`, `useAssistStream.test.ts`) |

### Sampling Rate
- **Per task commit:** `cd widget && pnpm test` and `cd fastapi && uv run pytest tests/ -x -q`
- **Per wave merge:** Full suite green in both widget and fastapi
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `fastapi/tests/test_conversations_router.py` — covers DASH-01 (GET /api/v1/conversations)
- [ ] `widget/__tests__/ConversationList.test.tsx` — covers DASH-01 (UI)
- [ ] `widget/__tests__/DashboardPage.test.tsx` — covers DASH-02 (two-pane layout)
- [ ] `widget/__tests__/NavBar.test.tsx` — covers DASH-04 (view toggle)
- [ ] `widget/__tests__/useAssistStream.controlled.test.ts` — covers DASH-02 (controlled prop mode)

*(Existing `DegradedBanner.test.tsx` and `useAssistStream.test.ts` already cover DASH-05 stale/degraded paths — no new test file needed for that requirement.)*

---

## Sources

### Primary (HIGH confidence)
- Direct codebase inspection — `widget/hooks/useAssistStream.ts` (conversation ID source, SSE lifecycle, stale/degraded state machine)
- Direct codebase inspection — `widget/components/AssistPanel.tsx`, `DegradedBanner.tsx`, `ContextCard.tsx` etc. (all UI components exist and are complete)
- Direct codebase inspection — `fastapi/routers/assist.py` (existing SSE + context card endpoints, Redis key patterns)
- Direct codebase inspection — `fastapi/services/sse_hub.py` (Redis pub/sub → SSE generator, reconnect replay)
- Direct codebase inspection — `widget/next.config.ts` (basePath: "/widget", standalone output)
- Direct codebase inspection — `nginx/nginx.conf` (upstream topology, /widget routing)
- Direct codebase inspection — `.planning/STATE.md` (nginx Basic Auth concern, conversation_id migration, architecture decisions)
- Direct codebase inspection — `.planning/REQUIREMENTS.md` (DASH-01/02/04/05 scope, DASH-03 deferred to Phase 12)

### Secondary (MEDIUM confidence)
- Redis SCAN docs (cursor-based pattern) — standard Redis operation, well-established

### Tertiary (LOW confidence)
- None

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries already in project, no new dependencies
- Architecture: HIGH — based on direct codebase reading; all patterns are extensions of existing code
- Pitfalls: HIGH — pitfalls 1-3 derived directly from code; pitfall 4-5 from operational observation
- Open questions: MEDIUM — conv:meta key contents unverified without running the ingest pipeline

**Research date:** 2026-03-13
**Valid until:** 2026-04-13 (stable stack, no fast-moving dependencies)
