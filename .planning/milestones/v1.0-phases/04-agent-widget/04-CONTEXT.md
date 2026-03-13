# Phase 4: Agent Widget - Context

**Gathered:** 2026-03-12
**Status:** Ready for planning

<domain>
## Phase Boundary

Agents see all assist outputs inside the Chatwoot sidebar without leaving their workspace — rendered progressively and showing a degraded state when the pipeline is unavailable. This phase builds the frontend widget only. Backend SSE hub, context card REST endpoint, and Redis pub/sub are already built in Phase 3.

</domain>

<decisions>
## Implementation Decisions

### Widget Tech Stack
- **Next.js** App Router as the framework — runs as its own Docker container in docker-compose
- **shadcn/ui + Tailwind CSS** for styling — pre-built accessible components (Card, Badge, Button) on Radix primitives
- Source code lives at **`widget/`** at project root, parallel to `fastapi/`
- **Nginx proxies `/widget/*`** to the Next.js container — follows existing single-gateway architecture
- Chatwoot Dashboard App iframe URL points to the Nginx `/widget/` route
- Separate Dockerfile for the widget container

### Panel Layout & Density
- **Stacked cards, all visible** — top-to-bottom order: Context Card → Sentiment → Suggested Responses → Actions → Summary
- Each section in a compact shadcn Card component
- Scrollable if content exceeds the ~360px sidebar viewport height
- **Sentiment displayed as inline badge** with color-coded pill (green/yellow/orange/red) + trend arrow (↑↓→) — sits next to or below the context card, not a separate section
- **Suggested responses as clickable cards** — each shows full text + tone badge. Click copies to clipboard. Agent pastes into Chatwoot composer to review/edit before sending
- **No tabs, no accordions** — all information visible at a glance without interaction

### Progressive Rendering
- **Context card loads instantly** from REST endpoint (`GET /api/v1/assist/{id}/context`) — cached 60s in Redis
- **Skeleton shimmer placeholders** below context card for suggestions/actions/summary while SSE connects and Claude responds
- Content replaces skeletons as each section arrives from SSE `assist_update` events
- **Conversation ID from postMessage** — widget listens for Chatwoot `appContext` postMessage event (validated in Phase 1 spike). On conversation switch, Chatwoot sends new `appContext` → widget resubscribes SSE to the new conversation
- **Subtle fade transition** when assist updates arrive — content fades out briefly, fades in with new data. Sentiment badge color transitions smoothly. No jarring flash

### Degraded State (WIDGET-03)
- **Top amber banner**: "AI assist temporarily unavailable" — displayed when SSE connection fails or `error` event received
- **Last-known data preserved** with subtle "stale" badge and muted styling on all sections
- **Stale suggestions remain interactive** — copy-to-clipboard still works. Agent judges relevance. Badge makes staleness clear
- **Banner auto-dismisses** when SSE reconnects successfully
- **First-load with pipeline down**: show "AI assist is starting up" card with subtle spinner. After 10s timeout with no SSE data, switch to degraded banner: "AI assist unavailable — will retry automatically"
- **No overlay, no blocking** — agent can always read and interact with whatever data is available

### Claude's Discretion
- Exact shadcn/ui component composition and Tailwind class choices
- Skeleton shimmer animation timing and style
- Fade transition duration and easing curve
- Exact color palette for sentiment badges (within green/yellow/orange/red family)
- SSE reconnection backoff strategy and timing
- Next.js App Router page structure and component decomposition
- Widget Dockerfile base image and build optimization

</decisions>

<specifics>
## Specific Ideas

- The spike page (`fastapi/static/spike/dashboard.html`) is a working reference for postMessage handling — the widget's postMessage listener should follow the same pattern (listen for `appContext` event, extract `conversation`, `contact`, `currentAgent`)
- Context card REST endpoint serves as the initial state when SSE connection opens — call REST first, then subscribe to SSE for updates (same pattern documented in Phase 3 context)
- The existing `ContextCardResponse` Pydantic model (`assist_schemas.py`) defines the exact shape of context card data the widget will receive
- The `AssistResponse` model defines the SSE payload shape — widget must render: `sentiment`, `suggested_responses` (always 3), `next_best_actions` (1-3), `conversation_summary` (3-5 bullets)

</specifics>

<code_context>
## Existing Code Insights

### Reusable Assets
- `fastapi/static/spike/dashboard.html`: Working postMessage listener for Chatwoot appContext — reference implementation for widget's message handling
- `fastapi/routers/assist.py`: REST context card endpoint + SSE stream endpoint — the API surface the widget consumes
- `fastapi/services/sse_hub.py`: SSE event generator with reconnect support via Last-Event-ID — widget must send this header on reconnect
- `fastapi/services/assist_schemas.py`: `ContextCardResponse` and `AssistResponse` Pydantic models — define the exact JSON shapes the widget renders

### Established Patterns
- Nginx as single external gateway — widget container added to docker-compose, proxied via Nginx route
- Docker health checks with `depends_on: condition: service_healthy` — widget container should follow this pattern
- SSE event types: `assist_update` (normal data), `close` (conversation resolved), `error` (pipeline failure) — widget handles all three
- Redis-cached context card with 60s TTL — widget can fetch aggressively knowing the backend caches

### Integration Points
- Chatwoot → iframe → widget: postMessage delivers conversation_id and contact data
- Widget → FastAPI (via Nginx): REST call for context card, SSE subscription for live updates
- Widget → Nginx: new proxy route `/widget/*` → Next.js container
- docker-compose.yml: new `widget` service with Dockerfile, health check, Nginx upstream

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 04-agent-widget*
*Context gathered: 2026-03-12*
