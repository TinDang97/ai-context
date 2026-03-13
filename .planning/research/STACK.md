# Technology Stack

**Project:** AI Customer Intelligence Platform (ai-context)
**Researched:** 2026-03-08
**Research Mode:** Ecosystem

---

## Recommended Stack

### Orchestration

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Langflow | 1.8.0 | Visual flow builder as production orchestration backbone | Open-source (MIT/Apache), native webhook trigger endpoint (`POST /v1/webhook/{flow_id}`), built-in SSE streaming output, Anthropic + Gemini components bundled, Docker-native deployment with PostgreSQL backend, session-aware API calls |

**Confidence: HIGH** — Official docs at docs.langflow.org verified. v1.8.0 released 2026-03-05 on GitHub.

Langflow exposes flows as REST endpoints. The integration pattern for this project is:
1. Chatwoot fires a webhook on `message_created`
2. Our middleware service calls `POST /v1/webhook/{flow_id}` on Langflow
3. Langflow executes the pipeline (Gemini extraction → Claude reasoning) and returns a streamed or JSON response
4. Middleware pushes the result to the agent UI via SSE

**Do NOT use Langchain directly.** Langflow is built on Langchain and exposes it via a controlled API surface. Bypassing Langflow for raw Langchain increases coupling and eliminates the visual debugging/editing capability that justifies Langflow's presence.

---

### Omnichannel Platform

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Chatwoot | Latest stable (self-hosted) | Omnichannel conversation hub — chat, email, voice inbox | Open-source (MIT), native webhook system for `message_created`, `conversation_created`, `conversation_status_changed` events, Agent Bot API for programmatic response injection, custom attributes API for writing context back to conversations |

**Confidence: HIGH** — Official developer docs at developers.chatwoot.com verified webhook event schema and Agent Bot protocol.

Key Chatwoot integration surfaces:
- **Inbound:** `POST` webhook to our service on every conversation event
- **Outbound:** Agent Bot API + Conversation Custom Attributes API to write AI-generated context back to the agent view
- **Agent UI:** Custom sidebar panel injected via Chatwoot's iframe/extension mechanism (Contact sidebar configurable iframe — GitHub issue #1587 confirmed this capability exists but requires upstream feature work; fallback is a companion browser extension or Chatwoot's co-pilot slot)

**Chatwoot version pinning:** Use Docker image tag from the official Chatwoot Docker Hub, pinned to a specific minor version (e.g., `chatwoot/chatwoot:v3.x.x`). Do not use `latest` in production.

---

### AI: Context Gathering

| Technology | Version/Model ID | Purpose | Why |
|------------|-----------------|---------|-----|
| Google Gemini API | `gemini-2.5-flash` (stable, released 2025-05-20) | Multimodal ingestion — audio transcription, text extraction, structured context extraction | 1M token context window, native audio input (WAV, MP3, AIFF, AAC, OGG, FLAC), best price-performance ratio for high-volume ingestion tasks, $0.30/MTok text input, $1.00/MTok audio input |

**Confidence: HIGH** — Model ID `gemini-2.5-flash` confirmed stable on ai.google.dev/gemini-api/docs/models. Audio pricing confirmed on pricing page.

Use `gemini-2.5-flash` for:
- Transcribing voice conversation audio (Chatwoot voice inbox attachments)
- Extracting structured customer context from conversation text
- Building/updating customer profile snapshots

**Do NOT use `gemini-2.5-pro`** for batch transcription — it costs approximately 5x more per token with marginal improvement for extraction tasks. Pro is appropriate only for complex reasoning, which is handled by Claude.

**Do NOT use `gemini-2.5-flash-live`** (Live API) unless adding real-time voice streaming. The Live API requires persistent WebSocket connections and is designed for sub-second voice agents, not batch transcription of stored audio.

---

### AI: Agent-Facing Reasoning

| Technology | Version/Model ID | Purpose | Why |
|------------|-----------------|---------|-----|
| Anthropic Claude API | `claude-sonnet-4-6` (primary) / `claude-haiku-4-5-20251001` (low-latency path) | Agent-facing reasoning — context card generation, suggested responses, action prompts, live sentiment scoring | Sonnet 4.6: best speed/intelligence balance ($3/$15 per MTok), 200K context, fast comparative latency. Haiku 4.5: fastest option ($1/$5 per MTok) for sentiment-only requests requiring sub-500ms response |

**Confidence: HIGH** — Model IDs and pricing verified directly from platform.claude.com/docs/en/about-claude/models/overview on 2026-03-08.

Model routing strategy:
- **Sonnet 4.6** (`claude-sonnet-4-6`): Full context card + suggested responses + action prompts (triggered on conversation events)
- **Haiku 4.5** (`claude-haiku-4-5-20251001`): Real-time sentiment scoring only (triggered on every incoming message for live sentiment bar)

**Do NOT use Opus 4.6** for production agent assist flows — $5/$25 per MTok pricing makes it 5x more expensive than Sonnet with no measurable gain for structured output tasks like suggestion generation. Reserve Opus for offline evaluation/testing only.

**Note:** Claude Haiku 3 (`claude-3-haiku-20240307`) is deprecated and retires 2026-04-19. Do not use it.

---

### Open-Source CRM

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Twenty CRM | v1.8.2 (latest on Docker Hub, 2026-03-08) | Customer profile enrichment and persistence | GraphQL + REST API, webhooks for real-time event push, Docker Compose native deployment, React + Node.js + PostgreSQL stack (matches project stack), AGPL-3.0 license, MCP server available for AI integration |

**Confidence: MEDIUM** — API capabilities confirmed via docs.twenty.com. Version number confirmed via Docker Hub image tag `twentycrm/twenty:v1.8.2`. License and webhook capability confirmed by multiple sources.

#### CRM Decision: Why Twenty CRM over alternatives

| Criterion | Twenty CRM | SuiteCRM | ERPNext |
|-----------|-----------|---------|---------|
| API Type | GraphQL + REST | REST only | REST only |
| Webhook support | Yes (real-time push) | Limited | Limited |
| Codebase quality | Modern (TypeScript/Node.js) | Legacy PHP (SugarCRM fork) | Python/JS, complex |
| Docker Compose | Yes, 1-click | Yes, complex | Yes, complex |
| AI integration | MCP server available | Manual only | Manual only |
| Self-hosted ease | High | Medium | Low (ERP complexity) |
| License | AGPL-3.0 | AGPL-3.0 | GPL-3.0 |
| CRM focus | Pure CRM | CRM + Sales ops | Full ERP (overkill) |
| Batch API | 60 records/request | No | Yes |

**Verdict: Use Twenty CRM.** SuiteCRM's legacy codebase is a maintenance liability. ERPNext is an ERP system — its full scope (HR, accounting, inventory) adds unnecessary operational overhead for a project that only needs a customer profile store with a good API. Twenty CRM is purpose-built as a modern CRM alternative, treats developers as first-class citizens, and already has an MCP server that could integrate with Langflow's MCP support.

**AGPL-3.0 implication:** Since this is a self-hosted, internal platform (not SaaS), AGPL does not require source disclosure of our integration code. Acceptable for this project.

---

### Backend Middleware Service

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| FastAPI | 0.115.x (latest stable) | Primary API service — webhook receiver, Langflow orchestrator, SSE streaming endpoint for agent UI | Async-native, built-in SSE support (`StreamingResponse`), minimal overhead, 50K req/s on 4-core, OpenAPI autodoc, Python type hints align with LLM SDK typing |
| Python | 3.12.x | Runtime | Langflow, Anthropic SDK, Google GenAI SDK all have first-class Python support |
| Celery | 5.4.x | Async task queue for background processing (transcription, profile update, CRM sync) | Prevents blocking the webhook receiver; decouples ingestion latency from Chatwoot webhook timeout window |
| Redis | 7.4.x | Celery broker + SSE pub/sub channel + response cache | Single shared store for task queuing, real-time channel bus for pushing AI results to open agent SSE connections, caching Gemini extraction results |

**Confidence: HIGH (FastAPI, Celery, Redis)** — Standard production pattern confirmed by multiple 2025-2026 sources. FastAPI + Celery + Redis is the established Python async task stack.

---

### Real-Time Streaming Layer

**Transport: Server-Sent Events (SSE) over HTTP**

**Confidence: MEDIUM** — SSE pattern confirmed as the dominant approach for unidirectional AI streaming in 2025-2026 (Anthropic, OpenAI, Langflow all use SSE). REST+SSE hybrid confirmed as best practice.

Architecture:
```
Agent browser (Chatwoot panel)
    └── GET /stream/{conversation_id}   ← long-lived SSE connection per conversation
            ↓
        FastAPI SSE endpoint
            ↓
        Redis pub/sub channel (keyed by conversation_id)
            ↑
        Celery worker (publishes Claude output chunks as they stream)
```

Why SSE over WebSocket:
- AI output is unidirectional — agent reads results, never sends back via this channel
- SSE is HTTP/1.1 compatible, no protocol upgrade needed, works through standard proxies/Nginx
- Langflow's own streaming also uses SSE (consistent mental model)
- WebSocket complexity (heartbeat, reconnection protocol, load balancing stickiness) is unnecessary overhead for this use case

Why Redis pub/sub for the bridge:
- Decouples Celery workers (which run the AI calls) from the FastAPI SSE endpoint (which holds open HTTP connections)
- Multiple workers can process different conversations; SSE endpoint subscribes to the right channel
- Redis channels are transient — no persistence overhead

**Reconnection:** Clients MUST implement `EventSource` with automatic reconnect (browser EventSource API handles this natively). Each SSE message includes a `conversation_id` field for client-side routing.

---

### Data Persistence

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| PostgreSQL | 16.x | Primary relational store — customer context profiles, conversation metadata, processed results | Standard for all components (Langflow uses it, Twenty CRM uses it), mature, ACID, JSON support for flexible profile schema |
| pgvector | 0.8.x | Vector extension on PostgreSQL — embedding storage for customer profiles | Enables semantic similarity search for profile matching, avoids a separate vector DB (Qdrant/Weaviate), 9x faster than 0.7.x, self-hosted, HIPAA-compatible |
| Redis | 7.4.x | Task queue + cache + pub/sub (see above) | One Redis instance serves three roles, reducing operational complexity |

**Confidence: HIGH** — pgvector 0.8.x confirmed on multiple 2025-2026 sources with performance benchmarks. PostgreSQL 16 is current stable.

**Do NOT add a dedicated vector database (Qdrant, Weaviate, Pinecone).** pgvector 0.8 handles datasets under 100M vectors with competitive performance and eliminates an additional service to operate and secure.

---

### Infrastructure / Deployment

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Docker Compose | v2.x | Local dev and initial production deployment | All components (Langflow, Chatwoot, Twenty CRM, PostgreSQL, Redis, FastAPI service) have official Docker images; Docker Compose is the lowest-friction path to a reproducible self-hosted environment |
| Nginx | 1.27.x (Alpine) | Reverse proxy + TLS termination | Route traffic to Chatwoot, Langflow, FastAPI service; handle SSL; SSE long-polling requires `proxy_buffering off` and `proxy_read_timeout` tuning |
| Kubernetes | (Phase 2) | Production scaling if needed | Not required for MVP; Docker Compose sufficient for single-node or small-cluster deployments |

**Confidence: HIGH** — Docker Compose deployment is the canonical self-hosted path for all named components.

**Nginx SSE configuration (critical):**
```nginx
location /stream/ {
    proxy_pass http://api_service;
    proxy_buffering off;
    proxy_cache off;
    proxy_read_timeout 300s;
    proxy_set_header X-Accel-Buffering no;
    add_header Content-Type text/event-stream;
}
```
Without `proxy_buffering off`, Nginx buffers SSE chunks and breaks real-time delivery.

---

### Observability

| Technology | Version | Purpose | Why |
|------------|---------|---------|-----|
| Langfuse | Latest stable (self-hosted) | LLM observability — trace Langflow executions, token costs, latency per step | Open-source, Docker Compose deployable, supports Anthropic + Gemini tracing via OpenTelemetry, identifies which pipeline steps are slow or expensive |

**Confidence: MEDIUM** — Langfuse self-hosted confirmed at langfuse.com/self-hosting. Note: there is a known issue where Anthropic traces in Langflow can show null data in Langfuse (GitHub discussion #3910). Mitigation: use Langfuse's direct Anthropic SDK instrumentation in middleware service as a fallback.

---

## Alternatives Considered

| Category | Recommended | Alternative | Why Not |
|----------|-------------|-------------|---------|
| Orchestration | Langflow 1.8.0 | LangGraph, n8n, Temporal | LangGraph is code-only (loses visual editing); n8n is Node.js (mismatches Python AI SDK ecosystem); Temporal adds distributed workflow complexity not needed at MVP scale |
| Agent reasoning | Claude Sonnet 4.6 | GPT-4o, Gemini 2.5 Pro | Project constraint: Claude is mandated for agent-facing output. Gemini is mandated for extraction only |
| CRM | Twenty CRM | SuiteCRM, ERPNext, Dolibarr | See CRM comparison table above |
| Vector DB | pgvector | Qdrant, Weaviate, Chroma | pgvector sufficient under 100M vectors, eliminates a separate service to operate |
| Message queue | Redis/Celery | RabbitMQ + Celery, Kafka | RabbitMQ adds operational overhead with no benefit at this scale; Kafka is over-engineered for sub-1000 msg/s volume |
| Streaming | SSE | WebSocket, gRPC streaming | SSE is simpler, HTTP/1.1 compatible, unidirectional (fits the use case), Langflow already uses it |
| Transcription | Gemini 2.5 Flash | OpenAI Whisper, AWS Transcribe | Gemini is already in the stack for context extraction; consolidating to one API reduces latency (no pipeline hand-off), Whisper requires self-hosted model serving infrastructure |

---

## Installation

```bash
# Python services (use uv, not pip)
uv add fastapi uvicorn celery redis anthropic google-genai httpx pydantic-settings

# Development
uv add --dev pytest pytest-asyncio httpx ruff mypy

# Docker Compose stack bootstrap
docker compose up -d postgres redis langflow chatwoot twenty
```

**Key environment variables required:**
```
ANTHROPIC_API_KEY=...
GOOGLE_API_KEY=...
LANGFLOW_HOST=http://langflow:7860
CHATWOOT_API_URL=http://chatwoot:3000
CHATWOOT_API_KEY=...
TWENTY_API_URL=http://twenty:3000
TWENTY_API_KEY=...
REDIS_URL=redis://redis:6379/0
DATABASE_URL=postgresql://user:pass@postgres:5432/ai_context
```

---

## Sources

- Langflow v1.8.0 release: https://github.com/langflow-ai/langflow/releases
- Langflow webhook docs: https://docs.langflow.org/webhook
- Langflow Anthropic component: https://docs.langflow.org/bundles-anthropic
- Chatwoot webhook events: https://www.chatwoot.com/docs/product/others/webhook-events
- Chatwoot Agent Bot docs: https://www.chatwoot.com/hc/user-guide/articles/1677497472-how-to-use-agent-bots
- Claude models overview (verified 2026-03-08): https://platform.claude.com/docs/en/about-claude/models/overview
- Gemini models (verified 2026-03-08): https://ai.google.dev/gemini-api/docs/models
- Gemini audio pricing: https://ai.google.dev/gemini-api/docs/pricing
- Twenty CRM API docs: https://docs.twenty.com/developers/extend/capabilities/apis
- Twenty CRM webhooks: https://docs.twenty.com/developers/extend/capabilities/webhooks
- Open-source CRM benchmark 2026: https://marmelab.com/blog/2026/01/09/open-source-crm-benchmark-2026.html
- pgvector 0.8 guide: https://dbadataverse.com/tech/postgresql/2025/12/pgvector-postgresql-vector-database-guide
- FastAPI + Celery + Redis production guide 2025: https://medium.com/@dewasheesh.rana/celery-redis-fastapi-the-ultimate-2025-production-guide-broker-vs-backend-explained-5b84ef508fa7
- SSE vs WebSocket for AI streaming: https://medium.com/@pranavprakash4777/streaming-ai-responses-with-websockets-sse-and-grpc-which-one-wins-a481cab403d3
- Langfuse self-hosting: https://langfuse.com/self-hosting
