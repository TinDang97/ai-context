# Feature Research

**Domain:** AI Customer Intelligence / Agent Assist Platform — v1.1 Milestone
**Researched:** 2026-03-13
**Confidence:** HIGH (Langflow docs direct fetch; contact center design patterns verified across multiple industry sources)

> **Scope note:** This document covers ONLY the three NEW feature areas for v1.1:
> (1) Langflow webhook trigger + callback integration, (2) generic/platform-agnostic webhook schema,
> (3) standalone Next.js dashboard (agent workspace + manager analytics).
> v1.0 features already shipped (Chatwoot ingestion, Gemini extraction, Redis dedup, profile upsert,
> SSE streaming, Twenty CRM enrichment, embedded widget) are NOT repeated here.

---

## Feature Landscape

### Table Stakes (Users Expect These)

Features that must exist for the v1.1 milestone to be coherent. Missing these = the milestone goal is not met.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| **Generic webhook endpoint (`POST /api/v1/webhooks/ingest`)** | Platform-agnostic ingestion is the stated v1.1 goal. Without it, aictx remains a Chatwoot-only tool. Adopters sending Zendesk/Freshdesk/custom events will have nowhere to POST. | MEDIUM | New router alongside existing `/webhooks/chatwoot`. Accepts normalized envelope. Validates required fields. Dispatches same Celery pipeline as Chatwoot path. Existing deduplication and HMAC hooks reusable. |
| **Normalized webhook envelope schema** | Any multi-platform ingestion layer requires a common internal format. Without it, every downstream task (extraction, assist, profile upsert) needs per-platform conditional logic — a maintenance nightmare. | LOW | Define a Pydantic model: `event_id`, `platform`, `event_type` (enum: message, conversation_start, conversation_end, voice_message), `conversation_id`, `contact` (id, email, name), `channel` (chat/email/voice), `content`, `attachments[]`, `occurred_at`, `raw`. Chatwoot router translates to this envelope before dispatching. |
| **Langflow webhook trigger (aictx → Langflow)** | PROJECT.md WEBHOOK-02. v1.0 uses synchronous `POST /api/v1/run/{flow_id}` which blocks the Celery worker and couples extraction/assist latency directly to Langflow response time. Webhook trigger decouples them. | MEDIUM | aictx POSTs to Langflow's `POST /api/v1/webhook/{flow_id}` endpoint. Langflow starts flow asynchronously and immediately returns `{"status":"in_progress"}`. No response body carries flow output — that is the fundamental behavioral characteristic of Langflow webhooks (confirmed via official docs). |
| **Langflow result callback (Langflow → aictx)** | PROJECT.md WEBHOOK-03. Langflow has no built-in result-delivery mechanism for webhook-triggered flows. The flow must POST results back to aictx explicitly using Langflow's built-in **API Request component** configured to POST to an aictx callback endpoint. | HIGH | aictx exposes `POST /api/v1/langflow/callback` (internal only, not public). Langflow flow ends with an API Request component that POSTs structured JSON result to this endpoint. aictx callback handler validates the payload, writes to DB, publishes SSE event. This is the standard pattern for bidirectional Langflow integration — there is no other mechanism. |
| **Callback endpoint security** | The callback endpoint must only accept calls from Langflow, not the public internet. Without network-level or token-level isolation, any caller could inject fabricated extraction results into the pipeline. | LOW | Shared secret (env var `LANGFLOW_CALLBACK_SECRET`) verified as Bearer token on the callback endpoint. Network-level isolation already exists (Docker internal network). Both layers together = sufficient for self-hosted. |
| **Agent workspace — conversation list pane** | Modern contact center desktops universally provide a left-panel conversation queue (task list). Without it, agents have no way to select which conversation to view assist for. This is structural to the dashboard layout. | MEDIUM | Left pane: active conversations with name, channel badge, sentiment indicator, last message preview. Clicking a row loads assist panel for that conversation_id. SSE subscription switches to that conversation's Redis pub/sub channel. |
| **Agent workspace — assist panel (right pane)** | The v1.0 embedded widget already renders this (ContextCard, SentimentBadge, SuggestedResponses, NextBestActions, ConversationSummary). The same components must work in the standalone dashboard context. MockDashboard.tsx already exists as a layout reference. | LOW | Port existing widget components into the Next.js dashboard app. SSE endpoint already exists at `/api/v1/assist/{conversation_id}/stream`. No backend changes required for this pane. |
| **Manager analytics — volume + sentiment trend view** | Manager dashboards in contact center tools (Aircall, Dialpad, Voiso, Amazon Connect) always surface: active conversation count, volume by channel/time, and aggregate sentiment trend. Without this, the "manager analytics" milestone goal is incomplete. | MEDIUM | Read from PostgreSQL: conversation counts grouped by channel and time bucket, sentiment aggregate over rolling 7d/30d. SSE or periodic polling refresh (30s). No new backend data collection needed — data already stored in customer profiles. |
| **Role-based navigation** | Industry standard: agents see their workspace; managers see analytics. A single view trying to serve both creates cognitive overload. Requires at minimum a nav toggle between "Agent View" and "Manager View". | LOW | Simple tab/nav switch in the Next.js app. No auth required (auth is explicitly deferred per v1.0 tech debt note). Navigation state held in URL param or local state. |

---

### Differentiators (Competitive Advantage)

Features that make the v1.1 milestone exceed the baseline and provide real differentiation over typical open-source agent assist tools.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| **Platform source attribution in envelope** | Generic webhook receivers typically lose the source platform identity after normalization. Preserving `platform` (chatwoot, zendesk, custom) and `raw` (original payload) in the envelope allows downstream flows to make platform-aware decisions (e.g., Chatwoot-specific CRM field mapping) without breaking the generic schema. Most OSS tools don't retain raw. | LOW | Add `platform: str` and `raw: dict` to the generic envelope model. Store `platform` on conversation records. Zero extra infra cost. |
| **Langflow flow-ID-per-event-type routing** | Instead of a single flow for all events, route different event types (message, voice, conversation_end) to different Langflow flow IDs via env vars (`LANGFLOW_EXTRACTION_FLOW_ID`, `LANGFLOW_ASSIST_FLOW_ID`). This already exists in v1.0 but should extend to the webhook trigger pattern. Visual pipeline authors can build specialized flows without modifying aictx code. | LOW | Extend existing EXTRACTION_MODE/ASSIST_MODE env var pattern to the webhook trigger dispatch logic. Config change, not a new feature. |
| **Correlation ID threading through the async chain** | Async webhook trigger → Langflow async execution → callback creates an invisible hand-off. Without a correlation ID threaded through all three hops (aictx → Langflow payload → Langflow callback), debugging dropped results is impossible. | LOW | Generate `job_id` (UUID) when triggering Langflow. Include `job_id` in the webhook payload sent to Langflow. Require Langflow flows to echo `job_id` in callback payload. aictx callback handler uses `job_id` to match result to originating conversation. This is a reliability differentiator: most webhook integrations skip this. |
| **Manager sentiment heatmap (by hour/channel)** | Voiso and Aircall offer sentiment trend charts. An hourly sentiment heatmap (x=hour of day, y=channel, color=avg sentiment) surfaces "voice calls on Monday mornings are consistently negative" insights that flat trend lines miss. | MEDIUM | Aggregate query on profile sentiment history table. Render with a simple grid (no charting library required for MVP — CSS grid with color interpolation). |
| **Graceful degradation indicator in dashboard** | v1.0 widget has DegradedBanner. The standalone dashboard must carry this forward: if SSE stream drops or Langflow callback times out (no result within configurable window), show a stale indicator rather than silently displaying outdated assist. | LOW | Port DegradedBanner component. Add callback timeout tracking: if no callback received within N seconds of trigger, mark assist as stale. |

---

### Anti-Features (Commonly Requested, Often Problematic)

Features that seem obvious for v1.1 but should be explicitly deferred or rejected.

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| **Langflow SSE/streaming result delivery** | Developers see that `/api/v1/run/` supports `?stream=true` and want streaming LLM tokens from Langflow to the dashboard in real time. | Langflow's webhook-triggered flows do not support streaming — only synchronous `/run` does. Mixing trigger patterns to get streaming back would require abandoning the async decoupling that webhook trigger provides. The two modes are architecturally incompatible. | Keep webhook trigger for async decoupling. Stream assist tokens via existing Redis pub/sub SSE path from aictx, not from Langflow directly. |
| **Platform-specific adapter auto-detection** | Automatically detect whether an incoming webhook is from Chatwoot, Zendesk, or Freshdesk based on header patterns and auto-translate. | Brittle: platforms change their headers/schemas. Auto-detection failures produce silent data corruption (fields mapped to wrong positions). High maintenance burden as platforms evolve. | Require explicit `platform` field in envelope or `?platform=chatwoot` query param. Fail loudly on unknown platform rather than guess. |
| **Real-time dashboard metrics via WebSocket** | Managers want sub-second refresh on queue size, sentiment shifts. | For a self-hosted single-tenant tool, sub-second refresh on aggregate metrics provides no operational value that 30-second polling doesn't. WebSocket infrastructure adds deployment complexity with zero user-visible benefit at this scale. | 30-second interval polling via REST. SSE only for per-conversation assist stream. Keep infrastructure simple. |
| **Dashboard authentication / login screen** | Users naturally ask for login given it's a standalone web app. | Explicitly deferred as tech debt from v1.0. Adding auth in v1.1 alongside three other major feature areas (webhook schema, Langflow integration, dashboard) creates scope overload. Auth is its own milestone. | Network-level isolation (Docker internal network + Nginx) is sufficient for v1.1 self-hosted deployments. Document the trade-off. |
| **Chatwoot widget removal before dashboard is stable** | PROJECT.md says "replace Chatwoot sidebar widget with dashboard." Removing the widget at v1.1 start is tempting. | Removing before the standalone dashboard is proven creates a regression: agents lose assist with no fallback. | Keep the widget alive through v1.1. Remove only after the dashboard's SSE streaming and assist panel are verified end-to-end in production. |
| **Generic webhook schema that covers ALL possible platforms** | Designing for Zendesk, Freshdesk, Intercom, Salesforce, HubSpot in one schema pass. | Over-engineered for v1.1. Each platform has unique concepts (Zendesk: ticket; Intercom: thread; Chatwoot: conversation). A universal schema that handles all of them becomes either extremely loose (loses structure) or requires per-platform normalization logic that belongs in adapters (a v2 concern). | Design the schema around the concepts already in aictx (conversation, message, contact, channel). Map Chatwoot to it. Document the mapping pattern. Adapters for other platforms are v2. |

---

## Feature Dependencies

```
[Generic Envelope Schema] (Pydantic model)
    └──required by──> [Generic Webhook Endpoint]
    └──required by──> [Langflow Webhook Trigger]
                          └──required by──> [Correlation ID Threading]
                          └──required by──> [Langflow Result Callback Endpoint]
                                                └──required by──> [Callback Security]

[Existing Redis Pub/Sub SSE hub] (already built)
    └──consumed by──> [Agent Workspace Assist Panel]
    └──consumed by──> [Graceful Degradation Indicator]

[Existing CustomerProfile PostgreSQL table] (already built)
    └──consumed by──> [Manager Analytics Volume View]
    └──consumed by──> [Manager Sentiment Heatmap]

[Agent Workspace Conversation List]
    └──required by──> [Agent Workspace Assist Panel]
    (list selects conversation → panel subscribes to that conversation's SSE)

[Agent Workspace Assist Panel]
    └──blocks removal of──> [Chatwoot Widget]
    (widget stays until dashboard panel is verified)
```

### Dependency Notes

- **Generic envelope schema required before webhook endpoint:** The endpoint validates against the schema — schema must be designed first or they will diverge.
- **Langflow callback required before webhook trigger is useful:** Triggering without a callback receiver means extraction results are lost. These must ship together in the same phase.
- **Correlation ID required with callback:** Without it, concurrent flows (multiple conversations being processed simultaneously) cannot be matched to their results. Ship with the callback, not after.
- **Manager analytics has no new backend dependency:** All aggregate data (sentiment, channel, conversation counts) already exists in PostgreSQL from v1.0. This is a query + UI concern only.
- **Conversation list pane gates the assist panel:** The assist panel is SSE-subscription-aware but needs a `conversation_id` to subscribe to. The list pane is the selection mechanism. Build list first, panel second.

---

## MVP Definition

> This MVP is for the v1.1 milestone, not the product overall. The product already has a working v1.0.

### Launch With (v1.1)

The minimum set that delivers the stated milestone goals (platform-agnostic webhook ingestion, Langflow webhook trigger, standalone dashboard).

- [x] **Generic envelope schema** — defines the normalized contract for all downstream features (LOW complexity, HIGH leverage)
- [x] **Generic webhook endpoint** — enables non-Chatwoot platforms to send events (MEDIUM complexity, enables the "platform-agnostic" claim)
- [x] **Langflow webhook trigger** — switches from synchronous `/run` call to async push trigger (MEDIUM complexity, decouples latency)
- [x] **Langflow result callback endpoint + correlation ID** — receives flow results and matches them to conversations (HIGH complexity, required for trigger to be useful)
- [x] **Callback security (shared secret)** — prevents external result injection (LOW complexity, non-negotiable for correctness)
- [x] **Agent workspace — conversation list pane** — allows agents to select a conversation to assist on (MEDIUM complexity, required for dashboard to be usable)
- [x] **Agent workspace — assist panel** — displays context card, sentiment, suggestions, actions via existing SSE (LOW complexity, components already exist in widget)
- [x] **Manager analytics — volume + sentiment view** — satisfies the "manager analytics" goal with minimal new backend work (MEDIUM complexity, reads existing data)
- [x] **Role-based navigation (agent/manager toggle)** — single-app routing, no auth required (LOW complexity)
- [x] **Backend rename to aictx** — RENAME-01 from PROJECT.md (LOW complexity, housekeeping prerequisite)

### Add After Validation (v1.1.x)

Features to add once the v1.1 core is running in production and verified end-to-end.

- [ ] **Chatwoot widget removal** — only after dashboard assist panel is verified working for real conversations
- [ ] **Manager sentiment heatmap** — after basic volume/sentiment view confirms managers use the dashboard at all
- [ ] **Platform source attribution and raw preservation** — useful once a second platform is actually integrated
- [ ] **Callback timeout / stale detection** — nice reliability improvement, low urgency while callback is new

### Future Consideration (v2+)

- [ ] **Platform-specific adapters (Zendesk, Freshdesk)** — translate platform-native payloads to generic envelope; wait for actual adopter demand
- [ ] **Dashboard authentication** — own milestone; do not conflate with v1.1
- [ ] **Langflow flow-per-agent routing** — route different conversation types to different Langflow flows based on agent team or conversation metadata

---

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Generic envelope schema | HIGH | LOW | P1 |
| Generic webhook endpoint | HIGH | MEDIUM | P1 |
| Backend rename (aictx) | LOW | LOW | P1 (prerequisite) |
| Langflow webhook trigger | MEDIUM | MEDIUM | P1 |
| Langflow result callback + correlation ID | HIGH | HIGH | P1 |
| Callback security | HIGH | LOW | P1 |
| Agent workspace — conversation list | HIGH | MEDIUM | P1 |
| Agent workspace — assist panel | HIGH | LOW | P1 |
| Manager analytics — volume + sentiment | HIGH | MEDIUM | P1 |
| Role-based nav (agent/manager) | MEDIUM | LOW | P1 |
| Graceful degradation indicator | MEDIUM | LOW | P2 |
| Manager sentiment heatmap | MEDIUM | MEDIUM | P2 |
| Platform source attribution / raw preservation | LOW | LOW | P2 |
| Chatwoot widget removal | MEDIUM | LOW | P2 (after dashboard verified) |
| Callback timeout / stale detection | MEDIUM | LOW | P2 |
| Platform-specific adapters | HIGH | HIGH | P3 (v2+) |
| Dashboard authentication | HIGH | HIGH | P3 (own milestone) |

**Priority key:**
- P1: Must have for v1.1 milestone launch
- P2: Should add in v1.1.x after core validation
- P3: Defer to future milestone

---

## Technical Behavior Reference

### Langflow Webhook Trigger Pattern (confirmed via official docs)

When aictx POSTs to `POST /api/v1/webhook/{flow_id}`:
- Langflow immediately returns `{"message": "Task started in the background", "status": "in_progress"}`
- The response does NOT contain flow output — this is a fire-and-forget trigger
- Flow executes asynchronously in Langflow's background task queue
- **No built-in callback mechanism exists** — the flow must contain an API Request component at its tail that POSTs results to an external URL (aictx's callback endpoint)
- Langflow's `/run` endpoint is the only synchronous alternative, but it blocks the caller for the full LLM round-trip

This means: **trigger + callback are a single atomic feature**. They cannot ship in separate phases.

### Generic Webhook Envelope (recommended schema)

Minimum viable normalized envelope (Pydantic):

```python
class WebhookEnvelope(BaseModel):
    event_id: str                  # idempotency key (for Redis dedup)
    platform: str                  # "chatwoot" | "zendesk" | "custom" | ...
    event_type: EventType          # message | conversation_start | conversation_end | voice_message
    conversation_id: str
    contact: ContactInfo           # id, email, name
    channel: ChannelType           # chat | email | voice
    content: str | None            # text content (None for voice)
    attachments: list[Attachment]  # audio URLs etc.
    occurred_at: datetime
    raw: dict                      # original platform payload preserved
```

Chatwoot's existing router translates its native payload to this envelope. The generic endpoint accepts this envelope directly from any platform that has already normalized.

### Manager Analytics — What Data Is Already Available

No new data collection is needed for v1.1 manager analytics. Existing PostgreSQL tables already contain:
- `customer_profiles.sentiment` — per-profile sentiment history
- `customer_profiles.conversation_count` — volume per contact
- `customer_profiles.channel_history` — channel breakdown per contact
- Conversation timestamps via profile `updated_at`

The manager view is a query and visualization problem, not a data collection problem.

---

## Sources

- [Langflow Webhook Docs](https://docs.langflow.org/webhook) — HIGH confidence (official, fetched directly)
- [Langflow Flow Trigger Endpoints](https://docs.langflow.org/api-flows-run) — HIGH confidence (official, fetched directly)
- [Langflow API Request Component](https://docs.langflow.org/api-request) — HIGH confidence (official, fetched directly)
- [Standard Webhooks Specification](https://github.com/standard-webhooks/standard-webhooks) — MEDIUM confidence (open-source spec, emerging standard)
- [Voiso Contact Center Analytics Dashboard](https://voiso.com/articles/top-8-call-center-dashboards/) — MEDIUM confidence (industry survey)
- [Aircall Dashboard KPIs](https://aircall.io/blog/call-center-dashboard-software/) — MEDIUM confidence (vendor blog)
- [Dialpad Contact Center Management](https://help.dialpad.com/docs/improved-contact-center-management) — HIGH confidence (official product docs)
- [Webex Contact Center Agent Desktop](https://help.webex.com/en-us/article/itebdl/Get-started-with-Agent-Desktop) — HIGH confidence (official product docs)
- [Contact Center Reporting Best Practices](https://getvoip.com/blog/contact-center-reporting/) — MEDIUM confidence (industry guide)
- PROJECT.md (this repository) — HIGH confidence (authoritative for existing features and constraints)

---

*Feature research for: AI Context v1.1 — Platform-Agnostic Webhook Ingestion + Langflow Webhook Integration + Standalone Dashboard*
*Researched: 2026-03-13*
