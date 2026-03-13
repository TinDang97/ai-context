# Architecture Research

**Domain:** Platform-agnostic webhook ingestion, Langflow webhook trigger integration, standalone Next.js dashboard
**Researched:** 2026-03-13
**Confidence:** HIGH (based on existing codebase inspection + Langflow official docs)

---

## System Overview

### v1.0 Architecture (Current)

```
┌──────────────────────────────────────────────────────────────────┐
│                         proxy network                            │
│  ┌──────────┐   ┌──────────┐   ┌──────────────┐                 │
│  │ chatwoot │   │ fastapi  │   │    widget    │  (iframe embed) │
│  │ :3000    │   │ :8000    │   │    :3000     │                 │
│  └─────┬────┘   └────┬─────┘   └──────────────┘                 │
│        │             │                                           │
│  ┌─────▼─────────────▼─────────────────────────────────────┐    │
│  │                   nginx :80                              │    │
│  └──────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────┘
                              │
┌──────────────────────────────▼───────────────────────────────────┐
│                        internal network                           │
│  ┌──────────┐   ┌──────────────────────┐   ┌──────────────────┐  │
│  │ langflow │   │ fastapi-worker       │   │ fastapi-assist   │  │
│  │ :7860    │◄──│ (ingest,extraction)  │   │ worker (assist)  │  │
│  │ (no ext) │   │  httpx POST /run/    │   │  httpx POST /run/│  │
│  └──────────┘   └──────────────────────┘   └──────────────────┘  │
│                                                                   │
│  ┌──────────┐   ┌──────────────────────┐   ┌──────────────────┐  │
│  │ postgres │   │ redis                │   │ fastapi-crm      │  │
│  │ :5432    │   │ :6379                │   │ worker (crm)     │  │
│  └──────────┘   └──────────────────────┘   └──────────────────┘  │
└──────────────────────────────────────────────────────────────────┘

v1.0 call path (synchronous pull):
chatwoot → POST /api/v1/webhooks/chatwoot → fastapi
    → Celery task (ingest queue)
    → Celery task (extraction queue) → httpx POST /api/v1/run/{flow_id} → langflow [BLOCKS]
    → Celery task (assist queue) → httpx POST /api/v1/run/{flow_id} → langflow [BLOCKS]
    → Redis pub/sub → SSE → widget iframe (Chatwoot postMessage context)
```

### v1.1 Target Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                         proxy network                            │
│  ┌───────────────────────────────────────────────────────────┐   │
│  │                      nginx :80                            │   │
│  │  /api/v1/webhooks/* → aictx:8000                         │   │
│  │  /api/v1/assist/*   → aictx:8000 (SSE)                   │   │
│  │  /api/v1/analytics/*→ aictx:8000 (NEW)                   │   │
│  │  /dashboard/*       → dashboard:3000 (NEW standalone)    │   │
│  │  NOTE: /api/v1/langflow-callback NOT exposed publicly     │   │
│  └───────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────────┐
│                        internal network                           │
│                                                                   │
│  External Platforms        aictx (renamed from fastapi)          │
│  ┌─────────────┐           ┌─────────────────────────────┐       │
│  │ chatwoot    │──webhook──► POST /api/v1/webhooks/ingest │       │
│  │ zendesk     │           │   normalizer: platform →     │       │
│  │ custom      │           │   GenericWebhookEvent        │       │
│  └─────────────┘           └─────────────┬───────────────┘       │
│                                          │ Celery ingest queue   │
│                              ┌───────────▼───────────────┐       │
│                              │ Celery extraction/assist  │       │
│                              │ workers (fire-and-forget) │       │
│                              └───────────┬───────────────┘       │
│                                          │                       │
│                              POST /api/v1/webhook/{flow_id}      │
│                                          │                       │
│  langflow :7860 ◄────────────────────────┘                       │
│  (Webhook input component)                                        │
│       │                                                           │
│       │ (API Request component — terminal node of each flow)     │
│       │ POST http://aictx:8000/api/v1/langflow-callback          │
│       ▼                                                           │
│  aictx /api/v1/langflow-callback                                 │
│       │                                                           │
│       ├─[flow_type=extraction]──► upsert_customer_profile()      │
│       │                          postgres customer_profiles      │
│       │                          crm.enrich_crm_contact.delay()  │
│       │                                                           │
│       └─[flow_type=assist]──► redis.publish("assist:{conv_id}")  │
│                               SSE stream                         │
│                               dashboard :3000 (standalone NEW)   │
│                                                                   │
│  ┌────────────────────┐   ┌──────────────────────────────────┐   │
│  │  postgres          │   │  redis                           │   │
│  │  customer_profiles │   │  cache / pub-sub / dedup /       │   │
│  │  failed_extractions│   │  message buffer / conv timers    │   │
│  └────────────────────┘   └──────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────┘
```

---

## Component Responsibilities

### New vs Modified Components

| Component | Status | Change |
|-----------|--------|--------|
| `fastapi/` directory | **RENAMED** → `aictx/` | RENAME-01 — no logic changes |
| `docker-compose.yml` service `fastapi*` | **RENAMED** → `aictx*` | Docker service names update |
| `docker-compose.yml` service `widget` | **RENAMED** → `dashboard` | Reflects standalone scope |
| `routers/webhooks.py` | **MODIFIED** | Add generic `/api/v1/webhooks/ingest` endpoint; keep `/chatwoot` for backward compat |
| `services/hmac_verifier.py` | **MODIFIED** | Make platform-dispatching; Chatwoot HMAC becomes one path of a multi-platform verifier |
| `services/normalizer.py` | **NEW** | Translate platform-specific payloads to `GenericWebhookEvent`; one adapter function per platform |
| `services/langflow_trigger.py` | **NEW** | Fire-and-forget POST to `/api/v1/webhook/{flow_id}` with embedded `callback_url` |
| `services/langflow_client.py` | **MODIFIED** | Becomes fallback-only (direct Gemini/Anthropic); primary path moves to `langflow_trigger.py` |
| `routers/langflow_callback.py` | **NEW** | Receive Langflow result callbacks; route by `flow_type` to upsert or pub/sub |
| `routers/analytics.py` | **NEW** | REST endpoints for manager analytics queries against existing tables |
| `tasks/extraction.py` | **MODIFIED** | Replace `run_extraction_flow()` blocking call with `trigger_extraction_webhook()` fire-and-forget |
| `tasks/assist.py` | **MODIFIED** | Replace `run_assist_flow()` blocking call with `trigger_assist_webhook()` fire-and-forget |
| `widget/` directory | **RENAMED** → `dashboard/` | Scope expansion from embedded panel to standalone app |
| `dashboard/hooks/useAssistStream.ts` | **MODIFIED** | Remove Chatwoot `window.postMessage` bridge; replace with URL query param (`?conversation_id=`) |
| `dashboard/app/agent/page.tsx` | **NEW** | Agent workspace route — context card + real-time SSE assist |
| `dashboard/app/analytics/page.tsx` | **NEW** | Manager analytics route — trends, sentiment, volumes |
| `dashboard/lib/api.ts` | **NEW** | Typed fetch wrappers for aictx REST endpoints |
| `nginx/nginx.conf` | **MODIFIED** | Add `/dashboard` upstream; remove old `/widget` location; do NOT add public route for langflow-callback |

---

## Integration Points

### Integration 1: Generic Webhook Ingestion (WEBHOOK-01)

**What changes:** New endpoint replaces Chatwoot-specific one as primary entry point.

**New endpoint:**
```
POST /api/v1/webhooks/ingest
```

**Platform-agnostic schema (`GenericWebhookEvent`):**
```python
class GenericWebhookEvent(BaseModel):
    platform: str          # "chatwoot" | "zendesk" | "custom" | ...
    event_type: str        # "message_created" | "conversation_resolved" | ...
    event_id: str          # platform-provided dedup ID (used by existing dedup service)
    conversation_id: str   # platform conversation reference
    contact_id: str        # platform contact reference
    contact_email: str | None
    contact_name: str | None
    channel: str           # "chat" | "email" | "voice"
    content: str | None    # message text
    attachments: list[dict]
    raw_payload: dict      # full original payload preserved for forward compat
    timestamp: datetime
```

**Normalizer pattern** in `services/normalizer.py`:
```python
def normalize_chatwoot(payload: dict) -> GenericWebhookEvent: ...
def normalize_generic(payload: dict) -> GenericWebhookEvent: ...
```

**Verification:** `services/hmac_verifier.py` dispatches by `platform` field:
- `platform=chatwoot` → existing Chatwoot HMAC (timestamp + body, `X-Chatwoot-Signature` header)
- `platform=custom` → generic HMAC using `WEBHOOK_SECRET` env var
- Skip-verification mode: env flag `WEBHOOK_VERIFY_ENABLED=false` for trusted internal senders

**What is unchanged downstream:** `services/deduplication.py` (uses `event_id`), all Celery task interfaces, Redis buffering, profile upsert pipeline.

**Existing endpoint:** `POST /api/v1/webhooks/chatwoot` kept untouched. It delegates to the same normalizer after verification. No migration forced at this milestone.

---

### Integration 2: Langflow Webhook Trigger (WEBHOOK-02 + WEBHOOK-03)

**The core shift:** From synchronous pull to async push + callback.

**Langflow webhook behavior (confirmed via official docs and GitHub #6675):**
- `POST /api/v1/webhook/{flow_id}` returns immediately: `{"message": "Task started in the background", "status": "in progress"}`
- Does NOT return results — no task_id in the response (issue unresolved as of Sep 2025)
- There is no status polling endpoint for webhook-triggered jobs
- Results must be delivered via a callback URL embedded in the trigger payload, using the API Request component as the terminal node of each Langflow flow

**New service: `services/langflow_trigger.py`**

```python
async def trigger_extraction_webhook(
    conversation_text: str,
    conversation_id: int,
    contact_id: int,
    contact_meta: dict,
) -> None:
    """Fire-and-forget: POST to /api/v1/webhook/{flow_id}. Returns immediately."""
    flow_id = os.environ.get("LANGFLOW_EXTRACTION_FLOW_ID")
    if not flow_id:
        # Fallback: direct Gemini call (synchronous, existing behavior)
        return await run_extraction_flow(conversation_text)

    payload = {
        "conversation_text": conversation_text,
        "conversation_id": str(conversation_id),
        "contact_id": str(contact_id),
        "contact_meta": contact_meta,
        "callback_url": os.environ["AICTX_INTERNAL_URL"] + "/api/v1/langflow-callback",
        "flow_type": "extraction",
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        await client.post(
            f"{LANGFLOW_API_URL}/api/v1/webhook/{flow_id}",
            json=payload,
            headers={"x-api-key": LANGFLOW_API_KEY},
        )
    # Returns immediately — result arrives via callback

async def trigger_assist_webhook(...) -> None: ...
```

**Langflow flow design requirement:** Every flow must end with an API Request component:
- Method: POST
- URL: `{callback_url}` value from the trigger payload
- Body: `{"flow_type": "{flow_type}", "conversation_id": "{conversation_id}", "result": {output}}`

**New router: `routers/langflow_callback.py`**
```
POST /api/v1/langflow-callback
```

Callback payload:
```json
{
  "flow_type": "extraction",
  "conversation_id": "12345",
  "contact_id": "678",
  "contact_meta": {"channel": "chat", "email": "...", "name": "..."},
  "result": { ... }
}
```

Router logic:
- `flow_type=extraction` → deserialize result → `upsert_customer_profile()` → `enrich_crm_contact.delay()`
- `flow_type=assist` → deserialize `AssistResponse` → `redis.publish(f"assist:{conversation_id}", result)`
- Authentication: internal Docker network only (no public Nginx route); optionally validate `LANGFLOW_CALLBACK_SECRET` HMAC header for defense-in-depth

**Celery task changes:**
- `tasks/extraction.py`: `_run_extraction()` calls `trigger_extraction_webhook()` (fire-and-forget); the task returns after dispatch — profile upsert moves to the callback handler
- `tasks/assist.py`: same — calls `trigger_assist_webhook()` and returns; SSE publish moves to callback handler

**Timing implication:** Celery worker threads are freed immediately after webhook dispatch. Profile upsert and SSE publish latency is unchanged — it happens when Langflow calls back. End-to-end latency for the agent (time-to-SSE event) may increase slightly depending on Langflow async scheduling overhead, but Celery queue backlog pressure is eliminated.

**Fallback preservation:** When `LANGFLOW_EXTRACTION_FLOW_ID` or `LANGFLOW_ASSIST_FLOW_ID` is unset, `langflow_trigger.py` delegates to the existing direct API functions in `langflow_client.py`. This means the fallback path (direct Gemini/Anthropic) still works synchronously in both Celery task context and tests. No breaking change for environments without Langflow configured.

**New env vars required:**
```
AICTX_INTERNAL_URL=http://aictx:8000    # used to build callback_url in trigger payload
LANGFLOW_CALLBACK_SECRET=...             # optional HMAC validation on callback endpoint
```

---

### Integration 3: Standalone Next.js Dashboard (DASH-01/02/03)

**What changes:** Remove Chatwoot iframe coupling; add agent workspace and analytics routes.

**The Chatwoot coupling to remove from `hooks/useAssistStream.ts`:**
```typescript
// REMOVE — only works inside Chatwoot iframe:
window.parent.postMessage("chatwoot-dashboard-app:fetch-info", "*");
window.addEventListener("message", handleMessage);
```

**Replace with URL-param conversation ID:**
```typescript
// dashboard/hooks/useAssistStream.ts — new pattern
import { useSearchParams } from "next/navigation";

export function useAssistStream(): AssistState {
  const searchParams = useSearchParams();
  const conversationId = searchParams.get("conversation_id");
  // dispatch SET_CONVERSATION when conversationId changes
  // ...
}
```

**New route structure:**
```
dashboard/app/
├── layout.tsx               # root layout (no iframe constraints, full viewport)
├── page.tsx                 # redirect → /dashboard/agent or conversation list
├── agent/
│   └── page.tsx             # agent workspace: conversation picker + AssistPanel
└── analytics/
    └── page.tsx             # manager analytics: sentiment trends, volumes, top issues
```

**Existing components unchanged:** `AssistPanel.tsx`, `ContextCard.tsx`, `SuggestedResponses.tsx`, `NextBestActions.tsx`, `ConversationSummary.tsx`, `SentimentBadge.tsx` — all reused directly. No component changes needed to support standalone.

**Existing aictx endpoints reused unchanged:**
- `GET /api/v1/assist/{conversation_id}/context` — context card (Redis cached)
- `GET /api/v1/assist/{conversation_id}/stream` — SSE assist stream

**New aictx endpoints for analytics (DASH-02) — `routers/analytics.py`:**
```
GET /api/v1/analytics/sentiment-trend?days=7    # aggregate over customer_profiles
GET /api/v1/analytics/volume?days=30            # conversation count by day/channel
GET /api/v1/analytics/top-issues?limit=10       # most frequent issue categories
GET /api/v1/customers?page=1&limit=20           # paginated customer list
```
All queries run against existing `customer_profiles` table — no schema changes.

**Authentication consideration (tech debt from v1.0):** The standalone dashboard has a public `/dashboard` URL. The existing `assist` and `webhooks` endpoints have no auth. v1.1 should add API key authentication (header `X-API-Key` or Bearer token, validated via middleware) to all `/api/v1/` endpoints before exposing the dashboard publicly.

**SSE in standalone dashboard:** Nginx already has `proxy_buffering off` and the aictx response sets `X-Accel-Buffering: no`. These are sufficient for SSE through Nginx. No Nginx changes needed for the SSE path.

**Nginx addition needed:**
```nginx
location /dashboard/ {
    proxy_pass http://dashboard_app;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```
The old `/widget` location block is replaced.

---

## Data Flow Changes

### Flow A: Inbound Message (v1.1 — chat/email)

```
External Platform
    │
    ▼ POST /api/v1/webhooks/ingest  (or /chatwoot for backward compat)
aictx webhook router
    │ normalize_platform(payload) → GenericWebhookEvent
    │ is_duplicate(event_id) → drop or continue
    │
    ├─[message_created]──► buffer_message_task.delay() [ingest queue]
    │                       ├─ redis: buffer message in conv:{id}
    │                       ├─ cancel previous idle timer
    │                       └─ schedule trigger_extraction_task after idle timeout
    │
    └─[message_created]──► generate_assist_task.delay() [assist queue]
                                │
                                ▼ trigger_assist_webhook() → POST langflow /webhook/{id}
                            [returns immediately — 202]
                                │
                                ▼ [Langflow executes async, Claude assist flow]
                            API Request component
                            POST /api/v1/langflow-callback {flow_type: "assist"}
                                │
                                ▼ redis.publish("assist:{conversation_id}", result)
                            SSE stream → dashboard agent workspace

[on idle timeout or conversation resolved:]
trigger_extraction_task.delay() [ingest queue]
    │
    ▼ trigger_extraction_webhook() → POST langflow /webhook/{id}
[returns immediately — 202]
    │
    ▼ [Langflow executes async, Gemini extraction flow]
API Request component
POST /api/v1/langflow-callback {flow_type: "extraction"}
    │
    ▼ upsert_customer_profile() → postgres customer_profiles
    ▼ enrich_crm_contact.delay() [crm queue]
```

### Flow B: Dashboard Agent Workspace (v1.1)

```
Agent opens /dashboard/agent?conversation_id=12345
    │
    ├─► GET /api/v1/assist/12345/context (REST, cached 60s in Redis)
    │       → ContextCard renders immediately
    │
    └─► EventSource /api/v1/assist/12345/stream (SSE, long-lived)
            │
            [real-time assist_update events from Flow A above]
            │
            ▼ AssistPanel renders suggested responses, actions, sentiment
```

### Flow C: Manager Analytics (v1.1 — new)

```
Manager opens /dashboard/analytics
    │
    ├─► GET /api/v1/analytics/sentiment-trend?days=7   (polled every 60s)
    ├─► GET /api/v1/analytics/volume?days=30           (polled every 5min)
    └─► GET /api/v1/analytics/top-issues?limit=10      (polled every 5min)
            │
            ▼ SQL aggregates on customer_profiles table
            ▼ charts rendered (no new DB tables required)
```

---

## Recommended Project Structure Changes

```
aictx/                              # renamed from fastapi/
├── main.py                         # MODIFIED: add langflow_callback, analytics routers
├── routers/
│   ├── webhooks.py                 # MODIFIED: add /ingest endpoint
│   ├── assist.py                   # UNCHANGED
│   ├── langflow_callback.py        # NEW: POST /api/v1/langflow-callback
│   └── analytics.py                # NEW: GET /api/v1/analytics/*
├── services/
│   ├── normalizer.py               # NEW: platform → GenericWebhookEvent
│   ├── langflow_trigger.py         # NEW: fire-and-forget webhook dispatch
│   ├── langflow_client.py          # MODIFIED: fallback (direct API) path only
│   ├── hmac_verifier.py            # MODIFIED: platform-dispatching
│   └── [all others]                # UNCHANGED
└── tasks/
    ├── ingest.py                   # MODIFIED: dispatch via trigger, not pull
    ├── extraction.py               # MODIFIED: fire-and-forget dispatch
    ├── assist.py                   # MODIFIED: fire-and-forget dispatch
    └── crm.py                      # UNCHANGED

dashboard/                          # renamed from widget/
├── app/
│   ├── layout.tsx                  # MODIFIED: remove iframe constraints
│   ├── page.tsx                    # MODIFIED: redirect to agent or conversation list
│   ├── agent/
│   │   └── page.tsx                # NEW: agent workspace
│   └── analytics/
│       └── page.tsx                # NEW: manager analytics
├── hooks/
│   └── useAssistStream.ts          # MODIFIED: URL-param conv_id, no postMessage
├── lib/
│   ├── types.ts                    # UNCHANGED
│   ├── api.ts                      # NEW: typed aictx REST client
│   └── mock-data.ts                # UNCHANGED
└── components/                     # ALL UNCHANGED — reused directly
    ├── AssistPanel.tsx
    ├── ContextCard.tsx
    └── ...
```

---

## Architectural Patterns

### Pattern 1: Async Webhook Trigger with Embedded Callback URL

**What:** aictx triggers Langflow via `POST /api/v1/webhook/{flow_id}` with a `callback_url` field in the payload. Each Langflow flow terminates with an API Request component that POSTs results to `callback_url`.

**When to use:** When the analysis engine cannot block the caller (Langflow 1.x webhook endpoint returns immediately with no task_id).

**Trade-offs:**
- Decouples aictx from Langflow execution time (good — workers freed immediately)
- Requires each Langflow flow to be designed with an API Request terminal node (architectural constraint on flow design)
- No task tracking / polling possible — GitHub issue #6675 confirms this is unresolved in Langflow 1.x
- Callback URL must be reachable by Langflow on the internal Docker network: `http://aictx:8000`
- If Langflow fails silently after trigger, the callback never arrives — requires timeout/watchdog for production hardening (post-v1.1)

### Pattern 2: Platform Normalizer (Adapter Layer)

**What:** A thin adapter translates platform-specific webhook payloads into `GenericWebhookEvent` before business logic runs.

**When to use:** When adding a new omnichannel platform. Only the normalizer function changes — all downstream tasks and services remain platform-unaware.

**Trade-offs:**
- Clean separation between platform concerns and business logic (good)
- `raw_payload` field on `GenericWebhookEvent` preserves full fidelity for forward compatibility
- Adds one normalization layer per platform to unit-test (straightforward — pure functions with known inputs)

### Pattern 3: URL-Param Conversation Context (replaces postMessage)

**What:** Dashboard receives conversation ID via URL query param (`?conversation_id=123`) instead of Chatwoot iframe `window.postMessage`.

**When to use:** Standalone dashboard mode (not embedded in Chatwoot iframe).

**Trade-offs:**
- Decouples dashboard from Chatwoot entirely (correct for platform-agnostic goal)
- Conversation ID is bookmarkable and link-shareable (useful for deep-linking)
- Agent workspace needs a conversation list/picker UI to drive navigation (new UI component needed)

---

## Anti-Patterns

### Anti-Pattern 1: Blocking Celery Workers on Langflow /run Calls

**What people do:** Call `run_extraction_flow()` synchronously from a Celery task, waiting for Langflow to process the full LLM pipeline before the task returns.

**Why it's wrong:** Ties up a Celery worker thread for the full LLM execution time (3-15s). Under load, all extraction workers block simultaneously, creating queue backlog that delays assist for live conversations. The existing code does this.

**Do this instead:** Trigger via `POST /api/v1/webhook/{flow_id}` (fire-and-forget). Worker returns immediately. Result arrives via callback.

### Anti-Pattern 2: Exposing Langflow Callback Endpoint Publicly

**What people do:** Add `/api/v1/langflow-callback` to the public Nginx location blocks.

**Why it's wrong:** The callback endpoint executes profile upserts and Redis publishes on whatever payload it receives. Without auth, any external caller can inject arbitrary data into the pipeline. This is especially dangerous for the assist path (arbitrary SSE events to agents).

**Do this instead:** Do NOT add a public Nginx location for `/api/v1/langflow-callback`. Langflow reaches it via `http://aictx:8000` on the internal Docker network. If auth is needed, add `LANGFLOW_CALLBACK_SECRET` HMAC validation.

### Anti-Pattern 3: Polling Langflow for Webhook Task Results

**What people do:** After triggering `POST /api/v1/webhook/{flow_id}`, attempt to retrieve the result by polling a task status endpoint using the response.

**Why it's wrong:** The webhook response does not include a `task_id` (GitHub issue #6675, unresolved as of Sep 2025). There is no status polling API for webhook-triggered jobs. Any polling attempt will return nothing actionable.

**Do this instead:** Embed `callback_url` in the trigger payload. Design Langflow flows to POST results to the callback. This is the only reliable result-retrieval pattern for Langflow 1.x webhook triggers.

### Anti-Pattern 4: Retaining Chatwoot postMessage in Standalone Dashboard

**What people do:** Keep `window.parent.postMessage("chatwoot-dashboard-app:fetch-info", "*")` as "backward compat" in the standalone dashboard.

**Why it's wrong:** In standalone mode, `window.parent === window`, so the message fires to itself silently. The `appContext` event listener receives nothing, `conversationId` never sets, and the dashboard renders empty indefinitely.

**Do this instead:** Replace with `useSearchParams()` URL-param routing. Remove all Chatwoot message bridge code from the standalone app entry point.

### Anti-Pattern 5: Putting Generic and Chatwoot Normalizers in the Webhook Router

**What people do:** Add `if payload.get("event") == "message_created":` Chatwoot-specific parsing inline inside the new generic `/ingest` endpoint handler.

**Why it's wrong:** Embeds platform assumptions inside what should be a platform-agnostic router. As platforms are added, the router becomes a platform-specific switch statement.

**Do this instead:** `normalizer.py` dispatches by `platform` field → returns `GenericWebhookEvent`. Router only sees normalized events.

---

## Integration Points Summary

### Internal Component Boundaries

| Boundary | Communication | v1.1 Change |
|----------|---------------|-------------|
| External platform → aictx | HTTP POST webhook | NEW: generic `/ingest` endpoint with normalizer layer |
| aictx → Langflow | HTTP POST | CHANGED: `/api/v1/run/{id}` (sync, blocking) → `/api/v1/webhook/{id}` (async, fire-and-forget) |
| Langflow → aictx | HTTP POST | NEW: callback endpoint `/api/v1/langflow-callback` on internal network |
| aictx Celery → Redis pub/sub | Redis PUBLISH | MOVED: from Celery assist task → to callback handler |
| Redis pub/sub → Dashboard SSE | EventSource | UNCHANGED: same `/api/v1/assist/{id}/stream` endpoint |
| Dashboard → aictx (context card) | HTTP GET REST | UNCHANGED: same `/api/v1/assist/{id}/context` endpoint |
| Dashboard → aictx (analytics) | HTTP GET REST | NEW: `/api/v1/analytics/*` endpoints |
| aictx → Postgres | SQLAlchemy async | UNCHANGED |
| aictx → Twenty CRM | HTTP POST REST | UNCHANGED |

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| Langflow 1.8 | Trigger: `POST /api/v1/webhook/{flow_id}` + Receive: `POST /api/v1/langflow-callback` | Webhook returns 202 immediately, no task_id. Each flow must end with API Request component calling callback_url. LANGFLOW_WEBHOOK_AUTH_ENABLE=TRUE requires `x-api-key` header on trigger. |
| Any omnichannel platform | `POST /api/v1/webhooks/ingest` with `platform` field | Platform-specific HMAC per platform; `raw_payload` preserved for forward compat |
| Chatwoot (backward compat) | `POST /api/v1/webhooks/chatwoot` remains | Delegates to normalizer after existing HMAC verification; no migration forced |

---

## Build Order

Dependencies drive this ordering:

**Step 1 — RENAME-01:** Rename `fastapi/` → `aictx/`, update Docker Compose service names, update Nginx upstream names. Pure rename, no logic changes. Required before Step 2-4 to avoid naming confusion.

**Step 2 — WEBHOOK-01:** Implement `GenericWebhookEvent` schema + `services/normalizer.py` + new `POST /api/v1/webhooks/ingest`. Pure addition — existing `/chatwoot` endpoint stays. Tests: normalizer unit tests + integration test that ingest endpoint routes correctly. Unblocks Steps 3 and 4 independently.

**Step 3 — WEBHOOK-02 + WEBHOOK-03:** Implement `services/langflow_trigger.py` + `routers/langflow_callback.py` + modify Celery tasks. These two are a single atomic change (trigger and callback are two halves of one pattern). Requires Langflow flows to be updated with API Request terminal nodes. Fallback (direct API calls) remains functional throughout development. Depends on Step 1 (correct service URL in `AICTX_INTERNAL_URL`). Does NOT depend on Step 2.

**Step 4 — DASH-01 + DASH-03:** Rename `widget/` → `dashboard/`, remove postMessage coupling, add URL-param routing, add agent workspace route. Reuses all existing components. Depends on Step 1 (Nginx upstream rename). Does NOT depend on Steps 2 or 3.

**Step 5 — DASH-02:** Implement `routers/analytics.py` + analytics queries. Depends on Step 4 (dashboard app structure exists for the route). Can be built in parallel with Step 3.

---

## Scaling Considerations

| Scale | Architecture Adjustment |
|-------|------------------------|
| 0-1k conversations/day | Single instance of each service. Async webhook pattern reduces worker blocking significantly vs v1.0. |
| 1k-10k conversations/day | First bottleneck: Langflow async execution queue. Workers are no longer blocked (good), but Langflow must process callbacks fast enough for SSE latency targets. Scale `LANGFLOW_WORKERS` env var or run Langflow with more workers. |
| 10k+ conversations/day | `POST /api/v1/langflow-callback` becomes a hot synchronous HTTP path. Consider Redis-based callback queue: Langflow pushes to Redis stream, aictx workers drain it — eliminates HTTP overhead per callback and provides backpressure. |

---

## Sources

- [Langflow Webhook Endpoint Documentation](https://docs.langflow.org/webhook) — HIGH confidence (official); confirms async behavior, immediate 202 response, no result in response
- [Langflow Flow Trigger Endpoints](https://docs.langflow.org/api-flows-run) — HIGH confidence (official); confirms `/run` synchronous vs `/webhook` async
- [Langflow API Request Component](https://docs.langflow.org/api-request) — HIGH confidence (official); confirms POST capability for callback use
- [GitHub Issue #6675: Webhook does not return task_id](https://github.com/langflow-ai/langflow/issues/6675) — HIGH confidence; unresolved Sep 2025; confirms no polling alternative
- Existing codebase — HIGH confidence (source of truth):
  - `fastapi/services/langflow_client.py` — current synchronous pull pattern
  - `fastapi/routers/webhooks.py` — current Chatwoot-specific handler
  - `fastapi/services/sse_hub.py` — existing Redis pub/sub → SSE path
  - `widget/hooks/useAssistStream.ts` — Chatwoot postMessage coupling
  - `docker-compose.yml`, `nginx/nginx.conf` — current network topology

---
*Architecture research for: AI Context v1.1 — Platform-Agnostic Webhook Ingestion, Langflow Webhook Trigger, Standalone Dashboard*
*Researched: 2026-03-13*
