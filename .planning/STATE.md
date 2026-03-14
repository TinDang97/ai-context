---
gsd_state_version: 1.0
milestone: v1.2
milestone_name: Redis Elimination
status: executing
stopped_at: "Checkpoint reached: 17-02 Task 2 (human-verify)"
last_updated: "2026-03-14T09:40:59.561Z"
last_activity: 2026-03-14 — Completed 17-01 (Redis/Celery cleanup + TTL cleanup Procrastinate task)
progress:
  total_phases: 4
  completed_phases: 4
  total_plans: 10
  completed_plans: 10
  percent: 93
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-03-14)

**Core value:** An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — regardless of which omnichannel platform they use.
**Current focus:** v1.2 Redis Elimination — roadmap defined, ready to plan Phase 14

## Current Position

Milestone: v1.2 Redis Elimination
Phase: 17 (1/2 plans — 17-01 done; 17-02 at checkpoint Task 2)
Status: Phase 17 in progress; 17-02 task 1 complete (validation tests pass); awaiting human-verify checkpoint
Last activity: 2026-03-14 — Completed 17-02 Task 1 (10 E2E validation tests: zero Redis audit, dedup E2E, SSE E2E)

```
Progress: [█████████░] 93% (9/10 plans complete — Phase 14: 4/4, Phase 15: 2/2, Phase 16: 2/2, Phase 17: 1/2)
```

## Phase Map

| Phase | Name | Requirements | Status |
|-------|------|--------------|--------|
| 14 | PostgreSQL Data Stores | DSTORE-01..06 | Complete |
| 15 | Pub/Sub Migration | PUBSUB-01..02 | Complete |
| 16 | Task Queue Migration | TQUEUE-01..03 | Complete |
| 17 | Cleanup + Validation | INFRA-01..04, VALID-01..03 | In progress (1/2 plans done) |

## Performance Metrics

| Metric | Value |
|--------|-------|
| Phases defined | 4 |
| Requirements covered | 18/18 |
| Plans created | 0 |
| Plans completed | 0 |
| Phase 14-postgresql-data-stores P14-01 | 4 | 2 tasks | 6 files |
| Phase 14-postgresql-data-stores P02 | 7 | 2 tasks | 7 files |
| Phase 14-postgresql-data-stores P03 | 8 | 2 tasks | 10 files |
| Phase 14-postgresql-data-stores P04 | 7 | 2 tasks | 10 files |
| Phase 15-pub-sub-migration P01 | 20 | 2 tasks | 5 files |
| Phase 15-pub-sub-migration P02 | 6 | 2 tasks | 8 files |
| Phase 16-task-queue-migration P01 | 13 | 2 tasks | 15 files |
| Phase 16-task-queue-migration P02 | 15 | 2 tasks | 1 files |
| Phase 17-cleanup-validation P01 | 5 | 2 tasks | 9 files |
| Phase 17-cleanup-validation P02 | 15 | 1/2 tasks | 1 files (checkpoint) |

## Accumulated Context

### Key Decisions

- Migration is incremental — Redis stays functional through Phase 15; cutover happens in Phase 16
- Steps 1-5 of the migration plan (data stores) are grouped into Phase 14 because they share the same dependency (Step 0 DB migration) and are all additive
- Pub/sub (Step 6) is isolated into Phase 15 — it requires a dedicated psycopg3 connection and is architecturally the most complex single step
- Celery → Procrastinate (Step 7) is Phase 16 — touches every task file simultaneously; must follow all data store migrations
- Redis removal + TTL cleanup + curl validation form the terminal phase (17) — nothing to remove until Procrastinate is live
- INFRA-01/02/03 (Redis removal) grouped with VALID-01/02/03 (curl validation) in Phase 17 because validation only makes sense after removal
- [14-01] Use JSON not JSONB in ORM models for SQLite/PostgreSQL portability; Alembic migration uses JSONB explicitly
- [14-01] UNLOGGED prefix handled via before/after_create event listeners that strip+restore _prefixes for non-PostgreSQL dialects
- [14-01] Cross-dialect upsert in cache_set uses DELETE+INSERT for SQLite compat (not INSERT ON CONFLICT)
- [14-01] Raw op.execute() for UNLOGGED tables in Alembic migration (op.create_table drops UNLOGGED silently)
- [14-02] Two-step SELECT + DELETE for drain_buffer: SQLite lacks DELETE RETURNING; portable cross-dialect
- [14-02] BigInteger().with_variant(Integer(), "sqlite") for autoincrement BigInt PKs — SQLite BIGINT doesn't support rowid autoincrement
- [14-02] _run_buffer/_run_trigger accept optional session for testability; None triggers production async_session factory (Celery task pattern)
- [14-03] SELECT+INSERT over INSERT ON CONFLICT for is_duplicate — avoids session-level rollback invalidating subsequent operations in same session
- [14-03] CRM dedup reuses WebhookDedup table with 'crm:enriched:' prefix — no dedicated table needed (YAGNI)
- [14-03] Langflow callback uses SELECT then DELETE (not DELETE RETURNING) for SQLite test compatibility
- [14-03] Redis retained in webhooks.py only for conversation_resolved pub/sub publish — Phase 15 scope
- [14-04] run_assist_pipeline removes redis_client param; reads ConversationBuffer via SELECT not LRANGE
- [14-04] assist_event_generator accepts optional session param; None disables pg_cache reconnect replay (backward compat)
- [14-04] async_session imported at module level in tasks/assist.py for test patchability (not inside _run_assist)
- [15-01] Per-invocation asyncpg.connect() in Celery tasks — workers don't share FastAPI app.state; Phase 16 (Procrastinate) will provide long-lived worker connections
- [15-01] _dispatch is synchronous def (not async) — asyncpg calls add_listener callbacks synchronously; put_nowait() required (not await queue.put())
- [15-01] commit BEFORE pg_notify — INSERT must be visible to SSE reader before NOTIFY is sent (prevents None payload race condition)
- [15-01] INSERT error AssistNotification on max retries — error events use same INSERT+NOTIFY pattern as success events
- [15-02] assist_event_generator signature: (conversation_id, pg_listener, session, last_event_id=None) — session required for AssistNotification SELECT on every notification
- [15-02] Channel name uses underscore: assist_{conversation_id} — PostgreSQL identifiers prohibit colons
- [15-02] 30-second asyncio.wait_for timeout on queue.get() — return cleanly; sse-starlette ping handles browser keepalive
- [15-02] Webhook resolution tests use FastAPI dependency override (_get_db_session → in-memory SQLite) to inject session with assist_notification table
- [16-01] Manual retry via retry_count param + defer_async(schedule_in=...) — preserves dead-letter store control at exact retry boundary; RetryStrategy would re-raise after final attempt without triggering dead-letter
- [16-01] Lazy in-function cross-task import (from tasks.extraction import extract_conversation inside _run_trigger) — prevents circular imports at module load time
- [16-01] Patch defining module in tests (tasks.crm.enrich_crm_contact not tasks.extraction.enrich_crm_contact) — lazy imports require patching where the object is defined
- [16-01] Per-invocation asyncpg.connect() retained in tasks/assist.py — Procrastinate workers still don't share FastAPI app.state.pg_listener
- [16-02] Redis service retained in docker-compose — Chatwoot (chatwoot + chatwoot-sidekiq) still requires it; full removal is Phase 17 scope (INFRA-01)
- [16-02] Single Procrastinate worker covers all 4 queues (ingest, extraction, assist, crm) — simpler operational model than 3 separate Celery workers
- [17-01] Python datetime arithmetic for assist_notification age cutoff — avoids SQL interval type incompatibility with SQLite in tests
- [17-01] Reuse existing 'ingest' queue for TTL cleanup — no new queue needed (YAGNI)
- [17-01] NULL expires_at rows in kv_cache preserved — NULL means indefinite TTL, only explicit expiry triggers deletion
- [17-02] StaticPool + check_same_thread=False for in-memory SQLite test engine enables cross-session DB visibility; session override must commit after yield so is_duplicate flush becomes visible to verification SELECT
- [17-02] AST import scan uses module root split (redis.asyncio → redis) to catch all submodule imports with a single set membership check

### Migration Step to Phase Mapping

| Migration Step | Phase |
|----------------|-------|
| Step 0: DB migration | Phase 14 |
| Step 1: Conversation buffer | Phase 14 |
| Step 2: Webhook dedup | Phase 14 |
| Step 3: Assist cache | Phase 14 |
| Step 4: Langflow correlation | Phase 14 |
| Step 5: CRM dedup | Phase 14 |
| Step 6: Idle timer | Phase 14 |
| Step 6: Assist pub/sub | Phase 15 |
| Step 7: Celery → Procrastinate | Phase 16 |
| Step 8: Remove Redis | Phase 17 |
| Step 9: TTL cleanup | Phase 17 |

### Tech Debt Carried from v1.1

- trigger_langflow_flow task never dispatched from production code (migrated to Procrastinate in Phase 16 — still not wired to any caller)
- contact_id: int annotations in tasks/assist.py and assist_service.py (cleanup opportunity in Phase 14 or 16)
- Langflow callback downstream dispatch deferred (out of scope for v1.2)

### Reference

- Migration plan: `.planning/quick/4-step-by-step-migrate-all-to-redis-free/MIGRATION-PLAN.md`
- Requirements: `.planning/REQUIREMENTS.md`
- Roadmap: `.planning/ROADMAP.md`

## Session Continuity

Last session: 2026-03-14T09:40:59.545Z
Stopped at: Checkpoint reached: 17-02 Task 2 (human-verify)
Resume: Plan Phase 17 (Cleanup + Validation — Redis removal, TTL cleanup, curl validation)

### Quick Tasks Completed

| # | Description | Date | Commit | Status | Directory |
|---|-------------|------|--------|--------|-----------|
| 2 | what are current langflow workflow builtin? | 2026-03-14 | db2156b | | [2-what-are-current-langflow-workflow-built](./quick/2-what-are-current-langflow-workflow-built/) |
| 3 | define langflow workflow specifications | 2026-03-14 | abf1eb5 | | [3-define-langflow-workflow-for-context-ai-](./quick/3-define-langflow-workflow-for-context-ai-/) |
| 4 | step-by-step migrate all to redis-free | 2026-03-14 | 76f9c08 | Verified | [4-step-by-step-migrate-all-to-redis-free](./quick/4-step-by-step-migrate-all-to-redis-free/) |
