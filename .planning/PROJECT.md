# AI Context — Customer Intelligence Platform

## What This Is

An open-source, self-hosted customer intelligence platform that extracts and synthesizes customer context from omnichannel conversations (chat, voice, email) and delivers real-time AI-powered assist to support agents and analytics to managers. Platform-agnostic — accepts webhooks from any omnichannel platform via a generic schema. Langflow handles conversation analysis flows triggered via internal webhooks. The backend (aictx) normalizes, stores, and serves data to a standalone Next.js dashboard.

## Core Value

An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — regardless of which omnichannel platform they use.

## Requirements

### Validated

- ✓ INFRA-01: Docker Compose deployment with all services — v1.0
- ✓ INFRA-02: Chatwoot Dashboard App iframe integration validated — v1.0
- ✓ INFRA-03: Langflow hardened (network-isolated, API restricted) — v1.0
- ✓ INGEST-01: Chatwoot webhook reception with HMAC verification — v1.0
- ✓ INGEST-02: Redis idempotency deduplication — v1.0
- ✓ INGEST-03: Gemini structured extraction (chat, email) — v1.0
- ✓ INGEST-04: Voice transcription via Gemini Audio — v1.0
- ✓ INGEST-05: PostgreSQL customer profile upsert — v1.0
- ✓ ASSIST-01: Customer context card with name, history, tier, issues — v1.0
- ✓ ASSIST-02: Live sentiment indicator per message — v1.0
- ✓ ASSIST-03: Claude suggested responses (2-3 per turn) — v1.0
- ✓ ASSIST-04: Next-best-action prompts — v1.0
- ✓ ASSIST-05: Progressive conversation summary — v1.0
- ✓ WIDGET-01: Embedded Chatwoot sidebar panel — v1.0
- ✓ WIDGET-02: Progressive rendering (context card instant, suggestions streamed) — v1.0
- ✓ WIDGET-03: Graceful degradation with stale indicator — v1.0
- ✓ CRM-01: Twenty CRM contact enrichment after conversation — v1.0
- ✓ CRM-02: Chatwoot-to-CRM conversation linking — v1.0
- ✓ CRM-03: Background CRM enrichment (non-blocking) — v1.0
- ✓ RENAME-01: Rename FastAPI backend service to aictx — v1.1
- ✓ RENAME-02: Rename widget service to dashboard — v1.1
- ✓ RENAME-03: Migrate conversation_id/contact_id INTEGER→TEXT — v1.1
- ✓ HOOK-01: Generic webhook envelope schema — v1.1
- ✓ HOOK-02: Generic webhook ingest endpoint — v1.1
- ✓ HOOK-03: Chatwoot webhook adapter — v1.1
- ✓ HOOK-04: Langflow webhook trigger — v1.1
- ✓ HOOK-05: Langflow result callback endpoint — v1.1
- ✓ HOOK-06: Callback security via Bearer token — v1.1
- ✓ DASH-01: Agent workspace conversation list — v1.1
- ✓ DASH-02: Agent workspace assist panel via SSE — v1.1
- ✓ DASH-03: Manager analytics volume/sentiment views — v1.1
- ✓ DASH-04: Role-based navigation toggle — v1.1
- ✓ DASH-05: Graceful degradation indicator — v1.1
- ✓ DSTORE-01..06: All Redis data stores migrated to PostgreSQL UNLOGGED tables — v1.2
- ✓ PUBSUB-01..02: PostgreSQL LISTEN/NOTIFY replaces Redis pub/sub for SSE — v1.2
- ✓ TQUEUE-01..03: Procrastinate replaces Celery as PostgreSQL-native task queue — v1.2
- ✓ INFRA-01..04: Redis config removed, zero redis/celery imports, TTL cleanup task — v1.2
- ✓ VALID-01..03: Full test suite + live curl validation confirms zero Redis dependency — v1.2

- ✓ NAV-01..02: App Router route split + design token system — v1.3
- ✓ MKPI-01..04, MCONV-01..02: Manager analytics KPI strip, charts, drill-down, escalation feed — v1.3
- ✓ AGENT-01..08: Agent workspace visual polish with design tokens — v1.3
- ✓ LLM-01..06: Local Phi-4-mini extraction via Ollama with Gemini fallback — v1.3
- ✓ PIPE-01..06, SSE-01..03, DASH-01..03, INFRA-01: Langflow integration hardening with 35+ regression tests — v1.3

### Active

## Current Milestone: v2.0 Enterprise Foundation

**Goal:** Transform AI Context from self-hosted prototype to enterprise-deployable product using Supabase and open-source tooling to minimize custom implementation.

**Target features:**
- Supabase Auth integration (self-hosted, GoTrue) for authentication + session management
- Row Level Security (RLS) for RBAC and tenant isolation
- Open-source observability stack (structured logging, metrics, tracing)
- API security hardening (rate limiting, security headers, TLS, CORS)
- CI/CD pipeline with automated quality gates
- Production-grade reverse proxy with built-in security features
- API improvements (pagination, config validation, error envelope)

### Out of Scope

- Platform-specific adapters (Zendesk, Intercom, etc.) — generic schema first, adapters when adopter demand exists
- Video call ingestion — high complexity, deferred
- Proprietary CRM integrations (HubSpot, Salesforce) — open-source first
- Cloud/SaaS hosted version — self-hosted only, data sovereignty is core value
- Real-time voice streaming (sub-second) — Gemini Audio batch sufficient
- Dashboard authentication / SSO — own milestone; network isolation sufficient for v1.1 self-hosted
- Real-time WebSocket metrics — 30s polling sufficient for self-hosted single-tenant

## Context

Shipped v1.3 UI/UX Redesign with ~13.8K LOC Python (fastapi/) + ~6.7K LOC TypeScript (widget/).

**Tech stack:**
- **Backend (aictx):** FastAPI + Procrastinate (async task queue, single worker) + PostgreSQL (sole data store)
- **Frontend:** Next.js 15 (App Router, standalone Docker build) + shadcn/ui + Tailwind CSS + Recharts
- **AI:** Gemini 2.5 Flash (extraction, voice transcription) + Langflow (assist pipeline) + Ollama/Phi-4-mini (local extraction fallback)
- **Infrastructure:** Docker Compose, Nginx reverse proxy, Langflow (webhook-triggered analysis flows), Alembic (migrations)
- **Pub/Sub:** PostgreSQL LISTEN/NOTIFY via asyncpg + PostgresListener singleton
- **Caching:** PostgreSQL UNLOGGED tables (kv_cache, conversation_buffer, webhook_dedup, etc.)
- **Observability:** Langfuse tracing (optional)
- **CRM:** Twenty CRM (REST API integration)

**v1.3 shipped:**
- App Router route split with manager sidebar and design token system
- Manager analytics: KPI strip, volume/sentiment charts, conversation drill-down, escalation feed
- Agent workspace redesign with sentiment intensity bars, trend arrows, copy-to-clipboard
- Local Phi-4-mini extraction via Ollama (zero-cost) with automatic Gemini fallback
- Langflow assist integration: x-api-key auth, response normalization, SSE replay + fallback
- Dashboard refresh button with auto-trigger for unanalyzed conversations
- 35+ new regression tests pinning pipeline fixes

**Known tech debt:**
See MILESTONES.md for per-milestone breakdown.

## Constraints

- **Tech Stack**: Langflow (analysis engine), Gemini API (extraction), Anthropic API (assist), Twenty CRM
- **Deployment**: Self-hosted only — no managed cloud services for core data processing
- **Privacy**: Customer conversation data must not leave self-hosted infrastructure
- **Open Source Preference**: Prefer open-source components throughout the stack
- **Platform-Agnostic**: No hard dependency on any specific omnichannel platform

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Langflow as orchestration backbone | Open-source, visual editing, multi-LLM flows | ✓ Good — pipeline runs through Langflow with direct-API fallback |
| Chatwoot as omnichannel layer | Open-source, chat/voice/email, webhook/API | ✓ Good — Dashboard App iframe mechanism proven |
| Gemini for ingestion, Claude for agent assist | Gemini multimodal for extraction; Claude reasoning for agent output | ✓ Good — clean separation of concerns |
| Video deferred to post-MVP | High complexity, not core to v1 value | ✓ Good — kept scope manageable |
| Twenty CRM as open-source CRM | REST API, modern stack, self-hosted | ✓ Good — enrichment pipeline integrated |
| EXTRACTION_MODE/ASSIST_MODE fallback | Direct API when Langflow flow ID unset | ✓ Good — enables testing without Langflow |
| Redis pub/sub for SSE streaming | Low-latency assist delivery to widget | ✓ Good — p95 < 3s achieved |
| Celery queue isolation (ingest/extraction/assist/crm) | Prevent CRM writes from blocking real-time assist | ✓ Good — background enrichment never delays assist |
| Infrastructure-as-code tests | Parse config files directly, no running stack | ✓ Good — catches drift in CI |
| No auth on assist endpoints (v1.0) | Network-level isolation sufficient for v1 | ⚠️ Revisit — add in future milestone |
| Rename backend to aictx | Better reflects platform identity vs generic "fastapi" | ✓ Good — clean rename, zero breakage |
| Langflow webhook trigger (push-based) | aictx triggers Langflow via internal webhook, Langflow calls back | ✓ Good — infrastructure ready, dispatch deferred until flow format confirmed |
| Generic webhook schema | Platform-agnostic ingestion — adapters normalize to common format | ✓ Good — Chatwoot adapter proven, extensible to other platforms |
| Replace Chatwoot widget with standalone dashboard | Single app for agent workspace + manager analytics | ✓ Good — dashboard serves both roles with view toggle |
| Alembic for migrations | Standard SQLAlchemy migration tool, sync engine for migration connections | ✓ Good — INTEGER→TEXT migration clean |
| str() at webhook boundary | Single conversion point for Chatwoot int IDs at router level | ✓ Good — minimal blast radius |
| Mock async_session in analytics tests | Avoid dead production code (no SQLite fallback) | ✓ Good — clean test isolation |
| 30s polling for analytics | Sufficient for self-hosted single-tenant; no WebSocket complexity | ✓ Good — simple and effective |
| UNLOGGED tables for caching | No WAL overhead for ephemeral data; acceptable loss on crash | ✓ Good — simpler than Redis, TTL cleanup handles expiry |
| PostgreSQL LISTEN/NOTIFY for pub/sub | Single data store, asyncpg LISTEN, asyncio.Queue fan-out | ✓ Good — p95 < 3s maintained, zero Redis dependency |
| Procrastinate over Celery | PostgreSQL-native, async-first, single worker covers all queues | ✓ Good — 3 workers → 1, no Redis broker needed |
| Manual retry_count over RetryStrategy | Preserves dead-letter store control at exact retry boundary | ✓ Good — consistent error handling across all tasks |
| psycopg (not asyncpg) for Procrastinate | Procrastinate 3.x requires psycopg3; asyncpg used separately for LISTEN/NOTIFY | ✓ Good — clean separation of concerns |
| Redis retained for Chatwoot | Third-party dependency; outside aictx scope | — Pending — remove when Chatwoot migrates off Redis |
| App Router route split (agent/manager) | Dedicated routes replace view-mode toggle | ✓ Good — clean separation, no state leaks |
| Design token system (CSS variables) | Consistent spacing/typography/color across components | ✓ Good — eliminated hard-coded values |
| Ollama/Phi-4-mini for local extraction | Zero-cost extraction with grammar-constrained JSON output | ✓ Good — Gemini fallback on validation error |
| Langflow x-api-key auth + response normalization | Production Langflow returns uppercase/compound values | ✓ Good — _coerce_enum handles all variants |
| SSE replay from assist_notification table | kv_cache TTL expires, notification table is persistent | ✓ Good — users always see last analysis |
| Auto-trigger refresh on 10s timeout | Opening unanalyzed conversation auto-kicks Langflow | ✓ Good — zero manual intervention needed |

## Latest Milestone: v1.3 UI/UX Redesign (SHIPPED 2026-03-17)

Delivered professional Modern SaaS dashboard with manager analytics, agent workspace polish, local LLM extraction, and Langflow integration hardening. 5 phases, 12 plans, 20.5K LOC.

---
*Last updated: 2026-03-17 after v2.0 milestone started*
