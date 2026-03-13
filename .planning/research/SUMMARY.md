# Project Research Summary

**Project:** AI Context — v1.1 Platform-Agnostic Dashboard
**Domain:** AI Customer Intelligence / Agent Assist Platform (self-hosted, single-tenant)
**Researched:** 2026-03-13
**Confidence:** HIGH

## Executive Summary

AI Context v1.1 extends a working v1.0 platform across three distinct feature areas: replacing synchronous Langflow calls with an async webhook-trigger + callback pattern, decoupling webhook ingestion from Chatwoot-specific field shapes via a generic envelope schema, and graduating the embedded iframe widget into a standalone Next.js dashboard with both agent workspace and manager analytics views. Architecture research confirms that all three areas have well-understood implementation paths with no new runtime dependencies on the Python side and three lightweight additions on the frontend (recharts via shadcn chart, date-fns v4, swr v2). The v1.0 foundation — FastAPI/Celery/PostgreSQL/Redis/Langflow/Twenty CRM — is unchanged and sound.

The single highest-risk element is the Langflow webhook integration. The Langflow `/api/v1/webhook/{flow_id}` endpoint is fire-and-forget: it returns immediately with no task ID, no result, and no built-in callback mechanism. This is a fundamental behavioral characteristic confirmed in official Langflow docs and open GitHub issue #6675. The only viable result-delivery pattern is to embed a `callback_url` in the trigger payload and terminate every Langflow flow with an API Request component that POSTs results back to aictx. Trigger and callback are a single atomic feature and must ship together — implementing trigger without callback produces a system that appears to work (Langflow executes flows) but delivers no results to aictx.

The rename (`fastapi/` → `aictx/`) is a deceptively simple housekeeping task that carries real operational risk. The Docker Compose service name is the DNS hostname used by nginx's upstream directive — renaming the directory without updating `nginx.conf` produces silent 502 errors on all proxied routes. The rename must be completed atomically in Phase 0 before any other v1.1 work begins. Beyond the rename, the generic webhook schema introduces a type-level breaking change: existing code uses `conversation_id: int` throughout, while a platform-agnostic schema requires `str`. This alembic migration must be part of Phase 1, not an afterthought.

## Key Findings

### Recommended Stack

The existing stack handles all v1.1 requirements without new Python dependencies. The Langflow webhook trigger reuses `httpx` (already present at `>=0.28.0`). The generic webhook schema uses Pydantic v2 models (already present at `>=2.9.0`). HMAC verification uses Python stdlib `hmac`/`hashlib`. On the frontend, three production dependencies are added to the dashboard: `recharts` (installed transitively by `pnpm dlx shadcn@latest add chart`), `date-fns ^4.x` for analytics time formatting, and `swr ^2.x` for polling manager analytics endpoints. Auth is explicitly deferred to v1.2; Nginx Basic Auth is the minimum acceptable gate for v1.1 dashboard deployment.

**Core technologies:**
- `httpx` (existing `>=0.28.0`): Langflow webhook trigger — no new library; fire-and-forget POST to `/api/v1/webhook/{flow_id}`
- `pydantic v2` (existing `>=2.9.0`): Generic webhook envelope `GenericWebhookEvent` — canonical normalization contract for all downstream tasks
- `hmac`/`hashlib` (stdlib): Platform-dispatching HMAC verifier registry — one verifier per platform, no external SDK required
- `recharts` (via shadcn chart, `pnpm dlx shadcn@latest add chart`): Dashboard analytics charts — zero-friction when already using shadcn/ui
- `date-fns ^4.x`: Analytics date formatting — ESM-only in v4, handled natively by Next.js 15
- `swr ^2.x`: Manager analytics polling — 6KB, appropriate for 30–60s staleness tolerance; SSE preserved for real-time agent assist

**Critical version notes:**
- Langflow 1.8.0 adds `LANGFLOW_WEBHOOK_AUTH_ENABLE` env var for `x-api-key` header auth on the webhook path — align with this in trigger calls
- Recharts v3 upgrade is pending (shadcn#7669, not yet released) — do not pin Recharts separately; use whatever version shadcn installs
- SWR must be used in `"use client"` components only — cannot be used in Next.js 15 App Router Server Components

### Expected Features

All P1 features can be shipped in v1.1 using existing infrastructure. No new PostgreSQL tables are required — manager analytics queries run against the existing `customer_profiles` table. The agent workspace assist panel reuses all existing widget components unchanged (`AssistPanel.tsx`, `ContextCard.tsx`, `SuggestedResponses.tsx`, `NextBestActions.tsx`, `ConversationSummary.tsx`, `SentimentBadge.tsx`).

**Must have (table stakes — P1 for v1.1):**
- Generic webhook envelope schema (`GenericWebhookEvent` Pydantic model) — normalization contract for all downstream features; must be the first artifact defined in Phase 1
- Generic webhook endpoint (`POST /api/v1/webhooks/ingest`) — enables platform-agnostic ingestion claim; existing `/chatwoot` endpoint preserved
- Backend rename to `aictx` (RENAME-01) — housekeeping prerequisite; Phase 0 blocker before all other work
- Langflow webhook trigger + result callback + correlation ID — atomic feature pair; trigger without callback is useless; ship together
- Callback security (`LANGFLOW_CALLBACK_SECRET` shared secret) — prevents fabricated result injection into profile pipeline; non-negotiable
- Agent workspace conversation list pane — required for dashboard navigation; gates the assist panel
- Agent workspace assist panel (URL-param `conversation_id`, no postMessage bridge) — reuses all existing widget components
- Manager analytics volume + sentiment view — reads existing `customer_profiles` data; query + UI concern only
- Role-based navigation (agent/manager toggle) — simple URL routing, no auth required

**Should have (P2 — add after v1.1 core validated in production):**
- Graceful degradation indicator / callback timeout tracking — port `DegradedBanner`; detect stale assist when Langflow callback times out
- Manager sentiment heatmap (hour × channel grid) — after basic analytics view confirms manager adoption
- Platform source attribution (`platform` + `raw` preserved on envelope) — useful once a second platform is actively integrated
- Chatwoot widget removal — only after dashboard SSE streaming is verified end-to-end in production

**Defer (v2+):**
- Platform-specific adapters for Zendesk, Freshdesk, Intercom — wait for actual adopter demand before building adapters
- Dashboard authentication — own milestone; do not conflate with v1.1
- Langflow flow-per-agent routing — when team/conversation-type routing becomes necessary

### Architecture Approach

The architecture shift from v1.0 to v1.1 is fundamentally a move from synchronous pull to async push-and-callback across the Langflow boundary, combined with an adapter layer insertion between external platforms and internal business logic. The Celery worker call chain transforms from blocking (worker waits for Langflow LLM processing, 3–15s) to fire-and-forget (worker dispatches trigger and returns in ~100ms; callback handler resumes downstream processing when Langflow completes). This eliminates queue backpressure under load. All downstream components — Redis pub/sub, SSE streaming, PostgreSQL upserts, CRM enrichment — are unchanged and receive results through the callback handler instead of directly from the Celery task.

**Major components:**
1. `services/normalizer.py` (NEW) — adapter layer; platform-specific payload → `GenericWebhookEvent`; pure functions, straightforward to unit test; one function per platform
2. `services/langflow_trigger.py` (NEW) — fire-and-forget POST to `/api/v1/webhook/{flow_id}`; embeds `callback_url` and `conversation_id` in payload; falls back to direct API path when `LANGFLOW_*_FLOW_ID` env vars are unset
3. `routers/langflow_callback.py` (NEW) — receives Langflow result callbacks on internal Docker network only (not exposed via public Nginx); routes by `flow_type` to upsert (extraction) or Redis publish (assist); validates `LANGFLOW_CALLBACK_SECRET` header
4. `routers/analytics.py` (NEW) — REST endpoints for manager analytics (`sentiment-trend`, `volume`, `top-issues`); SQL aggregates on existing `customer_profiles` table; no schema changes beyond column type migration
5. `dashboard/app/agent/page.tsx` (NEW) — agent workspace; conversation list pane + assist panel; `useSearchParams()` for `conversation_id` replaces Chatwoot `window.postMessage` bridge
6. `dashboard/app/analytics/page.tsx` (NEW) — manager view; SWR-polled charts via shadcn/recharts; default to "last 7 days" date range

**Key patterns to follow:**
- Async webhook trigger with embedded callback URL — the only viable pattern given Langflow 1.x webhook behavior (no task ID returned, no polling endpoint)
- Platform normalizer adapter — thin translation layer; webhook router stays platform-unaware; all platform field logic isolated to `normalizer.py`
- URL-param conversation context — replaces Chatwoot `window.postMessage` bridge; enables deep-linking and bookmark-ability
- Internal-only callback endpoint — `POST /api/v1/langflow-callback` is NOT added to public Nginx location blocks

### Critical Pitfalls

1. **Langflow webhook returns no result to caller** — `/webhook/{flow_id}` is fire-and-forget with no task ID (GitHub #6675, unresolved); implement `POST /api/v1/langflow-callback` first; every Langflow flow must terminate with an API Request component POSTing to this endpoint; trigger and callback ship atomically or not at all

2. **Service rename breaks nginx DNS resolution** — Docker DNS resolves by compose service name; renaming `fastapi` service without updating `nginx.conf` upstream `server fastapi:8000` → `server aictx:8000` causes silent 502 on all proxied routes; rename must be atomic across `docker-compose.yml`, `nginx.conf`, `Makefile`, smoke test scripts, and infra test string assertions in a single commit, verified with `curl http://localhost/health` before pushing

3. **`conversation_id: int` type assumption breaks generic webhook ingestion** — v1.0 uses `int` throughout task signatures, Redis keys, PostgreSQL columns, and Celery interfaces; non-Chatwoot platforms use string/UUID IDs; `GenericWebhookEvent` must define `conversation_id: str`; alembic migration to change PostgreSQL columns to `TEXT` must precede accepting any external non-Chatwoot webhooks

4. **Dual pull-and-push paths active simultaneously during migration** — if `LANGFLOW_EXTRACTION_FLOW_ID` is set while old `run_extraction_flow()` call is still active, every conversation triggers two Langflow executions, two profile upserts, and double CRM enrichment costs; migration must be atomic: disable the old path on the same deploy that enables the new callback path

5. **Callback endpoint and dashboard with no auth** — `internal` Docker network is shared by all services; add `X-Aictx-Internal-Secret` header verification with `secrets.compare_digest` on the callback endpoint from day one; add Nginx Basic Auth to the `/dashboard` location before any browser-accessible deployment (customer PII including sentiment and conversation summaries is exposed without it)

## Implications for Roadmap

The dependency graph drives a clear four-phase structure. The rename must precede all else (nginx DNS coupling). The generic schema must be defined before the webhook endpoint (schema gates validation). Langflow trigger and callback are atomic (ship together in Phase 1). Dashboard UI can proceed in parallel with Langflow integration after the rename is complete.

### Phase 0: Rename and Prerequisites (aictx + dashboard)

**Rationale:** Rename is the highest-risk housekeeping task with an 11+ file surface and a silent nginx 502 failure mode (Docker DNS coupling between compose service names and nginx upstream directives). All subsequent phases reference the new service names. Any mixed-state codebase cascades failures into later phases.

**Delivers:** `fastapi/` → `aictx/`, `widget/` → `dashboard/`, all Docker Compose service names updated (`fastapi*` → `aictx*`), `nginx.conf` upstreams updated, `Makefile` exec commands updated, smoke test scripts updated, infra test assertions updated to match `aictx_app` upstream name. Zero logic changes — pure rename.

**Addresses:** RENAME-01 from PROJECT.md

**Avoids:** Pitfall 3 (stale nginx references producing 502s), Pitfall 8 (basePath conflict widget vs dashboard)

**Verification gate:** `docker compose up -d && curl http://localhost/health` returns 200; all existing infra tests pass with new assertions.

---

### Phase 1: Generic Webhook Schema + Langflow Async Integration

**Rationale:** These two backend features share a common prerequisite: `GenericWebhookEvent` schema. The schema must be the first artifact because it gates both the ingest endpoint's validation and the callback handler's Pydantic model. The type migration (`conversation_id: int` → `str`) must land before any external webhook testing. Langflow trigger + callback are a single atomic deliverable — they must ship in the same phase because a trigger without a callback receiver produces silent data loss.

**Delivers:**
- `GenericWebhookEvent` Pydantic model + alembic migration (`conversation_id`/`contact_id` columns → `TEXT`)
- `services/normalizer.py` (Chatwoot adapter + generic passthrough)
- `services/hmac_verifier.py` refactored to platform-dispatching verifier registry (`platform` → verifier function)
- `POST /api/v1/webhooks/ingest` endpoint (existing `/chatwoot` endpoint preserved for backward compat)
- `services/langflow_trigger.py` (fire-and-forget; falls back to direct API when `LANGFLOW_*_FLOW_ID` is unset)
- `routers/langflow_callback.py` with `LANGFLOW_CALLBACK_SECRET` header validation
- Celery `extraction.py` and `assist.py` tasks updated to fire-and-forget dispatch
- Redis deduplication key namespaced: `dedup:{platform}:{event_id}`
- Langflow flows exported to `langflow/flows/` for version pinning

**Uses:** httpx (existing), pydantic v2 (existing), hmac stdlib, existing Celery/Redis infrastructure

**Avoids:** Pitfall 1 (no-result webhook), Pitfall 2 (Chatwoot assumptions in generic ingest), Pitfall 4 (callback no auth), Pitfall 5 (dual pull+push paths), Pitfall 6 (dedup key collisions), Pitfall 9 (flow ID not versioned), Pitfall 10 (type mismatch)

**Research flag:** NONE — patterns fully documented via official Langflow docs and existing codebase. One implementation-time validation needed: inspect the actual Langflow API Request component output envelope before finalizing the callback Pydantic model (see Gaps section).

---

### Phase 2: Standalone Dashboard — Agent Workspace

**Rationale:** Agent workspace depends on Phase 0 (correct nginx/compose service names) and on the existing SSE streaming infrastructure (unchanged from v1.0). It does NOT depend on Phase 1 — the existing `/api/v1/assist/{id}/stream` endpoint works regardless of whether Langflow uses push or pull internally. This phase can begin immediately after Phase 0 completes, in parallel with Phase 1.

**Delivers:**
- `dashboard/app/agent/page.tsx` — conversation list pane + assist panel
- `dashboard/hooks/useAssistStream.ts` modified: `useSearchParams()` for `conversation_id`; Chatwoot `window.postMessage` bridge removed
- Nginx `/dashboard` location block added; `/widget` location preserved until widget removal is separately verified
- `dashboard/lib/api.ts` typed fetch client for aictx REST endpoints
- `basePath: "/dashboard"` configured in `next.config.ts` (separate from widget's `/widget` basePath)
- Nginx Basic Auth gate on `/dashboard` location (minimum PII protection; documented as tech debt for full auth in v1.2)
- All existing assist components reused unchanged: `AssistPanel.tsx`, `ContextCard.tsx`, `SuggestedResponses.tsx`, `NextBestActions.tsx`, `ConversationSummary.tsx`, `SentimentBadge.tsx`

**Uses:** Next.js 15 App Router (existing), shadcn/ui (existing), Tailwind v4 (existing), existing SSE endpoint at `/api/v1/assist/{id}/stream`

**Avoids:** Pitfall 4 (dashboard PII exposure without auth), Pitfall 7 (standalone dashboard no auth), Pitfall 8 (basePath conflict)

**Research flag:** NONE — well-documented Next.js App Router patterns; existing component library; postMessage removal is a deletion, not an addition.

---

### Phase 3: Standalone Dashboard — Manager Analytics

**Rationale:** Manager analytics depends on Phase 2 (dashboard app structure and nginx routing established). It has no backend prerequisite beyond Phase 0 — all data already exists in `customer_profiles`. This phase adds the analytics backend router and the manager frontend view.

**Delivers:**
- `routers/analytics.py`: `GET /api/v1/analytics/sentiment-trend`, `/volume`, `/top-issues`, `/customers` (paginated, `LIMIT 50 OFFSET ?`)
- `dashboard/app/analytics/page.tsx` — shadcn/recharts charts, SWR polling at 30–60s interval
- Date range filter defaulting to "last 7 days" with visible UI control
- Index on `customer_profiles.updated_at` for query performance (no new tables)
- Role-based navigation toggle (agent view / manager view)

**Uses:** shadcn chart + recharts (`pnpm dlx shadcn@latest add chart`), date-fns ^4.x (`pnpm add date-fns`), swr ^2.x (`pnpm add swr`)

**Avoids:** Analytics full-table scan without pagination (always `LIMIT 50 OFFSET ?`); WebSocket complexity (30s polling sufficient for aggregate metrics at this scale)

**Research flag:** NONE — analytics query patterns are SQL aggregates on existing schema; shadcn/recharts chart integration is well-documented.

---

### Phase Ordering Rationale

- **Phase 0 before everything:** Nginx DNS coupling makes rename a blocking prerequisite; any mixed-state produces runtime 502s that are hard to trace
- **Schema before endpoint (Phase 1):** `GenericWebhookEvent` gates validation in both the ingest endpoint and the callback handler; defining it first prevents schema drift between the two
- **Type migration before external webhook testing (Phase 1):** `conversation_id: str` alembic migration must land before any non-Chatwoot payloads are accepted; integer coercion silently routes all events to the same Redis buffer key
- **Trigger and callback atomic (Phase 1):** trigger without callback produces a working-looking but result-less system; shipping them separately creates a window where Langflow runs flows with no output delivery path
- **Agent workspace before manager analytics (Phase 2 before Phase 3):** dashboard app structure and nginx routing established in Phase 2 are prerequisites for Phase 3 route additions
- **Widget removal deferred (post-Phase 2):** widget stays alive until dashboard SSE is verified end-to-end in production; removing it prematurely creates a regression window with no fallback

### Research Flags

Phases with well-documented patterns (skip `/gsd:research-phase`):
- **Phase 0 (Rename):** Pure filesystem + config change; checklist-driven; all failure modes identified
- **Phase 2 (Agent Workspace):** Next.js App Router + existing SSE endpoint; no new integration boundaries; component reuse
- **Phase 3 (Manager Analytics):** SQL aggregates + shadcn/recharts charts; standard patterns throughout

Targeted validation needed during Phase 1 implementation (not a full research phase):
- **Langflow API Request component output envelope:** Inspect the actual POST body that Langflow's built-in API Request component sends when used as a terminal node. The default output wrapping (`outputs[0].outputs[0].results.message.text`) differs from a clean JSON body and must be confirmed against real flows before the callback Pydantic model is finalized. Resolution: export flows from Langflow UI, trigger one manually, capture the actual callback POST body.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Python side: zero new dependencies, all existing. Frontend: three standard libraries confirmed on npm. Langflow webhook API verified at docs.langflow.org. |
| Features | HIGH | Feature set derived from PROJECT.md constraints + direct Langflow official docs. Industry dashboard patterns confirmed across Dialpad, Webex, Aircall, Voiso documentation. |
| Architecture | HIGH | Langflow webhook behavior confirmed via official docs AND GitHub issue #6675 (unresolved, confirms no task_id, no polling). Build order derived from direct codebase analysis of `fastapi/` source files. |
| Pitfalls | HIGH | Pitfalls derived from direct codebase read (field names, type assumptions, nginx config, test assertions) + official Langflow docs + Docker Compose DNS behavior documentation. All failure modes are concrete and observable, not hypothetical. |

**Overall confidence:** HIGH

### Gaps to Address

- **Langflow API Request component output envelope format:** The exact JSON shape that Langflow's built-in API Request component sends as the callback POST body is not pinned in research. Official docs confirm POST with custom body support, but the default output wrapping must be validated against actual flows before writing the callback Pydantic model. Resolution: inspect the Langflow flow output in the Langflow UI; capture a real callback POST body; then finalize the model schema.

- **Alembic migration path for `conversation_id`/`contact_id` type change:** Research confirms the columns must change from `INTEGER` to `TEXT`. PostgreSQL supports `ALTER COLUMN` with implicit `INTEGER` → `TEXT` cast (non-destructive), but the existing migration history must be inspected to confirm no other constraints block this. Resolution: run `\d customer_profiles` against the running database before writing the migration.

- **Nginx Basic Auth volume mount:** Research recommends Nginx Basic Auth for the dashboard as a stop-gap before full v1.2 auth. Whether the Docker Compose nginx service already has an `.htpasswd` volume mount or needs one added is not confirmed. Resolution: inspect `docker-compose.yml` nginx volumes during Phase 2.

## Sources

### Primary (HIGH confidence)
- [Langflow Webhook Docs](https://docs.langflow.org/webhook) — webhook trigger behavior, immediate 202 response, fire-and-forget semantics
- [Langflow Flow Run Endpoints](https://docs.langflow.org/api-flows-run) — synchronous `/run` vs async `/webhook` endpoint distinction
- [Langflow API Request Component](https://docs.langflow.org/api-request) — POST capability, custom headers, body configuration for callback use
- [GitHub Issue #6675: Webhook does not return task_id](https://github.com/langflow-ai/langflow/issues/6675) — confirms no polling alternative exists as of Sep 2025
- [Langflow 1.8 Release](https://www.langflow.org/blog/langflow-1-8) — `LANGFLOW_WEBHOOK_AUTH_ENABLE` env var; V2 workflow API beta status
- [shadcn/ui Charts](https://ui.shadcn.com/charts) — chart component availability, `pnpm dlx shadcn@latest add chart` install pattern
- Existing codebase (direct analysis): `fastapi/routers/webhooks.py`, `fastapi/services/langflow_client.py`, `fastapi/services/hmac_verifier.py`, `fastapi/services/conversation_buffer.py`, `nginx/nginx.conf`, `docker-compose.yml`, `fastapi/tests/test_infrastructure.py`, `widget/hooks/useAssistStream.ts`

### Secondary (MEDIUM confidence)
- [date-fns v4 npm](https://www.npmjs.com/package/date-fns) — v4.1.0 as latest stable, ESM-only confirmed
- [SWR v2 docs](https://swr.vercel.app/) — v2.3.x confirmed; App Router `"use client"` constraint
- [Webex Contact Center Agent Desktop](https://help.webex.com/en-us/article/itebdl/Get-started-with-Agent-Desktop) — agent workspace layout reference
- [Dialpad Contact Center Management](https://help.dialpad.com/docs/improved-contact-center-management) — manager analytics KPI reference
- [HMAC webhook signature pattern — Svix](https://www.svix.com/guides/receiving/receive-webhooks-with-python-fastapi/) — OWASP-aligned verifier pattern
- [Standard Webhooks Specification](https://github.com/standard-webhooks/standard-webhooks) — generic envelope design reference
- [shadcn Recharts v3 migration issue #7669](https://github.com/shadcn-ui/ui/issues/7669) — confirms v3 not yet released; do not pin separately

### Tertiary (informational, lower weight)
- [Voiso Dashboard KPIs](https://voiso.com/articles/top-8-call-center-dashboards/) — industry survey for manager analytics feature baseline
- [Aircall Dashboard](https://aircall.io/blog/call-center-dashboard-software/) — contact center analytics KPI reference

---
*Research completed: 2026-03-13*
*Ready for roadmap: yes*
