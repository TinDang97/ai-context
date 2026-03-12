---
phase: 01-infrastructure
plan: 01
subsystem: infra
tags: [docker, docker-compose, fastapi, nginx, postgres, redis, chatwoot, langflow, uvicorn, pytest, pytest-asyncio, uv]

# Dependency graph
requires: []
provides:
  - Six-service Docker Compose stack (postgres, redis, chatwoot, chatwoot-sidekiq, langflow, fastapi, nginx) with health checks
  - FastAPI /health endpoint with pytest test scaffolding
  - Nginx reverse proxy routing to Chatwoot (/) and FastAPI (/api/, /spike/)
  - PostgreSQL multi-database init script (chatwoot_db, langflow_db, app_db)
  - Per-service .env.example files documenting all required variables
  - Makefile developer workflow (up, down, logs, reset, langflow-port, chatwoot-prepare, test)
affects: [02-hardening, 03-langflow, 04-widget, 05-crm]

# Tech tracking
tech-stack:
  added:
    - fastapi 0.135.x (Python web framework)
    - uvicorn 0.41.x with standard extras (ASGI server)
    - httpx 0.28.x (HTTP client for tests)
    - pytest 9.x + pytest-asyncio 1.x (async test runner)
    - uv (Python package manager)
    - postgres:16-alpine (shared database server)
    - redis:7-alpine (message broker / cache)
    - chatwoot/chatwoot:v4.4.0-ce (omnichannel platform)
    - langflowai/langflow:1.8.0 (AI orchestration)
    - nginx:1.25-alpine (reverse proxy gateway)
  patterns:
    - Docker Compose with service_healthy dependency ordering
    - bind mounts to ./data/ for persistent volumes
    - per-service env files with .example counterparts
    - Multi-stage Dockerfile with uv for Python builds
    - pytest-asyncio auto mode with ASGITransport for FastAPI testing

key-files:
  created:
    - docker-compose.yml
    - Makefile
    - nginx/nginx.conf
    - postgres/init-databases.sql
    - fastapi/main.py
    - fastapi/Dockerfile
    - fastapi/pyproject.toml
    - fastapi/tests/__init__.py
    - fastapi/tests/conftest.py
    - fastapi/tests/test_health.py
    - chatwoot.env.example
    - langflow.env.example
    - fastapi.env.example
    - postgres.env.example
  modified:
    - .gitignore

key-decisions:
  - "Langflow has no exposed ports and is not routed through Nginx — only FastAPI talks to it via internal Docker network"
  - "Nginx is the single external gateway — only container with port 80 exposed"
  - "PostgreSQL single shared instance with separate databases (chatwoot_db, langflow_db, app_db)"
  - "pytest-asyncio asyncio_mode=auto with ASGITransport pattern for FastAPI test client"

patterns-established:
  - "TDD pattern: write failing tests first, implement to pass, verify GREEN before commit"
  - "Per-service env files: {service}.env (gitignored) + {service}.env.example (committed)"
  - "Docker health checks on all services with depends_on: condition: service_healthy ordering"

requirements-completed: [INFRA-01]

# Metrics
duration: 3min
completed: 2026-03-12
---

# Phase 1 Plan 1: Infrastructure Stack Summary

**Six-service Docker Compose stack (postgres, redis, chatwoot, langflow, fastapi, nginx) with health-checked dependency ordering, FastAPI /health endpoint, and pytest-asyncio test scaffolding via uv**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-12T05:38:38Z
- **Completed:** 2026-03-12T05:41:46Z
- **Tasks:** 2 completed
- **Files modified:** 15

## Accomplishments

- Full Docker Compose stack definition: 6 services with health checks, `service_healthy` dependency ordering, isolated internal/proxy networks
- FastAPI /health endpoint returning `{"status": "healthy"}` with TDD — 2 tests written and passing
- Nginx reverse proxy routing: Chatwoot at `/`, FastAPI at `/api/` and `/spike/`, WebSocket upgrade headers for Chatwoot — Langflow deliberately excluded
- PostgreSQL init script creating 3 isolated databases; per-service .env.example files for all secrets
- Makefile developer workflow with 7 targets including socat-based `langflow-port` for internal-only Langflow UI access

## Task Commits

Each task was committed atomically:

1. **Task 1: FastAPI skeleton with health endpoint and test scaffolding** - `0788048` (feat, TDD)
2. **Task 2: Docker Compose stack, Nginx, PostgreSQL init, env files, Makefile** - `520192d` (feat)

**Plan metadata:** (docs commit follows)

_Note: Task 1 followed TDD pattern: RED (tests fail, no main.py) → GREEN (main.py implements /health) → verified passing_

## Files Created/Modified

- `docker-compose.yml` - Six-service stack with health checks and depends_on service_healthy ordering
- `Makefile` - Developer workflow: up, down, logs, reset, langflow-port, chatwoot-prepare, test
- `nginx/nginx.conf` - Reverse proxy to Chatwoot and FastAPI; no Langflow route; WebSocket headers
- `postgres/init-databases.sql` - Creates chatwoot_db, langflow_db, app_db
- `fastapi/main.py` - Minimal FastAPI app with GET /health endpoint
- `fastapi/Dockerfile` - Multi-stage python:3.12-slim build with uv, curl for health checks
- `fastapi/pyproject.toml` - Dependencies and pytest-asyncio auto mode config
- `fastapi/tests/conftest.py` - ASGITransport async client fixture
- `fastapi/tests/test_health.py` - test_health_returns_200, test_health_returns_json
- `chatwoot.env.example` - Chatwoot Rails/Postgres/Redis variables
- `langflow.env.example` - Langflow database URL, auth, secret key
- `fastapi.env.example` - Langflow API URL/key, database URL, Redis URL
- `postgres.env.example` - POSTGRES_USER, POSTGRES_PASSWORD
- `.gitignore` - Added data/, *.env, *.pyc entries

## Decisions Made

- Used `asyncio_mode = "auto"` in pytest config with `pytest-asyncio` (simpler than anyio backend approach)
- Langflow service has no `ports:` block and is absent from nginx.conf — network isolation as defense in depth
- `langflow-port` Makefile target uses `alpine/socat` container on `ai-context_internal` network for temporary port-forward access to Langflow UI
- Multi-stage Dockerfile: builder installs uv and syncs deps; final stage copies .venv from builder to minimize image size

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- `docker compose config` failed without actual .env files (only .env.example committed). Created temporary copies from examples for validation, confirmed valid. The .env files are gitignored per design — users copy from .example before `make up`.

## User Setup Required

Before running `make up`, copy env example files:
```bash
cp chatwoot.env.example chatwoot.env
cp langflow.env.example langflow.env
cp fastapi.env.example fastapi.env
cp postgres.env.example postgres.env
```
Then edit each file to replace all `CHANGEME_*` values with real secrets.

Run once after first `make up`:
```bash
make chatwoot-prepare
```

## Next Phase Readiness

- Full stack is defined and validated (`docker compose config` passes)
- FastAPI tests pass locally via `uv run pytest`
- All infrastructure files committed; data/ and *.env are gitignored
- Ready for Phase 1 Plan 2: Langflow hardening (CVE mitigations, API key enforcement, network isolation verification)
- Chatwoot Dashboard App iframe spike (Plan 3) can proceed once stack is running

---
*Phase: 01-infrastructure*
*Completed: 2026-03-12*
