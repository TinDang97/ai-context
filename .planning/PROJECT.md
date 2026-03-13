# AI Context — Customer Intelligence Platform

## What This Is

An open-source, self-hosted customer intelligence platform that extracts and synthesizes customer context from omnichannel conversations (chat, voice, email) and delivers real-time AI-powered assist to support agents inside Chatwoot. Gemini handles multimodal context gathering; Claude (Anthropic) powers agent-facing summaries, suggested responses, and action recommendations. The full pipeline runs as a Docker Compose stack with FastAPI, Celery workers, Redis pub/sub, and a Next.js widget embedded in the Chatwoot sidebar.

## Core Value

An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — without leaving Chatwoot.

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

### Active

- [ ] VIDEO-01: Video call audio/video captured into transcription pipeline
- [ ] VIDEO-02: Speaker diarization for multi-party video calls
- [ ] OBS-01: Structured logs for Langflow flow execution metrics
- [ ] OBS-02: Langfuse tracing for per-conversation AI call chains
- [ ] ASSIST-06: Agent feedback on suggestions (rate/dismiss)
- [ ] ASSIST-07: Knowledge base article suggestions linked to action prompts
- [ ] SEC-01: Authentication on /api/v1/assist/* endpoints

### Out of Scope

- Video call ingestion — high complexity (AV sync, speaker diarization), deferred post-MVP
- Proprietary CRM integrations (HubSpot, Salesforce) — open-source first
- Cloud/SaaS hosted version — self-hosted only, data sovereignty is core value
- Custom omnichannel platform — Chatwoot covers this
- Real-time voice streaming (sub-second) — Gemini Audio batch sufficient for v1
- Agent authentication / SSO — relies on Chatwoot's own auth for v1

## Context

Shipped v1.0 MVP with ~109K LOC across Python and TypeScript.

**Tech stack:**
- **Backend:** FastAPI + Celery (4 worker types: ingest, extraction, assist, crm) + PostgreSQL + Redis
- **Frontend:** Next.js 15 (App Router, standalone Docker build) + shadcn/ui + Tailwind CSS
- **AI:** Gemini 2.5 Flash (extraction, voice transcription) + Claude Sonnet 4.6 (agent assist)
- **Infrastructure:** Docker Compose (8 services), Nginx reverse proxy, Langflow orchestration backbone
- **Observability:** Langfuse tracing (optional)
- **CRM:** Twenty CRM (REST API integration)

**Known tech debt (6 items):** No auth on assist endpoints, iframe hydration timing, widget depends_on missing, setup guide date placeholder, proposal slide 24 placeholder, implicit SSE proxy_buffering.

## Constraints

- **Tech Stack**: Langflow (orchestration), Chatwoot (omnichannel), Gemini API (context gathering), Anthropic API (agent assist), Twenty CRM
- **Deployment**: Self-hosted only — no managed cloud services for core data processing
- **Privacy**: Customer conversation data must not leave self-hosted infrastructure
- **Open Source Preference**: Prefer open-source components throughout the stack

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
| No auth on assist endpoints (v1.0) | Network-level isolation sufficient for v1 | ⚠️ Revisit — add SEC-01 in next milestone |

---
*Last updated: 2026-03-13 after v1.0 milestone*
