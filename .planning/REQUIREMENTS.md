# Requirements: AI Context Platform

**Defined:** 2026-03-13
**Core Value:** An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — regardless of which omnichannel platform they use.

## v1.1 Requirements

Requirements for Platform-Agnostic Dashboard milestone. Each maps to roadmap phases.

### Rename

- [x] **RENAME-01**: Rename `fastapi/` directory and Docker service to `aictx` across all config files (docker-compose, nginx, env files, imports)
- [x] **RENAME-02**: Rename `widget/` directory and Docker service to `dashboard` across all config files (docker-compose, nginx, healthchecks)
- [x] **RENAME-03**: Migrate `conversation_id` from INTEGER to TEXT in PostgreSQL schema, Redis keys, Celery task signatures, and all dependent code

### Webhook

- [x] **HOOK-01**: Generic webhook envelope schema (Pydantic model: event_id, platform, event_type, conversation_id, contact, channel, content, attachments, occurred_at, raw)
- [x] **HOOK-02**: Generic webhook endpoint (`POST /api/v1/webhooks/ingest`) accepting normalized envelope and dispatching to existing Celery pipeline
- [x] **HOOK-03**: Chatwoot webhook adapter translating existing Chatwoot payloads to generic envelope before dispatching
- [x] **HOOK-04**: Langflow webhook trigger (aictx POSTs to Langflow `/api/v1/webhook/{flow_id}` with correlation ID in payload)
- [x] **HOOK-05**: Langflow result callback endpoint (`POST /api/v1/langflow/callback`) receiving flow results and matching via correlation ID
- [x] **HOOK-06**: Callback security via shared secret (Bearer token) verification on Langflow→aictx callback endpoint

### Dashboard

- [x] **DASH-01**: Agent workspace conversation list pane (active conversations with channel badge, sentiment indicator, last message preview)
- [x] **DASH-02**: Agent workspace assist panel (context card, sentiment, suggested responses, next-best-actions via SSE stream)
- [x] **DASH-03**: Manager analytics volume and sentiment trend views (conversation counts by channel/time, sentiment aggregate over 7d/30d)
- [x] **DASH-04**: Role-based navigation (agent/manager view toggle in app navigation)
- [x] **DASH-05**: Graceful degradation indicator (stale banner when SSE drops, callback timeout detection)

## v2 Requirements

Deferred to future milestones. Tracked but not in current roadmap.

### Platform Adapters

- **ADAPT-01**: Zendesk webhook adapter (translate Zendesk ticket events to generic envelope)
- **ADAPT-02**: Freshdesk webhook adapter
- **ADAPT-03**: Intercom webhook adapter

### Authentication

- **AUTH-01**: Dashboard authentication (login, session management)
- **AUTH-02**: API endpoint authentication on /api/v1/assist/* and /api/v1/webhooks/*
- **AUTH-03**: Role-based access control (agent vs manager permissions)

### Advanced Analytics

- **ANALYTICS-01**: Manager sentiment heatmap (hour × channel grid)
- **ANALYTICS-02**: Agent performance metrics (response time, resolution rate)
- **ANALYTICS-03**: Conversation topic clustering

## Out of Scope

| Feature | Reason |
|---------|--------|
| Platform-specific adapters (Zendesk, Intercom, etc.) | Generic schema first; adapters when adopter demand exists |
| Dashboard authentication / SSO | Own milestone; network isolation sufficient for v1.1 self-hosted |
| Real-time WebSocket metrics | 30s polling sufficient for self-hosted single-tenant |
| Langflow SSE streaming | Incompatible with webhook trigger pattern; use Redis pub/sub SSE instead |
| Platform auto-detection | Brittle; require explicit `platform` field |
| Chatwoot widget removal | Defer until dashboard assist panel verified in production |
| Video call ingestion | High complexity, deferred |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| RENAME-01 | Phase 9 | Complete |
| RENAME-02 | Phase 9 | Complete |
| RENAME-03 | Phase 10 | Complete |
| HOOK-01 | Phase 10 | Complete |
| HOOK-02 | Phase 10 | Complete |
| HOOK-03 | Phase 10 | Complete |
| HOOK-04 | Phase 10 | Complete |
| HOOK-05 | Phase 10 | Complete |
| HOOK-06 | Phase 10 | Complete |
| DASH-01 | Phase 11 | Complete |
| DASH-02 | Phase 11 | Complete |
| DASH-03 | Phase 13 (gap closure) | Complete |
| DASH-04 | Phase 11 | Complete |
| DASH-05 | Phase 11 | Complete |

**Coverage:**
- v1.1 requirements: 14 total
- Mapped to phases: 14
- Satisfied: 13
- Pending (gap closure): 1 (DASH-03)

---
*Requirements defined: 2026-03-13*
*Last updated: 2026-03-13 after roadmap creation*
