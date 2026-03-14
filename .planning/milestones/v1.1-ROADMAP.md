# Roadmap: AI Context — Customer Intelligence Platform

## Milestones

- ✅ **v1.0 MVP** — Phases 1-8 (shipped 2026-03-13)
- 🚧 **v1.1 Platform-Agnostic Dashboard** — Phases 9-12 (in progress)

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

### 🚧 v1.1 Platform-Agnostic Dashboard (In Progress)

**Milestone Goal:** Decouple from Chatwoot, make Langflow the webhook-triggered analysis engine, and build a standalone Next.js dashboard for both agent assist and manager analytics.

- [x] **Phase 9: Rename** — Atomically rename backend to aictx and widget to dashboard across all config files (completed 2026-03-13)
- [x] **Phase 10: Generic Webhook + Langflow Integration** — Platform-agnostic webhook ingestion schema, Chatwoot adapter, and atomic Langflow trigger+callback (completed 2026-03-13)
- [x] **Phase 11: Agent Workspace Dashboard** — Standalone Next.js dashboard with conversation list, assist panel, role navigation, and graceful degradation (completed 2026-03-13)
- [x] **Phase 12: Manager Analytics** — Volume and sentiment trend views backed by aggregated SQL queries on existing customer profiles (completed 2026-03-13)
- [x] **Phase 13: Nginx & Integration Fixes** — Close audit gaps: nginx analytics proxy, conversation_id type annotations, smoke test and orphan cleanup (completed 2026-03-14)

## Phase Details

### Phase 9: Rename
**Goal**: All services and configs use the new names (aictx, dashboard) — the stack runs cleanly with zero 502 errors before any feature work begins
**Depends on**: Nothing (first v1.1 phase)
**Requirements**: RENAME-01, RENAME-02
**Success Criteria** (what must be TRUE):
  1. `docker compose up -d && curl http://localhost/health` returns 200 after rename
  2. All nginx upstream references point to `aictx:8000` (no remaining `fastapi` references in nginx.conf)
  3. All existing infra tests pass with updated service name assertions
  4. No mixed-state references remain — grep for `fastapi` and `widget` service names returns zero hits in docker-compose.yml, nginx.conf, Makefile, and smoke test scripts
**Plans:** 1/1 plans complete

Plans:
- [x] 09-01-PLAN.md — Atomic service rename (fastapi->aictx, widget->dashboard) across all config files

### Phase 10: Generic Webhook + Langflow Integration
**Goal**: Any omnichannel platform can deliver events to aictx via a normalized envelope, and aictx asynchronously triggers Langflow and receives results back via a secured callback
**Depends on**: Phase 9
**Requirements**: RENAME-03, HOOK-01, HOOK-02, HOOK-03, HOOK-04, HOOK-05, HOOK-06
**Success Criteria** (what must be TRUE):
  1. A `POST /api/v1/webhooks/ingest` with a generic envelope payload is accepted and dispatched to the Celery pipeline without error
  2. A Chatwoot webhook POST to the legacy endpoint is translated to a `GenericWebhookEvent` and routed identically to the generic endpoint
  3. Langflow fires and the aictx callback endpoint receives the result — a round-trip with a real flow produces a profile upsert or Redis publish
  4. A callback POST missing the `LANGFLOW_CALLBACK_SECRET` Bearer token is rejected with 401
  5. Non-Chatwoot string conversation IDs (e.g., UUIDs) are stored and retrieved correctly from PostgreSQL without type errors
**Plans:** 3/3 plans complete

Plans:
- [ ] 10-01-PLAN.md — Alembic init + INTEGER-to-TEXT migration for conversation_id/contact_id (RENAME-03)
- [ ] 10-02-PLAN.md — Generic webhook schema, ingest endpoint, and Chatwoot adapter (HOOK-01/02/03)
- [ ] 10-03-PLAN.md — Langflow trigger task and secured callback endpoint (HOOK-04/05/06)

### Phase 11: Agent Workspace Dashboard
**Goal**: An agent can open the standalone dashboard, select a conversation, and receive the full AI assist experience (context card, sentiment, suggestions, actions) without using the Chatwoot iframe widget
**Depends on**: Phase 9
**Requirements**: DASH-01, DASH-02, DASH-04, DASH-05
**Success Criteria** (what must be TRUE):
  1. The dashboard loads at `/dashboard` and shows a list of active conversations with channel badge, sentiment indicator, and last message preview
  2. Selecting a conversation loads the assist panel and streams context card, sentiment, suggested responses, and next-best-actions via SSE
  3. An agent can switch between agent and manager views using navigation controls
  4. When the SSE connection drops, a stale banner appears without crashing the page — the app degrades gracefully and shows the last known state
**Plans:** 3/3 plans complete

Plans:
- [ ] 11-01-PLAN.md — Foundation: types, useAssistStream refactor, basePath removal, nginx /dashboard route (DASH-02, DASH-05)
- [ ] 11-02-PLAN.md — FastAPI conversations list endpoint (DASH-01)
- [ ] 11-03-PLAN.md — Dashboard page with conversation list, assist panel, NavBar, and view toggle (DASH-01, DASH-02, DASH-04, DASH-05)

### Phase 12: Manager Analytics
**Goal**: A manager can view volume trends and sentiment aggregates across channels and time ranges directly in the dashboard
**Depends on**: Phase 11
**Requirements**: DASH-03
**Success Criteria** (what must be TRUE):
  1. The analytics view renders volume charts (conversation counts by channel and time) and sentiment trend charts defaulting to the last 7 days
  2. A date range control allows switching between 7-day and 30-day views and the charts re-render with updated data
  3. Analytics data refreshes automatically every 30-60 seconds without a full page reload
**Plans:** 2/2 plans complete

Plans:
- [ ] 12-01-PLAN.md — FastAPI analytics endpoint with volume and sentiment aggregation (DASH-03)
- [ ] 12-02-PLAN.md — Frontend ManagerAnalytics component with Recharts charts, polling hook, and DashboardPage wiring (DASH-03)

### Phase 13: Nginx & Integration Fixes
**Goal**: Close all audit gaps — analytics requests reach FastAPI, type annotations accept non-numeric platform IDs, and infrastructure config is clean
**Depends on**: Phase 12
**Requirements**: DASH-03 (gap closure)
**Gap Closure:** Closes gaps from v1.1 audit
**Success Criteria** (what must be TRUE):
  1. `curl http://localhost/api/v1/analytics/volume` returns 200 (proxied through nginx to aictx_app)
  2. `conversation_id` parameters in `tasks/assist.py`, `routers/assist.py`, and `services/sse_hub.py` accept `str` type
  3. `scripts/smoke-test-stack.sh` includes `dashboard` in SERVICES array
  4. `fastapi.env` no longer exists on disk
**Plans:** 1/1 plans complete

Plans:
- [ ] 13-01-PLAN.md — Nginx analytics proxy, conversation_id type fixes, smoke test and orphan cleanup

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
| 10. Generic Webhook + Langflow Integration | 3/3 | Complete    | 2026-03-13 | - |
| 11. Agent Workspace Dashboard | 3/3 | Complete    | 2026-03-13 | - |
| 12. Manager Analytics | 2/2 | Complete    | 2026-03-13 | - |
| 13. Nginx & Integration Fixes | 1/1 | Complete    | 2026-03-14 | - |
