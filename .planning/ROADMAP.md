# Roadmap: AI Context — Customer Intelligence Platform

## Milestones

- ✅ **v1.0 MVP** — Phases 1-8 (shipped 2026-03-13)
- ✅ **v1.1 Platform-Agnostic Dashboard** — Phases 9-13 (shipped 2026-03-14)
- 🚧 **v1.2 Redis Elimination** — Phases 14-17 (in progress)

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

### 🚧 v1.2 Redis Elimination (In Progress)

**Milestone Goal:** Replace all Redis usage with PostgreSQL-only alternatives — UNLOGGED tables for caching, LISTEN/NOTIFY for pub/sub, Procrastinate for task queue — ending with zero Redis services.

- [x] **Phase 14: PostgreSQL Data Stores** — Alembic migration creates all replacement tables; conversation buffer, dedup, assist cache, Langflow correlation, CRM dedup, and idle timer all migrate to PostgreSQL (additive layer — Redis remains functional throughout) (completed 2026-03-14)
- [x] **Phase 15: Pub/Sub Migration** — PostgreSQL LISTEN/NOTIFY replaces Redis pub/sub for SSE streaming; PostgresListener fans out notifications to multiple SSE clients via asyncio queues (completed 2026-03-14)
- [x] **Phase 16: Task Queue Migration** — Procrastinate replaces Celery as the task queue broker and backend; all 5 task files migrated; single Procrastinate worker replaces 3 Celery workers (completed 2026-03-14)
- [x] **Phase 17: Cleanup + Validation** — Redis service removed from docker-compose.yml and pyproject.toml; TTL cleanup periodic task added; end-to-end curl validation confirms zero Redis dependency (completed 2026-03-14)

## Phase Details

### Phase 14: PostgreSQL Data Stores
**Goal**: All ephemeral data that currently lives in Redis is readable and writable from PostgreSQL — the new tables exist, the service layer uses them, and the system behaves identically to before with Redis still running alongside
**Depends on**: Phase 13 (v1.1 complete)
**Requirements**: DSTORE-01, DSTORE-02, DSTORE-03, DSTORE-04, DSTORE-05, DSTORE-06
**Success Criteria** (what must be TRUE):
  1. `alembic upgrade head` creates all 7 replacement tables (conversation_buffer, conversation_meta, kv_cache, webhook_dedup, langflow_correlation, langflow_result, assist_notification) with correct indexes
  2. A webhook POST results in a dedup check against the `webhook_dedup` table — duplicate events are rejected without consulting Redis
  3. Conversation messages are buffered to and read from the `conversation_buffer` + `conversation_meta` PostgreSQL tables
  4. Assist result cache (last result, summary, context card) is written to and served from the `kv_cache` UNLOGGED table
  5. Langflow correlation IDs and results are stored in `langflow_correlation` + `langflow_result` tables; idle timer task IDs are stored in `kv_cache`
**Plans**: 4 plans
Plans:
- [ ] 14-01-PLAN.md — Foundation: Alembic migration, ORM models, pg_cache service, test fixtures
- [ ] 14-02-PLAN.md — Conversation buffer + idle timer migration to PostgreSQL
- [x] 14-03-PLAN.md — Webhook/CRM dedup + Langflow correlation migration to PostgreSQL
- [ ] 14-04-PLAN.md — Assist cache migration to pg_cache

### Phase 15: Pub/Sub Migration
**Goal**: SSE assist streaming reaches connected dashboard clients via PostgreSQL LISTEN/NOTIFY — Redis pub/sub is no longer in the real-time delivery path
**Depends on**: Phase 14
**Requirements**: PUBSUB-01, PUBSUB-02
**Success Criteria** (what must be TRUE):
  1. An assist task calls `pg_notify` instead of Redis PUBLISH — the notification is emitted on the `assist_{conversation_id}` channel via asyncpg
  2. A dashboard client with an open SSE connection for a conversation receives streamed assist updates within the existing p95 < 3s budget after the NOTIFY fires
  3. Two simultaneous SSE clients for the same conversation both receive the notification via asyncio queue fan-out from a single PostgresListener connection
  4. `services/sse_hub.py` contains zero Redis imports
**Plans**: 2 plans
Plans:
- [ ] 15-01-PLAN.md — PostgresListener singleton + lifespan + assist task producer migration
- [ ] 15-02-PLAN.md — SSE consumer + webhook close-event + router migration

### Phase 16: Task Queue Migration
**Goal**: All background tasks run through Procrastinate backed by PostgreSQL — Celery workers are gone, the single Procrastinate worker handles all task queues, and every task file is Redis-free
**Depends on**: Phase 15
**Requirements**: TQUEUE-01, TQUEUE-02, TQUEUE-03
**Success Criteria** (what must be TRUE):
  1. `docker compose up` starts one `procrastinate_worker` service instead of three Celery worker containers
  2. A webhook POST enqueues an ingest task visible in the `procrastinate_jobs` table; the task runs and completes without error
  3. All 5 task files (ingest, extraction, assist, crm, langflow) have zero `celery` or `redis` imports
  4. The procrastinate worker processes tasks across all queues (ingest, extraction, assist, crm) concurrently
**Plans**: 2 plans
Plans:
- [ ] 16-01-PLAN.md — Procrastinate foundation + all 5 task file migrations from Celery to async Procrastinate tasks
- [ ] 16-02-PLAN.md — Webhook dispatcher migration, docker-compose worker replacement, test suite migration

### Phase 17: Cleanup + Validation
**Goal**: Redis is fully removed from the stack — no service, no Python imports, no configuration references — and end-to-end curl tests confirm the entire migrated pipeline works
**Depends on**: Phase 16
**Requirements**: INFRA-01, INFRA-02, INFRA-03, INFRA-04, VALID-01, VALID-02, VALID-03
**Success Criteria** (what must be TRUE):
  1. `docker-compose.yml` contains zero Redis service definitions and zero `redis://` environment variable references
  2. `grep -r "import redis" fastapi/` and `grep -r "import celery" fastapi/` return no matches in production code
  3. `uv run pytest` passes with zero Redis mocks — all test fixtures use PostgreSQL-backed implementations
  4. `curl -X POST /api/v1/webhooks/ingest` with a valid payload triggers extraction and customer profile upsert — observable via database query
  5. `curl /api/v1/assist/{conversation_id}/stream` receives real-time SSE events delivered via LISTEN/NOTIFY after an assist task runs
  6. A periodic TTL cleanup Procrastinate task exists and purges expired rows from UNLOGGED tables when invoked
**Plans**: 2 plans
Plans:
- [ ] 17-01-PLAN.md — Infrastructure cleanup: remove Redis config from aictx, clean stale Celery docstrings, create TTL cleanup periodic task
- [ ] 17-02-PLAN.md — End-to-end validation: zero-Redis import audit, webhook ingestion e2e test, SSE streaming e2e test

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
| 17. Cleanup + Validation | 2/2 | Complete    | 2026-03-14 | - |
