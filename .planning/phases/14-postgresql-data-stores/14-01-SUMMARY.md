---
phase: 14-postgresql-data-stores
plan: 01
subsystem: database
tags: [postgresql, sqlalchemy, alembic, aiosqlite, redis-elimination, kv-cache, migration]

# Dependency graph
requires: []
provides:
  - 7 SQLAlchemy ORM models for Redis replacement tables (ConversationBuffer, ConversationMeta, KvCache, WebhookDedup, LangflowCorrelation, LangflowResult, AssistNotification)
  - Alembic migration 0002 creating all 7 tables with correct types and indexes
  - pg_cache service (cache_get, cache_set, cache_delete) over kv_cache table
  - db_session pytest fixture using aiosqlite in-memory engine for all subsequent tests
affects:
  - 14-02 (conversation buffer migration — depends on ConversationBuffer + ConversationMeta models)
  - 14-03 (webhook dedup — depends on WebhookDedup model)
  - 14-04 (assist cache — depends on KvCache model + pg_cache service)
  - 14-05 (langflow correlation — depends on LangflowCorrelation + LangflowResult models)
  - 14-06 (idle timer — depends on KvCache + pg_cache)
  - all subsequent plans that use db_session fixture

# Tech tracking
tech-stack:
  added:
    - aiosqlite (already in dev-deps, now exercised via db_session fixture)
    - SQLAlchemy event listeners for dialect-specific DDL stripping
  patterns:
    - Use JSON (not JSONB) in ORM models for SQLite/PostgreSQL portability; Alembic migration uses JSONB explicitly
    - Use raw op.execute() for UNLOGGED TABLE DDL in Alembic migrations (op.create_table silently drops UNLOGGED)
    - before_create/after_create event listeners on Base.metadata to strip+restore UNLOGGED prefix for non-PostgreSQL dialects
    - Cross-dialect upsert via DELETE+INSERT in same session (avoids dialect-specific INSERT ON CONFLICT syntax)
    - db_session fixture creates isolated aiosqlite in-memory engine per test, disposes after

key-files:
  created:
    - fastapi/db/migrations/versions/0002_redis_replacement_tables.py
    - fastapi/services/pg_cache.py
    - fastapi/tests/test_pg_cache.py
  modified:
    - fastapi/db/models.py
    - fastapi/tests/conftest.py
    - fastapi/tests/test_models.py

key-decisions:
  - "Use JSON not JSONB in ORM models — allows models to work with aiosqlite tests without dialect-specific code"
  - "UNLOGGED prefix handled via before/after_create event listeners that strip and restore the prefix list for non-PostgreSQL dialects"
  - "Cross-dialect upsert for cache_set uses DELETE+INSERT rather than INSERT ON CONFLICT to keep SQLite test compatibility"
  - "Alembic migration uses raw op.execute() for UNLOGGED tables because op.create_table silently drops the UNLOGGED keyword"

patterns-established:
  - "ORM portability pattern: use standard SQLAlchemy types (JSON, DateTime) in models; use dialect-specific types (JSONB, TIMESTAMPTZ) only in Alembic migrations"
  - "UNLOGGED DDL event pattern: Base.metadata before_create/after_create listeners strip+restore _prefixes for non-PostgreSQL dialects"
  - "db_session fixture: aiosqlite in-memory engine, creates all tables from Base.metadata, yields AsyncSession, disposes engine"

requirements-completed: [DSTORE-01, DSTORE-02, DSTORE-03, DSTORE-04, DSTORE-05, DSTORE-06]

# Metrics
duration: 4min
completed: 2026-03-14
---

# Phase 14 Plan 01: PostgreSQL Foundation for Redis Elimination Summary

**7 new SQLAlchemy ORM models, Alembic migration (UNLOGGED + regular tables), pg_cache service, and aiosqlite db_session test fixture — complete PostgreSQL foundation for all subsequent Redis elimination plans**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-14T06:15:34Z
- **Completed:** 2026-03-14T06:20:28Z
- **Tasks:** 2
- **Files modified:** 5 (2 created, 3 modified)

## Accomplishments

- Added 7 ORM models to `db/models.py`: ConversationBuffer, ConversationMeta, KvCache, WebhookDedup, LangflowCorrelation, LangflowResult, AssistNotification
- Created Alembic migration `0002_redis_replacement_tables.py` using raw `op.execute()` for UNLOGGED tables and `op.create_table()` for regular tables
- Created `pg_cache.py` service with cache_get/cache_set/cache_delete functions working over the kv_cache table with TTL support
- Added `db_session` pytest fixture to `conftest.py` using aiosqlite in-memory engine, available to all 14 subsequent plans
- 79 total tests pass (68 model + 11 pg_cache)

## Task Commits

1. **Task 1: ORM models and Alembic migration** - `eb3a257` (feat)
2. **Task 2: pg_cache service and db_session fixture** - `aad9bcd` (feat)

**Plan metadata:** _(see final commit below)_

## Files Created/Modified

- `fastapi/db/models.py` — 7 new ORM models, BigInteger import, UNLOGGED DDL event listeners
- `fastapi/db/migrations/versions/0002_redis_replacement_tables.py` — Alembic migration for all 7 tables
- `fastapi/services/pg_cache.py` — cache_get, cache_set, cache_delete over kv_cache
- `fastapi/tests/conftest.py` — db_session fixture using aiosqlite in-memory engine
- `fastapi/tests/test_models.py` — 37 new TDD tests for the 7 new ORM models
- `fastapi/tests/test_pg_cache.py` — 11 unit tests for pg_cache service (created)

## Decisions Made

- **JSON not JSONB in ORM:** Using SQLAlchemy's `JSON` type in ORM models (instead of `postgresql.JSONB`) keeps models portable across PostgreSQL and aiosqlite. The Alembic migration explicitly uses `JSONB` for PostgreSQL DDL. This pattern ensures unit tests never need a live PostgreSQL instance.

- **UNLOGGED via event listeners:** SQLite raises a syntax error on `CREATE UNLOGGED TABLE`. Rather than removing the semantically important `__table_args__ = {"prefixes": ["UNLOGGED"]}` from the model class, `before_create`/`after_create` event listeners on `Base.metadata` strip and restore `_prefixes` for non-PostgreSQL dialects. This preserves model introspection (test assertions, migration autogenerate) while making `Base.metadata.create_all` work on SQLite.

- **Cross-dialect upsert:** `cache_set` uses `DELETE + INSERT` in the same session flush rather than dialect-specific `INSERT ON CONFLICT DO UPDATE`. This trades a minor lock window for full SQLite compatibility. A future plan can switch to PostgreSQL-native upsert once aiosqlite tests are no longer needed.

- **Raw op.execute() for UNLOGGED migration:** Alembic's `op.create_table()` does not preserve non-standard SQL prefixes. Using `op.execute()` with raw SQL for the 5 UNLOGGED tables ensures the DDL matches the intended schema exactly.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] UNLOGGED prefix caused sqlite3.OperationalError in existing tests**
- **Found during:** Task 1 (GREEN phase — first test run after adding models)
- **Issue:** `__table_args__ = {"prefixes": ["UNLOGGED"]}` is passed to `Base.metadata.create_all`. SQLite raises `sqlite3.OperationalError: near "UNLOGGED": syntax error`. This broke existing tests that call `create_all` on aiosqlite (e.g., `test_failed_extraction_accepts_string_conversation_id`).
- **Fix:** Added `before_create`/`after_create` event listeners on `Base.metadata` in `models.py` that detect non-PostgreSQL dialects, clear `_prefixes` before DDL, and restore the list after. This is idempotent and transparent — the `__table_args__` dict retains `["UNLOGGED"]` for introspection tests.
- **Files modified:** `fastapi/db/models.py`
- **Verification:** All 68 model tests pass, including UNLOGGED assertion tests and the existing aiosqlite integration tests.
- **Committed in:** `eb3a257` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 — Bug fix)
**Impact on plan:** Fix was necessary for correctness — without it, adding UNLOGGED models would break all existing aiosqlite-based tests. No scope creep; the event-listener pattern is the idiomatic SQLAlchemy solution.

## Issues Encountered

None beyond the UNLOGGED/SQLite conflict documented above.

## User Setup Required

None — all changes are additive ORM + service code. `alembic upgrade head` must be run against a live PostgreSQL database before subsequent plans deploy. No env vars or external service configuration needed.

## Next Phase Readiness

- db_session fixture in conftest.py is available to all subsequent plans in Phase 14
- pg_cache service ready for Plans 14-03 (assist cache) and 14-06 (idle timer)
- ConversationBuffer + ConversationMeta models ready for Plan 14-02
- WebhookDedup model ready for Plan 14-03 webhook dedup
- LangflowCorrelation + LangflowResult models ready for Plan 14-05
- AssistNotification model ready for Phase 15 (pub/sub)

---
*Phase: 14-postgresql-data-stores*
*Completed: 2026-03-14*
