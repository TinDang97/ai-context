# Roadmap: AI Context — Customer Intelligence Platform

## Milestones

- ✅ **v1.0 MVP** — Phases 1-8 (shipped 2026-03-13)
- ✅ **v1.1 Platform-Agnostic Dashboard** — Phases 9-13 (shipped 2026-03-14)
- ✅ **v1.2 Redis Elimination** — Phases 14-17 (shipped 2026-03-14)
- 🚧 **v1.3 UI/UX Redesign** — Phases 18-20 (in progress)

## Phases

<details>
<summary>✅ v1.0 MVP (Phases 1-8) — SHIPPED 2026-03-13</summary>

- [x] Phase 1: Infrastructure (3/3 plans) — completed 2026-03-12
- [x] Phase 2: Ingestion Pipeline (4/4 plans) — completed 2026-03-12
- [x] Phase 3: Agent Assist Pipeline (3/3 plans) — completed 2026-03-12
- [x] Phase 4: Agent Widget (2/2 plans) — completed 2026-03-12
- [x] Phase 5: CRM Enrichment (2/2 plans) — completed 2026-03-13
- [x] Phase 6: Project Proposal (4/4 plans) — completed 2026-03-13
- [x] Phase 7: Integration Bug Fixes (1/1 plan) — completed 2026-03-13
- [x] Phase 8: Verification & Metadata (1/1 plan) — completed 2026-03-13

Full details: `milestones/v1.0-ROADMAP.md`

</details>

<details>
<summary>✅ v1.1 Platform-Agnostic Dashboard (Phases 9-13) — SHIPPED 2026-03-14</summary>

- [x] Phase 9: Rename (1/1 plan) — completed 2026-03-13
- [x] Phase 10: Generic Webhook + Langflow Integration (3/3 plans) — completed 2026-03-13
- [x] Phase 11: Agent Workspace Dashboard (3/3 plans) — completed 2026-03-13
- [x] Phase 12: Manager Analytics (2/2 plans) — completed 2026-03-13
- [x] Phase 13: Nginx & Integration Fixes (1/1 plan) — completed 2026-03-14

Full details: `milestones/v1.1-ROADMAP.md`

</details>

<details>
<summary>✅ v1.2 Redis Elimination (Phases 14-17) — SHIPPED 2026-03-14</summary>

- [x] Phase 14: PostgreSQL Data Stores (4/4 plans) — completed 2026-03-14
- [x] Phase 15: Pub/Sub Migration (2/2 plans) — completed 2026-03-14
- [x] Phase 16: Task Queue Migration (2/2 plans) — completed 2026-03-14
- [x] Phase 17: Cleanup + Validation (2/2 plans) — completed 2026-03-14

Full details: `milestones/v1.2-ROADMAP.md`

</details>

### v1.3 UI/UX Redesign (In Progress)

**Milestone Goal:** Transform the dashboard from a basic functional UI into a professional Modern SaaS command center for agents and managers, with deep conversation intelligence and team oversight capabilities.

- [x] **Phase 18: Navigation + Design Foundation** - App Router route split and design token system; prerequisite for all v1.3 work (completed 2026-03-16)
- [x] **Phase 19: Manager Analytics + Conversation Intelligence** - Backend API endpoints, manager KPI strip, charts, conversation drill-down, and escalation feed (completed 2026-03-16)
- [x] **Phase 20: Agent Workspace Polish** - Visual redesign of all agent components using established design tokens (completed 2026-03-16)

## Phase Details

### Phase 18: Navigation + Design Foundation
**Goal**: Managers and agents navigate to dedicated routes; a consistent design token system governs all visual decisions across the dashboard
**Depends on**: Phase 17 (v1.2 complete)
**Requirements**: NAV-01, NAV-02
**Success Criteria** (what must be TRUE):
  1. Navigating to `/dashboard` loads the agent workspace and navigating to `/dashboard/manager/*` loads the manager shell — no view-mode toggle exists anywhere
  2. The manager shell renders a persistent sidebar with navigation links to all manager screens; the sidebar is present on every manager page without re-mounting
  3. Design tokens (spacing, typography, color palette, border radius) are defined as CSS variables and applied consistently — no hard-coded color or size values remain in shared components
  4. Switching between agent and manager routes does not leak state from one role into the other
**Plans**: 2 plans
Plans:
- [ ] 18-01-PLAN.md — App Router route split, NavBar migration, ManagerSidebar, test migration (NAV-01)
- [ ] 18-02-PLAN.md — Design token system: spacing, typography, surface, sentiment, priority tokens (NAV-02)

### Phase 19: Manager Analytics + Conversation Intelligence
**Goal**: Managers can monitor team health, review AI-analyzed conversations, and act on escalating frustration from a professional-quality dashboard backed by real PostgreSQL data
**Depends on**: Phase 18
**Requirements**: MKPI-01, MKPI-02, MKPI-03, MKPI-04, MCONV-01, MCONV-02
**Success Criteria** (what must be TRUE):
  1. The manager analytics page shows today's conversation volume, frustrated count, and negative+frustrated percentage in a KPI strip that updates on page load
  2. The volume trend chart and sentiment distribution chart render at professional quality with consistent colors, responsive sizing, and tooltips — and do not re-animate on 30-second poll cycles
  3. The top issues leaderboard displays AI-extracted issue categories ranked by frequency, sourced from `GET /api/v1/analytics/summary`
  4. Clicking any conversation in the manager view opens a drill-down showing the emotion journey arc, intent, issue category, key facts, conversation summary, and message thread — all sourced from `GET /api/v1/conversations/{id}/detail`
  5. The escalation feed lists conversations with frustrated sentiment or escalating trend sorted by intensity; clicking any row navigates to that conversation's drill-down
**Plans**: 3 plans
Plans:
- [ ] 19-01-PLAN.md — Backend API endpoints: analytics/summary, conversations/{id}/detail, analytics/escalations (MKPI-01, MKPI-04, MCONV-01, MCONV-02)
- [ ] 19-02-PLAN.md — Manager trends page: KPI strip, volume/sentiment charts, top issues leaderboard (MKPI-01, MKPI-02, MKPI-03, MKPI-04)
- [ ] 19-03-PLAN.md — Conversation intelligence: detail drill-down page, escalation feed (MCONV-01, MCONV-02)

### Phase 20: Agent Workspace Polish
**Goal**: Every agent workspace component uses the v1.3 design token system and surfaces AI-extracted data (sentiment intensity, tone, priority) in clear visual treatments — with no regressions to SSE streaming behavior
**Depends on**: Phase 18
**Requirements**: AGENT-01, AGENT-02, AGENT-03, AGENT-04, AGENT-05, AGENT-06, AGENT-07, AGENT-08
**Success Criteria** (what must be TRUE):
  1. All agent workspace components (context card, sentiment badge, suggested responses, next best actions, conversation list) use design tokens exclusively — spacing, typography, and colors are visually consistent with the manager shell
  2. The sentiment badge displays a 0-1 intensity bar and a trend direction arrow (improving / stable / escalating) derived from live SSE data — and SSE streaming continues to function correctly after the visual redesign
  3. Each suggested response shows a tone label (empathetic / professional / casual) and a copy-to-clipboard button that copies the response text to the clipboard
  4. Next best actions render high-priority items prominently, medium items at standard weight, and low-priority items visually muted — priority sourced from `kv_cache.next_best_actions[].priority`
  5. Every async-loaded section shows a skeleton loading state on first load; every view with no data shows a descriptive empty state with an icon and guidance text; the assist panel header always shows the current connection status (Live / Stale / Degraded)
**Plans**: 3 plans
Plans:
- [ ] 20-01-PLAN.md — ConnectionStatus chip, EmptyState component, ConversationList skeleton + empty state (AGENT-06, AGENT-07, AGENT-08)
- [ ] 20-02-PLAN.md — V2 parallel variants: SentimentBadgeV2, NextBestActionsV2, ConversationItemV2, SuggestedResponsesV2 + sentiment_trend API extension (AGENT-01, AGENT-02, AGENT-03, AGENT-04, AGENT-05)
- [ ] 20-03-PLAN.md — Switch AssistPanel + ConversationList to V2 components, visual verification (all AGENT requirements)

### Phase 21: Local HuggingFace LLM (Phi-4-mini) for conversation extraction
**Goal**: Text channel extraction uses a locally-served Phi-4-mini model via Ollama instead of Gemini API, reducing per-extraction cost to zero while keeping Gemini as automatic fallback
**Depends on**: Phase 20
**Requirements**: LLM-01, LLM-02, LLM-03, LLM-04, LLM-05, LLM-06
**Success Criteria** (what must be TRUE):
  1. Setting `OLLAMA_EXTRACTION_URL` activates local extraction via Ollama/Phi-4-mini with grammar-constrained JSON schema output
  2. `LANGFLOW_EXTRACTION_FLOW_ID` takes priority over `OLLAMA_EXTRACTION_URL` when both are set (Langflow > local > Gemini)
  3. Local extraction parse/validation errors fall back to Gemini with WARNING-level logging (fallback is never silent)
  4. Ollama runs as an internal-network-only Docker Compose service with volume-persisted model weights and a healthcheck that verifies model availability
  5. All existing extraction tests pass with zero regressions; new tests cover local dispatch routing and extractor behavior
**Plans**: 2 plans
Plans:
- [ ] 21-01-PLAN.md — Local extractor service: Ollama AsyncClient with structured output, Gemini fallback, unit tests (LLM-01, LLM-04, LLM-06)
- [ ] 21-02-PLAN.md — Integration: three-way EXTRACTION_MODE dispatch, Ollama Docker service, env config (LLM-02, LLM-03, LLM-05, LLM-06)

### Phase 22: Real-time Langflow assist dashboard with live webhook sync
**Goal**: Every bugfix deployed during quick-task 5 is pinned by automated tests; the contact_id type mismatch in refresh_assist is fixed; full pipeline from webhook to SSE to dashboard has comprehensive regression coverage
**Depends on**: Phase 21
**Requirements**: PIPE-01, PIPE-02, PIPE-03, PIPE-04, PIPE-05, PIPE-06, SSE-01, SSE-02, SSE-03, DASH-01, DASH-02, DASH-03, INFRA-01
**Success Criteria** (what must be TRUE):
  1. ISO 8601 timestamps (Z suffix and +00:00 offset) from Chatwoot v4.11+ are parsed correctly by webhook adapter, with test coverage
  2. Langflow client sends x-api-key header, normalizes uppercase keys, coerces compound enum values, and aliases "summary" to "conversation_summary" — all with test coverage
  3. SSE hub replays from AssistNotification when kv_cache TTL expires, and skips error/close payloads during fallback — with test coverage
  4. POST /refresh endpoint returns 202, dispatches generate_assist with int contact_id (not string), and works both with and without ConversationMeta
  5. Frontend useAssistStream hook auto-triggers POST /refresh at 10s timeout and exposes refresh() callback — with test coverage
  6. AssistPanel shows refresh button for live/stale/degraded states and hides it for idle/connecting — with test coverage
  7. Docker Compose chatwoot and chatwoot-sidekiq services use identical image versions — with infrastructure test
**Plans**: 2 plans
Plans:
- [ ] 22-01-PLAN.md — Backend tests: webhook adapter ISO timestamps, HMAC no-header, langflow client normalization, SSE fallback, refresh endpoint + contact_id fix, infra version parity (PIPE-01 through PIPE-06, SSE-01 through SSE-03, DASH-01, INFRA-01)
- [ ] 22-02-PLAN.md — Frontend tests: useAssistStream auto-trigger + refresh callback, AssistPanel refresh button visibility and click (DASH-02, DASH-03)

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. Infrastructure | v1.0 | 3/3 | Complete | 2026-03-12 |
| 2. Ingestion Pipeline | v1.0 | 4/4 | Complete | 2026-03-12 |
| 3. Agent Assist Pipeline | v1.0 | 3/3 | Complete | 2026-03-12 |
| 4. Agent Widget | v1.0 | 2/2 | Complete | 2026-03-12 |
| 5. CRM Enrichment | v1.0 | 2/2 | Complete | 2026-03-13 |
| 6. Project Proposal | v1.0 | 4/4 | Complete | 2026-03-13 |
| 7. Integration Bug Fixes | v1.0 | 1/1 | Complete | 2026-03-13 |
| 8. Verification & Metadata | v1.0 | 1/1 | Complete | 2026-03-13 |
| 9. Rename | v1.1 | 1/1 | Complete | 2026-03-13 |
| 10. Generic Webhook + Langflow | v1.1 | 3/3 | Complete | 2026-03-13 |
| 11. Agent Workspace Dashboard | v1.1 | 3/3 | Complete | 2026-03-13 |
| 12. Manager Analytics | v1.1 | 2/2 | Complete | 2026-03-13 |
| 13. Nginx & Integration Fixes | v1.1 | 1/1 | Complete | 2026-03-14 |
| 14. PostgreSQL Data Stores | v1.2 | 4/4 | Complete | 2026-03-14 |
| 15. Pub/Sub Migration | v1.2 | 2/2 | Complete | 2026-03-14 |
| 16. Task Queue Migration | v1.2 | 2/2 | Complete | 2026-03-14 |
| 17. Cleanup + Validation | v1.2 | 2/2 | Complete | 2026-03-14 |
| 18. Navigation + Design Foundation | v1.3 | 2/2 | Complete | 2026-03-16 |
| 19. Manager Analytics + Conversation Intelligence | v1.3 | 3/3 | Complete | 2026-03-16 |
| 20. Agent Workspace Polish | v1.3 | 3/3 | Complete | 2026-03-16 |
| 21. Local LLM Extraction | — | 2/2 | Complete | 2026-03-16 |
| 22. Pipeline Hardening + Test Coverage | 2/2 | Complete    | 2026-03-17 | — |
