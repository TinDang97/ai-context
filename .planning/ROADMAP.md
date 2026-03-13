# Roadmap: AI Context — Customer Intelligence Platform

## Overview

The platform is built in five sequential phases where each phase's output is the prerequisite for the next. Infrastructure comes first because Langflow cannot be migrated from SQLite to PostgreSQL after flows are stored. Ingestion comes second because no assist pipeline can run without at least one customer profile in the store. The agent assist pipeline comes third because the widget must wire to real streaming data, not a mock. The widget comes fourth as the only surface agents touch directly. CRM enrichment comes last because writing back to Twenty CRM is only safe after the extraction pipeline is validated on real data.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Infrastructure** - Docker Compose stack with all services running, Langflow hardened, and Chatwoot Dashboard App embedding validated (completed 2026-03-12)
- [x] **Phase 2: Ingestion Pipeline** - Chatwoot webhook events flow into persistent customer profiles via Gemini extraction (chat, email, voice) (completed 2026-03-12)
- [x] **Phase 3: Agent Assist Pipeline** - Claude generates real-time context cards, sentiment, suggested responses, and action prompts streamed to agents via SSE (completed 2026-03-12)
- [x] **Phase 4: Agent Widget** - Embedded Chatwoot sidebar panel renders all assist outputs progressively with graceful degradation (completed 2026-03-12)
- [x] **Phase 5: CRM Enrichment** - Extracted customer profiles written back to Twenty CRM as a non-blocking background flow (completed 2026-03-13)
- [x] **Phase 6: Project Proposal** - Marp document + slide deck with executive summary, feature overview, architecture, roadmap, and cost estimates (completed 2026-03-13)
- [x] **Phase 7: Integration Bug Fixes** - Fix Nginx webhook routing and assist.py contact_id mismatch that break the E2E pipeline (completed 2026-03-13)
- [x] **Phase 8: Verification & Metadata Reconciliation** - Independent verification of WIDGET-01/02/03 and metadata cleanup across phases (completed 2026-03-13)

## Phase Details

### Phase 1: Infrastructure
**Goal**: The complete self-hosted stack is running from a single command, Langflow is secured against known CVEs, and the Chatwoot widget embedding mechanism is validated before any UI work begins
**Depends on**: Nothing (first phase)
**Requirements**: INFRA-01, INFRA-02, INFRA-03
**Success Criteria** (what must be TRUE):
  1. Running `docker compose up` starts all services (Chatwoot, Langflow, PostgreSQL, Redis, FastAPI, Nginx) and they pass health checks
  2. Langflow is accessible only from the internal Docker network — any direct external request to the Langflow API is refused
  3. A test Chatwoot Dashboard App iframe loads in the agent sidebar, receives a `postMessage` from Chatwoot, and resizes correctly — confirming the embedding mechanism works before the widget is built
**Plans**: 3 plans

Plans:
- [x] 01-01-PLAN.md — Docker Compose stack with all services, FastAPI skeleton, health checks, Makefile, env files, and Wave 0 test scaffolding
- [x] 01-02-PLAN.md — Langflow hardening verification (network isolation, API key enforcement, CVE mitigation smoke tests)
- [x] 01-03-PLAN.md — Chatwoot Dashboard App iframe spike (postMessage validation, resize behavior, context injection, human verification)

### Phase 2: Ingestion Pipeline
**Goal**: Chatwoot webhook events are received, deduplicated, and converted into persistent customer profiles via Gemini extraction — covering chat, email, and voice channels
**Depends on**: Phase 1
**Requirements**: INGEST-01, INGEST-02, INGEST-03, INGEST-04, INGEST-05
**Success Criteria** (what must be TRUE):
  1. A Chatwoot chat or email message triggers a webhook call that is HMAC-verified and enqueued within 200ms — the sender receives a 200 response immediately
  2. Sending the same webhook event twice results in exactly one profile update — the second event is silently dropped via Redis idempotency
  3. After a chat or email conversation, a PostgreSQL record exists for the customer containing name, intent, issue category, sentiment, and key facts extracted by Gemini
  4. After a voice call, a transcript exists in the system and the same extraction pipeline produces a structured profile record identical in schema to text-channel records
  5. Sending multiple Chatwoot events for the same customer results in one updated profile row — not duplicate rows
**Plans**: 4 plans

Plans:
- [x] 02-01-PLAN.md — Foundation: dependencies, DB models (CustomerProfile + FailedExtraction), Celery app config, HMAC verifier, Redis deduplication with tests
- [x] 02-02-PLAN.md — Webhook receiver: FastAPI endpoint, conversation message buffer, Celery ingest tasks, docker-compose worker service
- [x] 02-03-PLAN.md — Extraction pipeline: Gemini 2.5 Flash structured extraction, Langflow client, profile upsert with merge semantics, extraction Celery task
- [x] 02-04-PLAN.md — Voice adapter: Gemini Audio transcription, voice routing through extraction pipeline

### Phase 3: Agent Assist Pipeline
**Goal**: Claude generates a customer context card, live sentiment, suggested responses, and action prompts for every active conversation — streamed to agents with p95 latency under 3 seconds
**Depends on**: Phase 2
**Requirements**: ASSIST-01, ASSIST-02, ASSIST-03, ASSIST-04, ASSIST-05
**Success Criteria** (what must be TRUE):
  1. When an agent opens a conversation, a context card appears containing the customer's name, channel history, inferred tier, and past issue summary — sourced from the persisted profile
  2. After each customer message, the sentiment indicator updates — visible frustration or satisfaction level reflects the current message, not a stale value
  3. After each agent turn, 2-3 Claude-drafted reply suggestions appear that are contextually appropriate to the current conversation state
  4. Next-best-action prompts (e.g. "Offer refund", "Escalate to L2", "Send KB article") are visible and appropriate to the conversation's current intent
  5. A conversation summary is available and reflects the current state of the conversation — updated progressively, not just at conversation end
**Plans**: 3 plans

Plans:
- [x] 03-01-PLAN.md — Assist schemas, Claude Sonnet 4.6 structured output service with prompt caching, context card REST endpoint, inferred tier heuristic
- [x] 03-02-PLAN.md — SSE hub (Redis pub/sub to EventSourceResponse), Celery assist task, webhook dispatch, dedicated assist worker
- [x] 03-03-PLAN.md — Langfuse instrumentation, p95 latency validation under 10 concurrent conversations, human verification

### Phase 4: Agent Widget
**Goal**: Agents see all assist outputs inside the Chatwoot sidebar without leaving their workspace — rendering progressively and showing a degraded state when the pipeline is unavailable
**Depends on**: Phase 3
**Requirements**: WIDGET-01, WIDGET-02, WIDGET-03
**Success Criteria** (what must be TRUE):
  1. After enabling the Dashboard App in Chatwoot, the agent sidebar shows the assist panel without any additional setup — embedded via the iframe mechanism validated in Phase 1
  2. When an agent opens a conversation, the customer context card appears immediately from cache; sentiment and suggestions stream in as Claude responds — agents never wait for a full page load
  3. When the AI pipeline is unavailable, the panel shows the last-known state with a visible degraded indicator — not a blank panel or spinner
**Plans**: 2 plans

Plans:
- [x] 04-01-PLAN.md — Next.js scaffold, TypeScript types, useAssistStream hook, Dockerfile, docker-compose widget service, Nginx proxy
- [x] 04-02-PLAN.md — UI components (AssistPanel, ContextCard, SentimentBadge, SuggestedResponses, NextBestActions, ConversationSummary, SkeletonPanel, DegradedBanner), page wiring, human verification

### Phase 5: CRM Enrichment
**Goal**: Extracted customer profiles are written back to Twenty CRM after each conversation, linking Chatwoot records to CRM contacts, without ever blocking the real-time assist pipeline
**Depends on**: Phase 4
**Requirements**: CRM-01, CRM-02, CRM-03
**Success Criteria** (what must be TRUE):
  1. After a conversation ends, the corresponding Twenty CRM contact record is updated with extracted attributes (inferred tier, issue history, sentiment trend) — visible in the CRM without manual entry
  2. The Chatwoot conversation URL or ID is stored on the Twenty CRM contact record — an agent can navigate from CRM to the Chatwoot conversation directly
  3. CRM writes never delay the context card or suggested responses visible to the agent — the enrichment flow runs entirely in the background on a separate Celery queue
**Plans**: 2 plans

Plans:
- [x] 05-01-PLAN.md — CRM client (Twenty REST API), enrich_crm_contact Celery task with Redis deduplication, unit tests, Celery routing, Docker CRM worker service
- [x] 05-02-PLAN.md — Wire CRM dispatch into extraction pipeline, custom field provisioning script for Twenty CRM

### Phase 7: Integration Bug Fixes
**Goal**: Fix the two integration defects that break the E2E pipeline — Nginx missing webhook route and assist.py contact_id mismatch
**Depends on**: Phase 3, Phase 4
**Requirements**: ASSIST-01
**Gap Closure:** Closes integration and flow gaps from v1.0 audit
**Success Criteria** (what must be TRUE):
  1. Webhook POST to `http://localhost/api/v1/webhooks/chatwoot` via Nginx port 80 reaches FastAPI — not Chatwoot Rails
  2. Opening a real conversation in the widget shows the correct customer name and data in the context card — not "Unknown"
**Plans**: 1 plan

Plans:
- [x] 07-01-PLAN.md — Add Nginx webhook location block, fix assist.py conversation_id→contact_id lookup via Redis, tests

### Phase 8: Verification & Metadata Reconciliation
**Goal**: Independently verify WIDGET-01/02/03 and reconcile metadata inconsistencies across phases
**Depends on**: Phase 7
**Requirements**: WIDGET-01, WIDGET-02, WIDGET-03, INGEST-04
**Gap Closure:** Closes orphaned requirements and metadata gaps from v1.0 audit
**Success Criteria** (what must be TRUE):
  1. Phase 4 has a VERIFICATION.md that independently confirms WIDGET-01, WIDGET-02, and WIDGET-03 are satisfied
  2. INGEST-04 SUMMARY frontmatter includes the requirement in requirements_completed
  3. ROADMAP.md progress table accurately reflects all phase statuses
**Plans**: 1 plan

Plans:
- [x] 08-01-PLAN.md — Run Phase 4 verification, fix INGEST-04 SUMMARY frontmatter, final ROADMAP reconciliation

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Infrastructure | 3/3 | Complete   | 2026-03-12 |
| 2. Ingestion Pipeline | 4/4 | Complete   | 2026-03-12 |
| 3. Agent Assist Pipeline | 3/3 | Complete   | 2026-03-12 |
| 4. Agent Widget | 2/2 | Complete   | 2026-03-12 |
| 5. CRM Enrichment | 2/2 | Complete   | 2026-03-13 |
| 6. Project Proposal | 4/4 | Complete   | 2026-03-13 |
| 7. Integration Bug Fixes | 1/1 | Complete   | 2026-03-13 |
| 8. Verification & Metadata | 1/1 | Complete   | 2026-03-13 |
