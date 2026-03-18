# Milestones

## v2.0 Enterprise Foundation (Shipped: 2026-03-18)

**Phases completed:** 3 phases, 8 plans, 2 tasks

**Key accomplishments:**
- (none recorded)

---

## v1.3 UI/UX Redesign (Shipped: 2026-03-17)

**Phases completed:** 5 phases, 12 plans, 2 tasks

**Key accomplishments:**
- (none recorded)

---

## v1.2 Redis Elimination (Shipped: 2026-03-14)

**Phases:** 4 phases (14-17), 10 plans, 20 tasks
**Commits:** 44
**Files modified:** 86 (9,672 insertions, 2,187 deletions)
**Lines of code:** ~11.8K Python (fastapi/)
**Timeline:** 1 day (2026-03-14)
**Git range:** docs(14) → docs(phase-17)
**Requirements:** 18/18 satisfied

**Key accomplishments:**
1. PostgreSQL UNLOGGED tables replace all Redis data stores — conversation buffer, webhook dedup, assist cache, Langflow correlation, CRM dedup, idle timer all migrated with Alembic migrations
2. PostgresListener singleton replaces Redis pub/sub — asyncpg LISTEN/NOTIFY with asyncio.Queue fan-out delivers real-time SSE events to dashboard clients
3. Procrastinate replaces Celery as task queue — all 5 task files migrated to async Procrastinate tasks; single worker replaces 3 Celery workers in docker-compose
4. Zero Redis dependency in application stack — AST-validated zero redis/celery imports in production code, no REDIS_URL in env files
5. Periodic TTL cleanup Procrastinate task purges expired rows from all 5 UNLOGGED tables on hourly cron
6. Live E2E validated — webhook ingestion and SSE streaming confirmed working via curl against Docker stack with Procrastinate job visible in procrastinate_jobs table

**Delivered:** Complete Redis elimination from the aictx application stack — all caching, pub/sub, and task queue operations now use PostgreSQL exclusively, reducing infrastructure complexity from 2 data stores to 1.

**Known Tech Debt (3 items carried from v1.1):**
- trigger_langflow_flow task never dispatched from production code (migrated to Procrastinate, still not wired)
- contact_id: int annotations in tasks/assist.py and assist_service.py
- Langflow callback downstream dispatch deferred

**Infrastructure fixes discovered during deployment:**
- Dockerfile needed libpq5/libpq-dev for psycopg, celery_app.py COPY replaced with procrastinate_app.py
- docker-compose worker command: `python -m procrastinate` (CLI entrypoint fails in container)
- FastAPI lifespan must open Procrastinate app for defer_async() to work
- Redis service retained in docker-compose for Chatwoot dependency (outside aictx scope)

**Archives:**
- `milestones/v1.2-ROADMAP.md`
- `milestones/v1.2-REQUIREMENTS.md`

---

## v1.1 Platform-Agnostic Dashboard (Shipped: 2026-03-14)

**Phases:** 5 phases (9-13), 10 plans
**Commits:** 43
**Files modified:** 107 (11,915 insertions, 257 deletions)
**Lines of code:** ~105K (Python + TypeScript)
**Timeline:** 2 days (2026-03-12 → 2026-03-14)
**Git range:** feat(09-01) → feat(13-01)
**Requirements:** 14/14 satisfied

**Key accomplishments:**
1. Renamed Docker services to aictx/dashboard — platform identity established across all config files
2. Alembic initialized, conversation_id/contact_id migrated INTEGER→TEXT for platform-agnostic IDs
3. Generic webhook envelope schema + POST /api/v1/webhooks/ingest endpoint with Chatwoot adapter
4. Langflow webhook trigger + secured callback endpoint with Bearer token auth and correlation ID tracking
5. Standalone Next.js dashboard with conversation list, SSE assist panel, and agent/manager role navigation
6. Manager analytics with volume/sentiment charts (Recharts), 30s polling, and nginx proxy wiring

**Delivered:** Platform-agnostic customer intelligence dashboard — agents and managers use a standalone Next.js app to view conversations, receive AI-assisted context, and track analytics, decoupled from Chatwoot via a generic webhook schema.

**Known Tech Debt (7 items):**
- trigger_langflow_flow task exists but never dispatched from production code (Phase 10)
- contact_id: int annotations remain in tasks/assist.py and assist_service.py (Phase 10, deferred)
- Langflow callback downstream dispatch deferred — result stored but not acted upon (Phase 10)
- 6 human verification items pending for dashboard visual checks (Phase 11)
- TypeScript channel_history.conversation_id: number should be string (Phase 11)
- Nyquist validation partial across all 5 phases
- REQUIREMENTS.md coverage counter stale (Phase 13)

**Archives:**
- `milestones/v1.1-ROADMAP.md`
- `milestones/v1.1-REQUIREMENTS.md`
- `milestones/v1.1-MILESTONE-AUDIT.md`

---

## v1.0 MVP (Shipped: 2026-03-13)

**Phases:** 8 phases (1-8), 20 plans
**Commits:** 109
**Files modified:** 188 (32,613 insertions)
**Lines of code:** ~109K (Python, TypeScript, JS)
**Timeline:** 2 days (2026-03-12 → 2026-03-13)
**Git range:** feat(01-01) → feat(08-01)
**Requirements:** 19/19 satisfied

**Key accomplishments:**
1. Self-hosted Docker Compose stack with 8 services deployable from a single command
2. Omnichannel ingestion pipeline — Chatwoot webhooks with HMAC verification, Redis deduplication, and Gemini-powered extraction across chat, email, and voice
3. Real-time agent assist — Claude generates context cards, sentiment, suggested responses, and action prompts streamed via SSE (p95 < 3s)
4. Embedded Chatwoot sidebar widget (Next.js 15) with progressive rendering and graceful degradation
5. Background CRM enrichment writing extracted customer profiles to Twenty CRM via isolated Celery queue
6. 24-slide project proposal deck (PDF + HTML) with architecture diagrams, cost analysis, and ROI comparison

**Delivered:** AI-powered customer intelligence platform that gives support agents instant context, sentiment, suggested responses, and next-best-actions inside Chatwoot — powered by Gemini extraction and Claude reasoning.

**Known Tech Debt (6 items):**
- Unfilled date placeholder in setup guide (Phase 1)
- No authentication on /api/v1/assist/* endpoints (Phase 3, accepted scope decision)
- Chatwoot iframe hydration timing issue (Phase 4)
- Widget service missing depends_on in docker-compose.yml (Phase 4)
- Slide 24 placeholder text never authored (Phase 6)
- Nginx implicit SSE proxy_buffering (Phase 6)

**Archives:**
- `milestones/v1.0-ROADMAP.md`
- `milestones/v1.0-REQUIREMENTS.md`
- `milestones/v1.0-MILESTONE-AUDIT.md`

---

