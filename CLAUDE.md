# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AI Context is a self-hosted customer intelligence platform. It extracts context from omnichannel conversations (chat, voice, email) and delivers real-time AI-powered assist to support agents and analytics to managers. Platform-agnostic — accepts webhooks from any omnichannel platform via a generic schema.

## Commands

### Backend (fastapi/)

```bash
cd fastapi
uv sync --dev                                    # Install deps
uv run uvicorn main:app --reload                 # Dev server (port 8000)
uv run ruff check .                              # Lint
uv run pytest tests/ -x -q                       # All tests
uv run pytest tests/test_auth.py -xvs            # Single file
uv run pytest tests/test_auth.py::test_name -xvs # Single test
uv run alembic upgrade head                      # Apply migrations
uv run alembic revision --autogenerate -m "msg"  # Create migration
```

### Frontend (widget/)

```bash
cd widget
pnpm install          # Install deps
pnpm dev              # Dev server (port 3000)
pnpm type-check       # TypeScript
pnpm lint             # ESLint
pnpm test             # Vitest
```

### Docker

```bash
make up       # Start all 14 services
make down     # Stop
make logs     # Follow logs
make reset    # Nuke volumes + restart
make test     # Run backend tests in container
```

### Quality gates (run before every commit)

- Backend: `uv run ruff check . && uv run pytest tests/ -x -q`
- Frontend: `pnpm type-check && pnpm lint && pnpm test`

## Architecture

### Monorepo Layout

- `fastapi/` — Python backend service ("aictx")
- `widget/` — Next.js 16 frontend dashboard
- `postgres/` — DB init scripts (databases, GoTrue roles, RBAC hook)
- `data/` — Docker volume mounts (gitignored)

### Backend Architecture (FastAPI)

**Entry point:** `fastapi/main.py` — lifespan starts structlog, validates settings (fail-fast), opens PostgresListener, opens Procrastinate.

**Routers** (`routers/`, prefix `/api/v1/`):
- `webhooks.py` — Chatwoot + generic webhook ingestion
- `assist.py` — Context card, SSE stream, refresh trigger
- `conversations.py` — Conversation CRUD with cursor pagination
- `analytics.py` — Manager volume/sentiment/escalation endpoints
- `langflow_callback.py` — Langflow async callback receiver

**Services** (`services/`): Business logic layer. Key ones:
- `sse_hub.py` — SSE event generator (subscribes to pg LISTEN/NOTIFY)
- `pg_notify.py` — PostgresListener singleton (asyncpg → asyncio.Queue fan-out)
- `pg_cache.py` — K-V cache on UNLOGGED PostgreSQL table
- `assist_service.py` — Tier inference, context assembly, assist pipeline
- `langflow_client.py` — HTTP to Langflow or direct Gemini fallback
- `webhook_adapter.py` — Chatwoot → GenericWebhookEvent translation

**Tasks** (`tasks/`, Procrastinate queues):
- `ingest` — buffer messages, trigger extraction after 300s idle
- `extraction` — Gemini/Langflow structured extraction → upsert profile
- `assist` — Langflow/Gemini assist → INSERT notification → pg_notify
- `crm` — Twenty CRM background enrichment
- `langflow` — Async callback handler

**Database** (`db/models.py`): SQLAlchemy 2.0 async. Regular tables for durable data (customer_profiles, user_roles, langflow_correlation). UNLOGGED tables for ephemeral data (kv_cache, conversation_buffer, webhook_dedup, assist_notification). UNLOGGED prefix is stripped for SQLite in tests.

**Auth** (`dependencies/auth.py`): Supabase GoTrue JWT (HS256). `get_required_user` enforces auth on endpoints. `require_manager` enforces RBAC. SSE uses cookie auth (`get_required_user_from_cookie`) — must be called inline before EventSourceResponse, NOT via Depends().

**Settings** (`dependencies/settings.py`): Pydantic BaseSettings. Required: `DATABASE_URL`, `CHATWOOT_WEBHOOK_SECRET`, `SUPABASE_JWT_SECRET`. Optional: `GOOGLE_API_KEY`, `LANGFLOW_API_URL`, `OLLAMA_EXTRACTION_URL`, `CORS_ORIGINS`.

### Frontend Architecture (Next.js 16 App Router)

**Routes** (`widget/app/`):
- `/login`, `/signup`, `/forgot-password`, `/mfa/enroll` — Auth pages
- `/dashboard` — Agent workspace (conversation list + assist panel)
- `/dashboard/manager` — Manager analytics (KPI strip, charts, escalations)

**Middleware** (`widget/middleware.ts`): Route protection via `getUser()` server-side validation. Redirects unauthenticated users to `/login`. Gates `/dashboard/manager` to manager/admin roles.

**Hooks** (`widget/hooks/`):
- `useAssistStream` — Core SSE integration. Fetches context card, opens EventSource, manages reconnect via Last-Event-ID, auto-triggers refresh on 10s timeout.
- `useConversationList`, `useAnalytics`, `useEscalations` — Data fetching hooks.

**Components** (`widget/components/`): shadcn/ui primitives in `ui/`. Domain components: AssistPanel, ContextCard, SentimentBadge, SuggestedResponses, NextBestActions, ConversationList, ManagerAnalytics.

**Auth** (`widget/lib/supabase/`): `@supabase/ssr` for server/client Supabase clients. Env: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`.

### Data Flow: Webhook → Assist → SSE

1. Webhook arrives → HMAC verify → dedup → adapt to GenericWebhookEvent
2. Procrastinate task: buffer message → idle timer (300s) → extract
3. Extraction: Gemini/Langflow → structured JSON → upsert CustomerProfile
4. Assist: query profile + buffer → Langflow/Gemini → AssistResponse
5. INSERT into assist_notification table → `pg_notify('assist_{conv_id}')`
6. PostgresListener fans out to SSE subscribers → EventSource yields update

### Pub/Sub

PostgreSQL LISTEN/NOTIFY (not Redis). Single asyncpg connection in PostgresListener fans out to asyncio.Queues per channel. Payloads stored in assist_notification table (bypasses 8KB NOTIFY limit).

### Infrastructure (docker-compose.yml)

14 services: postgres (pgvector:pg16), supabase-auth (GoTrue v2.184), aictx + aictx-worker (FastAPI + Procrastinate), dashboard (Next.js), traefik (v3.6 reverse proxy + auto-TLS), langflow, ollama, chatwoot + sidekiq, redis (Chatwoot only), loki + alloy + grafana.

### Testing

- **Backend:** pytest + pytest-asyncio. In-memory SQLite fixtures in `conftest.py`. `asyncio_mode = "auto"`.
- **Frontend:** Vitest + @testing-library/react + jsdom. Config in `vitest.config.mts`, setup in `vitest.setup.ts`.
- **Integration:** `test_latency.py` hits live Gemini (requires `GOOGLE_API_KEY`).

## Design Context

### Users

**Support Agents** use this dashboard during live conversations. They need to scan customer context, sentiment, and suggested responses instantly while under time pressure. The interface must reduce cognitive load, not add to it.

**Managers** use the analytics views to monitor team performance, sentiment trends, and escalations. They need trustworthy data presentation and clear hierarchy.

### Brand Personality

**Precise. Calm. Intelligent.** Think Linear, Vercel Dashboard, Raycast, Superhuman.

**Anti-references:** Generic SaaS admin templates, playful consumer apps, dense monitoring dashboards, bland enterprise software.

### Aesthetic Direction

oklch color system with indigo primary (hue 264), Inter for body text, Geist Mono for data, shadcn/ui primitives, full light/dark mode. 0.5rem base radius. Spacing scale --space-1 through --space-10. Full token reference in `.impeccable.md`.

### Design Principles

1. **Calm over clever** — Reduce cognitive load. No decorative flourishes. Animations only when they aid comprehension.
2. **Information hierarchy is everything** — Most important element unmistakable via size, weight, color.
3. **Density follows role** — Agent views spacious and scannable. Manager views denser but never cluttered.
4. **Semantic color, not decorative color** — Color = meaning (sentiment, priority, status). Never decoration alone.
5. **Consistent craft** — Alignment, spacing, weight, radius consistent across every view.
