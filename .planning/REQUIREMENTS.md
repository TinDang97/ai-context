# Requirements: AI Context — Customer Intelligence Platform

**Defined:** 2026-03-08
**Core Value:** An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — without leaving Chatwoot.

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### Infrastructure

- [x] **INFRA-01**: System can be deployed via Docker Compose with all services (Chatwoot, Langflow, PostgreSQL, Redis, FastAPI) starting from a single command
- [x] **INFRA-02**: Chatwoot Dashboard App iframe integration is validated as the widget embedding mechanism (spike confirming postMessage API, resize behavior, context injection)
- [x] **INFRA-03**: Langflow is hardened against active CVEs — network-isolated, API access restricted, not publicly exposed

### Ingestion

- [x] **INGEST-01**: System receives Chatwoot webhook events via FastAPI and validates HMAC signature before processing
- [x] **INGEST-02**: Duplicate webhook events are deduplicated using Redis idempotency keys — the same event never triggers two profile updates
- [x] **INGEST-03**: Gemini extracts structured customer context (name, intent, issue category, sentiment, key facts) from chat and email conversation text
- [x] **INGEST-04**: Voice call audio is transcribed via Gemini Audio and the transcript fed into the same extraction pipeline as text channels
- [x] **INGEST-05**: Customer profile is persisted in PostgreSQL and upserted on every new conversation event — one profile per customer across all channels

### Agent Assist

- [x] **ASSIST-01**: Agent sees a customer context card when opening a conversation — includes name, channel history, inferred tier, and summary of past issues
- [x] **ASSIST-02**: Live sentiment indicator updates after each customer message — frustration/satisfaction level visible to agent throughout the conversation
- [x] **ASSIST-03**: Claude generates 2-3 suggested responses based on the current conversation context, updated per agent turn
- [x] **ASSIST-04**: Claude surfaces next-best-action prompts (e.g. "Offer refund", "Escalate to L2", "Send KB article") appropriate to the conversation state
- [x] **ASSIST-05**: Auto-generated conversation summary is available — updated as the conversation progresses

### Widget

- [x] **WIDGET-01**: Agent assist is surfaced as an embedded sidebar panel inside the Chatwoot agent workspace (Dashboard App iframe mechanism)
- [x] **WIDGET-02**: Widget renders progressively — context card appears immediately on conversation open; suggestions stream in as Claude responds
- [x] **WIDGET-03**: Widget shows last-known state with a degraded indicator when the AI pipeline is unavailable — never shows a blank panel

### CRM Enrichment

- [x] **CRM-01**: Extracted customer profile is written back to Twenty CRM after each conversation ends — contact record enriched with inferred attributes
- [x] **CRM-02**: Chatwoot conversation records are linked to the corresponding Twenty CRM contact record
- [x] **CRM-03**: CRM enrichment runs as a background flow — never blocks real-time agent assist pipeline

## v2 Requirements

Deferred to future release. Tracked but not in current roadmap.

### Video Channel

- **VIDEO-01**: Video call audio/video is captured and fed into the transcription pipeline
- **VIDEO-02**: Speaker diarization identifies customer vs. agent in multi-party video calls

### Observability

- **OBS-01**: Structured logs surface Langflow flow execution metrics (latency, errors, token usage)
- **OBS-02**: Langfuse tracing captures per-conversation AI call chains for debugging

### Advanced Assist

- **ASSIST-06**: Agent can rate or dismiss suggestions — feedback stored for future prompt tuning
- **ASSIST-07**: Knowledge base article suggestions linked to the action prompts

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature | Reason |
|---------|--------|
| Video call ingestion | High complexity (AV sync, speaker diarization) — post-MVP |
| Proprietary CRM integrations (HubSpot, Salesforce) | Open-source first; enterprise integrations in future milestone |
| Cloud/SaaS hosted version | Self-hosted only for v1 — data sovereignty is a core value |
| Custom omnichannel platform | Chatwoot covers this; building a custom platform duplicates solved problems |
| Real-time voice streaming (sub-second) | Gemini Audio batch transcription is sufficient for v1; streaming adds significant complexity |
| Agent authentication / SSO | Out of scope for v1 — use Chatwoot's own auth |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| INFRA-01 | Phase 1 | Complete |
| INFRA-02 | Phase 1 | Complete |
| INFRA-03 | Phase 1 | Complete |
| INGEST-01 | Phase 2 | Complete |
| INGEST-02 | Phase 2 | Complete |
| INGEST-03 | Phase 2 | Complete |
| INGEST-04 | Phase 8 | Complete |
| INGEST-05 | Phase 2 | Complete |
| ASSIST-01 | Phase 7 | Complete |
| ASSIST-02 | Phase 3 | Complete |
| ASSIST-03 | Phase 3 | Complete |
| ASSIST-04 | Phase 3 | Complete |
| ASSIST-05 | Phase 3 | Complete |
| WIDGET-01 | Phase 8 | Complete |
| WIDGET-02 | Phase 8 | Complete |
| WIDGET-03 | Phase 8 | Complete |
| CRM-01 | Phase 5 | Complete |
| CRM-02 | Phase 5 | Complete |
| CRM-03 | Phase 5 | Complete |

**Coverage:**
- v1 requirements: 19 total
- Mapped to phases: 19
- Unmapped: 0 ✓

---
*Requirements defined: 2026-03-08*
*Last updated: 2026-03-08 after initial definition*
