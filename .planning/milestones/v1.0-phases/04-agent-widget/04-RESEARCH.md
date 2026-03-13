# Phase 4: Agent Widget - Research

**Researched:** 2026-03-12
**Domain:** Next.js 15 App Router, shadcn/ui, SSE client, postMessage, Docker, Nginx
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **Next.js** App Router as the framework — runs as its own Docker container in docker-compose
- **shadcn/ui + Tailwind CSS** for styling — pre-built accessible components (Card, Badge, Button) on Radix primitives
- Source code lives at **`widget/`** at project root, parallel to `fastapi/`
- **Nginx proxies `/widget/*`** to the Next.js container — follows existing single-gateway architecture
- Chatwoot Dashboard App iframe URL points to the Nginx `/widget/` route
- Separate Dockerfile for the widget container
- **Stacked cards, all visible** — top-to-bottom: Context Card → Sentiment → Suggested Responses → Actions → Summary
- Each section in a compact shadcn Card component, scrollable
- **Sentiment displayed as inline badge** with color-coded pill (green/yellow/orange/red) + trend arrow (↑↓→)
- **Suggested responses as clickable cards** — click copies to clipboard
- **No tabs, no accordions** — all information visible at a glance
- Context card loads instantly from REST endpoint (`GET /api/v1/assist/{id}/context`)
- **Skeleton shimmer placeholders** for suggestions/actions/summary while SSE connects
- Content replaces skeletons as each section arrives from SSE `assist_update` events
- **Conversation ID from postMessage** — widget listens for Chatwoot `appContext` postMessage event
- **Subtle fade transition** when assist updates arrive
- **Top amber banner** when SSE fails: "AI assist temporarily unavailable"
- **Last-known data preserved** with "stale" badge and muted styling
- **Stale suggestions remain interactive** — copy-to-clipboard still works
- **Banner auto-dismisses** when SSE reconnects
- **First-load with pipeline down**: "AI assist is starting up" → 10s timeout → degraded banner
- **No overlay, no blocking** — agent always has access to available data

### Claude's Discretion
- Exact shadcn/ui component composition and Tailwind class choices
- Skeleton shimmer animation timing and style
- Fade transition duration and easing curve
- Exact color palette for sentiment badges (within green/yellow/orange/red family)
- SSE reconnection backoff strategy and timing
- Next.js App Router page structure and component decomposition
- Widget Dockerfile base image and build optimization

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| WIDGET-01 | Agent assist surfaced as embedded sidebar panel inside Chatwoot (Dashboard App iframe mechanism) | Next.js App Router serves at `/widget/`, Nginx proxies `/widget/*` → Next.js container, iframe URL is `http://localhost/widget/`. postMessage listener pattern validated in Phase 1 spike (`dashboard.html`). |
| WIDGET-02 | Widget renders progressively — context card appears immediately; suggestions stream in as Claude responds | REST call to `GET /api/v1/assist/{id}/context` first (Redis-cached 60s), then EventSource to `GET /api/v1/assist/{id}/stream`. Skeleton components while SSE connects; replace with real data on `assist_update` events. |
| WIDGET-03 | Widget shows last-known state with degraded indicator when AI pipeline unavailable — never blank | Three-state degraded machine: (1) connecting/startup (spinner), (2) data + stale badge when SSE errors, (3) amber banner. EventSource `onerror` triggers degraded state. Banner clears on successful `assist_update`. |
</phase_requirements>

## Summary

Phase 4 builds a Next.js 15 App Router single-page widget served as a Docker container, embedded in the Chatwoot agent sidebar via the Dashboard App iframe mechanism (validated in Phase 1). The widget is a pure frontend consumer: it reads conversation identity from Chatwoot's `appContext` postMessage, fetches the context card from the FastAPI REST endpoint, then subscribes to the FastAPI SSE stream for live assist updates.

The core data flow is: postMessage → extract `conversation.id` → `GET /api/v1/assist/{id}/context` → render context card → open `EventSource` to `GET /api/v1/assist/{id}/stream` → replace skeletons with real data as `assist_update` events arrive. On conversation switch, Chatwoot fires a new `appContext` message, triggering close of current EventSource and opening a new one for the new conversation ID.

The degraded state machine (WIDGET-03) handles three distinct conditions: initial connecting state (subtle spinner, 10s timeout), live data with stale indicator (SSE error after receiving data), and full unavailable state (no data + amber banner). The FastAPI SSE endpoint already handles `X-Accel-Buffering: no` via the response header, so no additional Nginx-level `proxy_buffering off` is required for the SSE route.

**Primary recommendation:** Build the widget as a single Next.js 15 App Router `"use client"` page component. Use a custom `useAssistStream` hook that encapsulates postMessage listening, REST fetch, and EventSource lifecycle. Keep state in a single reducer to handle the three-phase degraded state machine cleanly.

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| next | 15.x | Framework (App Router) | Locked decision — runs as Docker container |
| react | 19.x | UI runtime | Paired with Next.js 15 |
| typescript | 5.x | Type safety | Project standard |
| shadcn/ui | latest (CLI) | UI components (Card, Badge, Button, Skeleton) | Locked decision — Radix primitives + Tailwind |
| tailwindcss | 4.x | Styling | Bundled with shadcn/ui init in 2025 |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| vitest | ^3.x | Unit testing | Next.js official testing recommendation for App Router |
| @vitejs/plugin-react | ^4.x | React transform for Vitest | Required by Vitest setup |
| @testing-library/react | ^16.x | Component testing | Paired with Vitest |
| jsdom | ^26.x | DOM environment for tests | Required by Vitest config |
| vite-tsconfig-paths | ^5.x | TypeScript path aliases in Vitest | Supports `@/` imports |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Vitest | Jest | Jest has App Router RSC limitations in 2025; Vitest is Next.js official recommendation for App Router |
| Native EventSource | @microsoft/fetch-event-source | Native EventSource doesn't support custom request headers (needed for `Last-Event-ID`) — but the FastAPI backend reads it as a query param alternative or via standard reconnect; native is sufficient |
| Custom fade | Tailwind `transition-opacity` | Tailwind transitions are zero-dependency and sufficient for the subtle fade described |

**Installation:**
```bash
# From widget/ directory
pnpm dlx shadcn@latest init -t next
pnpm dlx shadcn@latest add card badge button skeleton
pnpm add -D vitest @vitejs/plugin-react jsdom @testing-library/react @testing-library/dom vite-tsconfig-paths
```

## Architecture Patterns

### Recommended Project Structure
```
widget/
├── app/
│   ├── layout.tsx          # Minimal layout — no nav, sets 100vh body
│   └── page.tsx            # Single page: AssistPanel (uses client hook)
├── components/
│   ├── AssistPanel.tsx     # Top-level panel, orchestrates layout
│   ├── ContextCard.tsx     # Customer name, tier, history, past issues
│   ├── SentimentBadge.tsx  # Color pill + trend arrow (↑↓→)
│   ├── SuggestedResponses.tsx  # 3 clickable cards with tone badge
│   ├── NextBestActions.tsx # 1-3 action items with priority
│   ├── ConversationSummary.tsx # 3-5 bullet points
│   ├── SkeletonPanel.tsx   # Skeleton shimmer for all sections below context
│   └── DegradedBanner.tsx  # Amber top banner
├── hooks/
│   └── useAssistStream.ts  # postMessage + REST + SSE lifecycle
├── lib/
│   └── types.ts            # TypeScript types matching AssistResponse schema
├── __tests__/
│   ├── useAssistStream.test.ts
│   ├── AssistPanel.test.tsx
│   ├── DegradedBanner.test.tsx
│   └── SuggestedResponses.test.tsx
├── next.config.ts          # output: 'standalone', basePath: '/widget'
├── vitest.config.mts
└── Dockerfile
```

### Pattern 1: postMessage Listener (Chatwoot appContext)
**What:** Widget listens for `appContext` events from the Chatwoot parent window, triggered both automatically on load and on every conversation switch.
**When to use:** This is the only mechanism to get conversation context inside the Chatwoot iframe.
**Example:**
```typescript
// Source: fastapi/static/spike/dashboard.html (validated Phase 1 spike)
// Fetch on mount, then passively listen for switches
window.parent.postMessage('chatwoot-dashboard-app:fetch-info', '*');

window.addEventListener('message', (event) => {
  const eventData = typeof event.data === 'string'
    ? JSON.parse(event.data)
    : event.data;
  if (!eventData || eventData.event !== 'appContext') return;
  const { conversation, contact, currentAgent } = eventData.data ?? {};
  // conversation.id is the key — used for REST + SSE calls
});
```

### Pattern 2: Progressive Data Load Hook
**What:** `useAssistStream` encapsulates the full data lifecycle: postMessage → REST fetch → SSE subscription → degraded state machine.
**When to use:** All widget state lives here; components are pure rendering.
**Example:**
```typescript
// Source: derived from spike, Next.js "use client" pattern
'use client';
import { useEffect, useReducer, useRef } from 'react';

type AssistState = {
  conversationId: number | null;
  contextCard: ContextCardResponse | null;
  assistData: AssistResponse | null;
  status: 'idle' | 'connecting' | 'live' | 'stale' | 'degraded';
  lastUpdated: number | null;
};

// In useEffect:
const es = new EventSource(`/api/v1/assist/${conversationId}/stream`);
es.addEventListener('assist_update', (e) => {
  const data = JSON.parse(e.data) as AssistResponse;
  dispatch({ type: 'ASSIST_UPDATE', payload: data });
});
es.addEventListener('error', () => {
  dispatch({ type: 'SSE_ERROR' });
});
es.addEventListener('close', () => {
  es.close();
  dispatch({ type: 'SSE_CLOSED' });
});

// Cleanup on conversation switch:
return () => { es.close(); };
```

### Pattern 3: SSE Reconnection with Backoff
**What:** Exponential backoff with jitter for SSE reconnection. The FastAPI backend supports `Last-Event-ID` replay, but native EventSource reconnects automatically. Manual reconnect needed only after `onerror` when implementing backoff.
**When to use:** After SSE `error` event — native reconnect is too aggressive for a backend that may be fully down.
**Example:**
```typescript
// SSE reconnection backoff strategy (Claude's discretion area)
const backoffDelays = [1000, 2000, 4000, 8000, 16000]; // ms, cap at ~16s
let attempt = 0;

function reconnect() {
  const delay = backoffDelays[Math.min(attempt, backoffDelays.length - 1)];
  attempt++;
  setTimeout(() => openSSE(conversationId), delay);
}
```

### Pattern 4: Degraded State Machine
**What:** Three-phase degraded state driven by SSE lifecycle events.
**When to use:** Covers WIDGET-03 in full.

```
idle
  └─ conversationId received
       └─ [status: connecting] (show startup card + 10s timer)
            ├─ REST success + first assist_update → [status: live]
            │     └─ assist_update → stays live (update data)
            │     └─ SSE error → [status: stale] (amber banner, stale badge)
            │          └─ reconnect + assist_update → [status: live] (banner clears)
            └─ 10s timeout, no data, SSE error → [status: degraded] (amber banner only)
```

### Pattern 5: Next.js basePath for Nginx Routing
**What:** `basePath: '/widget'` in `next.config.ts` makes all Next.js routes and assets served under `/widget/`. Nginx proxies `/widget/` to the Next.js container without path rewriting.
**When to use:** Required — Chatwoot Dashboard App iframe URL is `http://nginx/widget/`.
```typescript
// next.config.ts
const nextConfig = {
  output: 'standalone',
  basePath: '/widget',
};
```

### Anti-Patterns to Avoid
- **Not cleaning up EventSource on conversation switch:** Leaving stale EventSource connections open causes memory leaks and double-rendering. Always call `es.close()` in the useEffect cleanup.
- **Fetching REST endpoint on every SSE event:** Call REST once on conversation load to get the initial context card. SSE provides the streaming updates; REST provides the static snapshot.
- **Using `async` Server Components for the widget page:** The whole widget is `"use client"` — postMessage and EventSource are browser APIs. Do not attempt RSC for the panel logic.
- **Not sending `fetch-info` postMessage on mount:** Chatwoot only fires `appContext` on conversation switch, not on initial load. You must request it explicitly with `window.parent.postMessage('chatwoot-dashboard-app:fetch-info', '*')`.
- **X-Frame-Options blocking the iframe:** Next.js by default sends `X-Frame-Options: SAMEORIGIN`. In `next.config.ts`, override headers to remove this or allow framing from the Chatwoot origin.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Accessible UI components | Custom Card, Badge, Button | shadcn/ui (Radix primitives) | Locked decision; handles keyboard nav, focus rings, ARIA |
| Skeleton loading placeholders | Custom CSS pulsing divs | `shadcn/ui Skeleton` with `animate-pulse` | Zero boilerplate, consistent with shadcn design system |
| Clipboard copy | Custom clipboard API wrapper | `navigator.clipboard.writeText()` directly | One-liner; no library needed for this use case |
| SSE client | Custom fetch-based stream reader | Native `EventSource` | Browser-native; auto-reconnects, handles event names |
| TypeScript types for API responses | Manually written interfaces | Mirror Pydantic models verbatim from `assist_schemas.py` | Avoids type drift; schemas are already stable from Phase 3 |
| Component testing | Playwright e2e for unit behavior | Vitest + RTL for component logic | Fast feedback loop; RTL tests hooks and render output |

**Key insight:** Every problem in this phase has a well-supported browser-native or shadcn/ui solution. Custom implementations are larger, less accessible, and introduce drift from the design system.

## Common Pitfalls

### Pitfall 1: Chatwoot postMessage race condition on mount
**What goes wrong:** Widget mounts inside iframe but `appContext` event fires before the listener is attached.
**Why it happens:** `window.addEventListener('message', ...)` registers asynchronously after the parent frame sends `appContext` on iframe load.
**How to avoid:** Immediately on mount, call `window.parent.postMessage('chatwoot-dashboard-app:fetch-info', '*')` to pull the current context. This is the validated pattern from the Phase 1 spike.
**Warning signs:** Widget stays in idle/connecting state with no conversation ID appearing despite the iframe being visible.

### Pitfall 2: Nginx buffering kills SSE frames
**What goes wrong:** SSE events arrive in batches, not in real-time. Agent sees no streaming updates for 10-30 seconds then a flood of events.
**Why it happens:** Nginx default proxy buffering accumulates upstream response body before forwarding.
**How to avoid:** The FastAPI SSE endpoint already sets `X-Accel-Buffering: no` in the response headers (confirmed in `assist.py`). Nginx respects this header. However, the `/widget/*` → Next.js proxy route does NOT stream SSE — the widget talks to `/api/*` (the FastAPI upstream) for SSE. Verify Nginx `/api/` location has `proxy_http_version 1.1` and `proxy_set_header Connection ""` for chunked transfer.
**Warning signs:** SSE events arrive in bulk rather than individually; browser DevTools Network tab shows SSE stream stalling.

### Pitfall 3: NEXT_PUBLIC_* env vars in standalone output
**What goes wrong:** `NEXT_PUBLIC_API_BASE_URL` is undefined in the browser bundle.
**Why it happens:** Next.js 15.3+ has a reported regression where `NEXT_PUBLIC_*` variables defined at runtime are not inlined in standalone output in some configurations.
**How to avoid:** Since the widget always calls `/api/` (relative, proxied by Nginx), hardcode the relative path rather than relying on an env var for the API base URL. This avoids the env var issue entirely and keeps the config portable.
**Warning signs:** `fetch('/api/v1/assist/...')` works but `fetch(process.env.NEXT_PUBLIC_API_URL + '/api/...')` returns undefined.

### Pitfall 4: X-Frame-Options blocks Chatwoot iframe
**What goes wrong:** Browser console shows `Refused to display in a frame because it set 'X-Frame-Options' to 'SAMEORIGIN'`.
**Why it happens:** Next.js sets `X-Frame-Options: SAMEORIGIN` by default in its security headers.
**How to avoid:** In `next.config.ts`, add custom `headers()` config to override or remove `X-Frame-Options`:
```typescript
async headers() {
  return [{ source: '/(.*)', headers: [{ key: 'X-Frame-Options', value: 'ALLOWALL' }] }];
}
```
Since the widget is only served within Chatwoot (same Docker network), this is safe for v1.
**Warning signs:** Widget iframe shows blank white area; browser console shows frame-blocking error.

### Pitfall 5: EventSource doesn't support custom request headers
**What goes wrong:** `Last-Event-ID` on reconnect is not sent correctly, losing replay capability.
**Why it happens:** The native `EventSource` API automatically sends `Last-Event-ID` as a header on automatic reconnect — this is part of the SSE spec and works correctly. The issue only arises if you close and manually re-open EventSource (e.g., on conversation switch), in which case the new instance starts fresh with no Last-Event-ID.
**How to avoid:** On conversation switch, the widget intentionally starts fresh (new conversation, different ID). The `Last-Event-ID` replay is for network interruptions within the same conversation, which native EventSource handles automatically.
**Warning signs:** Manual reconnect after SSE error shows outdated data — mitigate by always fetching REST context card on reconnect.

### Pitfall 6: Next.js standalone output requires explicit public asset handling
**What goes wrong:** Static files in `public/` directory are not served by the standalone output server.
**Why it happens:** `output: 'standalone'` copies only server code; `public/` must be copied manually in the Dockerfile.
**How to avoid:** In Dockerfile runner stage, add `COPY --from=builder /app/public ./public` and `COPY --from=builder /app/.next/static ./.next/static`.
**Warning signs:** Fonts, icons, or other static assets return 404 in Docker.

## Code Examples

Verified patterns from official sources and established project code:

### Context Card TypeScript Types (mirroring `assist_schemas.py`)
```typescript
// Source: fastapi/services/assist_schemas.py — mirror exactly

export interface ContextCardResponse {
  name: string;
  channel_history: Array<{ channel: string; conversation_id: number; timestamp: string }>;
  inferred_tier: string; // "VIP" | "Returning" | "New"
  past_issue_summary: string;
}

export interface SentimentResult {
  label: 'positive' | 'neutral' | 'negative' | 'frustrated';
  intensity: number;  // 0.0–1.0
  trend: 'escalating' | 'stable' | 'improving';
}

export interface SuggestedResponse {
  text: string;
  tone: 'empathetic' | 'professional' | 'casual';
  confidence: number;
}

export interface NextBestAction {
  action: string;
  reason: string;
  priority: 'high' | 'medium' | 'low';
}

export interface AssistResponse {
  sentiment: SentimentResult;
  suggested_responses: [SuggestedResponse, SuggestedResponse, SuggestedResponse];
  next_best_actions: NextBestAction[];
  conversation_summary: string[];
}
```

### Next.js standalone Dockerfile (multi-stage, pnpm)
```dockerfile
# Source: https://medium.com/@she11fish/dockerizing-next-js-15-application-with-pnpm-for-production-39c841ce8323
# Adapted for project patterns (Dockerfile in widget/)

FROM node:22-alpine AS base
RUN corepack enable pnpm

FROM base AS deps
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

FROM base AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN pnpm run build

FROM base AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
RUN addgroup --system --gid 1001 nodejs
RUN adduser --system --uid 1001 nextjs
COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static
USER nextjs
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=5s --retries=5 --start-period=30s \
  CMD wget -qO- http://localhost:3000/widget || exit 1
CMD ["node", "server.js"]
```

### Nginx location block for widget (add to existing `nginx.conf`)
```nginx
# Source: nginx/nginx.conf (existing) — add upstream + location

upstream widget_app {
    server widget:3000;
}

# Add inside server {} block:
location /widget/ {
    proxy_pass http://widget_app;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

Note: SSE requests go to `/api/v1/assist/*/stream` (existing FastAPI route), not through the widget location. The existing `/api/` block handles SSE with `X-Accel-Buffering: no` from the FastAPI response header.

### Vitest config for Next.js 15 App Router
```typescript
// Source: https://nextjs.org/docs/app/guides/testing/vitest (official Next.js docs, 2026-02-27)
// widget/vitest.config.mts
import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tsconfigPaths from 'vite-tsconfig-paths'

export default defineConfig({
  plugins: [tsconfigPaths(), react()],
  test: {
    environment: 'jsdom',
  },
})
```

### shadcn Skeleton usage pattern
```typescript
// Source: https://ui.shadcn.com/docs/components/skeleton (official shadcn/ui docs)
import { Skeleton } from "@/components/ui/skeleton"

// Panel skeleton while SSE connects:
function SkeletonPanel() {
  return (
    <div className="space-y-3 p-3">
      <Skeleton className="h-4 w-3/4" />
      <Skeleton className="h-4 w-1/2" />
      <Skeleton className="h-16 w-full" />
      <Skeleton className="h-16 w-full" />
      <Skeleton className="h-16 w-full" />
    </div>
  )
}
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| shadcn init with tailwind v3 | shadcn init with Tailwind CSS v4 (inline theming, no config file) | 2025 | No `tailwind.config.ts` needed; CSS-variable theming inline |
| Next.js Pages Router | Next.js App Router (file-system based, RSC-first) | 2023, stable by 2024 | `"use client"` directive required for browser APIs |
| jest for Next.js testing | Vitest recommended by Next.js official docs for App Router | 2024-2025 | Jest has RSC compatibility issues; Vitest is the standard |
| npm with --legacy-peer-deps for React 19 | pnpm handles React 19 peer deps natively | 2024 | No flags needed with pnpm (project standard) |

**Deprecated/outdated:**
- `npx shadcn-ui@latest`: Use `pnpm dlx shadcn@latest` — the package name changed from `shadcn-ui` to `shadcn`
- `next.config.js`: Use `next.config.ts` (TypeScript config is now default)
- `output: 'export'` (static HTML): Use `output: 'standalone'` for Docker deployments

## Open Questions

1. **Chatwoot iframe URL on non-localhost deployments**
   - What we know: Dashboard App URL is configured in Chatwoot Admin → Settings → Integrations → Dashboard Apps. For v1, the URL will be `http://localhost/widget/`.
   - What's unclear: If the Chatwoot instance is accessed via a domain name (not localhost), the iframe URL must match — `/widget/` is relative but Chatwoot stores absolute URLs. This is a deployment concern, not a code concern for v1.
   - Recommendation: Hardcode `http://localhost/widget/` for v1 (local Docker setup). Document in project README.

2. **Copy-to-clipboard in iframe context**
   - What we know: `navigator.clipboard.writeText()` requires a secure context (HTTPS) or `localhost`. The widget runs on `http://localhost/widget/` in v1.
   - What's unclear: Does clipboard API work inside a cross-origin iframe at `http://localhost`? HTTP + localhost is a secure context per spec, but browsers differ.
   - Recommendation: Implement primary path with `navigator.clipboard.writeText()`. Fallback to `document.execCommand('copy')` (deprecated but widely supported in iframes). Test in Chromium on first implementation.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | Vitest ^3.x + @testing-library/react |
| Config file | `widget/vitest.config.mts` — Wave 0 creation required |
| Quick run command | `pnpm --filter widget test --run` |
| Full suite command | `pnpm --filter widget test --run --reporter=verbose` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| WIDGET-01 | `useAssistStream` extracts `conversation.id` from `appContext` postMessage | unit | `pnpm --filter widget test --run useAssistStream` | ❌ Wave 0 |
| WIDGET-01 | `useAssistStream` calls `fetch-info` on mount | unit | `pnpm --filter widget test --run useAssistStream` | ❌ Wave 0 |
| WIDGET-02 | Context card renders immediately from REST response; skeletons visible before SSE data | unit | `pnpm --filter widget test --run AssistPanel` | ❌ Wave 0 |
| WIDGET-02 | Skeletons replaced by real data when `assist_update` event fires | unit | `pnpm --filter widget test --run AssistPanel` | ❌ Wave 0 |
| WIDGET-02 | EventSource closed and re-opened on conversation switch | unit | `pnpm --filter widget test --run useAssistStream` | ❌ Wave 0 |
| WIDGET-03 | Amber banner appears on SSE error event | unit | `pnpm --filter widget test --run DegradedBanner` | ❌ Wave 0 |
| WIDGET-03 | Last-known data preserved with stale badge after SSE error | unit | `pnpm --filter widget test --run DegradedBanner` | ❌ Wave 0 |
| WIDGET-03 | Banner clears on successful reconnect + assist_update | unit | `pnpm --filter widget test --run DegradedBanner` | ❌ Wave 0 |
| WIDGET-03 | 10s timeout transitions startup state to degraded banner | unit | `pnpm --filter widget test --run useAssistStream` | ❌ Wave 0 |
| WIDGET-02 | SuggestedResponse card copies text on click | unit | `pnpm --filter widget test --run SuggestedResponses` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `pnpm --filter widget test --run`
- **Per wave merge:** `pnpm --filter widget test --run --reporter=verbose`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `widget/vitest.config.mts` — Vitest configuration (framework not yet installed)
- [ ] `widget/__tests__/useAssistStream.test.ts` — covers WIDGET-01, WIDGET-02, WIDGET-03
- [ ] `widget/__tests__/AssistPanel.test.tsx` — covers WIDGET-02 render/skeleton behavior
- [ ] `widget/__tests__/DegradedBanner.test.tsx` — covers WIDGET-03
- [ ] `widget/__tests__/SuggestedResponses.test.tsx` — covers WIDGET-02 copy interaction
- [ ] Framework install: `pnpm add -D vitest @vitejs/plugin-react jsdom @testing-library/react @testing-library/dom vite-tsconfig-paths`

## Sources

### Primary (HIGH confidence)
- `fastapi/static/spike/dashboard.html` — Validated postMessage listener pattern (Phase 1 spike, project-local)
- `fastapi/services/assist_schemas.py` — Exact SSE payload and context card shapes (project-local)
- `fastapi/routers/assist.py` — REST and SSE endpoint signatures + `X-Accel-Buffering: no` header (project-local)
- `fastapi/services/sse_hub.py` — SSE event types: `assist_update`, `close`, `error` (project-local)
- `nginx/nginx.conf` — Existing upstream/location patterns for widget integration (project-local)
- `docker-compose.yml` — Service pattern with `depends_on: condition: service_healthy` (project-local)
- [Next.js Vitest testing docs](https://nextjs.org/docs/app/guides/testing/vitest) — Official Next.js, updated 2026-02-27
- [shadcn/ui Skeleton docs](https://ui.shadcn.com/docs/components/skeleton) — Official shadcn/ui
- [shadcn/ui Next.js installation](https://ui.shadcn.com/docs/installation/next) — Official shadcn/ui

### Secondary (MEDIUM confidence)
- [Dockerizing Next.js 15 with pnpm](https://medium.com/@she11fish/dockerizing-next-js-15-application-with-pnpm-for-production-39c841ce8323) — Verified against Next.js standalone output docs
- [Next.js standalone output docs](https://nextjs.org/docs/pages/api-reference/config/next-config-js/output) — Official Next.js
- [Nginx X-Accel-Buffering for SSE](https://nginx.org/en/docs/http/ngx_http_proxy_module.html) — Official Nginx docs
- [Chatwoot Dashboard App postMessage API](https://www.chatwoot.com/hc/user-guide/articles/1677691702-how-to-use-dashboard-apps) — Official Chatwoot user guide

### Tertiary (LOW confidence)
- Next.js 15.3 regression: `NEXT_PUBLIC_*` vars undefined in standalone output (GitHub issue #80194) — flagged as known risk; mitigated by using relative API paths

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — Next.js 15, shadcn/ui, Vitest all verified via official docs; pnpm is project standard
- Architecture: HIGH — postMessage pattern directly validated in Phase 1 spike; API shapes from Phase 3 code; Nginx pattern from existing nginx.conf
- Pitfalls: HIGH for X-Frame-Options, EventSource cleanup, Chatwoot postMessage race; MEDIUM for NEXT_PUBLIC env var regression (known issue, mitigation available)

**Research date:** 2026-03-12
**Valid until:** 2026-04-12 (stable stack; Tailwind v4 + shadcn still in active development but APIs are stable for project scope)
