---
phase: 02-ingestion-pipeline
plan: "01"
subsystem: ingestion-foundation
tags: [celery, sqlalchemy, hmac, redis, deduplication, models]
dependency_graph:
  requires: []
  provides:
    - CustomerProfile SQLAlchemy model (customer_profiles table)
    - FailedExtraction SQLAlchemy model (failed_extractions table)
    - async_engine + async_session factory
    - Celery app with Redis broker and ingest/extraction queues
    - verify_chatwoot_signature FastAPI dependency
    - is_duplicate Redis atomic dedup function
  affects:
    - fastapi/main.py (new packages importable)
    - fastapi.env.example (CHATWOOT_WEBHOOK_SECRET added)
tech_stack:
  added:
    - celery[redis]>=5.4.0
    - redis>=5.0.0
    - sqlalchemy[asyncio]>=2.0.36
    - asyncpg>=0.30.0
    - alembic>=1.14.0
    - google-genai>=0.8.0
    - pydantic>=2.9.0
    - fakeredis>=2.21.0 (dev)
    - aiosqlite>=0.20.0 (dev)
  patterns:
    - SQLAlchemy 2.0 DeclarativeBase with mapped_column/Mapped
    - Celery task_routes for queue separation
    - hmac.compare_digest for timing-safe signature verification
    - Redis SET NX EX for atomic idempotency
    - fakeredis.aioredis.FakeRedis for unit tests without real Redis
key_files:
  created:
    - fastapi/db/__init__.py
    - fastapi/db/engine.py
    - fastapi/db/models.py
    - fastapi/celery_app.py
    - fastapi/services/__init__.py
    - fastapi/services/hmac_verifier.py
    - fastapi/services/deduplication.py
    - fastapi/tasks/__init__.py
    - fastapi/routers/__init__.py
    - fastapi/tests/test_models.py
    - fastapi/tests/test_hmac_verifier.py
    - fastapi/tests/test_deduplication.py
  modified:
    - fastapi/pyproject.toml (9 new deps added)
    - fastapi/uv.lock (dependency lock updated)
    - fastapi/tests/conftest.py (redis_client + webhook_secret fixtures added)
    - fastapi.env.example (CHATWOOT_WEBHOOK_SECRET added)
decisions:
  - key: sqlite+aiosqlite default for test DB URL
    rationale: asyncpg requires a live PostgreSQL; sqlite+aiosqlite enables import-time engine creation in CI without a DB. Production always uses DATABASE_URL env var pointing to PostgreSQL+asyncpg.
  - key: aiosqlite added as dev dep
    rationale: SQLAlchemy async engine with sqlite:// dialect requires aiosqlite driver. Discovered during TDD GREEN phase (Rule 3 auto-fix).
  - key: TDD approach for both tasks
    rationale: RED-first commits ensure tests define the contract before implementation. All 37 new tests were committed as RED before implementation.
metrics:
  duration: "4 min"
  completed_date: "2026-03-12"
  tasks_completed: 2
  files_created: 12
  files_modified: 4
  tests_added: 37
  tests_total: 51
---

# Phase 2 Plan 1: Foundation Layer Summary

**One-liner:** HMAC-SHA256 Chatwoot signature verifier, Redis atomic deduplication, CustomerProfile/FailedExtraction SQLAlchemy 2.0 models, Celery app with ingest/extraction queues, and async PostgreSQL engine.

## What Was Built

### Task 1: Dependencies, DB Models, Celery App, Async Engine

Installed 9 production dependencies (celery, redis, sqlalchemy, asyncpg, alembic, google-genai, pydantic) and 3 dev deps (fakeredis, aiosqlite, as well as fakeredis already listed above).

Created `fastapi/db/models.py` with SQLAlchemy 2.0 DeclarativeBase:
- **CustomerProfile** — 13 fields: id, chatwoot_contact_id (unique+indexed), name, email, phone, sentiment, intent, issue_category, key_facts (JSON), channel_history (JSON), conversation_count (default=0), first_seen, last_seen
- **FailedExtraction** — 7 fields: id, conversation_id (indexed), contact_id, raw_text, error_message, channel, created_at

Created `fastapi/db/engine.py` with `async_engine` (sqlite+aiosqlite default for tests, postgresql+asyncpg in production) and `async_session` factory.

Created `fastapi/celery_app.py` with Redis broker, two task queues (ingest, extraction), task_acks_late=True, task_reject_on_worker_lost=True.

### Task 2: HMAC Verifier and Redis Deduplication

Created `fastapi/services/hmac_verifier.py`:
- `verify_chatwoot_signature` FastAPI dependency
- Reads raw body bytes before any JSON parsing
- Computes `sha256=HMAC-SHA256(secret, "{timestamp}.{raw_body}")`
- Uses `hmac.compare_digest()` for timing-safe comparison
- Raises `HTTPException(401)` on mismatch

Created `fastapi/services/deduplication.py`:
- `is_duplicate(redis_client, event_id) -> bool`
- Key format: `webhook:dedup:{event_id}`
- Atomic `SET NX EX 86400` (24h TTL)
- Returns `False` (new event) or `True` (duplicate)

## Tests

| File | Tests | Coverage |
|------|-------|----------|
| test_models.py | 25 | Models, engine, celery config |
| test_hmac_verifier.py | 6 | Valid/invalid signature, tampered body, timing safety |
| test_deduplication.py | 6 | New/duplicate events, key format, TTL |

All 51 tests pass (37 new + 14 pre-existing).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Added aiosqlite dev dependency**
- **Found during:** Task 1 TDD GREEN phase
- **Issue:** `db/engine.py` uses `sqlite+aiosqlite:///./test.db` as the default DATABASE_URL for test environments. SQLAlchemy's async sqlite dialect requires the `aiosqlite` package, which was not in `pyproject.toml`.
- **Fix:** `uv add --dev "aiosqlite>=0.20.0"` — dev dep since production always uses asyncpg with PostgreSQL.
- **Files modified:** `fastapi/pyproject.toml`, `fastapi/uv.lock`
- **Commit:** 04ba84a (included in Task 1 GREEN commit)

## Self-Check: PASSED

Files created:
- fastapi/db/models.py: FOUND
- fastapi/db/engine.py: FOUND
- fastapi/celery_app.py: FOUND
- fastapi/services/hmac_verifier.py: FOUND
- fastapi/services/deduplication.py: FOUND
- fastapi/tests/test_models.py: FOUND
- fastapi/tests/test_hmac_verifier.py: FOUND
- fastapi/tests/test_deduplication.py: FOUND

Commits:
- 40e90d0: test(02-01) RED tests for models/engine/celery — FOUND
- 04ba84a: feat(02-01) GREEN models/engine/celery — FOUND
- 9d5b2d5: test(02-01) RED tests for HMAC/dedup — FOUND
- fe0616b: feat(02-01) GREEN HMAC verifier and deduplication — FOUND
