# Requirements: AI Context — v1.2 Redis Elimination

**Defined:** 2026-03-14
**Core Value:** An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — regardless of which omnichannel platform they use.

## v1.2 Requirements

Requirements for Redis elimination migration. Each maps to roadmap phases.

### Data Store Migration

- [x] **DSTORE-01**: Conversation buffer uses PostgreSQL UNLOGGED table instead of Redis LIST/HASH
- [x] **DSTORE-02**: Webhook deduplication uses PostgreSQL UPSERT instead of Redis SET NX
- [x] **DSTORE-03**: Assist cache (last result, summary, context card) uses PostgreSQL UNLOGGED table instead of Redis GET/SET
- [x] **DSTORE-04**: Langflow correlation and result storage uses PostgreSQL table instead of Redis key-value
- [x] **DSTORE-05**: CRM deduplication uses PostgreSQL instead of Redis
- [x] **DSTORE-06**: Idle timer task ID stored in PostgreSQL kv_cache instead of Redis

### Pub/Sub Migration

- [x] **PUBSUB-01**: Assist SSE streaming uses PostgreSQL LISTEN/NOTIFY instead of Redis PUBLISH/SUBSCRIBE
- [x] **PUBSUB-02**: PostgresListener class fans out notifications to multiple SSE clients via asyncio queues

### Task Queue Migration

- [x] **TQUEUE-01**: Procrastinate replaces Celery as task queue broker/backend (PostgreSQL-native, async-first)
- [x] **TQUEUE-02**: All 5 Celery task files migrated to Procrastinate task definitions
- [x] **TQUEUE-03**: Procrastinate worker replaces 3 Celery workers in docker-compose.yml

### Infrastructure Cleanup

- [x] **INFRA-01**: Redis service removed from docker-compose.yml
- [x] **INFRA-02**: All redis/celery Python dependencies removed from pyproject.toml
- [x] **INFRA-03**: Zero `import redis` or `import celery` statements in production code
- [x] **INFRA-04**: TTL cleanup periodic Procrastinate task purges expired rows from UNLOGGED tables

### Validation

- [x] **VALID-01**: Full test suite passes with zero Redis mocks (all PostgreSQL-backed)
- [x] **VALID-02**: End-to-end curl test: webhook ingestion triggers extraction and profile upsert
- [x] **VALID-03**: End-to-end curl test: assist SSE stream receives real-time updates via LISTEN/NOTIFY

## v2 Requirements

Deferred to future release. Not in current roadmap.

### Observability

- **OBS-01**: Procrastinate job dashboard for monitoring task health
- **OBS-02**: PostgreSQL connection pool metrics exposed via /health endpoint

### Performance

- **PERF-01**: Connection pooling tuning for LISTEN/NOTIFY under concurrent SSE load
- **PERF-02**: Benchmark UNLOGGED table cache latency vs Redis baseline

## Out of Scope

| Feature | Reason |
|---------|--------|
| Redis kept for Celery broker | Full elimination — Procrastinate replaces Celery entirely |
| RabbitMQ as alternative broker | PostgreSQL-only architecture is the goal |
| pg_cron for TTL cleanup | Procrastinate periodic task handles it, no pg_cron dependency |
| WebSocket replacement for SSE | SSE + LISTEN/NOTIFY sufficient, no architecture change |
| Multi-database sharding | Single PostgreSQL instance sufficient for self-hosted |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| DSTORE-01 | Phase 14 | Complete |
| DSTORE-02 | Phase 14 | Complete |
| DSTORE-03 | Phase 14 | Complete |
| DSTORE-04 | Phase 14 | Complete |
| DSTORE-05 | Phase 14 | Complete |
| DSTORE-06 | Phase 14 | Complete |
| PUBSUB-01 | Phase 15 | Complete |
| PUBSUB-02 | Phase 15 | Complete |
| TQUEUE-01 | Phase 16 | Complete |
| TQUEUE-02 | Phase 16 | Complete |
| TQUEUE-03 | Phase 16 | Complete |
| INFRA-01 | Phase 17 | Complete |
| INFRA-02 | Phase 17 | Complete |
| INFRA-03 | Phase 17 | Complete |
| INFRA-04 | Phase 17 | Complete |
| VALID-01 | Phase 17 | Complete |
| VALID-02 | Phase 17 | Complete |
| VALID-03 | Phase 17 | Complete |

**Coverage:**
- v1.2 requirements: 18 total
- Mapped to phases: 18
- Unmapped: 0

---
*Requirements defined: 2026-03-14*
*Last updated: 2026-03-14 after roadmap creation*
