# Redis Elimination Migration Plan

**Goal:** Replace all Redis usage with PostgreSQL-only alternatives, ending with zero Redis services in
`docker-compose.yml`, zero `redis` imports in `fastapi/`, and full test suite green.

---

## Guiding Principles

1. **Incremental migration** — Redis code remains functional alongside new PostgreSQL code throughout
   Steps 0–6. The system never enters a "partly migrated" broken state.
2. **No big-bang cutover** — Each step is independently committable and deployable. A feature branch
   per step is the recommended flow.
3. **Each step is independently testable** — Every step lists exact `pytest` commands. All listed tests
   must pass before the step is considered complete.
4. **Tests pass at every step boundary** — Test files are updated in the same step as the production
   code they test. No step leaves a test file broken.
5. **Dependency graph respected** — Infrastructure (tables, pg_cache, pg_notify) is created before the
   consumers that depend on it. Celery replacement (Step 7) is sequenced after all data store
   migrations (Steps 1–6) because it touches every task file simultaneously.

---

## Architecture: Current State vs Target State

### Current State

```
┌────────────┐   broker/backend   ┌─────────────────────────────────────────────────┐
│ PostgreSQL │                    │ Redis                                           │
│            │                    │                                                 │
│ Profiles   │    ┌───────────┐   │  conv:buffer:*     (conversation buffer LIST)   │
│ Extractions│◄───┤ FastAPI   │──►│  conv:meta:*       (conversation meta HASH)     │
│            │    │           │   │  assist:last:*     (assist result cache)        │
│            │    │  Celery   │   │  assist:summary:*  (summary cache)              │
│            │    │  Tasks    │──►│  assist:card:*     (card cache)                 │
│            │    │           │   │  assist:{id}       (pub/sub channel)            │
│            │    └───────────┘   │  langflow:cb:*     (correlation store)          │
│            │                    │  langflow:result:* (result store)               │
│            │    ┌───────────┐   │  webhook:dedup:*   (dedup SET NX)              │
│            │    │ 3 Celery  │   │  crm:enriched:*    (CRM dedup)                 │
│            │    │ Workers   │──►│  conv:timer:*      (idle timer key)             │
│            │    └───────────┘   │  celery-task-meta* (broker protocol)           │
└────────────┘                    └─────────────────────────────────────────────────┘
```

### Target State

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ PostgreSQL (single datastore)                                                    │
│                                                                                  │
│  EXISTING TABLES          NEW TABLES (added by Step 0)                           │
│  ─────────────            ───────────────────────────                            │
│  customer_profiles        conversation_buffer   (UNLOGGED)                       │
│  failed_extractions       conversation_meta     (UNLOGGED)                       │
│  procrastinate_jobs       kv_cache              (UNLOGGED)                       │
│  procrastinate_*          webhook_dedup         (UNLOGGED)                       │
│                           langflow_correlation  (regular)                         │
│                           langflow_result       (regular)                         │
│                           assist_notification   (UNLOGGED)                       │
└──────────────────────────────────────────────────────────────────────────────────┘
         │
         │  LISTEN/NOTIFY (replaces Redis pub/sub)
         │  SQLAlchemy async sessions (replaces Redis data ops)
         │  Procrastinate worker (replaces Celery + Redis broker)
         ▼
    ┌────────────┐      ┌────────────────────┐
    │  FastAPI   │      │ Procrastinate       │
    │  App       │      │ Worker              │
    │            │      │ (1 service,         │
    │  pg_cache  │      │  multiple queues)   │
    │  pg_notify │      └────────────────────┘
    └────────────┘
```

---

## Redis Usage Inventory

All 8 Redis usage areas discovered in the codebase:

| # | Usage Area | Redis Pattern | Key Pattern | Files | PostgreSQL Replacement |
|---|-----------|---------------|-------------|-------|----------------------|
| 1 | Conversation buffer | LIST + HASH | `conv:buffer:*`, `conv:meta:*` | `services/conversation_buffer.py`, `tasks/ingest.py`, `services/assist_service.py`, `routers/conversations.py`, `routers/assist.py` | `UNLOGGED TABLE conversation_buffer` + `conversation_meta` with `DELETE RETURNING` |
| 2 | Webhook deduplication | SET NX with TTL | `webhook:dedup:*` | `services/deduplication.py`, `routers/webhooks.py` | `UNLOGGED TABLE webhook_dedup` with `INSERT ON CONFLICT DO NOTHING` |
| 3 | Assist cache | GET/SET with TTL | `assist:last:*`, `assist:summary:*`, `assist:card:*` | `tasks/assist.py`, `services/assist_service.py`, `routers/assist.py`, `services/sse_hub.py` | `UNLOGGED TABLE kv_cache` with `expires_at`, served by `services/pg_cache.py` |
| 4 | Langflow correlation | GET/SET/DELETE with TTL | `langflow:cb:*`, `langflow:result:*` | `tasks/langflow.py`, `routers/langflow_callback.py` | `TABLE langflow_correlation` + `langflow_result` (regular, not UNLOGGED) |
| 5 | CRM deduplication | GET/SET with TTL | `crm:enriched:*` | `tasks/crm.py` | Same `webhook_dedup` table with namespace prefix (or `kv_cache`) |
| 6 | Idle timer | GET/SET/DELETE with TTL | `conv:timer:*` | `tasks/ingest.py` | `kv_cache` table (Celery task ID stored as value, replaced by Procrastinate job ID in Step 7) |
| 7 | Assist pub/sub | PUBLISH/SUBSCRIBE | `assist:{conversation_id}` | `tasks/assist.py`, `services/sse_hub.py`, `routers/assist.py`, `routers/webhooks.py` | PostgreSQL `LISTEN/NOTIFY` via `services/pg_notify.py` with per-channel asyncio.Queue fan-out |
| 8 | Celery broker/backend | Full broker protocol | `celery-task-meta-*`, `_kombu.*` | `celery_app.py`, all `tasks/*.py`, `docker-compose.yml`, `pyproject.toml` | Procrastinate (`procrastinate[psycopg]`) — PostgreSQL-native task queue |

---

## Dependency Graph

```
Step 0: DB migration — create all PostgreSQL replacement tables
         (purely additive, no Redis removal, no dependencies)
         │
         ├──► Step 1: Conversation buffer (conv:buffer:*, conv:meta:*)
         │           depends on: Step 0 (conversation_buffer + conversation_meta tables)
         │
         ├──► Step 2: Webhook deduplication (webhook:dedup:*, crm:enriched:*)
         │           depends on: Step 0 (webhook_dedup table)
         │
         ├──► Step 3: Assist cache (assist:last:*, assist:summary:*, assist:card:*)
         │           depends on: Step 0 (kv_cache table)
         │
         ├──► Step 4: Langflow correlation (langflow:cb:*, langflow:result:*)
         │           depends on: Step 0 (langflow_correlation + langflow_result tables)
         │
         ├──► Step 5: Idle timer (conv:timer:*)
         │           depends on: Step 0 (kv_cache table) + Step 1 (same file: ingest.py)
         │           NOTE: must run AFTER Step 1 because both touch ingest.py
         │
         └──► Step 6: Assist pub/sub (assist:{id} channel)
                     depends on: Step 0 (assist_notification table) + Step 3 (cache migrated)
                     NOTE: most complex step — dedicated psycopg3 connection required

Steps 1–6 can run in parallel (except Step 5 must follow Step 1).
All of Steps 1–6 must complete before Step 7.

Step 7: Replace Celery with Procrastinate
         depends on: ALL of Steps 1–6
         (every task file is modified; Redis data stores must already be on PostgreSQL)
         sub-steps: 7a → 7b → 7c → 7d (sequential within Step 7)
         │
         └──► Step 8: Remove Redis from docker-compose + pyproject.toml
                     depends on: Step 7

Step 9: Add TTL cleanup periodic Procrastinate task
         depends on: Step 7 (Procrastinate must exist), Step 8 (Redis fully removed)
```

**Key insight:** Steps 1–6 are purely additive — Redis still works, PostgreSQL code is added alongside.
Step 7 is the cutover point for the task queue. Step 8 pulls out Redis. The system is functional
throughout because by Step 7 every data path already has a PostgreSQL implementation.

---

## Step 0: Database Migration — Create PostgreSQL Replacement Tables

### Objective
Create Alembic migration with all tables needed by Steps 1–6. This step is purely additive — no
existing code is changed, no Redis is removed. All tables are safe to create before any migration step.

### Why this order
Nothing depends on Step 0. Everything else depends on it. Run this first in all cases.

### Files created
- `fastapi/db/migrations/versions/0002_redis_replacement_tables.py` — Alembic migration
- SQLAlchemy model additions to `fastapi/db/models.py`

### Database migration

```sql
-- conversation_buffer: replaces Redis LIST conv:buffer:*
-- UNLOGGED for performance (ephemeral buffer data, ok to lose on crash)
CREATE UNLOGGED TABLE conversation_buffer (
    id BIGSERIAL PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    message JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_conv_buffer_conv_id ON conversation_buffer(conversation_id);

-- conversation_meta: replaces Redis HASH conv:meta:*
-- UNLOGGED: metadata reconstructed from webhook on crash recovery
CREATE UNLOGGED TABLE conversation_meta (
    conversation_id TEXT PRIMARY KEY,
    contact_id TEXT,
    channel TEXT,
    email TEXT DEFAULT '',
    name TEXT DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- kv_cache: replaces assist:last:*, assist:summary:*, assist:card:*, conv:timer:*, crm:enriched:*
-- UNLOGGED: cache data, safe to lose on crash
CREATE UNLOGGED TABLE kv_cache (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_kv_cache_expires ON kv_cache(expires_at) WHERE expires_at IS NOT NULL;

-- webhook_dedup: replaces Redis SET NX webhook:dedup:*
-- UNLOGGED: dedup window is 24h, a crash loses the last batch window at most
CREATE UNLOGGED TABLE webhook_dedup (
    event_id TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX idx_webhook_dedup_expires ON webhook_dedup(expires_at);

-- langflow_correlation: replaces langflow:cb:* (regular — correlation data matters)
CREATE TABLE langflow_correlation (
    correlation_id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    contact_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX idx_langflow_corr_expires ON langflow_correlation(expires_at);

-- langflow_result: replaces langflow:result:* (regular — result data matters)
CREATE TABLE langflow_result (
    correlation_id TEXT PRIMARY KEY,
    conversation_id TEXT,
    contact_id TEXT,
    result JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX idx_langflow_result_expires ON langflow_result(expires_at);

-- assist_notification: stores payloads for LISTEN/NOTIFY (avoids 8KB NOTIFY limit)
-- UNLOGGED: ephemeral notification data
CREATE UNLOGGED TABLE assist_notification (
    id BIGSERIAL PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_assist_notif_conv ON assist_notification(conversation_id);
```

### Implementation details

Add SQLAlchemy ORM models to `fastapi/db/models.py`:

```python
class ConversationBuffer(Base):
    __tablename__ = "conversation_buffer"
    __table_args__ = {"prefixes": ["UNLOGGED"]}
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    message: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ, server_default=func.now())

class ConversationMeta(Base):
    __tablename__ = "conversation_meta"
    __table_args__ = {"prefixes": ["UNLOGGED"]}
    conversation_id: Mapped[str] = mapped_column(Text, primary_key=True)
    contact_id: Mapped[str | None] = mapped_column(Text)
    channel: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str] = mapped_column(Text, default="")
    name: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ, server_default=func.now())

class KvCache(Base):
    __tablename__ = "kv_cache"
    __table_args__ = {"prefixes": ["UNLOGGED"]}
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(TIMESTAMPTZ)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ, server_default=func.now())

class WebhookDedup(Base):
    __tablename__ = "webhook_dedup"
    __table_args__ = {"prefixes": ["UNLOGGED"]}
    event_id: Mapped[str] = mapped_column(Text, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ, nullable=False, index=True)

class LangflowCorrelation(Base):
    __tablename__ = "langflow_correlation"
    correlation_id: Mapped[str] = mapped_column(Text, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(Text, nullable=False)
    contact_id: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ, nullable=False, index=True)

class LangflowResult(Base):
    __tablename__ = "langflow_result"
    correlation_id: Mapped[str] = mapped_column(Text, primary_key=True)
    conversation_id: Mapped[str | None] = mapped_column(Text)
    contact_id: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict] = mapped_column(JSONB, default={})
    created_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ, nullable=False, index=True)

class AssistNotification(Base):
    __tablename__ = "assist_notification"
    __table_args__ = {"prefixes": ["UNLOGGED"]}
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMPTZ, server_default=func.now())
```

### Test changes
None — this step is purely additive. Existing tests are unchanged.

### Verification
```bash
cd fastapi && uv run alembic upgrade head
# Check all tables exist:
psql $DATABASE_URL -c "\dt" | grep -E "conversation_buffer|conversation_meta|kv_cache|webhook_dedup|langflow_correlation|langflow_result|assist_notification"
```

### Rollback
```bash
cd fastapi && uv run alembic downgrade -1
```

### Commit message
```
feat(database): add PostgreSQL replacement tables for Redis elimination

- conversation_buffer, conversation_meta (UNLOGGED)
- kv_cache (UNLOGGED, replaces assist cache + idle timer + CRM dedup)
- webhook_dedup (UNLOGGED)
- langflow_correlation, langflow_result (regular)
- assist_notification (UNLOGGED, for LISTEN/NOTIFY payloads)
```

---

## Step 1: Migrate Conversation Buffer (conv:buffer:\*, conv:meta:\*)

### Objective
Replace Redis LIST/HASH buffer with PostgreSQL `conversation_buffer` and `conversation_meta` tables.
After this step, `services/conversation_buffer.py` has zero Redis imports.

### Why this order
Depends only on Step 0. Can run in parallel with Steps 2, 3, 4. Must complete before Step 5
(both touch `tasks/ingest.py`).

### Files created
None.

### Files modified
- `fastapi/services/conversation_buffer.py` — full rewrite to SQLAlchemy async
- `fastapi/tasks/ingest.py` — update to pass DB session instead of Redis client
- `fastapi/routers/conversations.py` — rewrite `list_conversations` to query PostgreSQL tables
- `fastapi/routers/assist.py` — update `get_context_card` to read from `conversation_meta` table
- `fastapi/services/assist_service.py` — update `run_assist_pipeline` to read from `conversation_buffer`

### Implementation details

**`services/conversation_buffer.py`** — rewrite both public functions:

```python
async def buffer_message(
    session: AsyncSession,
    conversation_id: str,
    message: dict,
    contact_id: str,
    channel: str,
    email: str = "",
    name: str = "",
) -> None:
    """INSERT message into conversation_buffer + upsert conversation_meta."""
    session.add(ConversationBuffer(conversation_id=conversation_id, message=message))
    await session.execute(
        insert(ConversationMeta)
        .values(conversation_id=conversation_id, contact_id=contact_id,
                channel=channel, email=email, name=name)
        .on_conflict_do_nothing(index_elements=["conversation_id"])
    )
    await session.commit()

async def drain_buffer(
    session: AsyncSession,
    conversation_id: str,
) -> tuple[list[dict], dict | None]:
    """DELETE RETURNING messages + meta atomically. Returns (messages, meta)."""
    msgs_result = await session.execute(
        delete(ConversationBuffer)
        .where(ConversationBuffer.conversation_id == conversation_id)
        .returning(ConversationBuffer.message)
    )
    messages = [row[0] for row in msgs_result.all()]

    meta_result = await session.execute(
        delete(ConversationMeta)
        .where(ConversationMeta.conversation_id == conversation_id)
        .returning(ConversationMeta)
    )
    meta_row = meta_result.first()
    meta = meta_row._mapping if meta_row else None
    await session.commit()
    return messages, meta
```

**`routers/conversations.py`** — replace Redis SCAN pipeline with SQL:

```python
# Replace Redis pipeline:
# keys = await r.keys("conv:meta:*")
# pipeline fetching each meta hash
# With:
result = await session.execute(
    select(ConversationMeta, func.count(ConversationBuffer.id))
    .outerjoin(ConversationBuffer, ConversationMeta.conversation_id == ConversationBuffer.conversation_id)
    .group_by(ConversationMeta.conversation_id)
    .order_by(ConversationMeta.created_at.desc())
)
```

### Test changes
- `tests/test_conversation_buffer.py` — replace `fakeredis.FakeServer` + `FakeRedis` with
  async SQLite test session via `aiosqlite`. Use in-memory SQLite with `Base.metadata.create_all`.
- `tests/test_conversations_router.py` — replace Redis mock with DB session fixture,
  seed `ConversationMeta` + `ConversationBuffer` rows.
- `tests/test_assist_service.py` — replace Redis LRANGE mock with DB session fixture seeding
  `ConversationBuffer` rows.
- `tests/test_assist_router.py` — replace Redis hash mock for `conv:meta:*` with
  `ConversationMeta` DB fixture.
- `tests/test_latency.py` — replace `fakeredis.aioredis.FakeRedis` buffer seeding
  (`_seed_redis` function and `latency_redis` fixture) with a `latency_db` fixture that seeds
  `ConversationBuffer` rows directly. Remove `latency_redis` fixture entirely. Update
  `run_assist_pipeline` call signature (remove `redis_client` argument).

### Verification
```bash
cd fastapi && uv run pytest tests/test_conversation_buffer.py tests/test_conversations_router.py tests/test_assist_service.py tests/test_assist_router.py tests/test_latency.py -x -v
```

### Rollback
Revert the 5 modified files. The PostgreSQL tables remain (Step 0 migration not rolled back).

### Commit message
```
feat(buffer): migrate conversation buffer from Redis to PostgreSQL

- conversation_buffer.py: AsyncSession replaces redis_client
- drain_buffer uses DELETE RETURNING for atomicity
- conversations router: SQL replaces Redis SCAN pipeline
- test_conversation_buffer: fakeredis replaced with aiosqlite
- test_latency: latency_redis fixture replaced with DB seeding
```

---

## Step 2: Migrate Webhook Deduplication (webhook:dedup:\*, crm:enriched:\*)

### Objective
Replace Redis `SET NX` dedup with PostgreSQL `INSERT ON CONFLICT DO NOTHING` on `webhook_dedup`.
After this step, `services/deduplication.py` has zero Redis imports.

### Why this order
Depends only on Step 0. Can run in parallel with Steps 1, 3, 4.

### Files created
None.

### Files modified
- `fastapi/services/deduplication.py` — rewrite `is_duplicate()` to use `AsyncSession`
- `fastapi/routers/webhooks.py` — inject DB session for dedup calls
- `fastapi/tasks/crm.py` — replace Redis dedup with `webhook_dedup` table (namespace prefix)

### Implementation details

**`services/deduplication.py`** — new signature:

```python
async def is_duplicate(session: AsyncSession, event_id: str, ttl_hours: int = 24) -> bool:
    """Return True if event_id already exists (duplicate). INSERT ON CONFLICT otherwise."""
    expires_at = datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
    result = await session.execute(
        insert(WebhookDedup)
        .values(event_id=event_id, expires_at=expires_at)
        .on_conflict_do_nothing(index_elements=["event_id"])
    )
    await session.commit()
    return result.rowcount == 0  # 0 rows inserted = already existed = duplicate
```

**`tasks/crm.py`** — use `webhook_dedup` with `crm:` prefix:

```python
# Replace: r.get(f"crm:enriched:{contact_id}") / r.set(...)
# With:
is_dup = await is_duplicate(session, event_id=f"crm:enriched:{contact_id}", ttl_hours=24)
if is_dup:
    return
```

### Test changes
- `tests/test_deduplication.py` — replace `fakeredis` with async SQLite session fixture.
  Test both "first event is not duplicate" and "repeated event IS duplicate".
- `tests/test_webhook_receiver.py` — update Redis dedup mock to DB fixture.
- `tests/test_crm_task.py` — replace Redis dedup mock with DB fixture.

### Verification
```bash
cd fastapi && uv run pytest tests/test_deduplication.py tests/test_webhook_receiver.py tests/test_crm_task.py -x -v
```

### Rollback
Revert `deduplication.py`, `webhooks.py`, `crm.py`.

### Commit message
```
feat(dedup): migrate webhook/CRM deduplication from Redis to PostgreSQL

- deduplication.py: INSERT ON CONFLICT DO NOTHING replaces SET NX
- crm.py: uses webhook_dedup table with crm: prefix
- test_deduplication: fakeredis replaced with aiosqlite
```

---

## Step 3: Migrate Assist Cache (assist:last:\*, assist:summary:\*, assist:card:\*)

### Objective
Replace Redis `GET/SET` TTL cache with PostgreSQL `kv_cache` table. Create a generic
`services/pg_cache.py` that all cache consumers call. After this step, assist cache paths
have zero Redis calls.

### Why this order
Depends only on Step 0. Can run in parallel with Steps 1, 2, 4. Should complete before Step 6
(sse_hub reconnect replay uses the cache).

### Files created
- `fastapi/services/pg_cache.py` — generic PostgreSQL cache service

### Files modified
- `fastapi/services/assist_service.py` — replace Redis get/set for `assist:summary:*`
- `fastapi/tasks/assist.py` — replace Redis set for `assist:last:*` cache key
- `fastapi/routers/assist.py` — replace Redis get/set for `assist:card:*` cache
- `fastapi/services/sse_hub.py` — replace Redis get for reconnect replay cache

### Implementation details

**`services/pg_cache.py`** — three functions:

```python
from datetime import datetime, timedelta, timezone
from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from db.models import KvCache

async def cache_get(session: AsyncSession, key: str) -> str | None:
    """Return cached value if exists and not expired. Returns None otherwise."""
    result = await session.execute(
        select(KvCache.value)
        .where(KvCache.key == key)
        .where(
            (KvCache.expires_at == None) | (KvCache.expires_at > datetime.now(timezone.utc))
        )
    )
    row = result.first()
    return row[0] if row else None

async def cache_set(
    session: AsyncSession,
    key: str,
    value: str,
    ttl_seconds: int | None = None,
) -> None:
    """Upsert key-value with optional TTL."""
    expires_at = (
        datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
        if ttl_seconds is not None
        else None
    )
    await session.execute(
        insert(KvCache)
        .values(key=key, value=value, expires_at=expires_at)
        .on_conflict_do_update(
            index_elements=["key"],
            set_={"value": value, "expires_at": expires_at},
        )
    )
    await session.commit()

async def cache_delete(session: AsyncSession, key: str) -> None:
    """Remove a cache entry."""
    await session.execute(delete(KvCache).where(KvCache.key == key))
    await session.commit()
```

**`services/assist_service.py`** — replace:
```python
# Before: summary = await redis_client.get(f"assist:summary:{conversation_id}")
# After:
summary = await cache_get(session, f"assist:summary:{conversation_id}")

# Before: await redis_client.set(f"assist:summary:{conversation_id}", new_summary, ex=3600)
# After:
await cache_set(session, f"assist:summary:{conversation_id}", new_summary, ttl_seconds=3600)
```

### Test changes
- `tests/test_assist_service.py` — replace Redis cache mock with `db_session` fixture + pg_cache calls.
- `tests/test_assist_task.py` — replace `redis_client.set` mock with `cache_set` assertion via DB.
- `tests/test_assist_router.py` — replace Redis cache mock for `assist:card:*` with DB fixture.
- `tests/test_sse_hub.py` — replace Redis get mock for reconnect replay with DB fixture seeding
  `kv_cache` row directly.

### Verification
```bash
cd fastapi && uv run pytest tests/test_assist_service.py tests/test_assist_task.py tests/test_assist_router.py tests/test_sse_hub.py -x -v
```

### Rollback
Delete `services/pg_cache.py`, revert 4 modified files.

### Commit message
```
feat(cache): migrate assist cache from Redis to PostgreSQL kv_cache

- services/pg_cache.py: new generic cache_get/set/delete over kv_cache table
- assist_service, assist task, assist router: use pg_cache
- sse_hub: reconnect replay reads from kv_cache
```

---

## Step 4: Migrate Langflow Correlation (langflow:cb:\*, langflow:result:\*)

### Objective
Replace Redis correlation storage with `langflow_correlation` and `langflow_result` tables.
After this step, `tasks/langflow.py` and `routers/langflow_callback.py` have zero Redis imports.

### Why this order
Depends only on Step 0. Can run in parallel with Steps 1, 2, 3.

### Files created
None.

### Files modified
- `fastapi/tasks/langflow.py` — replace `redis_client.set(f"langflow:cb:{correlation_id}", ...)`
  with INSERT into `langflow_correlation`
- `fastapi/routers/langflow_callback.py` — replace Redis get/delete/set pattern with SQL:
  lookup → one-time delete → store result

### Implementation details

**`tasks/langflow.py`** — store correlation before triggering flow:

```python
# Before: await redis_client.set(f"langflow:cb:{correlation_id}", json.dumps(meta), ex=300)
# After:
expires_at = datetime.now(timezone.utc) + timedelta(seconds=300)
async with async_session() as session:
    session.add(LangflowCorrelation(
        correlation_id=correlation_id,
        conversation_id=str(conversation_id),
        contact_id=str(contact_id),
        expires_at=expires_at,
    ))
    await session.commit()
```

**`routers/langflow_callback.py`** — lookup, delete, store result in one transaction:

```python
# Step 1: look up correlation (one-time use — delete immediately)
result = await session.execute(
    delete(LangflowCorrelation)
    .where(LangflowCorrelation.correlation_id == correlation_id)
    .returning(LangflowCorrelation.conversation_id, LangflowCorrelation.contact_id)
)
row = result.first()
if not row:
    raise HTTPException(status_code=404, detail="Unknown correlation_id")

# Step 2: store result
expires_at = datetime.now(timezone.utc) + timedelta(seconds=300)
session.add(LangflowResult(
    correlation_id=correlation_id,
    conversation_id=row.conversation_id,
    contact_id=row.contact_id,
    result=payload,
    expires_at=expires_at,
))
await session.commit()
```

### Test changes
- `tests/test_langflow_trigger.py` — replace `fakeredis` with DB fixture. Verify
  `LangflowCorrelation` row is inserted with correct TTL.
- `tests/test_langflow_callback.py` — replace Redis mock with DB fixture. Seed
  `LangflowCorrelation` row, call callback endpoint, verify row is deleted and
  `LangflowResult` is inserted.

### Verification
```bash
cd fastapi && uv run pytest tests/test_langflow_trigger.py tests/test_langflow_callback.py -x -v
```

### Rollback
Revert `tasks/langflow.py` and `routers/langflow_callback.py`.

### Commit message
```
feat(langflow): migrate correlation storage from Redis to PostgreSQL

- tasks/langflow.py: INSERT into langflow_correlation replaces SET
- langflow_callback.py: DELETE RETURNING + INSERT replaces GET/DEL/SET pattern
- test_langflow_trigger, test_langflow_callback: fakeredis replaced with aiosqlite
```

---

## Step 5: Migrate Idle Timer (conv:timer:\*)

### Objective
Replace Redis timer key storage with `kv_cache` table. This completes the Redis removal from
`tasks/ingest.py`. After this step, `ingest.py` has zero Redis imports.

### Why this order
Depends on Step 0 (kv_cache table) and must run AFTER Step 1 (both modify `ingest.py`).
Can run immediately after Step 1.

### Files created
None.

### Files modified
- `fastapi/tasks/ingest.py`:
  - Replace `r.get(timer_key)` with `await cache_get(session, timer_key)`
  - Replace `r.set(timer_key, task_id)` with `await cache_set(session, timer_key, task_id, ttl_seconds=N)`
  - Replace `r.delete(timer_key)` with `await cache_delete(session, timer_key)`
  - Remove `_get_sync_redis()` function entirely
  - Remove `_async_redis_from_url()` function entirely (or already removed in Step 1)
  - Remove `redis` import entirely

### Implementation details

**`tasks/ingest.py`** — timer operations use pg_cache:

```python
from services.pg_cache import cache_get, cache_set, cache_delete

# Check if timer already exists:
existing_task_id = await cache_get(session, f"conv:timer:{conversation_id}")
if existing_task_id:
    # Cancel previous Celery task (still Celery in Step 5, Procrastinate job in Step 7)
    AsyncResult(existing_task_id).revoke(terminate=True)

# Schedule new extraction task:
task = extract_conversation.apply_async(args=[...], countdown=idle_timeout_seconds)
await cache_set(session, f"conv:timer:{conversation_id}", task.id, ttl_seconds=idle_timeout_seconds + 60)
```

**Note:** In Step 5, the timer still stores a Celery task ID. In Step 7, this will change to a
Procrastinate job ID and the revoke call will change to `await job.cancel_async()`.

### Test changes
- `tests/test_webhook_ingest.py` — replace Redis timer mocks (`r.get`, `r.set`, `r.delete`)
  with DB fixture + assertions on `kv_cache` rows.

### Verification
```bash
cd fastapi && uv run pytest tests/test_webhook_ingest.py -x -v
# Confirm no Redis imports remain in ingest.py:
grep -n "redis" fastapi/tasks/ingest.py  # should return empty
```

### Rollback
Revert `tasks/ingest.py`.

### Commit message
```
feat(timer): migrate idle timer storage from Redis to PostgreSQL kv_cache

- tasks/ingest.py: cache_get/set/delete replace r.get/set/delete
- Remove _get_sync_redis() and _async_redis_from_url() helpers
- ingest.py now has zero Redis imports
```

---

## Step 6: Migrate Assist Pub/Sub (assist:{conversation\_id} channel)

### Objective
Replace Redis `PUBLISH/SUBSCRIBE` with PostgreSQL `LISTEN/NOTIFY`. This is the most architecturally
complex step. Create `services/pg_notify.py` with a persistent psycopg3 connection that dispatches
notifications to per-channel asyncio queues.

### Why this order
Depends on Step 0 (assist_notification table) and Step 3 (cache already migrated from SSE hub).
Must complete before Step 7 (Procrastinate migration touches assist.py).

### Files created
- `fastapi/services/pg_notify.py` — PostgresListener class

### Files modified
- `fastapi/services/sse_hub.py` — rewrite event generator to use PostgresListener.subscribe()
- `fastapi/tasks/assist.py` — replace `redis_client.publish()` with INSERT + pg_notify.notify()
- `fastapi/routers/webhooks.py` — replace `redis_client.publish()` with pg_notify pattern
- `fastapi/routers/assist.py` — remove Redis client creation, wire PostgresListener
- `fastapi/main.py` — initialize/shutdown PostgresListener in lifespan

### Implementation details

**`services/pg_notify.py`** — PostgresListener class:

```python
import asyncio
import logging
from collections import defaultdict
from typing import DefaultDict

import psycopg
from psycopg.rows import dict_row

logger = logging.getLogger(__name__)

class PostgresListener:
    """Manages ONE persistent psycopg3 AsyncConnection in autocommit mode for LISTEN/NOTIFY.

    CRITICAL: This connection MUST be separate from the SQLAlchemy pool.
    SQLAlchemy does not expose raw LISTEN/NOTIFY because it manages transactions.
    psycopg3's AsyncConnection in autocommit mode is required.

    Architecture:
    - ONE persistent background task runs `async for notify in conn.notifies()`
    - Each `subscribe(channel)` call returns an asyncio.Queue
    - Multiple SSE clients for the same conversation each get their own Queue (fan-out)
    - Channels are prefixed: "assist_{conversation_id}"
    """

    def __init__(self) -> None:
        self._conn: psycopg.AsyncConnection | None = None
        self._queues: DefaultDict[str, list[asyncio.Queue]] = defaultdict(list)
        self._listener_task: asyncio.Task | None = None

    async def start(self, conninfo: str) -> None:
        """Open dedicated connection, start listener background task."""
        self._conn = await psycopg.AsyncConnection.connect(conninfo, autocommit=True)
        self._listener_task = asyncio.create_task(self._listen_loop())

    async def _listen_loop(self) -> None:
        """Background task: dispatch notifications to per-channel queues."""
        assert self._conn is not None
        async for notify in self._conn.notifies():
            channel = notify.channel
            payload = notify.payload  # row ID stored in assist_notification
            for queue in list(self._queues.get(channel, [])):
                await queue.put(payload)

    async def notify(self, channel: str, payload: str) -> None:
        """Send NOTIFY. Caller must INSERT assist_notification row first, pass row ID as payload."""
        assert self._conn is not None
        await self._conn.execute(f"NOTIFY {channel}, '{payload}'")

    async def subscribe(self, channel: str) -> asyncio.Queue:
        """Register a new Queue for channel. Returns Queue that receives notification payloads."""
        assert self._conn is not None
        queue: asyncio.Queue = asyncio.Queue()
        if not self._queues[channel]:
            # First subscriber for this channel — start listening
            await self._conn.execute(f"LISTEN {channel}")
        self._queues[channel].append(queue)
        return queue

    async def unsubscribe(self, channel: str, queue: asyncio.Queue) -> None:
        """Remove queue from channel's fan-out list. UNLISTEN when last subscriber leaves."""
        self._queues[channel].discard(queue) if hasattr(self._queues[channel], "discard") \
            else None
        if channel in self._queues:
            try:
                self._queues[channel].remove(queue)
            except ValueError:
                pass
            if not self._queues[channel]:
                del self._queues[channel]
                if self._conn:
                    await self._conn.execute(f"UNLISTEN {channel}")

    async def stop(self) -> None:
        """Cancel listener task and close connection."""
        if self._listener_task:
            self._listener_task.cancel()
        if self._conn:
            await self._conn.close()
```

**NOTIFY payload strategy:** The 8KB NOTIFY payload limit is avoided by:
1. INSERT full JSON into `assist_notification` table, get `row.id`
2. NOTIFY with just the row ID as payload (small integer string)
3. Subscriber reads the row by ID to get the full payload

**`services/sse_hub.py`** — event generator rewrite:

```python
async def assist_event_generator(
    conversation_id: str,
    pg_listener: PostgresListener,
    session: AsyncSession,
) -> AsyncGenerator[str, None]:
    channel = f"assist_{conversation_id}"
    queue = await pg_listener.subscribe(channel)
    try:
        # Replay last cached result on reconnect
        cached = await cache_get(session, f"assist:last:{conversation_id}")
        if cached:
            yield f"data: {cached}\n\n"

        # Stream live notifications
        while True:
            row_id = await asyncio.wait_for(queue.get(), timeout=30.0)
            # Fetch full payload from assist_notification table
            result = await session.execute(
                select(AssistNotification.payload)
                .where(AssistNotification.id == int(row_id))
            )
            payload = result.scalar_one_or_none()
            if payload:
                yield f"data: {payload}\n\n"
                if '"type":"close"' in payload:
                    break
    except asyncio.TimeoutError:
        yield ": keepalive\n\n"
    finally:
        await pg_listener.unsubscribe(channel, queue)
```

**`tasks/assist.py`** — replace Redis publish:

```python
# Before: await redis_client.publish(f"assist:{conversation_id}", result_json)
# After:
async with async_session() as session:
    notif = AssistNotification(
        conversation_id=str(conversation_id),
        payload=result_json,
    )
    session.add(notif)
    await session.flush()
    row_id = notif.id
    await session.commit()
    await pg_listener.notify(f"assist_{conversation_id}", str(row_id))
```

### Connection architecture
- `PostgresListener` uses ONE persistent `psycopg.AsyncConnection` in autocommit mode
- This is NOT from the SQLAlchemy pool — it's a separate long-lived connection
- `conninfo` comes from `DATABASE_URL` env var (same PostgreSQL instance)
- Initialized in FastAPI lifespan, stored as app state: `app.state.pg_listener`
- The listener loop runs `async for notify in conn.notifies()` — a psycopg3 built-in

### Test changes
- `tests/test_sse_hub.py` — rewrite to mock `PostgresListener.subscribe()` returning a
  pre-populated `asyncio.Queue`. Replace Redis pubsub mock entirely.
- `tests/test_assist_router_sse.py` — update SSE test to inject `PostgresListener` mock.
- `tests/test_assist_task.py` — replace Redis `publish` mock with `pg_listener.notify` mock +
  verify `AssistNotification` row is inserted before notify.
- `tests/test_webhook_receiver.py` — replace Redis `publish` mock with `pg_listener.notify` mock.

### Verification
```bash
cd fastapi && uv run pytest tests/test_sse_hub.py tests/test_assist_router_sse.py tests/test_assist_task.py tests/test_webhook_receiver.py -x -v
# Confirm no Redis pub/sub imports remain:
grep -n "publish\|subscribe\|redis" fastapi/services/sse_hub.py  # redis lines should be 0
```

### Rollback
Delete `services/pg_notify.py`, revert `sse_hub.py`, `tasks/assist.py`, `routers/webhooks.py`,
`routers/assist.py`, `main.py`.

### Commit message
```
feat(pubsub): migrate assist pub/sub from Redis to PostgreSQL LISTEN/NOTIFY

- services/pg_notify.py: new PostgresListener with asyncio.Queue fan-out
- sse_hub.py: event generator uses PostgresListener.subscribe()
- tasks/assist.py: INSERT assist_notification + pg_notify.notify()
- main.py: initialize/shutdown PostgresListener in lifespan
```

---

## Step 7: Replace Celery with Procrastinate

### Objective
Replace Celery task queue (requires Redis as broker) with Procrastinate (PostgreSQL-native).
After this step, `celery_app.py` is deleted and all task files use Procrastinate.

### Why this order
MUST run after ALL of Steps 1–6. All Redis data stores must already be migrated to PostgreSQL
before touching task files, because Procrastinate migration restructures every task file and
there is no safe partial state.

### Sub-step 7a: Install Procrastinate, create app definition

**Files modified:**
- `fastapi/pyproject.toml`:
  - Remove: `celery[redis]`
  - Add: `procrastinate[psycopg]>=3.0.0`
  - Remove from dev-dependencies: `fakeredis` (all tests already using aiosqlite by Step 6)

**Files created:**
- `fastapi/procrastinate_app.py` — replaces `celery_app.py`:

```python
from procrastinate import App, SyncPsycopgConnector
import os

app = App(
    connector=SyncPsycopgConnector(),
    import_paths=[
        "tasks.ingest",
        "tasks.extraction",
        "tasks.assist",
        "tasks.crm",
        "tasks.langflow",
        "tasks.cleanup",
    ],
)
```

**Apply Procrastinate schema:**
```bash
cd fastapi && uv run procrastinate --app=procrastinate_app.app schema --apply
```

### Sub-step 7b: Migrate each task file

For EACH task file, the migration pattern is:

```python
# Before:
from celery_app import celery

@celery.task(name="tasks.assist.generate_assist", queue="assist", bind=True)
def generate_assist(self, conversation_id: str, contact_id: str) -> None:
    asyncio.run(_run_assist(conversation_id, contact_id))

# After:
from procrastinate_app import app

@app.task(name="tasks.assist.generate_assist", queue="assist")
async def generate_assist(conversation_id: str, contact_id: str) -> None:
    await _run_assist(conversation_id, contact_id)
    # No asyncio.run() wrapper — Procrastinate is async-native
```

**Retry strategy change:**
```python
# Before: self.retry(exc=exc, countdown=60, max_retries=3)
# After (configure in decorator):
@app.task(
    name="...",
    retry=procrastinate.RetryStrategy(max_attempts=3, wait=60),
)
```

**Task dispatch change:**
```python
# Before: task.apply_async(args=[...], countdown=30)
# After: await task.defer_async(arg1=..., arg2=..., schedule_in={"seconds": 30})

# Before: celery.send_task("tasks.crm.enrich_crm_contact", args=[...], queue="crm")
# After: await enrich_crm_contact.defer_async(contact_id=..., conversation_id=...)
```

**Files modified per task:**

- `fastapi/tasks/ingest.py`:
  - `buffer_message_task` becomes `async def`, remove `asyncio.run()` wrapper
  - `trigger_extraction_task` becomes `async def`
  - Timer revocation: change `AsyncResult(task_id).revoke()` to `await job.cancel_async()`
    where `job` is fetched via `await app.job_manager.get_job(int(task_id))`
  - Store Procrastinate job ID (integer) in kv_cache instead of Celery UUID

- `fastapi/tasks/extraction.py`:
  - `extract_conversation` and `extract_voice_conversation` become `async def`
  - `celery.send_task("tasks.crm.enrich_crm_contact", ...)` becomes
    `await enrich_crm_contact.defer_async(...)`

- `fastapi/tasks/assist.py`:
  - `generate_assist` becomes `async def` directly (remove `asyncio.run(_run_assist(...))`)
  - Already uses async internally — this is a simplification

- `fastapi/tasks/crm.py`:
  - `enrich_crm_contact` becomes `async def`
  - Remove Redis client (dedup already on PostgreSQL since Step 2)

- `fastapi/tasks/langflow.py`:
  - `trigger_langflow_flow` becomes `async def`
  - Remove all Redis helper functions (correlation already on PostgreSQL since Step 4)

### Sub-step 7c: Update task dispatchers

**Files modified:**
- `fastapi/routers/webhooks.py`:
  - Replace `.delay(...)` calls with `await task_name.defer_async(...)`
  - Example: `buffer_message_task.delay(...)` → `await buffer_message_task.defer_async(...)`
- Check all other files dispatching Celery tasks with `grep -r "\.delay\|\.apply_async\|send_task" fastapi/`

### Sub-step 7d: Delete celery_app.py, update docker-compose.yml

**Files deleted:**
- `fastapi/celery_app.py`

**`docker-compose.yml`** changes:
- Remove services: `aictx-worker`, `aictx-assist-worker`, `aictx-crm-worker`
- Add new worker service:
```yaml
aictx-worker:
  build: ./fastapi
  command: >
    uv run procrastinate
    --app=procrastinate_app.app
    worker
    --queues=ingest,extraction,assist,crm,langflow
  environment:
    - DATABASE_URL=${DATABASE_URL}
  depends_on:
    - db
  # No redis dependency
```
- Remove `redis` service dependency from `aictx` and all worker services

**Test changes for sub-step 7d:**
- `tests/test_extraction.py` — replace Celery task mock with Procrastinate
  `InMemoryConnector` test fixture.
- `tests/test_assist_task.py` — replace Celery task mock with Procrastinate test fixture.
- `tests/test_webhook_ingest.py` — replace `task.delay()` mock with `task.defer_async()` mock.
- `tests/test_webhook_receiver.py` — replace `task.delay()` mock.
- `tests/test_crm_task.py` — replace Celery task mock.
- `tests/test_langflow_trigger.py` — replace Celery task mock.
- `tests/conftest.py` — remove all `fakeredis` fixtures (should already be removed by Step 6),
  add Procrastinate `InMemoryConnector` fixture:
  ```python
  @pytest.fixture
  async def procrastinate_app():
      from procrastinate import App, InMemoryConnector
      connector = InMemoryConnector()
      test_app = App(connector=connector)
      async with test_app.open_async():
          yield test_app
  ```
- `tests/test_models.py` — the `TestCeleryApp` class (5 tests: `test_celery_importable`,
  `test_celery_has_broker_configured`, `test_celery_has_ingest_queue_route`,
  `test_celery_has_extraction_queue_route`, `test_celery_task_serializer_is_json`,
  `test_celery_acks_late`) must be replaced with equivalent `TestProcrastinateApp` tests
  asserting: app is importable, queues are configured (ingest, extraction, assist, crm, langflow),
  connector is `PsycopgConnector` (or `SyncPsycopgConnector`).

### Verification
```bash
cd fastapi && uv run pytest -x -v
# Full test suite must pass
# Confirm celery is gone:
grep -r "celery\|redis" fastapi/ --include="*.py" -l  # should return only procrastinate_app.py (if any)
```

### Rollback
This is the highest-risk step. If it fails:
1. Revert all task files from version control
2. Restore `celery_app.py`
3. Restore `docker-compose.yml` Celery worker services
4. Note: Procrastinate schema migration is non-destructive (additive tables only)

### Commit message
```
feat(tasks): replace Celery with Procrastinate (PostgreSQL-native task queue)

- procrastinate_app.py: replaces celery_app.py
- All task files: async def replaces asyncio.run() wrappers
- Task dispatch: defer_async replaces delay/apply_async
- docker-compose.yml: single Procrastinate worker replaces 3 Celery workers
- test_models.py: TestProcrastinateApp replaces TestCeleryApp
```

---

## Step 8: Remove Redis Entirely

### Objective
Remove all Redis traces from the codebase and infrastructure. After this step,
`docker compose up` starts without any Redis service.

### Why this order
Must run after Step 7 (Celery — the last Redis consumer — is fully replaced).

### Files deleted
None (docker-compose changes are file modifications).

### Files modified
- `docker-compose.yml` — remove `redis` service definition and `./data/redis` volume
- `fastapi/pyproject.toml` — remove `redis>=5.0.0` from dependencies (already done in 7a);
  confirm `fakeredis` is not in dev-dependencies
- `aictx.env` (or `.env`) — remove `REDIS_URL` env var
- Any remaining files with Redis imports — found via grep below

### Verification
```bash
# All four must return ZERO files:
grep -r "redis" fastapi/ --include="*.py" -l
grep -r "REDIS_URL" . --include="*.py" --include="*.yml" --include="*.env" -l
grep -r "celery" fastapi/ --include="*.py" -l
grep -r "fakeredis" fastapi/ --include="*.py" -l

# Full test suite still passes:
cd fastapi && uv run pytest -x -v

# Docker compose starts cleanly (no Redis service):
docker compose config | grep -i redis  # should return empty
```

### Rollback
Revert `docker-compose.yml` and env files. Re-add `redis` and `celery[redis]` to
`pyproject.toml`. (At this point rollback is equivalent to undoing Step 7 as well.)

### Commit message
```
chore(infra): remove Redis service from docker-compose and dependencies

- docker-compose.yml: remove redis service and volume
- pyproject.toml: confirm redis/fakeredis fully removed
- .env: remove REDIS_URL variable
- Zero redis/celery/fakeredis imports in fastapi/
```

---

## Step 9: Add TTL Cleanup Periodic Task

### Objective
Expired rows in `kv_cache`, `webhook_dedup`, `langflow_correlation`, `langflow_result`, and
`assist_notification` accumulate over time. Add a Procrastinate periodic task to clean them up hourly.

### Why this order
Depends on Step 7 (Procrastinate must exist). Can run before or after Step 8.

### Files created
- `fastapi/tasks/cleanup.py`

### Files modified
- `fastapi/procrastinate_app.py` — add `"tasks.cleanup"` to `import_paths`

### Implementation details

**`fastapi/tasks/cleanup.py`**:

```python
from datetime import datetime, timezone
from sqlalchemy import delete
from procrastinate_app import app
from db.engine import async_session
from db.models import (
    KvCache, WebhookDedup, LangflowCorrelation, LangflowResult, AssistNotification,
)
from datetime import timedelta

@app.periodic(cron="0 * * * *")
@app.task(name="tasks.cleanup.purge_expired", queue="ingest")
async def purge_expired(timestamp: int) -> None:
    """Delete expired rows from all cache/dedup/correlation/notification tables."""
    async with async_session() as session:
        now = datetime.now(timezone.utc)
        cutoff_notif = now - timedelta(hours=1)

        await session.execute(delete(KvCache).where(KvCache.expires_at < now))
        await session.execute(delete(WebhookDedup).where(WebhookDedup.expires_at < now))
        await session.execute(
            delete(LangflowCorrelation).where(LangflowCorrelation.expires_at < now)
        )
        await session.execute(
            delete(LangflowResult).where(LangflowResult.expires_at < now)
        )
        await session.execute(
            delete(AssistNotification).where(AssistNotification.created_at < cutoff_notif)
        )
        await session.commit()
```

### Test changes
- `tests/test_cleanup.py` — NEW test file:
  - Fixture: seed expired and non-expired rows in each table
  - Test: call `purge_expired(timestamp=0)` directly
  - Assert: expired rows deleted, non-expired rows preserved across all 5 tables

### Verification
```bash
cd fastapi && uv run pytest tests/test_cleanup.py -x -v
```

### Commit message
```
feat(cleanup): add Procrastinate periodic task to purge expired cache rows

- tasks/cleanup.py: purge_expired runs hourly via Procrastinate cron
- Cleans kv_cache, webhook_dedup, langflow_correlation, langflow_result, assist_notification
- test_cleanup.py: verifies expired rows removed, live rows preserved
```

---

## Summary: Execution Order and Estimated Sessions

```
Step 0: DB migration (tables)           -- no dependencies, purely additive
    │
    ├──► Step 1: Conversation buffer   -- depends on Step 0 only       (~1 session)
    ├──► Step 2: Webhook dedup         -- depends on Step 0 only       (~1 session)
    ├──► Step 3: Assist cache          -- depends on Step 0 only       (~1 session)
    ├──► Step 4: Langflow correlation  -- depends on Step 0 only       (~1 session)
    │
    ├──► Step 5: Idle timer            -- after Step 1 (same file)     (~0.5 session)
    └──► Step 6: Assist pub/sub        -- after Steps 0+3              (~1.5 sessions)
    │
    └──► Step 7: Celery -> Procrastinate  -- after Steps 1-6           (~2-3 sessions)
             │
             └──► Step 8: Remove Redis   -- after Step 7              (~0.5 session)
                      │
                      └──► Step 9: TTL cleanup  -- after Step 7       (~0.5 session)
```

**Estimated total:** 9–11 sessions. Steps 1–4 can be parallelized across sessions.

---

## Risk Mitigation

- **Steps 1–6 are additive**: Redis code still works alongside new PostgreSQL code during transition.
  If a step fails in production, revert the one step without affecting others.
- **Each step can be merged and deployed independently**: No coordinated deployment required.
- **Step 5 must follow Step 1**: Both modify `ingest.py`. Merge them as one PR or sequence carefully.
- **Step 7 is the highest-risk step**: It touches every task file. Run full test suite before merging.
  If Procrastinate proves problematic, Steps 1–6 still eliminate 7 of 8 Redis use areas.
- **UNLOGGED tables**: Trade crash-safety for performance. Acceptable for ephemeral data
  (buffer, cache, dedup windows). `langflow_correlation` and `langflow_result` are regular tables
  because losing them on crash would break in-flight langflow requests.
- **`DELETE RETURNING` atomicity**: Conversation buffer drain uses `DELETE ... RETURNING` in a
  single statement. This is equivalent to Redis `LRANGE` + `DEL` pipeline — atomic at the
  statement level.
- **8KB NOTIFY limit**: Avoided by storing full payload in `assist_notification` table and
  sending only the row ID via NOTIFY.
- **psycopg3 vs SQLAlchemy**: LISTEN/NOTIFY requires a dedicated psycopg3 connection in autocommit
  mode — SQLAlchemy manages transactions and cannot expose raw notifications. This is expected
  and documented in psycopg3 docs.

---

## Testing Strategy

- **Steps 1–6**: Each step migrates affected test files from `fakeredis` to async SQLite
  (`aiosqlite`) in-memory DB. The `db_session` fixture in `conftest.py` is shared.
- **Step 6 (pub/sub)**: Cannot mock LISTEN/NOTIFY with SQLite. Use `unittest.mock.AsyncMock` to
  mock `PostgresListener.subscribe()` returning a pre-populated `asyncio.Queue`.
- **Step 7 (Procrastinate)**: Use `procrastinate.InMemoryConnector` for task dispatch tests.
  This is Procrastinate's official test connector — tasks are recorded in memory, not executed.
- **Integration tests** (if any use real LISTEN/NOTIFY): Require a real PostgreSQL instance.
  Mark with `@pytest.mark.integration` and skip in CI without `DATABASE_URL`.
- **`test_latency.py`**: Migrated in Step 1. The `latency_redis` fixture and `_seed_redis()`
  helper are replaced with `ConversationBuffer` DB seeding. The `test_no_redis_connection_leak`
  test is removed (no longer relevant post-migration) or replaced with a DB connection pool test.
- **`test_models.py` TestCeleryApp**: Migrated in Step 7d. The 5 Celery broker tests are
  replaced with equivalent Procrastinate configuration tests.
