---
phase: quick-4
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - .planning/quick/4-step-by-step-migrate-all-to-redis-free/MIGRATION-PLAN.md
autonomous: true
requirements: [QUICK-4]

must_haves:
  truths:
    - "Migration plan covers all 8 Redis usage areas with PostgreSQL replacement strategy"
    - "Each migration step is independently committable and testable"
    - "System remains functional at every step boundary (no big-bang cutover)"
    - "Step ordering respects dependency graph (shared infrastructure first, consumers last)"
    - "Celery-to-Procrastinate migration is sequenced after data store migrations"
  artifacts:
    - path: ".planning/quick/4-step-by-step-migrate-all-to-redis-free/MIGRATION-PLAN.md"
      provides: "Complete step-by-step Redis elimination plan"
      min_lines: 300
  key_links:
    - from: "MIGRATION-PLAN.md step ordering"
      to: "actual file dependencies in fastapi/"
      via: "dependency analysis of imports and Redis key sharing"
      pattern: "Step \\d+"
---

<objective>
Create a comprehensive step-by-step migration plan document to eliminate Redis entirely from the ai-context project, replacing all Redis usage with PostgreSQL-only alternatives.

Purpose: Provide a detailed, session-by-session executable plan that maintains a working system throughout migration. Each step is independently committable and testable.

Output: MIGRATION-PLAN.md document with ordered steps, file changes, SQL migrations, test updates, and verification commands.
</objective>

<execution_context>
@./.claude/get-shit-done/workflows/execute-plan.md
@./.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md

Key codebase files analyzed for this plan:
- fastapi/celery_app.py — Celery broker/backend (Redis)
- fastapi/services/conversation_buffer.py — Redis list + hash (conv:buffer:*, conv:meta:*)
- fastapi/services/deduplication.py — Redis SET NX (webhook:dedup:*)
- fastapi/services/assist_service.py — Redis reads (conv:buffer, assist:summary)
- fastapi/services/sse_hub.py — Redis pub/sub (assist:*)
- fastapi/tasks/assist.py — Celery task + Redis pub/sub + cache (assist:last:*)
- fastapi/tasks/ingest.py — Celery task + Redis timer (conv:timer:*)
- fastapi/tasks/extraction.py — Celery task
- fastapi/tasks/langflow.py — Celery task + Redis correlation (langflow:cb:*)
- fastapi/tasks/crm.py — Celery task + Redis dedup (crm:enriched:*)
- fastapi/routers/assist.py — Redis client for cache + pub/sub SSE stream
- fastapi/routers/conversations.py — Redis SCAN + pipeline (conv:meta:*, conv:buffer:*, assist:card:*)
- fastapi/routers/langflow_callback.py — Redis get/set/delete (langflow:cb:*, langflow:result:*)
- fastapi/routers/webhooks.py — Redis dedup + pub/sub publish
- docker-compose.yml — Redis service, 3 Celery worker services
- fastapi/pyproject.toml — celery[redis], redis, fakeredis dependencies
- 14 test files using fakeredis or Redis mocks
</context>

<tasks>

<task type="auto">
  <name>Task 1: Create comprehensive Redis-to-PostgreSQL migration plan document</name>
  <files>.planning/quick/4-step-by-step-migrate-all-to-redis-free/MIGRATION-PLAN.md</files>
  <action>
Create a detailed step-by-step migration plan document covering the complete elimination of Redis from the project. The document must be structured as independently executable steps that maintain system functionality at every boundary.

## Document Structure

### Header Section
- Title: "Redis Elimination Migration Plan"
- Goal statement: Replace all Redis usage with PostgreSQL-only alternatives
- Guiding principles: incremental migration, no big-bang cutover, each step independently committable and testable, tests pass at every step
- Architecture overview: current state (Redis + Celery + PostgreSQL) vs target state (PostgreSQL-only + Procrastinate)

### Redis Usage Inventory Table
Complete table of all 8 Redis usage areas discovered in the codebase:

| # | Usage Area | Redis Pattern | Key Pattern | Files | PostgreSQL Replacement |
|---|-----------|---------------|-------------|-------|----------------------|
| 1 | Conversation buffer | LIST + HASH | conv:buffer:*, conv:meta:* | conversation_buffer.py, ingest.py, assist_service.py, conversations.py, assist.py (router) | UNLOGGED table with JSONB, DELETE RETURNING |
| 2 | Assist pub/sub | PUBLISH/SUBSCRIBE | assist:{id} | assist.py (task), sse_hub.py, assist.py (router), webhooks.py | PostgreSQL LISTEN/NOTIFY with fan-out |
| 3 | Assist cache | GET/SET with TTL | assist:last:*, assist:summary:*, assist:card:* | assist.py (task), assist_service.py, assist.py (router), sse_hub.py | UNLOGGED cache table with expires_at |
| 4 | Langflow correlation | GET/SET/DELETE with TTL | langflow:cb:*, langflow:result:* | langflow.py (task), langflow_callback.py | Regular table, DELETE after lookup |
| 5 | Webhook deduplication | SET NX with TTL | webhook:dedup:* | deduplication.py, webhooks.py | UNLOGGED table, INSERT ON CONFLICT DO NOTHING |
| 6 | CRM deduplication | GET/SET with TTL | crm:enriched:* | crm.py | Same dedup table as #5 (different namespace) |
| 7 | Idle timer | GET/SET/DELETE with TTL | conv:timer:* | ingest.py | Cache table entry (same as #3 table) |
| 8 | Celery broker/backend | Full broker protocol | celery-task-meta-*, _kombu.* | celery_app.py, all tasks/*.py, docker-compose.yml | Procrastinate (PostgreSQL-native task queue) |

### Dependency Graph
Show which steps must come before others and WHY. Key insight: data store migrations (steps 1-6) are independent of each other but ALL must complete before the Celery-to-Procrastinate migration (step 7+) because Procrastinate changes every task file.

### Step-by-Step Plan

Each step MUST include:
- **Objective**: What this step accomplishes
- **Why this order**: Why it can/must run at this position
- **Files created**: New files
- **Files modified**: Existing files changed
- **Database migration**: SQL for new tables (if any)
- **Implementation details**: Specific code changes with enough detail to execute
- **Test changes**: Which test files need updating and how
- **Verification**: Commands to run to prove the step works
- **Rollback**: How to undo if something goes wrong
- **Commit message**: Suggested commit message

---

## STEP 0: Database Migration — Create PostgreSQL tables for Redis replacement

Create Alembic migration with these tables:

**conversation_buffer** (UNLOGGED):
```sql
CREATE UNLOGGED TABLE conversation_buffer (
    id BIGSERIAL PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    message JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_conv_buffer_conv_id ON conversation_buffer(conversation_id);
```

**conversation_meta** (UNLOGGED):
```sql
CREATE UNLOGGED TABLE conversation_meta (
    conversation_id TEXT PRIMARY KEY,
    contact_id TEXT,
    channel TEXT,
    email TEXT DEFAULT '',
    name TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

**kv_cache** (UNLOGGED — replaces assist cache, idle timer, CRM dedup):
```sql
CREATE UNLOGGED TABLE kv_cache (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_kv_cache_expires ON kv_cache(expires_at) WHERE expires_at IS NOT NULL;
```

**webhook_dedup** (UNLOGGED):
```sql
CREATE UNLOGGED TABLE webhook_dedup (
    event_id TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX idx_webhook_dedup_expires ON webhook_dedup(expires_at);
```

**langflow_correlation** (regular table — NOT UNLOGGED, correlation data matters):
```sql
CREATE TABLE langflow_correlation (
    correlation_id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    contact_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX idx_langflow_corr_expires ON langflow_correlation(expires_at);
```

**langflow_result** (regular table):
```sql
CREATE TABLE langflow_result (
    correlation_id TEXT PRIMARY KEY,
    conversation_id TEXT,
    contact_id TEXT,
    result JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX idx_langflow_result_expires ON langflow_result(expires_at);
```

**assist_notification** (for LISTEN/NOTIFY data storage — avoids 8KB NOTIFY limit):
```sql
CREATE UNLOGGED TABLE assist_notification (
    id BIGSERIAL PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_assist_notif_conv ON assist_notification(conversation_id);
```

- Files: `fastapi/db/migrations/versions/0002_redis_replacement_tables.py`, `fastapi/db/models.py` (add SQLAlchemy models)
- Verification: `alembic upgrade head` succeeds, tables exist
- This step has NO Redis removal — purely additive

---

## STEP 1: Migrate Conversation Buffer (conv:buffer:*, conv:meta:*)

**Objective**: Replace Redis list/hash buffer with PostgreSQL tables.

**Files modified**:
- `fastapi/services/conversation_buffer.py` — rewrite to use SQLAlchemy async session instead of Redis client
  - `buffer_message()`: INSERT into conversation_buffer + INSERT ON CONFLICT DO NOTHING into conversation_meta
  - `drain_buffer()`: `DELETE FROM conversation_buffer WHERE conversation_id = $1 RETURNING message` + `DELETE FROM conversation_meta WHERE conversation_id = $1 RETURNING *`
  - Both functions change signature: accept `AsyncSession` instead of `redis_client`
- `fastapi/tasks/ingest.py` — update `buffer_message_task` and `trigger_extraction_task` to pass DB session instead of Redis client
- `fastapi/routers/conversations.py` — rewrite `list_conversations` to query conversation_meta + conversation_buffer tables (replaces Redis SCAN + pipeline)
- `fastapi/routers/assist.py` — update `get_context_card` to read contact_id from conversation_meta table instead of Redis hash
- `fastapi/services/assist_service.py` — update `run_assist_pipeline` to read messages from conversation_buffer table instead of Redis LRANGE

**Test changes**:
- `tests/test_conversation_buffer.py` — replace fakeredis with async SQLite test session
- `tests/test_conversations_router.py` — replace Redis mock with DB fixtures
- `tests/test_assist_service.py` — replace Redis mock for buffer reads
- `tests/test_assist_router.py` — replace Redis mock for conv:meta reads

**Verification**: `pytest tests/test_conversation_buffer.py tests/test_conversations_router.py -x` all pass

**Key detail**: This step still keeps Redis for other uses (pub/sub, cache, dedup). Only the buffer/meta keys are migrated.

---

## STEP 2: Migrate Webhook Deduplication (webhook:dedup:*, crm:enriched:*)

**Objective**: Replace Redis SET NX dedup with PostgreSQL INSERT ON CONFLICT.

**Files modified**:
- `fastapi/services/deduplication.py` — rewrite `is_duplicate()` to accept `AsyncSession`:
  ```python
  async def is_duplicate(session: AsyncSession, event_id: str, ttl_hours: int = 24) -> bool:
      expires_at = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
      result = await session.execute(
          insert(WebhookDedup).values(event_id=event_id, expires_at=expires_at)
          .on_conflict_do_nothing(index_elements=["event_id"])
      )
      await session.commit()
      return result.rowcount == 0  # 0 = already existed = duplicate
  ```
- `fastapi/routers/webhooks.py` — inject DB session dependency instead of Redis client for dedup calls
- `fastapi/tasks/crm.py` — replace Redis dedup check with same PostgreSQL pattern (kv_cache table or webhook_dedup table with namespace prefix)

**Test changes**:
- `tests/test_deduplication.py` — replace fakeredis with async SQLite
- `tests/test_webhook_receiver.py` — update Redis mock to DB fixture
- `tests/test_webhook_ingest.py` — update if it touches dedup
- `tests/test_crm_task.py` — replace Redis dedup mock

**Verification**: `pytest tests/test_deduplication.py tests/test_webhook_receiver.py tests/test_crm_task.py -x`

---

## STEP 3: Migrate Assist Cache (assist:last:*, assist:summary:*, assist:card:*)

**Objective**: Replace Redis GET/SET TTL cache with PostgreSQL kv_cache table.

**Create** `fastapi/services/pg_cache.py` — generic PostgreSQL cache service:
```python
async def cache_get(session: AsyncSession, key: str) -> str | None:
    """Get value if not expired, return None otherwise."""

async def cache_set(session: AsyncSession, key: str, value: str, ttl_seconds: int | None = None) -> None:
    """Upsert key-value with optional TTL (ON CONFLICT DO UPDATE)."""

async def cache_delete(session: AsyncSession, key: str) -> None:
    """Delete a cache entry."""
```

**Files modified**:
- `fastapi/services/assist_service.py` — replace `redis_client.get(summary_key)` / `redis_client.set(summary_key, ...)` with `pg_cache.cache_get/set`
- `fastapi/tasks/assist.py` — replace `redis_client.set(cache_key, ...)` with `pg_cache.cache_set`
- `fastapi/routers/assist.py` — replace `redis_client.get/set` for assist:card cache with `pg_cache`
- `fastapi/services/sse_hub.py` — replace `redis_client.get(cache_key)` reconnect replay with `pg_cache.cache_get`

**Test changes**:
- `tests/test_assist_service.py` — replace Redis cache mocks
- `tests/test_assist_task.py` — replace Redis cache mock
- `tests/test_assist_router.py` — replace Redis cache mock
- `tests/test_sse_hub.py` — replace Redis cache mock for reconnect replay

**Verification**: `pytest tests/test_assist_service.py tests/test_assist_task.py tests/test_assist_router.py tests/test_sse_hub.py -x`

---

## STEP 4: Migrate Langflow Correlation (langflow:cb:*, langflow:result:*)

**Objective**: Replace Redis correlation storage with PostgreSQL tables.

**Files modified**:
- `fastapi/tasks/langflow.py` — replace `redis_client.set(f"langflow:cb:{correlation_id}", ...)` with INSERT into langflow_correlation table
- `fastapi/routers/langflow_callback.py` — replace Redis get/delete/set with:
  - `SELECT ... FROM langflow_correlation WHERE correlation_id = $1` (lookup)
  - `DELETE FROM langflow_correlation WHERE correlation_id = $1` (one-time use)
  - `INSERT INTO langflow_result ...` (store result)
  - Replace `get_redis` dependency with DB session dependency

**Test changes**:
- `tests/test_langflow_trigger.py` — replace fakeredis with DB fixture
- `tests/test_langflow_callback.py` — replace Redis mock with DB fixture

**Verification**: `pytest tests/test_langflow_trigger.py tests/test_langflow_callback.py -x`

---

## STEP 5: Migrate Idle Timer (conv:timer:*)

**Objective**: Replace Redis timer key storage with kv_cache table.

**Files modified**:
- `fastapi/tasks/ingest.py` — replace `r.get(timer_key)` / `r.set(timer_key, ...)` / `r.delete(timer_key)` with pg_cache calls. Note: timer stores a Celery task ID, which will become a Procrastinate job ID in Step 7. For now, keep storing the Celery task ID in kv_cache.
  - `_get_sync_redis()` — remove entirely after this step
  - `_async_redis_from_url()` — already removed in Step 1

**Test changes**:
- `tests/test_webhook_ingest.py` — replace Redis timer mocks

**Verification**: `pytest tests/test_webhook_ingest.py -x`

**Key detail**: After this step, `tasks/ingest.py` has zero Redis imports. But it still uses Celery (migrated in Step 7).

---

## STEP 6: Migrate Assist Pub/Sub (assist:{conversation_id} channel)

**Objective**: Replace Redis PUBLISH/SUBSCRIBE with PostgreSQL LISTEN/NOTIFY.

This is the most complex step. Create `fastapi/services/pg_notify.py`:

```python
class PostgresListener:
    """Manages a dedicated psycopg3 AsyncConnection in autocommit mode for LISTEN/NOTIFY.

    CRITICAL: This connection MUST be separate from the SQLAlchemy pool.
    SQLAlchemy does not expose raw LISTEN/NOTIFY because it manages transactions.
    psycopg3's AsyncConnection in autocommit mode is required.
    """

    async def start(self, conninfo: str) -> None:
        """Open dedicated connection, start listening."""

    async def notify(self, channel: str, key: str) -> None:
        """Send NOTIFY on channel with key (not full payload — avoids 8KB limit).
        Caller must store payload in assist_notification table first."""

    async def subscribe(self, channel: str) -> asyncio.Queue:
        """Return an asyncio.Queue that receives notifications for this channel.
        Multiple SSE clients per conversation each get their own Queue (fan-out)."""

    async def unsubscribe(self, channel: str, queue: asyncio.Queue) -> None:
        """Remove a queue from the channel's fan-out list."""

    async def stop(self) -> None:
        """Close the dedicated connection."""
```

**NOTIFY payload strategy**: Store full JSON in `assist_notification` table, NOTIFY just the row ID. Subscriber reads the row by ID. This avoids the 8000-byte NOTIFY payload limit.

**Files modified**:
- `fastapi/services/pg_notify.py` — NEW: PostgresListener class
- `fastapi/services/sse_hub.py` — rewrite `assist_event_generator` to use PostgresListener.subscribe() instead of Redis pubsub. The generator awaits on the asyncio.Queue returned by subscribe().
- `fastapi/tasks/assist.py` — replace `redis_client.publish(channel, result_json)` with: INSERT into assist_notification + call `pg_listener.notify(channel, row_id)`
- `fastapi/routers/webhooks.py` — replace `redis_client.publish(f"assist:{...}", close_event)` with same pattern
- `fastapi/routers/assist.py` — remove Redis client creation, wire PostgresListener
- FastAPI app startup/shutdown — initialize/teardown PostgresListener singleton

**Connection architecture**:
- PostgresListener uses ONE persistent `psycopg.AsyncConnection` in autocommit mode
- This is NOT from the SQLAlchemy pool — it's a separate long-lived connection
- `conninfo` comes from DATABASE_URL env var (same PostgreSQL instance)
- The listener task runs `await conn.notifies()` in a background asyncio task, dispatching to per-channel queues

**Test changes**:
- `tests/test_sse_hub.py` — rewrite to mock PostgresListener instead of Redis pubsub
- `tests/test_assist_router_sse.py` — update SSE test to use PostgresListener mock
- `tests/test_assist_task.py` — replace Redis publish mock with notification table + pg_notify mock
- `tests/test_webhook_receiver.py` — replace Redis publish mock

**Verification**: `pytest tests/test_sse_hub.py tests/test_assist_router_sse.py tests/test_assist_task.py tests/test_webhook_receiver.py -x`

---

## STEP 7: Replace Celery with Procrastinate

**Objective**: Replace Celery task queue (which requires Redis as broker) with Procrastinate (PostgreSQL-native).

This is the largest step. Consider splitting into sub-steps:

### Step 7a: Install Procrastinate and create task definitions

**Dependencies**:
- Remove from pyproject.toml: `celery[redis]`
- Add to pyproject.toml: `procrastinate[aiopg]>=3.0.0` (or `procrastinate[psycopg]` for psycopg3)
- Remove from dev-dependencies: `fakeredis`

**Create** `fastapi/procrastinate_app.py` — replaces `celery_app.py`:
```python
from procrastinate import App, PsycopgConnector

app = App(
    connector=PsycopgConnector(),  # Uses DATABASE_URL
    import_paths=["tasks.ingest", "tasks.extraction", "tasks.assist", "tasks.crm", "tasks.langflow"],
)
```

**Create** Procrastinate schema migration: `procrastinate --app=procrastinate_app.app schema --apply`
(Procrastinate ships its own migration SQL for job tables.)

### Step 7b: Migrate each task file

For EACH task file, the pattern is:
1. Replace `from celery_app import celery` with `from procrastinate_app import app`
2. Replace `@celery.task(name="...", queue="...", bind=True, ...)` with `@app.task(name="...", queue="...")`
3. Remove `asyncio.run()` wrapper — Procrastinate is async-native, tasks are `async def` directly
4. Replace `self.retry(exc=exc, countdown=N)` with Procrastinate retry strategy (configure in task decorator)
5. Replace `celery.send_task("...", args=[...], queue="...")` with `await task_name.defer_async(arg1=..., arg2=...)`
6. Replace `task.apply_async(args=[...], countdown=N)` with `await task_name.defer_async(..., schedule_in={"seconds": N})`

**Files modified** (one by one):
- `fastapi/tasks/ingest.py`:
  - `buffer_message_task` becomes async, no more `asyncio.run()` or `_get_sync_redis()`
  - `apply_async(countdown=N)` becomes `defer_async(schedule_in={"seconds": N})`
  - Timer revocation: Procrastinate uses `job.cancel()` — store job_id in kv_cache instead of Celery task_id
- `fastapi/tasks/extraction.py`:
  - `extract_conversation` and `extract_voice_conversation` become async
  - Replace `celery.send_task(...)` with `await enrich_crm_contact.defer_async(...)`
- `fastapi/tasks/assist.py`:
  - `generate_assist` becomes async directly (remove `asyncio.run(_run_assist(...))` wrapper)
  - Already uses async internally — simplification
- `fastapi/tasks/crm.py`:
  - `enrich_crm_contact` becomes async
  - Remove Redis client entirely (dedup already migrated in Step 2)
- `fastapi/tasks/langflow.py`:
  - `trigger_langflow_flow` becomes async
  - Remove `_async_redis_from_url()` (correlation already migrated in Step 4)

### Step 7c: Update task dispatchers

**Files modified**:
- `fastapi/routers/webhooks.py` — replace `.delay(...)` calls with `await task_name.defer_async(...)`
- Any other file that dispatches Celery tasks

### Step 7d: Delete celery_app.py and update infrastructure

**Files deleted**:
- `fastapi/celery_app.py`

**Files modified**:
- `docker-compose.yml`:
  - Remove: `aictx-worker`, `aictx-assist-worker`, `aictx-crm-worker` services
  - Add: `aictx-worker` service running `procrastinate --app=procrastinate_app.app worker --queues=ingest,extraction,assist,crm`
  - OR: Multiple worker services with different queue assignments (same pattern as Celery but different command)
  - Remove `redis` dependency from `aictx` and worker services
- `fastapi/pyproject.toml` — dependencies already updated in 7a

**Test changes** (all task tests):
- `tests/test_extraction.py` — replace Celery task mock with Procrastinate
- `tests/test_assist_task.py` — replace Celery task mock
- `tests/test_webhook_ingest.py` — replace Celery delay mock
- `tests/test_webhook_receiver.py` — replace Celery delay mock
- `tests/test_crm_task.py` — replace Celery task mock
- `tests/test_langflow_trigger.py` — replace Celery task mock
- `tests/conftest.py` — remove fakeredis fixtures, add Procrastinate test fixtures

**Verification**: `pytest -x` (full test suite)

---

## STEP 8: Remove Redis entirely

**Objective**: Remove all Redis traces from the codebase and infrastructure.

**Files modified**:
- `docker-compose.yml` — remove `redis` service entirely, remove `./data/redis` volume
- `fastapi/pyproject.toml` — remove `redis>=5.0.0` from dependencies, remove `fakeredis` from dev-dependencies
- `aictx.env` — remove REDIS_URL env var
- Any remaining imports of `redis` or `aioredis` — grep and remove

**Verification**:
- `grep -r "redis" fastapi/ --include="*.py" -l` returns ZERO files
- `grep -r "REDIS_URL" . --include="*.py" --include="*.yml" --include="*.env" -l` returns ZERO files
- `grep -r "celery" fastapi/ --include="*.py" -l` returns ZERO files
- `pytest -x` full suite passes
- `docker compose up` starts without Redis service

---

## STEP 9: Add TTL cleanup periodic task

**Objective**: Expired rows in kv_cache, webhook_dedup, langflow_correlation, langflow_result, assist_notification accumulate over time. Add a Procrastinate periodic task to clean them up.

**Create** `fastapi/tasks/cleanup.py`:
```python
@app.periodic(cron="0 * * * *")  # Every hour
@app.task(name="tasks.cleanup.purge_expired")
async def purge_expired(timestamp):
    """Delete expired rows from all cache/dedup/correlation tables."""
    async with async_session() as session:
        now = datetime.now(timezone.utc)
        await session.execute(delete(KvCache).where(KvCache.expires_at < now))
        await session.execute(delete(WebhookDedup).where(WebhookDedup.expires_at < now))
        await session.execute(delete(LangflowCorrelation).where(LangflowCorrelation.expires_at < now))
        await session.execute(delete(LangflowResult).where(LangflowResult.expires_at < now))
        # Purge assist_notification older than 1 hour
        cutoff = now - timedelta(hours=1)
        await session.execute(delete(AssistNotification).where(AssistNotification.created_at < cutoff))
        await session.commit()
```

**Verification**: `pytest tests/test_cleanup.py -x`

---

## Summary: Execution Order and Dependencies

```
Step 0: DB migration (tables)           -- no dependencies, purely additive
    |
    +---> Step 1: Conversation buffer   -- depends on Step 0 only
    +---> Step 2: Webhook dedup         -- depends on Step 0 only
    +---> Step 3: Assist cache          -- depends on Step 0 only
    +---> Step 4: Langflow correlation  -- depends on Step 0 only
    +---> Step 5: Idle timer            -- depends on Step 0 + Step 1 (same file: ingest.py)
    +---> Step 6: Assist pub/sub        -- depends on Step 0 + Step 3 (cache already migrated)
    |
    v
Step 7: Celery -> Procrastinate         -- depends on Steps 1-6 (all Redis data stores migrated)
    |
    v
Step 8: Remove Redis                    -- depends on Step 7
    |
    v
Step 9: TTL cleanup task                -- depends on Step 7 (needs Procrastinate)
```

**Estimated sessions**: 7-10 sessions (Steps 1-6 are ~1 session each, Step 7 is 2-3 sessions, Steps 8-9 are 1 session combined).

### Risk Mitigation
- Steps 1-6 are additive: Redis code still works alongside new PostgreSQL code during transition
- Each step can be merged independently and deployed
- If Procrastinate proves problematic, Steps 1-6 still eliminate most Redis usage (only broker remains)
- UNLOGGED tables trade crash-safety for performance — acceptable for ephemeral cache/buffer data
- Conversation buffer drain uses `DELETE RETURNING` for atomicity (equivalent to Redis LRANGE+DEL pipeline)

### Testing Strategy
- Every step updates affected test files to use async SQLite (via aiosqlite) instead of fakeredis
- conftest.py gains a `db_session` fixture that other tests consume
- Integration tests (if any) need a test PostgreSQL instance for LISTEN/NOTIFY (cannot mock with SQLite)
- Procrastinate has `InMemoryConnector` for testing — use this in test fixtures
  </action>
  <verify>
    <automated>test -f .planning/quick/4-step-by-step-migrate-all-to-redis-free/MIGRATION-PLAN.md && wc -l .planning/quick/4-step-by-step-migrate-all-to-redis-free/MIGRATION-PLAN.md | awk '{if ($1 >= 300) print "PASS: " $1 " lines"; else print "FAIL: only " $1 " lines"}'</automated>
  </verify>
  <done>
    - MIGRATION-PLAN.md exists with 300+ lines
    - Covers all 8 Redis usage areas with specific PostgreSQL replacements
    - 10 ordered steps with clear dependencies
    - Each step lists files created, files modified, test changes, verification commands
    - Dependency graph shows which steps can run in parallel vs sequentially
    - System remains functional at every step boundary
    - Includes SQL for all new tables
    - Includes Procrastinate migration strategy with sub-steps
    - Includes risk mitigation and rollback notes
  </done>
</task>

</tasks>

<verification>
- MIGRATION-PLAN.md covers all Redis usage found via `grep -r "redis" fastapi/ --include="*.py" -l` (31 files)
- Every file in the grep output is addressed in at least one step
- Step ordering respects import/dependency relationships between files
- No step leaves the system in a broken state
</verification>

<success_criteria>
- Complete migration plan document exists at `.planning/quick/4-step-by-step-migrate-all-to-redis-free/MIGRATION-PLAN.md`
- Document covers all 8 Redis usage areas, 10 migration steps, with file-level specificity
- Each step is independently committable with its own verification commands
- Dependency graph is explicit and correct
</success_criteria>

<output>
After completion, create `.planning/quick/4-step-by-step-migrate-all-to-redis-free/4-SUMMARY.md`
</output>
