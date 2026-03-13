---
marp: true
theme: gaia
paginate: true
size: 16:9
header: "AI Context — Customer Intelligence Platform"
footer: "Confidential — March 2026"
---

<!-- _class: lead -->
<!-- _paginate: false -->
<!-- _header: "" -->
<!-- _footer: "" -->

# AI Context
### Customer Intelligence Platform
#### Proposal — March 2026

---

<!-- _class: invert -->

## Agenda

- The Opportunity
- Solution & Features
- Architecture
- Implementation Roadmap
- Investment & Cost

---

<!-- _class: default -->

## The Opportunity

Support agents today juggle multiple tabs — CRM, chat history, notes — while a customer waits. Real-time context is missing at the moment it matters most.

- **Repeat questions erode trust** — agents ask what the customer already told a colleague
- **Handle time inflates** — agents spend the first 60–90 seconds of every call reconstructing context
- **Satisfaction drops** — customers feel unknown; agents feel unsupported
- **Data stays siloed** — CRM records lag by hours or days after the conversation ends
- **No AI leverage** — teams pay per-seat SaaS rates without owning their own intelligence layer

AI Context closes this gap: one panel in Chatwoot, instant intelligence, zero context switching.

---

<!-- _class: default -->

## Solution Overview

> An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — without leaving Chatwoot.

**Four capabilities, one panel:**

- **Real-time context cards** — customer history, sentiment trend, and key facts surface as the conversation opens
- **AI-suggested responses** — Claude-powered next-action prompts drafted from full conversation history
- **Live sentiment tracking** — per-message sentiment updates streamed via SSE to the agent widget
- **Automated CRM enrichment** — conversation outcomes written back to Twenty CRM without agent effort

**Built on open-source, self-hosted infrastructure.** Chatwoot, Langflow, FastAPI, PostgreSQL, Redis — all running on a single Hetzner VPS. No vendor lock-in. Customer data never leaves your infrastructure.

---

<!-- _class: default -->

## Business Value

- **Reduced average handle time** — context is available the moment a conversation opens; no tab switching, no re-reading history
- **Improved first-contact resolution** — AI-suggested responses and action prompts guide agents to the right answer faster
- **Zero per-seat AI licensing** — ~$27–68/mo total cost for a 10-agent team vs. $290–1,150/mo for SaaS alternatives
- **Full data sovereignty** — self-hosted stack; no customer conversation data sent to third-party SaaS platforms

| | AI Context | Typical SaaS (10 agents) |
|---|---|---|
| Monthly cost | ~$27–68 | $290–1,150 |
| AI included | Pay-per-use | Bundled (locked) |
| Data leaves infra | Never | Always |
| Per-seat limit | None | Billed per agent |

---

<!-- _class: lead invert -->

# For Business Stakeholders

---

<!-- _class: default -->

## Total Cost of Ownership

All costs are monthly estimates for a 10-agent team at ~1,000 conversations/month.

| Category | Monthly Cost | Notes |
|----------|-------------|-------|
| Infrastructure | ~$10–15 | Hetzner CX32 VPS + storage |
| AI API (Gemini) | ~$2–8 | Extraction, ~1K conv/mo |
| AI API (Anthropic) | ~$15–45 | Assist, ~1K conv/mo |
| Licensing | $0 | All open-source |
| **Total** | **~$27–68** | **Scales with volume** |

Infrastructure cost is fixed. AI API cost scales linearly with conversation volume.

---

<!-- _class: default -->

## Monthly Cost Model

**Assumptions:** 1,000 conversations/month · 5K tokens/conv (extraction) · 10K tokens/conv (assist)

| API | Model | Pricing | Estimated/mo |
|-----|-------|---------|-------------|
| Gemini (extraction) | Gemini 2.5 Flash | $0.30 input / $1.00 output per MTok | ~$2–8 |
| Anthropic (assist) | Claude Sonnet | $3.00 input / $15.00 output per MTok | ~$15–45 |
| **Total AI API** | | | **~$17–53** |

**Scaling behavior:** costs scale linearly — 2× conversations ≈ 2× AI API cost; infrastructure stays flat. At 5,000 conv/mo, AI API reaches ~$85–265/mo; infra stays at ~$10–15.

---

<!-- _class: default -->

## SaaS Comparison (10-Agent Team)

| Solution | Monthly Cost | AI Included | Data Sovereignty |
|----------|-------------|-------------|-----------------|
| **AI Context** | **~$27–68** | Pay-per-use | Full (self-hosted) |
| Intercom Fin AI | $290–990 | Bundled | No |
| Zendesk AI | $500–1,150 | Bundled | No |
| Freshdesk Freddy AI | $290–790 | Bundled | No |

*SaaS pricing based on per-seat rates at 10 agents (March 2026 list prices, approximate).*

AI Context delivers the same capabilities at 4–17× lower monthly cost while keeping data on your infrastructure.

---

<!-- _class: default -->

## Open-Source Licensing

Every component in the v1 stack is open-source with $0 licensing cost.

| Component | License | Cost | Notes |
|-----------|---------|------|-------|
| Chatwoot | MIT | $0 | Self-hosted community edition |
| Langflow | MIT | $0 | Flow orchestration |
| Twenty CRM | AGPL-3.0 | $0 | Self-hosted CRM |
| FastAPI | MIT | $0 | Python API layer |
| PostgreSQL | PostgreSQL License | $0 | Primary database |
| Redis | BSD | $0 | Message broker + cache |

**No vendor lock-in.** Source is auditable. Community-maintained. No per-seat, per-flow, or per-API-call licensing fees from any component vendor.

---

<!-- _class: default -->

## ROI Summary

**Monthly cost: ~$27–68 (AI Context) vs. $290–1,150 (SaaS, 10 agents)**

| Metric | AI Context | SaaS Alternative |
|--------|-----------|-----------------|
| Monthly cost | ~$27–68 | $290–1,150 |
| Annual cost | ~$324–816 | $3,480–13,800 |
| **Annual savings** | **~$2,664–13,000+** | — |

**Additional value beyond cost:**
- Unlimited agents — no per-seat billing as team grows
- Full data sovereignty — customer data stays on-premises
- Customizable AI pipeline — tune prompts, swap models, add flows
- One-time build cost: **8.5–14 weeks** for one engineer (vs. perpetual SaaS fees)

---

<!-- _class: lead invert -->

# For Technical Stakeholders

---

<!-- _class: default -->

## Architecture Overview

![w:900px](img/architecture.svg)

- Single Docker Compose deployment — one `docker compose up` starts the full stack
- Nginx as sole external gateway — only container with port 80 exposed
- Langflow isolated on internal network only — FastAPI calls it; never routable from outside

---

<!-- _class: default -->

## Data Flow

![w:900px](img/data-flow.svg)

- Webhook to profile in < 30 seconds end-to-end
- Assist card streamed via SSE in < 3 seconds (p95)

---

<!-- _class: default -->

## Technology Stack

| Layer | Technology | Role |
|-------|-----------|------|
| Gateway | Nginx | Reverse proxy, SSL termination |
| Backend | FastAPI + Celery | REST API, async task processing |
| Orchestration | Langflow | Visual AI flow builder |
| Extraction AI | Gemini 2.5 Flash | Multimodal context extraction |
| Assist AI | Claude Sonnet | Context cards, suggestions, actions |
| Database | PostgreSQL | Customer profiles, app state |
| Cache/Pub-Sub | Redis | Dedup, buffering, SSE pub/sub |
| Chat Platform | Chatwoot | Omnichannel agent workspace |
| CRM | Twenty CRM | Contact enrichment target |
| Widget | Next.js | Agent sidebar (Dashboard App) |

---

<!-- _class: default -->

## Ingestion Pipeline

- Chatwoot sends webhook on every message (chat, email, voice)
- HMAC signature verification + Redis idempotency dedup
- Conversation buffer accumulates messages per contact
- Gemini 2.5 Flash extracts: name, intent, issue category, sentiment, key facts
- CustomerProfile upserted in PostgreSQL (one record per customer, all channels merged)
- Voice messages transcribed via Gemini Audio before extraction

---

<!-- _class: default -->

## Agent Assist Pipeline

- On conversation open: context card assembled from stored profile (name, tier, history, past issues)
- On each message: Claude generates sentiment update, 2-3 suggested responses, next-best-action prompts
- Results streamed via Redis pub/sub to SSE endpoint
- Widget receives Server-Sent Events and renders progressively
- Conversation summary updated continuously (not just at close)
- Langfuse tracing for observability across the full pipeline

---

<!-- _class: default -->

## CRM Enrichment

- After conversation ends, extracted profile written to Twenty CRM
- Chatwoot conversation linked to CRM contact record
- Runs on dedicated Celery queue — never blocks assist pipeline
- Redis dedup prevents double writes on retries
- Fire-and-forget: CRM unavailability does not affect agent experience

---

<!-- _class: lead invert -->

# Implementation Roadmap

---

<!-- _class: default -->

## Implementation Timeline

![fit](img/gantt.svg)

6 phases, ~8.5–14 weeks for one engineer

---

<!-- _class: default -->

## Phase Summaries

| Phase | Duration | Key Deliverable |
|-------|----------|----------------|
| 1. Infrastructure | 1-2 weeks | Docker Compose stack, Langflow hardening |
| 2. Ingestion | 2-3 weeks | Webhook receiver, Gemini extraction |
| 3. Agent Assist | 2-3 weeks | Claude pipeline, SSE streaming |
| 4. Widget | 2-3 weeks | Chatwoot sidebar panel |
| 5. CRM | 1-2 weeks | Twenty CRM write-back |
| 6. Proposal | 0.5-1 week | This document |

---

<!-- _class: default -->

## Risks & Mitigation

| Risk | Impact | Mitigation |
|------|--------|-----------|
| AI API pricing changes | Cost variance | Pay-per-use model; switch providers via Langflow |
| Langflow throughput limits | Latency degradation | Direct API fallback mode (already implemented) |
| Chatwoot iframe limitations | Widget rendering issues | Spike validated in Phase 1; browser extension fallback |
| Single-server bottleneck | Scalability ceiling | Horizontal scaling via Docker Swarm/K8s when needed |

---

<!-- _class: lead invert -->

# Investment Summary

---

<!-- _class: default -->

## Next Steps

[Content placeholder — filled in Plan 02]

Review checkpoint: stakeholder approval required before Phase 7+ execution.
