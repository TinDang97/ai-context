# Architecture Patterns

**Domain:** AI Customer Intelligence Platform with Real-Time Agent Assist
**Project:** ai-context
**Researched:** 2026-03-08
**Overall confidence:** HIGH (verified against official Chatwoot docs, Langflow docs, and multiple authoritative sources)

---

## Recommended Architecture

The system decomposes into five distinct runtime boundaries that communicate asynchronously. The dominant data flow is unidirectional: Chatwoot fires events → a thin webhook receiver queues them → Langflow orchestrates the AI pipeline → results are stored in a profile store → a dashboard app widget reads the store via SSE and renders for the agent.

```
┌─────────────────────────────────────────────────────────────────┐
│  CHATWOOT (omnichannel UI + conversation engine)                │
│  ┌───────────┐     ┌──────────────────┐    ┌────────────────┐  │
│  │  Agent UI  │◄───│  Dashboard App   │    │  Webhook OUT   │  │
│  │ (browser) │     │  (iframe panel)  │    │  (HMAC-signed) │  │
│  └───────────┘     └────────┬─────────┘    └───────┬────────┘  │
│                             │ postMessage           │ HTTP POST │
└─────────────────────────────┼─────────────────────-┼───────────┘
                              │                       │
                    SSE stream│                       ▼
                              │          ┌──────────────────────┐
                              │          │  WEBHOOK RECEIVER    │
                              │          │  (FastAPI service)   │
                              │          │  - HMAC verification │
                              │          │  - 200 OK immediate  │
                              │          │  - Enqueue to Redis  │
                              │          └──────────┬───────────┘
                              │                     │ Redis queue
                              │                     ▼
                              │          ┌──────────────────────┐
                              │          │  LANGFLOW ORCHESTR.  │
                              │          │  Flow A: Ingest       │
                              │          │  Flow B: Enrich       │
                              │          │  Flow C: Agent Assist │
                              │          └──────────┬───────────┘
                              │                     │
                        ┌─────┴──────┐    ┌─────────▼──────────┐
                        │  ASSIST    │    │  PROFILE STORE      │
                        │  SERVICE   │◄───│  PostgreSQL+pgvector│
                        │  (FastAPI) │    │  Redis (hot cache)  │
                        │  SSE push  │    └────────────────────-┘
                        └────────────┘
                                │
                         ┌──────▼──────┐
                         │  GEMINI API │  (multimodal extraction)
                         │  CLAUDE API │  (agent-facing reasoning)
                         └─────────────┘
```

---

## Component Boundaries

### 1. Chatwoot (Omnichannel Platform)
**Responsibility:** All customer-facing conversation channels (chat, email, voice), agent UI, conversation state management.
**What it owns:** Conversations, contacts, inboxes, agents, message history.
**Communicates outward via:**
- Webhook HTTP POST for all conversation/message events (HMAC-SHA256 signed)
- REST API (for the assist service to write private notes or labels back if needed)
**Communicates inward from:** Dashboard App iframe via postMessage

**Webhook events fired:**
- `message_created` — primary trigger for the assist pipeline
- `conversation_created` — triggers profile bootstrap
- `conversation_status_changed` — triggers close/resolution processing
- `conversation_updated` — attribute changes

**Webhook payload includes:** Account, Inbox, Contact, Conversation, Message objects.

---

### 2. Webhook Receiver (FastAPI Service)
**Responsibility:** Accept Chatwoot webhooks, verify signatures, immediately acknowledge, enqueue jobs.
**What it owns:** Nothing persistent; stateless.
**Why separate from Langflow:** Chatwoot requires a sub-second HTTP 200. Langflow flows take seconds. The receiver decouples ingestion latency from processing latency.

**Pattern:**
```
POST /webhook/chatwoot
  → verify HMAC-SHA256 header (X-Chatwoot-Signature)
  → push job to Redis queue (conversation_id, event_type, payload)
  → return 200 {"status": "accepted"}
```

**Implementation:** FastAPI + Redis (via `redis-py` or `rq`). Alternatively, Langflow's own webhook endpoint (`POST /api/v1/webhook/$FLOW_ID`) can be used directly if sub-second response tolerance exists, but a dedicated receiver is safer for production reliability.

---

### 3. Langflow Orchestration (Three Flows)
**Responsibility:** Coordinate the full AI pipeline using three distinct flows triggered by job type.
**What it owns:** Flow logic, component wiring, prompt templates.
**Trigger:** HTTP POST to Langflow `/api/v1/run/$FLOW_ID` (authenticated via `x-api-key`).

**Flow A — Ingest & Extract (Gemini pipeline):**
```
Webhook job → Langflow Flow A
  → Pull full conversation from Chatwoot REST API
  → If voice: route to transcription (Gemini Audio API)
  → Extract structured context with Gemini (sentiment, intent, entities, key facts)
  → Upsert to customer_profiles table in PostgreSQL
  → Invalidate Redis cache for customer_id
```

**Flow B — Profile Enrichment (background):**
```
Triggered post-ingest or on schedule
  → Pull all conversation history for contact
  → Gemini: synthesize long-term profile (preferences, history patterns)
  → Update customer_profiles.summary_embedding (pgvector)
  → Write to open-source CRM via REST API
```

**Flow C — Agent Assist (Claude pipeline, streaming):**
```
Triggered by message_created event
  → Load customer profile from Redis cache (fallback PostgreSQL)
  → Build context window: profile + recent messages
  → POST to Langflow /api/v1/run/$FLOW_C_ID?stream=true
  → Claude: generate context card + suggested responses + sentiment + actions
  → Stream tokens via SSE to Assist Service
  → Assist Service pushes to agent dashboard widget
```

**Langflow API — key endpoint patterns:**
- `/api/v1/run/$FLOW_ID` — synchronous or streaming (`?stream=true`)
- `/api/v1/webhook/$FLOW_ID` — fire-and-forget background trigger
- SSE event types from streaming: `add_message`, `token`, `end`

---

### 4. Profile Store (PostgreSQL + pgvector + Redis)
**Responsibility:** Persistent customer intelligence storage; hot cache for active conversations.
**What it owns:** Customer profiles, conversation extractions, embeddings.

**PostgreSQL schema (core tables):**
```sql
-- Long-lived customer intelligence
customer_profiles (
  id UUID PRIMARY KEY,
  chatwoot_contact_id INT UNIQUE NOT NULL,
  display_name TEXT,
  email TEXT,
  phone TEXT,
  sentiment_trend FLOAT,         -- rolling average
  intent_history JSONB,          -- extracted intents over time
  key_facts JSONB,               -- entities, preferences, history
  summary TEXT,                  -- Gemini-generated narrative
  summary_embedding VECTOR(1536),-- pgvector for similarity search
  crm_synced_at TIMESTAMPTZ,
  updated_at TIMESTAMPTZ
);

-- Per-conversation extraction snapshots
conversation_extractions (
  id UUID PRIMARY KEY,
  chatwoot_conversation_id INT NOT NULL,
  customer_profile_id UUID REFERENCES customer_profiles(id),
  extracted_at TIMESTAMPTZ,
  sentiment FLOAT,
  intent TEXT,
  entities JSONB,
  raw_transcript TEXT,           -- for voice conversations
  extraction_model TEXT          -- 'gemini-2.0-flash', etc.
);

-- Agent assist outputs (for audit + reuse)
assist_outputs (
  id UUID PRIMARY KEY,
  chatwoot_conversation_id INT NOT NULL,
  generated_at TIMESTAMPTZ,
  context_card JSONB,
  suggested_responses JSONB,
  action_prompts JSONB,
  sentiment_score FLOAT,
  claude_model TEXT
);
```

**Redis usage:**
- Key: `profile:{customer_profile_id}` — serialized profile JSON, TTL 30 min
- Key: `assist:{conversation_id}` — latest assist output, TTL for session duration
- Purpose: sub-millisecond reads for the SSE assist stream; avoids PostgreSQL round-trips per token

**pgvector usage:** Cosine similarity search on `summary_embedding` for "find similar past customers" use case. Index: HNSW for approximate nearest neighbor at low latency.

---

### 5. Assist Service (FastAPI + SSE)
**Responsibility:** Receive streaming output from Langflow's Claude flow, maintain SSE connections to active agent dashboard widgets, push real-time assist updates.
**What it owns:** Active SSE connections map (conversation_id → SSE client).
**Why separate:** Langflow is a processing engine, not a connection manager. The Assist Service holds long-lived agent connections and fans out streamed tokens.

**SSE is chosen over WebSocket because:**
- Communication is one-directional: server pushes to agent browser
- Works natively with browser `EventSource` API — no extra libraries
- HTTP/2 multiplexing handles multiple simultaneous SSE streams efficiently
- Simpler infrastructure (no upgrade handshake, works through standard reverse proxies)

**SSE endpoint:**
```
GET /assist/stream/{conversation_id}
  → Agent browser opens EventSource connection
  → Assist Service holds connection open
  → When Flow C streams tokens from Langflow, Assist Service pushes:
      event: token
      data: {"chunk": "Based on this customer's history..."}

      event: assist_complete
      data: {"context_card": {...}, "suggestions": [...], "sentiment": 0.3}
```

**Connection lifecycle:** Agent opens conversation → dashboard app requests SSE stream → connection lives for conversation session → closed on conversation status_changed to resolved.

---

### 6. Dashboard App Widget (Chatwoot Embedded Panel)
**Responsibility:** Render real-time agent assist inside Chatwoot agent UI without requiring agents to leave the platform.
**What it owns:** UI only; no persistent state.
**Technology:** Next.js (TypeScript) embedded as Chatwoot Dashboard App (iframe).

**How Chatwoot Dashboard Apps work:**
1. Configured in Chatwoot: Settings → Integrations → Dashboard Apps
2. Rendered as an iframe tab in the conversation sidebar
3. Receives conversation/contact context via `window.postMessage` from Chatwoot parent frame
4. On-demand refresh: sends `window.parent.postMessage('chatwoot-dashboard-app:fetch-info', '*')` to get updated context

**Widget data flow:**
```
Agent opens conversation
  → Chatwoot loads dashboard app iframe
  → Chatwoot postMessages conversation + contact payload to iframe
  → Widget extracts conversation_id and contact_id
  → Widget opens SSE connection: GET /assist/stream/{conversation_id}
  → Widget renders streaming assist output in real-time
  → On new message: Chatwoot postMessages updated context
  → Widget updates conversation context, SSE stream continues
```

**Rendering sections:**
- Context card: who this customer is, their history, sentiment trend
- Suggested responses: 2-3 Claude-generated replies (one-click copy to Chatwoot reply box)
- Action prompts: escalate, issue refund, create ticket — contextual
- Live sentiment indicator: updates per message via SSE

---

## Data Flow Direction (Explicit)

```
Chatwoot
  → [HMAC-signed webhook HTTP POST]
  → Webhook Receiver (FastAPI)
  → [Redis job queue]
  → Langflow Flow A (Gemini extraction)
  → [PostgreSQL upsert]
  → Profile Store (PostgreSQL + Redis)
  → [Langflow reads profile]
  → Langflow Flow C (Claude reasoning, streaming)
  → [SSE token stream]
  → Assist Service (FastAPI SSE hub)
  → [SSE push to browser]
  → Dashboard App Widget (iframe in Chatwoot)
  → [postMessage context from Chatwoot]
  → Widget knows which conversation is active
```

**Write-back path (optional):**
```
Assist Service
  → [Chatwoot REST API]
  → POST /api/v1/accounts/{id}/conversations/{id}/messages (private note)
  → Appears in Chatwoot conversation timeline as internal note
```

---

## Patterns to Follow

### Pattern 1: Webhook Acknowledge-Then-Process
**What:** Return HTTP 200 immediately to Chatwoot, process asynchronously via queue.
**When:** Any webhook receiver in production. Chatwoot will retry on timeout.
**Why:** Chatwoot has a short webhook timeout. LLM calls take 2-15 seconds. Without decoupling, Chatwoot retries cause duplicate processing.
```python
@app.post("/webhook/chatwoot")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks):
    verify_hmac(request)                        # raises 401 if invalid
    payload = await request.json()
    await redis.rpush("webhook_jobs", json.dumps(payload))
    return {"status": "accepted"}              # immediate 200
```

### Pattern 2: Redis as Context Hot Cache
**What:** Serialize customer profile to Redis on every Langflow write; Flow C reads Redis first.
**When:** Any time the assist flow triggers (every new message).
**Why:** Flow C runs on every incoming message. PostgreSQL reads add 5-20ms per call. Redis reads are sub-millisecond.

### Pattern 3: SSE Event Taxonomy
**What:** Define a fixed set of SSE event types for the widget to handle.
**Events:**
```
event: thinking       # Langflow flow started, Claude processing
event: token          # Streaming token chunk
event: assist_update  # Partial structured output available
event: assist_complete # Full assist payload ready
event: error          # Pipeline failure (widget shows graceful fallback)
```

### Pattern 4: Langflow Flow Separation by Concern
**What:** Three separate flows rather than one monolithic flow.
**Why:** Different triggers, different latency requirements, different models.
- Flow A (Gemini ingest): triggered by all events, ~5-10s acceptable latency
- Flow B (Gemini enrich): triggered background/scheduled, minutes acceptable
- Flow C (Claude assist): triggered by message_created, must complete in <3s for good UX

### Pattern 5: Chatwoot API Write-Back via Private Notes
**What:** Post Claude's context card as a private (internal) note on the conversation.
**Why:** Creates a durable audit trail of AI recommendations visible to supervisors. Private notes are invisible to customers.
**Endpoint:** `POST /api/v1/accounts/{account_id}/conversations/{conversation_id}/messages` with `message_type: "activity"` or `private: true`.

---

## Anti-Patterns to Avoid

### Anti-Pattern 1: Synchronous Langflow Call from Webhook Handler
**What:** Calling Langflow `/run` directly inside the webhook POST handler and waiting for result.
**Why bad:** Chatwoot webhook timeout (typically 10-15s) will expire before Claude finishes. Chatwoot retries, causing duplicate processing and compounding API costs.
**Instead:** Queue the job; return 200 immediately; worker calls Langflow async.

### Anti-Pattern 2: Polling the Profile Store from Widget
**What:** Dashboard app polling PostgreSQL (via API) every second for new assist output.
**Why bad:** N+1 database load, high latency UX, unnecessary round-trips.
**Instead:** SSE push from Assist Service — one persistent HTTP connection per active conversation.

### Anti-Pattern 3: One God Langflow Flow
**What:** A single Langflow flow that ingests, extracts, enriches, and produces agent assist.
**Why bad:** Different steps have incompatible latency budgets. Agent assist must be fast; enrichment can be slow. A monolithic flow serializes all steps.
**Instead:** Three flows with independent triggers and latency budgets.

### Anti-Pattern 4: Storing Conversation Data in Chatwoot Only
**What:** Treating Chatwoot as the source of truth for customer intelligence.
**Why bad:** Chatwoot's data model is conversation-centric, not customer-centric. Cross-conversation synthesis requires pulling all conversations per contact, expensive and fragile.
**Instead:** Customer profiles in PostgreSQL are the intelligence source of truth; Chatwoot is the event source and UI layer only.

### Anti-Pattern 5: Using Langflow Webhook Endpoint Directly as the Chatwoot Target
**What:** Configuring Chatwoot's webhook URL to point directly to `POST /api/v1/webhook/$FLOW_ID`.
**Why bad:** Langflow's webhook endpoint starts a background task but doesn't guarantee sub-second response under load. No HMAC verification (unless Langflow 1.7 webhook auth is configured). No job deduplication.
**Instead:** FastAPI receiver validates, deduplicates, queues — then calls Langflow.

---

## Component Build Order

Dependencies drive the order. Each layer depends on the one below it.

```
Phase 1 — Foundation
  ├── PostgreSQL schema + pgvector extension
  ├── Redis instance
  └── Chatwoot instance (self-hosted, configure webhooks)

Phase 2 — Ingestion Pipeline
  ├── FastAPI Webhook Receiver (HMAC verification + Redis enqueue)
  ├── Langflow Flow A (Gemini extraction → profile upsert)
  └── Integration test: Chatwoot message → profile written to PostgreSQL

Phase 3 — Agent Assist Pipeline
  ├── Langflow Flow C (Claude reasoning, streaming)
  ├── FastAPI Assist Service (SSE hub)
  └── Integration test: message arrives → SSE event appears

Phase 4 — Dashboard App Widget
  ├── Next.js dashboard app (Chatwoot iframe, postMessage listener)
  ├── SSE client in widget
  ├── Configure in Chatwoot: Settings → Integrations → Dashboard Apps
  └── Integration test: agent opens conversation → widget renders assist

Phase 5 — Enrichment + CRM
  ├── Langflow Flow B (Gemini enrichment, background)
  ├── CRM adapter (write-back to chosen open-source CRM)
  └── pgvector embedding pipeline for similarity search

Phase 6 — Voice Channel
  ├── Audio transcription adapter (Gemini Audio API)
  └── Route voice conversations through Flow A post-transcription
```

**Hard dependencies:**
- Profile Store must exist before any Langflow flow runs
- Webhook Receiver must exist before Langflow flows (it's the trigger)
- Flow A must run at least once per customer before Flow C (profile must exist)
- Assist Service must exist before Dashboard App can connect SSE
- Dashboard App is the only component an agent directly interacts with

---

## Scalability Considerations

| Concern | At 10 concurrent agents | At 100 concurrent agents | At 1000 concurrent agents |
|---------|------------------------|--------------------------|---------------------------|
| SSE connections | Single FastAPI instance sufficient | Multiple FastAPI instances + Redis pub/sub fan-out | Redis pub/sub as SSE message bus; horizontal FastAPI scaling |
| Langflow throughput | Single Langflow instance, sequential flows | Langflow worker scaling (multiple workers) | Multiple Langflow instances behind load balancer |
| PostgreSQL writes | Single instance, synchronous upserts | Connection pooling (PgBouncer) | Read replicas for Flow C profile reads; primary for writes |
| Redis cache hit rate | High (small active customer set) | Moderate (larger concurrent set, shorter TTL) | Redis Cluster for horizontal scaling |
| Webhook ingestion | Single FastAPI receiver | Multiple receivers, shared Redis queue | Redis Streams instead of simple queue for partitioned consumption |

---

## Deployment Topology (Self-Hosted, Docker Compose)

```yaml
services:
  chatwoot:          # Chatwoot Rails app + Sidekiq + PostgreSQL (Chatwoot's own)
  webhook-receiver:  # FastAPI service (our code)
  assist-service:    # FastAPI SSE service (our code)
  langflow:          # Langflow server
  postgres:          # Shared PostgreSQL for profile store
  redis:             # Shared Redis (job queue + cache)
  dashboard-app:     # Next.js app served statically or via Node
```

Note: Chatwoot has its own PostgreSQL and Redis. The profile store uses a separate PostgreSQL instance to avoid coupling with Chatwoot's schema migrations.

---

## Sources

- [Chatwoot Webhook Documentation](https://www.chatwoot.com/hc/user-guide/articles/1677693021-how-to-use-webhooks) — HMAC-SHA256 signing, event types, payload structure (HIGH confidence)
- [Chatwoot Dashboard Apps Guide](https://www.chatwoot.com/hc/user-guide/articles/1677691702-how-to-use-dashboard-apps) — postMessage API, iframe embedding, conversation/contact context (HIGH confidence)
- [Chatwoot Developer Docs](https://developers.chatwoot.com/introduction) — REST API reference (HIGH confidence)
- [Langflow Webhook Docs](https://docs.langflow.org/webhook) — webhook endpoint format, auth, payload parsing (HIGH confidence)
- [Langflow Flow Run API](https://docs.langflow.org/api-flows-run) — /run endpoint, streaming `?stream=true`, SSE event types (HIGH confidence)
- [Langflow 1.7 Release](https://www.langflow.org/blog/langflow-1-7) — MCP Streamable HTTP, webhook auth, new agent components (HIGH confidence)
- [Langflow Streaming Node.js Guide](https://www.langflow.org/blog/how-to-stream-responses-from-langflow-api-in-node-js) — SSE event format (`token`, `add_message`, `end`) (HIGH confidence)
- [SSE for AI Streaming — Procedure Tech Blog](https://procedure.tech/blogs/the-streaming-backbone-of-llms-why-server-sent-events-(sse)-still-wins-in-2025) — SSE vs WebSocket rationale for LLM streaming (MEDIUM confidence)
- [pgvector GitHub](https://github.com/pgvector/pgvector) — HNSW indexing, halfvec, self-hosted vector search (HIGH confidence)
- [Chatwoot Dashboard App Template](https://github.com/figurolatam/chatwoot-dashboard-app) — Next.js + postMessage `useChatwoot` hook pattern (MEDIUM confidence)
- [FastAPI + Celery + Redis pattern](https://testdriven.io/blog/fastapi-and-celery/) — Async webhook processing architecture (MEDIUM confidence)
- [Gemini Audio API](https://ai.google.dev/gemini-api/docs/audio) — Audio transcription, structured output, single-call pipeline (HIGH confidence)
