# Technology Stack

**Project:** AI Context — v1.1 Platform-Agnostic Dashboard (Milestone Additions)
**Researched:** 2026-03-13
**Confidence:** HIGH (core patterns) / MEDIUM (Langflow v2 workflow API, beta)

> This file covers only what is NEW for v1.1. The existing validated stack
> (FastAPI, Celery, PostgreSQL, Redis, Next.js 15, shadcn/ui, Tailwind, Gemini,
> Claude, Docker Compose, Nginx, Langflow 1.8.0, Langfuse, Twenty CRM) is
> unchanged — do not re-introduce or alter those decisions.

---

## Feature Area 1: Langflow Webhook Trigger Integration

### The Problem

v1.0 calls Langflow synchronously via `POST /api/v1/run/{flow_id}` and blocks
waiting for the response. v1.1 decouples this: aictx fires a webhook at Langflow
and Langflow POSTs results back to aictx when done.

### Integration Pattern: Two-Step Webhook Pair

**Step 1 — aictx triggers Langflow (push)**

Langflow exposes `POST /api/v1/webhook/{flow_id}` as an inbound webhook
endpoint. The flow must contain a **Webhook component** as its entry node; this
is what makes the `/webhook/` path available. Calling `/api/v1/run/{flow_id}`
on a webhook-triggered flow does NOT work — the path changes.

Trigger call (from aictx Celery worker):

```python
# Existing httpx dependency — no new library required
await httpx.AsyncClient().post(
    f"{LANGFLOW_URL}/api/v1/webhook/{flow_id}",
    json={"conversation_id": "...", "text": "..."},
    headers={"x-api-key": LANGFLOW_API_KEY},
)
# Returns: {"message": "Task started in the background", "status": "in progress"}
# No job_id, no result — Langflow executes asynchronously.
```

**Confidence: HIGH** — Verified at docs.langflow.org/webhook. Langflow 1.8.0
adds `LANGFLOW_WEBHOOK_AUTH_ENABLE` env var for key-based webhook auth; already
aligned with `x-api-key` pattern in use.

**Step 2 — Langflow calls back to aictx (result delivery)**

Langflow has no native "result callback" mechanism. The webhook response is
always `{"message": "Task started in the background", "status": "in progress"}`.
**Langflow does not return a job_id from the webhook path.** Polling is not
possible from this endpoint.

The solution: place a **Langflow API Request component** at the END of the
flow. This component makes an outbound HTTP POST to aictx's result callback
endpoint, carrying the flow's computed output.

```
[Webhook Component]
     ↓
[Parser Component]
     ↓
[Gemini / Claude components]
     ↓
[API Request Component]  →  POST http://aictx:8000/api/v1/langflow/result
```

The API Request component is a built-in Langflow component (confirmed at
docs.langflow.org/api-request). It supports custom URL, method, headers, and
body dictionary. No custom component required.

**New aictx endpoint required:** `POST /api/v1/langflow/result`
This endpoint receives the structured result payload from Langflow, validates an
HMAC or shared secret header, and dispatches downstream (Redis pub/sub for SSE).

**Confidence: HIGH** — API Request component confirmed in Langflow docs with
full POST + custom headers + body support. Pattern is the only viable approach
given Langflow webhook's async-only design.

### What NOT to Use

| Avoid | Why |
|-------|-----|
| Langflow v2 workflow API (`/api/v2/workflows`) | Beta as of Langflow 1.8, background job polling exists but requires Langflow to expose job_id and a poll loop on aictx side — adds complexity with no benefit vs. API Request component callback |
| Synchronous `/api/v1/run/{flow_id}` | Blocks Celery worker for the full LLM call duration (3–15s), prevents queue throughput scaling, incompatible with v1.1 push-based architecture |
| Langflow native streaming (SSE from Langflow) | Requires keeping a long-lived connection open to Langflow from aictx, re-introduces blocking; existing Redis pub/sub → SSE layer already solves real-time delivery |

### No New Python Libraries Required

All Langflow integration uses the existing `httpx` dependency (already in
pyproject.toml at `>=0.28.0`). The new result callback router is a standard
FastAPI router. No additions to pyproject.toml for this feature area.

---

## Feature Area 2: Generic Webhook Schema

### The Problem

v1.0 hardcodes Chatwoot's payload structure throughout the webhook router and
task dispatchers. v1.1 decouples ingestion from the source platform by defining
a canonical internal event schema.

### Design Pattern: Adapter + Canonical Schema

The canonical schema is a **Pydantic v2 model** — no new library, Pydantic is
already in the stack at `>=2.9.0`.

```python
class WebhookEvent(BaseModel):
    """Platform-agnostic webhook event. All platform adapters normalize to this."""
    event_id: str          # Globally unique — used for deduplication
    platform: str          # "chatwoot" | "zendesk" | "intercom" | "generic"
    event_type: str        # "message_created" | "conversation_resolved" | "voice_message"
    conversation_id: str
    contact_id: str
    contact_email: str | None
    contact_name: str | None
    channel: str           # "chat" | "email" | "voice"
    content: str | None    # Text content if text message
    audio_url: str | None  # Audio URL if voice message
    timestamp: datetime
    raw: dict              # Original payload preserved for adapter debugging
```

### HMAC Verification Pattern

Each platform uses a different signature header name and algorithm. The generic
endpoint accepts a **platform hint** (query param or path segment) to select the
right verifier:

```
POST /api/v1/webhooks/ingest?platform=chatwoot
POST /api/v1/webhooks/ingest?platform=generic
```

The existing `hmac_verifier.py` is Chatwoot-specific (reads
`X-Chatwoot-Signature`). v1.1 needs a verifier registry:

```python
VERIFIERS: dict[str, Callable] = {
    "chatwoot": verify_chatwoot_signature,   # existing
    "generic":  verify_generic_hmac,         # new — reads X-Webhook-Signature
}
```

The generic verifier uses `hmac.compare_digest` with HMAC-SHA256 — same
standard Python `hmac` library, no new dependency.

**Confidence: HIGH** — Python stdlib `hmac` module. Pattern is OWASP standard
for webhook signature verification. Multiple authoritative sources confirm
(Svix guide, Stripe docs, GitHub webhook docs all use this pattern).

### What NOT to Add

| Avoid | Why |
|-------|-----|
| svix Python SDK | Svix is a managed webhook service — adds external SaaS dependency, violates self-hosted constraint |
| jsonschema validation library | Pydantic v2 already provides schema validation with better ergonomics and type inference |
| Platform-specific adapter libraries (e.g. chatwoot-python) | Unofficial, unmaintained; direct payload normalization in ~30 lines is more reliable |

### No New Python Libraries Required

Pydantic v2 (already present), stdlib `hmac`+`hashlib`, existing `redis.asyncio`
for deduplication. The new router module is a refactor of existing
`routers/webhooks.py` into a generic pattern — no pyproject.toml changes.

---

## Feature Area 3: Standalone Next.js Dashboard

### Architecture Decision

Replace the Chatwoot-embedded iframe widget with a standalone Next.js 15 App
Router application. The existing `widget/` directory becomes `dashboard/` — same
framework, different scope.

The dashboard serves two views from one Next.js app using **route groups**:
- `(agent)/workspace` — real-time assist panel (mirrors current widget behavior)
- `(manager)/analytics` — aggregated metrics, sentiment trends, volume charts

Route groups `(agent)` and `(manager)` share no layout, keeping bundle sizes
separate and navigation logic isolated.

### New Frontend Libraries

#### 1. shadcn/ui Chart Components (via Recharts)

**What:** shadcn/ui ships 53 chart components (bar, line, area, pie, radar)
styled with CSS variables that auto-adapt to light/dark mode. These are
copy-paste components — no separate npm package. They use Recharts as the
underlying renderer.

**Why:** The dashboard already uses shadcn/ui (`shadcn@^4.0.5` in package.json).
Adding chart components is zero-friction — run `npx shadcn@latest add chart`
and the component lands in `components/ui/chart.tsx`. No additional bundle
weight beyond what Recharts adds.

**Recharts version note:** shadcn/ui currently uses Recharts v2. An upgrade to
Recharts v3 is in progress (GitHub issue #7669) but not yet released. Use
whatever Recharts version shadcn installs — do not pin Recharts separately.

**Confidence: HIGH** — Verified at ui.shadcn.com/charts. shadcn chart
components are the canonical choice when already using shadcn/ui.

**Install:**
```bash
# From the dashboard directory (formerly widget/)
pnpm dlx shadcn@latest add chart
# Installs: recharts (as dependency), chart.tsx component
```

#### 2. date-fns (^4.x)

**What:** Date formatting and manipulation for analytics time ranges (last 7
days, last 30 days, etc.).

**Why:** Analytics views need human-readable date labels on chart axes and
range selectors. `date-fns` is the standard lightweight alternative to `moment`
(deprecated) and Luxon. It is tree-shakeable, TypeScript-native, and has no
external dependencies.

**Version:** date-fns v4.x (released 2024, stable in 2026). v4 drops CommonJS
— Next.js 15 handles ESM-only packages natively.

**Confidence: MEDIUM** — npm registry confirms v4.1.0 as latest stable.
Standard choice confirmed in multiple Next.js 15 project templates.

**Install:**
```bash
pnpm add date-fns
```

#### 3. SWR (^2.x) — for Manager Analytics Data Fetching

**What:** React data fetching with stale-while-revalidate strategy. Polls
analytics endpoints on a configurable interval.

**Why:** Manager analytics (sentiment trends, volume charts, resolution times)
are aggregated metrics that tolerate 30–60s staleness. SWR provides automatic
revalidation on focus, interval polling, and error retry — all configurable.
It is 6KB gzipped, works with Next.js App Router server/client boundary, and
avoids the overhead of React Query (TanStack Query) when complex cache
invalidation is not needed.

The existing agent workspace uses `useAssistStream` (EventSource/SSE) for
real-time data — that pattern is preserved for the agent view. SWR is added
only for the manager analytics view where polling is appropriate.

**Confidence: MEDIUM** — SWR v2.3.x confirmed on npm as of March 2026.
Standard data fetching choice for Next.js projects not using TanStack Router.

**Install:**
```bash
pnpm add swr
```

### What NOT to Add to the Dashboard

| Avoid | Why |
|-------|-----|
| TanStack Query (React Query) | Over-engineered for this use case; SWR + native fetch sufficient. Add TanStack Query only if cache invalidation across views becomes complex. |
| Tremor | Would conflict with existing shadcn/ui components; Tremor's chart components are wrappers around the same Recharts — redundant |
| D3.js directly | Custom D3 requires significant boilerplate; shadcn/ui chart components cover all needed chart types (bar, line, area, pie) |
| Redux / Zustand | State is local to each view (SSE stream state for agent, SWR cache for manager); global state manager adds complexity with no benefit |
| NextAuth.js / Auth.js | Auth is deferred to v1.2 (see Project.md known tech debt item). The dashboard is network-isolated (Docker internal network + Nginx), making auth lower urgency. When added: use NextAuth.js v5 (Auth.js), which is the standard Next.js 15 App Router auth library. |
| Tailwind CSS v3 | The project already uses Tailwind v4 (`tailwindcss@^4`). Do not downgrade. shadcn/ui v4+ is compatible with Tailwind v4. |
| Next.js Pages Router | The project uses App Router. Do not mix patterns. |

### Auth Deferral Note

Auth on assist endpoints is listed as known tech debt. For v1.1, the dashboard
maintains network-level isolation (Docker internal + Nginx proxy). When v1.2
adds auth, the recommended path is:

- **Backend:** FastAPI `python-jose[cryptography]` for JWT creation/verification
  (lightweight, no new service needed, plays well with Celery worker contexts)
- **Frontend:** NextAuth.js v5 (Auth.js) with credentials provider calling
  aictx's `/auth/token` endpoint
- **Do NOT use** Keycloak or Authelia for v1.2 unless multi-tenant SSO is
  required — they introduce significant operational overhead for a single-tenant
  self-hosted deployment

**Confidence: MEDIUM** — Auth is deferred; recommendation based on Next.js 15
community consensus for self-hosted deployments (multiple 2025-2026 sources).

---

## Rename: fastapi → aictx

The backend directory renames from `fastapi/` to `aictx/`. Changes required:

| Location | Change |
|----------|--------|
| `docker-compose.yml` | `build: ./fastapi` → `build: ./aictx`; service names `fastapi`, `fastapi-worker`, `fastapi-assist-worker`, `fastapi-crm-worker` → `aictx`, `aictx-worker`, `aictx-assist-worker`, `aictx-crm-worker` |
| `fastapi.env` / `fastapi.env.example` | Rename to `aictx.env` / `aictx.env.example` |
| `nginx/nginx.conf` | Update `proxy_pass` targets to `http://aictx:8000` |
| `pyproject.toml` | `name = "ai-context-aictx"` |
| Internal imports | No change — Python imports by package path, not directory name |

No new libraries required for the rename.

---

## Complete v1.1 Additions Summary

### Python (aictx backend)

| Package | Version | Purpose | Action |
|---------|---------|---------|--------|
| `httpx` | `>=0.28.0` | Langflow webhook trigger + result callback | Already present — no change |
| `pydantic` | `>=2.9.0` | Generic webhook canonical schema models | Already present — no change |
| `hmac`, `hashlib` | stdlib | Generic HMAC verifier registry | stdlib — no install |

**Net pyproject.toml changes: NONE.**

### TypeScript (dashboard / Next.js)

| Package | Version | Purpose | Action |
|---------|---------|---------|--------|
| `recharts` | (installed by shadcn chart) | Chart rendering engine | Installed by `pnpm dlx shadcn@latest add chart` |
| `date-fns` | `^4.x` | Date formatting for analytics time axes | `pnpm add date-fns` |
| `swr` | `^2.x` | Analytics data polling in manager view | `pnpm add swr` |

**Net new production dependencies: 3** (recharts indirect, date-fns, swr).

---

## Installation Commands

```bash
# Python backend — no new dependencies for v1.1
# All Langflow integration uses existing httpx

# Dashboard (run from dashboard/ directory, formerly widget/)
pnpm dlx shadcn@latest add chart
pnpm add date-fns swr
```

---

## Version Compatibility

| Package | Version | Compatible With | Notes |
|---------|---------|-----------------|-------|
| shadcn/ui chart | latest (copy-paste) | Next.js 15, Tailwind v4, React 19 | Copies chart.tsx into project — no version lock |
| Recharts | ^2.x (shadcn-installed) | React 18/19 | v3 upgrade pending (shadcn#7669); do not pin separately |
| date-fns | ^4.x | TypeScript 5, Next.js 15 | ESM-only in v4; Next.js 15 handles this natively |
| SWR | ^2.3.x | Next.js 15 App Router (client components only) | Cannot use in Server Components — place in `"use client"` components |
| Langflow webhook API | 1.8.0 | `POST /api/v1/webhook/{flow_id}` | Requires Webhook component as flow entry node |
| Langflow API Request | 1.8.0 | Outbound POST from flow | Built-in component, no version constraint |

---

## Sources

- Langflow webhook docs (verified 2026-03-13): https://docs.langflow.org/webhook
- Langflow API Request component: https://docs.langflow.org/api-request
- Langflow flow run endpoints: https://docs.langflow.org/api-flows-run
- Langflow 1.8 release (V2 workflow API beta, webhook auth): https://www.langflow.org/blog/langflow-1-8
- shadcn/ui charts (verified 2026-03-13): https://ui.shadcn.com/charts
- shadcn Recharts v3 migration issue: https://github.com/shadcn-ui/ui/issues/7669
- date-fns v4 npm: https://www.npmjs.com/package/date-fns
- SWR v2 docs: https://swr.vercel.app/
- Next.js 15 SSE with App Router: https://hackernoon.com/streaming-in-nextjs-15-websockets-vs-server-sent-events
- HMAC webhook signature pattern: https://www.svix.com/guides/receiving/receive-webhooks-with-python-fastapi/
- NextAuth.js v5 (deferred auth reference): https://authjs.dev/

---

*Stack research for: AI Context v1.1 — Langflow webhook trigger, generic webhook schema, standalone dashboard*
*Researched: 2026-03-13*
