# Requirements: AI Context v1.3 — UI/UX Redesign

**Defined:** 2026-03-16
**Core Value:** An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — regardless of which omnichannel platform they use.

## v1.3 Requirements

Requirements for milestone v1.3. Each maps to roadmap phases.

### Navigation & Design Foundation

- [x] **NAV-01**: Dashboard uses App Router nested routes (`/dashboard` for agent, `/dashboard/manager/*` for manager) instead of view-mode toggle
- [x] **NAV-02**: Design token system defines spacing, typography, color palette, and border radius tokens used consistently across all components

### Manager KPI & Analytics

- [x] **MKPI-01**: Manager sees KPI summary strip showing today's conversation volume, frustrated count, and negative+frustrated percentage
- [x] **MKPI-02**: Volume trend chart upgraded to professional quality with consistent color system, tooltips, and responsive sizing
- [x] **MKPI-03**: Sentiment distribution chart upgraded to professional quality matching volume chart style
- [x] **MKPI-04**: AI-extracted top issues leaderboard shows most common issue categories ranked by frequency

### Manager Conversation Intelligence

- [x] **MCONV-01**: Manager can click any conversation to see full AI analysis: emotion journey arc, intent, issue category, key facts, conversation summary, and message thread
- [x] **MCONV-02**: Frustration escalation feed shows conversations with frustrated sentiment or escalating trend, sorted by intensity, with click-through to drill-down

### Agent Workspace

- [x] **AGENT-01**: All agent workspace components use consistent design tokens (spacing, typography, colors) matching Modern SaaS aesthetic
- [x] **AGENT-02**: Sentiment badge displays intensity bar (0-1) and trend direction arrow (improving/stable/escalating)
- [x] **AGENT-03**: Suggested responses show tone label (empathetic/professional/casual) and copy-to-clipboard button
- [x] **AGENT-04**: Next best actions display priority-based visual treatment (high=prominent, medium=standard, low=muted)
- [x] **AGENT-05**: Conversation list rows show sentiment trend chip (improving/stable/escalating arrow)
- [x] **AGENT-06**: Persistent connection status indicator in assist panel header (Live/Stale/Degraded)
- [x] **AGENT-07**: All views have descriptive empty states with icon and guidance text
- [x] **AGENT-08**: All async-loaded components have proper skeleton loading states (no spinners or blank spaces)

## Phase 22 Requirements — Pipeline Hardening

Requirements for Phase 22 (hardening phase). Pins quick-task 5 bugfixes with automated tests.

### Webhook Pipeline

- [ ] **PIPE-01**: Webhook adapter accepts both epoch float and ISO 8601 string in `created_at` — with test coverage
- [ ] **PIPE-02**: HMAC verifier accepts requests with no signature headers (backwards-compatible with Chatwoot < v4.6) — with test coverage
- [ ] **PIPE-03**: Langflow client uses `x-api-key` header (not `Authorization: Bearer`) for API calls — with test coverage
- [ ] **PIPE-04**: Langflow client `_normalize_keys` recursively lowercases dict keys and coerces enum values — with test coverage
- [ ] **PIPE-05**: Langflow client `_coerce_enum` handles compound values like `"negative/frustrated"` — with test coverage
- [ ] **PIPE-06**: Langflow client aliases `"summary"` key to `"conversation_summary"` in assist response — with test coverage

### SSE Hub

- [ ] **SSE-01**: SSE hub replays last response on initial connection from `kv_cache` (existing, verified passing)
- [ ] **SSE-02**: SSE hub falls back to `assist_notification` table when `kv_cache` TTL has expired — with test coverage
- [ ] **SSE-03**: SSE hub skips error/close payloads during fallback replay — with test coverage

### Dashboard Refresh

- [ ] **DASH-01**: `POST /api/v1/assist/{conversation_id}/refresh` returns 202, dispatches `generate_assist` with correct int contact_id — with test coverage
- [x] **DASH-02**: `useAssistStream` auto-triggers POST /refresh after 10s startup timeout with no data — with test coverage
- [x] **DASH-03**: `useAssistStream` exposes `refresh()` callback and `AssistPanel` renders refresh button for appropriate states — with test coverage

### Infrastructure

- [ ] **INFRA-01**: `chatwoot` and `chatwoot-sidekiq` Docker Compose services use identical image versions — with infrastructure test

## Future Requirements

Deferred to future release. Tracked but not in current roadmap.

### Manager Analytics (v1.3.x)

- **MKPI-05**: Sentiment intensity by channel shows average intensity (0-1) per channel
- **MKPI-06**: Customer tier distribution chart with sentiment correlation (New/Returning/VIP)

### Conversation Explorer (v1.4)

- **MCONV-03**: Conversation explorer with searchable/filterable list (channel + sentiment + date range filters)
- **MCONV-04**: Conversation list supports URL-persisted filter state for shareable views

### Agent Identity (v2.0)

- **ATEAM-01**: Real-time agent status / availability board
- **ATEAM-02**: Per-agent performance metrics (reply time, volume, CSAT)

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature | Reason |
|---------|--------|
| CSAT / customer satisfaction surveys | No post-conversation survey infrastructure exists — separate milestone |
| SLA breach alerts and timers | No SLA configuration system — separate product milestone |
| Customizable widget layout (drag-and-drop) | High complexity, zero value until core data proven — v2+ consideration |
| Export to CSV/PDF reports | No auth system for export security — self-hosted operators can query PG directly |
| Push notifications (email, Slack, webhook) | Requires notification delivery infrastructure — separate milestone |
| Custom date range picker | 7d/30d covers 95% of operational monitoring — future enhancement |
| Real-time WebSocket metrics | 30s polling sufficient for self-hosted single-tenant |
| Dark mode / theme toggle | Not requested — can add incrementally later |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| NAV-01 | Phase 18 | Complete |
| NAV-02 | Phase 18 | Complete |
| MKPI-01 | Phase 19 | Complete |
| MKPI-02 | Phase 19 | Complete |
| MKPI-03 | Phase 19 | Complete |
| MKPI-04 | Phase 19 | Complete |
| MCONV-01 | Phase 19 | Complete |
| MCONV-02 | Phase 19 | Complete |
| AGENT-01 | Phase 20 | Complete |
| AGENT-02 | Phase 20 | Complete |
| AGENT-03 | Phase 20 | Complete |
| AGENT-04 | Phase 20 | Complete |
| AGENT-05 | Phase 20 | Complete |
| AGENT-06 | Phase 20 | Complete |
| AGENT-07 | Phase 20 | Complete |
| AGENT-08 | Phase 20 | Complete |
| PIPE-01 | Phase 22 | Planned |
| PIPE-02 | Phase 22 | Planned |
| PIPE-03 | Phase 22 | Planned |
| PIPE-04 | Phase 22 | Planned |
| PIPE-05 | Phase 22 | Planned |
| PIPE-06 | Phase 22 | Planned |
| SSE-01 | Phase 22 | Planned |
| SSE-02 | Phase 22 | Planned |
| SSE-03 | Phase 22 | Planned |
| DASH-01 | Phase 22 | Planned |
| DASH-02 | Phase 22 | Planned |
| DASH-03 | Phase 22 | Planned |
| INFRA-01 | Phase 22 | Planned |

**Coverage:**
- v1.3 requirements: 16 total — all complete
- Phase 22 requirements: 13 total — all planned
- Unmapped: 0

---
*Requirements defined: 2026-03-16*
*Last updated: 2026-03-17 after Phase 22 planning*
