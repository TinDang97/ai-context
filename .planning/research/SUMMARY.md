# Project Research Summary

**Project:** ai-context — AI Customer Intelligence Platform
**Domain:** Agent Assist / Real-Time AI-Augmented Customer Support
**Researched:** 2026-03-08
**Confidence:** HIGH

## Executive Summary

This is a self-hosted, omnichannel agent-assist platform that augments human support agents in real time — it does not replace them. The production-proven pattern for this domain is: ingest conversation events via webhooks, extract structured customer context with a fast multimodal model (Gemini 2.5 Flash), persist a living customer intelligence profile, and deliver streamed reasoning results to the agent UI (Claude Sonnet 4.6) before the agent has committed to a response. Every major commercial platform (Intercom Copilot, Zendesk Copilot, Kustomer IQ) operates this way. The differentiating factor for this project is privacy-first self-hosting and open-source CRM integration — neither of which proprietary alternatives offer.

The recommended architecture is a five-component event-driven system: Chatwoot as the conversation layer and event source, a FastAPI webhook receiver that decouples ingestion from processing, Langflow as the visual AI orchestration layer running three purpose-built flows (ingest, enrich, assist), a profile store (PostgreSQL + pgvector + Redis), and a Next.js dashboard app embedded in Chatwoot's agent sidebar via its Dashboard Apps iframe mechanism. The critical insight is that the customer profile — not the current conversation — is the intelligence foundation. All assist features are downstream consumers of the profile.

The top risks are operational (Langflow defaults to SQLite in production, causing silent data loss; Langflow has two actively-exploited CVEs if exposed publicly), architectural (Chatwoot fires duplicate webhook events with no idempotency guarantee; the Chatwoot sidebar extension point is undocumented and requires early spiking), and economic (LLM token costs grow proportionally with conversation length if context management is not built in from day one). All three categories of risk are addressable in infrastructure and pipeline design phases — they cannot be retrofitted later without significant rework.

---

## Key Findings

### Recommended Stack

The stack is anchored by four verified, self-hosted-friendly open-source systems: Chatwoot (omnichannel conversation platform), Langflow 1.8.0 (AI pipeline orchestrator), Twenty CRM v1.8.2 (customer profile persistence and enrichment), and a FastAPI/Celery/Redis middleware service. AI capabilities are split by function: Gemini 2.5 Flash handles all extraction and transcription work (1M token window, native audio input, best price-performance for structured extraction at $0.30/MTok text), while Claude Sonnet 4.6 handles all agent-facing reasoning and suggestion generation (200K context, fast streaming, $3/$15 per MTok). Claude Haiku 4.5 serves the sub-500ms sentiment-only path.

All infrastructure runs on Docker Compose for the initial deployment, with PostgreSQL 16 + pgvector 0.8.x as the primary data store (avoiding a separate vector database). Redis 7.4 serves three roles: Celery broker, SSE pub/sub channel bus, and hot profile cache. Nginx handles TLS termination and requires `proxy_buffering off` for SSE to work correctly — this is a non-obvious production requirement.

**Core technologies:**
- **Langflow 1.8.0**: Visual AI pipeline orchestration — REST-triggered flows, SSE streaming output, Anthropic + Gemini components bundled, Docker-native
- **Chatwoot (self-hosted)**: Omnichannel conversation platform — webhook events, Agent Bot API, Dashboard Apps iframe for panel injection
- **Gemini 2.5 Flash**: Multimodal extraction — conversation context, entity extraction, audio transcription ($0.30/MTok text, $1.00/MTok audio)
- **Claude Sonnet 4.6**: Agent-facing reasoning — context card generation, suggested responses, action recommendations
- **FastAPI 0.115.x + Celery 5.4.x + Redis 7.4.x**: Async middleware — webhook receiver, task queue, SSE hub, profile cache
- **PostgreSQL 16 + pgvector 0.8.x**: Profile persistence + semantic similarity search — single store for all components
- **Twenty CRM v1.8.2**: Open-source CRM for customer record enrichment — GraphQL API, webhooks, MCP server available
- **Langfuse (self-hosted)**: LLM observability — trace token costs and latency per pipeline step

### Expected Features

The feature research is grounded in direct analysis of Intercom Copilot, Zendesk Copilot, Kustomer IQ, Salesforce Einstein, and Google Agent Assist. The dependency chain is clear: webhook ingestion → transcript store → profile building → all higher-order features.

**Must have (table stakes) — Phase 1-2:**
- Chatwoot webhook ingestion (chat + email) — the event-driven foundation; without this nothing else works
- Conversation summary on-demand — every major platform offers this; agents on escalation handoffs depend on it
- Real-time sentiment indicator (per-message, rolling) — expected by agents familiar with any modern platform
- Customer context card — persistent profile rendered at conversation open; the "magic moment" for agent adoption
- Agent workspace embedded panel — agents will not context-switch; the assist must live inside Chatwoot

**Should have (differentiators) — Phase 3:**
- Suggested reply (Claude-drafted, one-click copy) — requires a trustworthy profile first; not valuable on bad data
- Action recommendations (next-best-action: escalate, refund, create ticket) — rare in OSS; maps intent to discrete actions
- CRM auto-enrichment from conversations — writes extracted data to Twenty CRM without manual entry; rare in OSS tooling
- Privacy-first / data sovereignty architecture — the primary reason regulated industries choose self-hosted; must be enforced architecturally

**Defer (post-MVP):**
- Voice transcription pipeline (Gemini Audio) — high complexity, production accuracy unverified; defer until core profile pipeline is stable
- Sentiment trend over relationship lifetime — requires profile history maturity; needs data before it provides value
- Gemini audio-native sentiment — requires voice pipeline as prerequisite
- Real-time voice streaming (sub-3s latency) — contact-center-grade infrastructure, separate engineering domain

**Anti-features (explicitly do not build):**
- Autonomous AI agent (self-resolving conversations) — a different product requiring safety guardrails and RLHF
- Custom reporting/analytics dashboard — multi-quarter project; use Chatwoot's native reporting
- Multi-tenant SaaS architecture — explicit project constraint; single-tenant only in v1

### Architecture Approach

The system is a five-component event-driven pipeline with strict unidirectional data flow. Chatwoot fires HMAC-signed webhook events; a stateless FastAPI receiver verifies the signature, deduplicates by `message_id`, and enqueues to Redis; Langflow workers run three purpose-separated flows (Flow A: Gemini extraction → profile upsert; Flow B: Gemini background enrichment → CRM write; Flow C: Claude assist → SSE stream); a FastAPI SSE hub holds long-lived browser connections and fans out streamed tokens to the agent's embedded panel. Langflow and Chatwoot each use their own PostgreSQL instances; the profile store uses a third, shared instance to avoid coupling with either system's schema migrations.

The three-flow separation is a key architectural decision: different triggers (all events vs. message_created only), different latency budgets (5-10s vs. < 3s), and different models. A monolithic flow would serialize all steps and make the < 3s agent assist latency target impossible.

**Major components:**
1. **Chatwoot** — Conversation layer, event source, agent UI host, Dashboard Apps iframe embedding point
2. **FastAPI Webhook Receiver** — Stateless ingestion gate: HMAC verification, deduplication, Redis enqueue; returns 200 immediately
3. **Langflow (3 flows)** — Flow A (Gemini ingest + extraction), Flow B (Gemini enrichment + CRM write), Flow C (Claude streaming assist)
4. **Profile Store** — PostgreSQL (customer profiles, conversation extractions, assist audit log) + pgvector (embeddings) + Redis (hot cache + SSE bus)
5. **FastAPI Assist Service** — SSE hub: holds agent browser connections, fans out Claude token stream from Redis pub/sub
6. **Next.js Dashboard App** — Chatwoot iframe panel: postMessage listener, SSE client, renders context card + suggestions + sentiment

### Critical Pitfalls

Ten pitfalls were identified with prevention and recovery details. The top five that must be addressed before production:

1. **Langflow defaults to SQLite — silent data loss under load** — Set `LANGFLOW_DATABASE_URL=postgresql://...` before first run; never run production on SQLite. Retrofitting after flows are stored in SQLite requires manual export with risk of data loss. Address in Phase 1.

2. **Langflow has two actively-exploited CVEs (CVSS 9.4-9.8) if exposed publicly** — Run >= 1.6.0 (enforced auth), place behind Nginx with network segmentation, never expose Langflow API to public internet. Both CVEs had confirmed botnet exploitation in the wild. Address in Phase 1.

3. **Chatwoot fires duplicate webhook events with no built-in idempotency** — Build Redis-backed idempotency at the webhook receiver using `{conversation_id, message_id, event_type}` tuples with 5-minute TTL. At-least-once delivery is Chatwoot's stated semantic. Confirmed duplicate events in GitHub issues #11901 and #13144. Address in Phase 2.

4. **LLM token costs grow proportionally with conversation length** — Implement sliding context window (last 8-12 messages + compressed summary) and use Gemini/Claude prompt caching for stable system prompt and profile prefix. Without this, the 200th invocation costs 20x more than the 10th. Address in Phase 3.

5. **End-to-end assist latency exceeds agent adoption threshold (> 3-5 seconds)** — Use streaming APIs for both Gemini and Claude, parallelize profile lookup and extraction, cache profile in Redis, stream partial results progressively to the widget. Agents who don't get a response in the first 5 seconds stop looking at the panel. Address in Phase 3-4.

---

## Implications for Roadmap

Based on the combined research, the architecture's hard dependency chain directly maps to the phase order. Each phase is a prerequisite for the next — this is not arbitrary sequencing.

### Phase 1: Foundation and Infrastructure

**Rationale:** All components require PostgreSQL, Redis, and Docker Compose infrastructure. Langflow must be configured with PostgreSQL from the first run (SQLite is unrecoverable after flows are stored). The Chatwoot Dashboard App integration mechanism is undocumented and must be spiked before UI work begins — if the iframe approach is too constrained, the fallback (browser extension) must be chosen before wiring the widget to any backend. Langflow security configuration (network segmentation, auth enforcement) cannot be retrofitted once the service is deployed.

**Delivers:** Running Docker Compose stack (Chatwoot, Langflow, PostgreSQL, Redis, Twenty CRM, Nginx), Langflow configured with PostgreSQL backend, Langflow locked behind internal network with auth enforced, Chatwoot Dashboard App iframe spike validated, PostgreSQL schema initialized (customer_profiles, conversation_extractions, assist_outputs), network topology documented.

**Addresses features:** Omnichannel coverage (infrastructure prerequisite), Agent workspace embedded panel (spike/validate)

**Avoids pitfalls:** Langflow SQLite data loss (Pitfall 1), Langflow RCE CVEs (Pitfall 2), Chatwoot widget integration complexity discovered late (Pitfall 8)

**Research flag:** Standard patterns — Docker Compose, PostgreSQL configuration, Nginx SSE setup are well-documented. No additional research phase needed. Langflow security configuration is documented in official deployment guide.

---

### Phase 2: Webhook Ingestion Pipeline

**Rationale:** Nothing else can run until Chatwoot events flow into the profile store. The webhook receiver must include idempotency from the start — adding it after duplicate events are observed in production requires replaying events and reconciling duplicates. The Gemini extraction flow (Flow A) must produce at least one profile record before the Claude assist flow (Flow C) can be triggered.

**Delivers:** FastAPI webhook receiver (HMAC verification, deduplication, Redis enqueue), Langflow Flow A (Gemini 2.5 Flash extraction pipeline → PostgreSQL profile upsert), Redis hot cache invalidation on profile write, integration test proving end-to-end: Chatwoot message → profile written to PostgreSQL.

**Addresses features:** Chatwoot webhook ingestion (chat + email), Customer context profile (data foundation)

**Avoids pitfalls:** Chatwoot duplicate webhook events (Pitfall 3), voice transcription accuracy gap (Pitfall 7 — defer voice, validate chat/email first)

**Research flag:** Standard patterns for webhook receiver + Celery + Redis. Gemini 2.5 Flash structured output mode is well-documented. No research phase needed.

---

### Phase 3: Real-Time Agent Assist Pipeline

**Rationale:** The Claude assist pipeline (Flow C) is the highest-risk phase. It must meet a < 3s latency target from message receipt to first widget update. This requires: streaming API usage, Redis cache hits for profiles, parallelized pipeline stages, and a defined SSE event taxonomy. Token cost management (sliding context window, prompt caching) must be built here — it cannot be bolted on after GA without rewriting all prompt assembly logic. The Gemini-Claude handoff schema contract must be validated with Pydantic before the Claude prompt is finalized.

**Delivers:** Langflow Flow C (Claude Sonnet 4.6, streaming), FastAPI SSE hub (Redis pub/sub fan-out to agent browser connections), sliding context window implementation (last 8-12 messages + compressed summary), Pydantic schema validation at Gemini-Claude boundary, per-conversation token usage instrumented in Langfuse, p95 latency measured and gated at < 3s under 10 concurrent conversations.

**Addresses features:** Real-time sentiment indicator (per-message, Claude Haiku 4.5 on fast path), Conversation summary on-demand, Customer context card (read surface)

**Avoids pitfalls:** LLM token cost explosion (Pitfall 5), stale context card (Pitfall 4 — trigger on every message_created), end-to-end latency > 3s (Pitfall 10), Gemini-Claude schema inconsistency (Pitfall 9), Langflow single point of failure (Pitfall 6)

**Research flag:** Needs research-phase during planning. The latency optimization strategies (parallelism in Langflow, streaming SSE fan-out architecture under concurrent load) are partially documented. The specific Langflow 1.8.0 streaming behavior with multiple concurrent flows needs validation against official docs and load testing.

---

### Phase 4: Agent Dashboard Widget

**Rationale:** The widget is the only component agents directly interact with — it is the product from the agent's perspective. It must be built after the SSE pipeline (Phase 3) is validated end-to-end so that the widget is wired to real data from the start. Progressive rendering (show customer name from cache immediately; stream sentiment, then suggestions as each stage completes) is a UX requirement that must be built in, not added later. Building the widget against a mock before the pipeline exists creates integration risk.

**Delivers:** Next.js dashboard app (configured in Chatwoot → Integrations → Dashboard Apps), postMessage event listener (conversation/contact context from Chatwoot parent frame), SSE client (EventSource with auto-reconnect), progressive rendering (context card, sentiment indicator, suggested replies, action prompts), graceful degraded state on pipeline unavailability, one-click copy to Chatwoot reply box.

**Addresses features:** Agent workspace embedded panel, Conversation summary on-demand (rendered), Real-time sentiment indicator (rendered), Customer context card (rendered)

**Avoids pitfalls:** "Generating..." spinner for 3-8s causing adoption failure (UX pitfall), full context card rewrite on every message causing visual disruption (UX pitfall), widget functioning outside Chatwoot but failing inside the iframe (Pitfall 8 remediation)

**Research flag:** Standard patterns — Next.js, EventSource API, postMessage are well-documented. Chatwoot Dashboard Apps postMessage schema is documented. No research phase needed beyond the Phase 1 spike.

---

### Phase 5: Enrichment, CRM Write-Back, and Suggested Actions

**Rationale:** CRM enrichment (Langflow Flow B) and suggested reply/action recommendations require the profile to be trustworthy first. Writing bad data to the CRM before the extraction pipeline is validated creates a remediation problem. Suggested replies depend on profile quality for context — they should not ship until a validated profile is available. Action recommendations require an intent classification catalog that cannot be designed without real conversation data from Phases 2-4.

**Delivers:** Langflow Flow B (Gemini background enrichment + Twenty CRM write-back via REST/GraphQL), pgvector embedding pipeline (semantic similarity search on customer profiles), suggested reply (Claude-drafted, 2-3 options per message), action recommendations (intent → structured actions from catalog), CRM write idempotency (no duplicate profile corruption on duplicate webhooks), sentiment trend over conversation lifetime.

**Addresses features:** Suggested reply, Action recommendations (next-best-action), CRM auto-enrichment, Persistent customer intelligence profile (full lifecycle)

**Avoids pitfalls:** CRM write-back without access control (security pitfall), duplicate webhook events corrupting CRM records

**Research flag:** Twenty CRM GraphQL API behavior under bulk writes needs validation. The action recommendations intent catalog design is domain-specific — needs input from actual support workflows before implementation.

---

### Phase 6: Voice Channel

**Rationale:** Voice is deferred because: (1) transcription accuracy in production conditions is 3-6x worse than benchmarks and requires real call samples to validate before committing to the architecture; (2) voice is a superset of the text pipeline, not a replacement — all prior phases must be stable before adding this complexity; (3) production WER on real support calls must be measured and gated before the voice pipeline goes live.

**Delivers:** Audio transcription adapter (Gemini Audio API with 5-10s chunk segmentation + VAD preprocessing), voice conversation routing through Flow A post-transcription, WER validation on 20+ real production call samples (gate: < 15% WER before launch), confidence-gated pipeline (flag low-confidence transcripts for human review).

**Addresses features:** Omnichannel coverage (voice), Gemini multimodal ingestion

**Avoids pitfalls:** Voice transcription accuracy degradation 3-6x from benchmark to production (Pitfall 7)

**Research flag:** Needs research-phase during planning. Gemini Audio API chunking behavior for long calls, VAD preprocessing integration with Langflow, and speaker diarization options require deeper documentation review. The decision between Gemini Audio and faster-whisper should be informed by real call sample testing.

---

### Phase Ordering Rationale

- **Infrastructure before ingestion:** Langflow cannot be retrofitted from SQLite to PostgreSQL without data loss risk. Security must be set before any flow is deployed.
- **Ingestion before assist:** Flow C requires at least one profile to exist (Flow A must have run at least once per customer). There is no fallback profile.
- **Assist pipeline before widget:** Building the widget against a real pipeline prevents integration surprises. Mock data masks latency and schema issues.
- **Core assist before enrichment:** CRM write-back must be validated against real profile data. Writing bad extractions to the CRM creates a data quality debt.
- **Text before voice:** Voice transcription accuracy in production is an open question. The text pipeline is the prerequisite, and voice simply routes through it post-transcription.

### Research Flags

**Needs research-phase during planning:**
- **Phase 3 (Real-Time Assist Pipeline):** Langflow 1.8.0 concurrent flow streaming behavior under load; optimal parallelism patterns within Langflow flows; Redis pub/sub SSE fan-out at 50+ concurrent agent conversations
- **Phase 6 (Voice Channel):** Gemini Audio API chunking for long calls; VAD preprocessing integration; speaker diarization options; faster-whisper vs. Gemini Audio decision criteria

**Standard patterns (skip research-phase):**
- **Phase 1:** Docker Compose multi-service setup, Nginx SSE configuration, Langflow PostgreSQL configuration — all documented in official deployment guides
- **Phase 2:** FastAPI webhook receiver, Celery + Redis task queue, Gemini 2.5 Flash structured output — well-established patterns with verified documentation
- **Phase 4:** Next.js, EventSource API, Chatwoot Dashboard Apps postMessage schema — well-documented; Phase 1 spike covers the unknown

---

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All core technologies verified against official docs on 2026-03-08. Model IDs and pricing confirmed on provider consoles. pgvector 0.8.x and Langflow 1.8.0 releases verified via GitHub. |
| Features | HIGH | Primary sources are official Intercom, Zendesk, Google, Salesforce documentation. Feature comparison table grounded in direct product analysis, not vendor marketing. |
| Architecture | HIGH | All component integration points (Chatwoot webhook schema, Langflow API endpoints, Dashboard Apps postMessage) verified against official documentation. |
| Pitfalls | MEDIUM-HIGH | Critical pitfalls 1-3 (SQLite, CVEs, duplicate webhooks) verified via official CVE databases, GitHub issues, and Langflow docs. Latency and cost pitfalls are based on community consensus and load testing patterns from multiple corroborating sources. |

**Overall confidence:** HIGH

### Gaps to Address

- **Chatwoot Dashboard Apps iframe sizing behavior:** The postMessage mechanism is documented, but iframe height/resize behavior inside the Chatwoot agent sidebar is not officially documented and may require workarounds. Phase 1 spike must validate this. Fallback: browser extension approach.

- **Langflow concurrent flow throughput under load:** Official docs do not provide throughput benchmarks for concurrent Flow C executions. The Phase 3 latency target (< 3s p95) must be validated via load testing, not assumed from documentation.

- **Twenty CRM GraphQL bulk write behavior:** The CRM's documented batch API (60 records/request) is confirmed, but behavior under concurrent writes from multiple Celery workers needs validation. Address during Phase 5 planning.

- **Gemini Audio API maximum file size and streaming support:** Official docs confirm audio input, but chunking behavior for 30-60 minute calls and whether the API supports true streaming transcription (not batch) needs validation before Phase 6 architecture is finalized.

- **Langfuse-Anthropic trace data gap:** Known issue (GitHub discussion #3910) where Anthropic traces in Langflow show null data in Langfuse. Fallback (direct Anthropic SDK instrumentation in the middleware service) is identified but not yet validated in the stack.

---

## Sources

### Primary (HIGH confidence)
- Langflow v1.8.0 release notes and official docs: https://docs.langflow.org, https://github.com/langflow-ai/langflow/releases
- Chatwoot webhook events and Dashboard Apps: https://www.chatwoot.com/hc/user-guide/articles/1677693021-how-to-use-webhooks, https://www.chatwoot.com/hc/user-guide/articles/1677691702-how-to-use-dashboard-apps
- Claude models overview (verified 2026-03-08): https://platform.claude.com/docs/en/about-claude/models/overview
- Gemini models and pricing (verified 2026-03-08): https://ai.google.dev/gemini-api/docs/models, https://ai.google.dev/gemini-api/docs/pricing
- Twenty CRM API docs: https://docs.twenty.com/developers/extend/capabilities/apis
- pgvector GitHub (HNSW indexing, 0.8.x): https://github.com/pgvector/pgvector
- CVE-2025-3248 (Langflow RCE): https://www.zscaler.com/blogs/security-research/cve-2025-3248-rce-vulnerability-langflow
- CVE-2025-34291 (Langflow account takeover): https://www.obsidiansecurity.com/blog/cve-2025-34291-critical-account-takeover-and-rce-vulnerability-in-the-langflow-ai-agent-workflow-platform
- Langflow production best practices: https://docs.langflow.org/deployment-prod-best-practices
- Intercom AI features (official docs): https://www.intercom.com/help/en/articles/6955446-ai-features-available-in-the-inbox
- Zendesk Copilot (official docs): https://support.zendesk.com/hc/en-us/articles/5608652527386
- Gemini Audio API: https://ai.google.dev/gemini-api/docs/audio

### Secondary (MEDIUM confidence)
- Open-source CRM benchmark 2026: https://marmelab.com/blog/2026/01/09/open-source-crm-benchmark-2026.html
- FastAPI + Celery + Redis production guide: https://medium.com/@dewasheesh.rana/celery-redis-fastapi-the-ultimate-2025-production-guide-broker-vs-backend-explained-5b84ef508fa7
- SSE vs WebSocket for AI streaming: https://medium.com/@pranavprakash4777/streaming-ai-responses-with-websockets-sse-and-grpc-which-one-wins-a481cab403d3
- Langfuse self-hosting: https://langfuse.com/self-hosting
- Chatwoot duplicate webhook GitHub issues: #11901, #13144
- Chatwoot sidebar extension GitHub issue: #1587
- Kustomer AI features: https://bestaiaicustomercare.com/customer-support/kustomer-overview-features
- Context window management at scale: https://ilovedevops.substack.com/p/context-window-management-at-scale
- AI agent latency: https://blog.langchain.com/how-do-i-speed-up-my-agent/
- Chatwoot dashboard app template (Next.js + postMessage pattern): https://github.com/figurolatam/chatwoot-dashboard-app

### Tertiary (requires validation during implementation)
- Langflow 8 alternatives comparison: https://www.zenml.io/blog/langflow-alternatives — used for alternative evaluation rationale
- Speaker diarization production accuracy: https://roamingpigs.com/field-manual/speaker-diarization-hardest/ — WER/DER ranges need validation against real call samples
- pgvector 0.8 performance guide: https://dbadataverse.com/tech/postgresql/2025/12/pgvector-postgresql-vector-database-guide — performance claims need benchmark validation at project's data scale

---
*Research completed: 2026-03-08*
*Ready for roadmap: yes*
