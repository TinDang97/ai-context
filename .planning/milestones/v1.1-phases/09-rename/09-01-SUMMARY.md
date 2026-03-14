---
phase: 09-rename
plan: 01
subsystem: infra
tags: [docker-compose, nginx, rename, services]

# Dependency graph
requires: []
provides:
  - Docker service keys renamed from fastapi/widget to aictx/dashboard and workers
  - nginx upstreams renamed from fastapi_app/widget_app to aictx_app/dashboard_app
  - env_file references updated from fastapi.env to aictx.env across all services
  - fastapi.env.example renamed to aictx.env.example via git mv
  - Makefile exec target updated from fastapi to aictx
  - Both smoke-test scripts updated to exec aictx
  - Infrastructure test assertions reference aictx_app
affects: [10-webhook, 11-agent-workspace, 12-manager-analytics]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Service naming convention: aictx for FastAPI app, dashboard for Next.js widget"
    - "Upstream naming convention: {service}_app for nginx upstream blocks"

key-files:
  created:
    - aictx.env.example
  modified:
    - docker-compose.yml
    - nginx/nginx.conf
    - Makefile
    - scripts/smoke-test-stack.sh
    - fastapi/scripts/smoke-test-stack.sh
    - fastapi/tests/test_infrastructure.py

key-decisions:
  - "Directory names (fastapi/, widget/) are intentionally NOT renamed — only service-level identifiers changed"
  - "nginx /widget location path (URL, not service name) is intentionally kept unchanged"

patterns-established:
  - "Service naming: aictx prefix for all FastAPI-based services, dashboard for Next.js"
  - "Env file naming: matches service key (aictx.env, not fastapi.env)"

requirements-completed: [RENAME-01, RENAME-02]

# Metrics
duration: 2min
completed: 2026-03-13
---

# Phase 9 Plan 01: Rename Summary

**Docker service keys and nginx upstreams atomically renamed from fastapi/widget to aictx/dashboard, with all config files, smoke tests, and infra test assertions updated to match.**

## Performance

- **Duration:** 2 min
- **Started:** 2026-03-13T13:25:48Z
- **Completed:** 2026-03-13T13:27:52Z
- **Tasks:** 2
- **Files modified:** 7 (including 1 rename)

## Accomplishments
- All 5 Docker service keys renamed (fastapi->aictx, 3 workers, widget->dashboard)
- All 4 env_file references updated to aictx.env across compose services
- nginx upstreams renamed (fastapi_app->aictx_app, widget_app->dashboard_app) with 6 proxy_pass directives updated
- Both smoke-test-stack.sh scripts updated (root + fastapi/scripts/)
- Infrastructure test assertion updated to verify aictx_app (not fastapi_app)
- fastapi.env.example renamed to aictx.env.example via git mv

## Task Commits

Each task was committed atomically:

1. **Task 1: Rename all service references atomically** - `92e4144` (feat)
2. **Task 2: Validate infra tests pass with renamed services** - validation only, no file changes

**Plan metadata:** committed in final docs commit

## Files Created/Modified
- `docker-compose.yml` - All service keys and env_file references updated, nginx depends_on updated
- `nginx/nginx.conf` - Upstream blocks and all proxy_pass directives renamed
- `Makefile` - exec target updated from fastapi to aictx
- `scripts/smoke-test-stack.sh` - SERVICES array and exec targets updated
- `fastapi/scripts/smoke-test-stack.sh` - exec targets updated
- `fastapi/tests/test_infrastructure.py` - Assertion references aictx_app
- `aictx.env.example` - Renamed from fastapi.env.example (git mv)

## Decisions Made
- Directory names `fastapi/` and `widget/` intentionally kept unchanged — only service-level identifiers (Docker keys, nginx upstreams, exec targets) were renamed
- nginx `location /widget` URL path block was correctly kept unchanged (it's a URL path, not a service name)
- `fastapi/scripts/smoke-test-stack.sh` was already an untracked file before this plan — staged and committed alongside the changes as part of the atomic rename

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

**One manual step required.** The gitignored `fastapi.env` file must be renamed manually:

```bash
mv fastapi.env aictx.env
```

Run this in the project root before starting the stack. Docker Compose will look for `aictx.env` and fail to start `aictx`, `aictx-worker`, `aictx-assist-worker`, and `aictx-crm-worker` services if this rename is not done.

## Next Phase Readiness
- Rename complete — Phase 10 (webhook integration) and Phase 11 (agent workspace) can proceed with new service names
- Stack must be restarted with new service names: `docker compose down && docker compose up -d`
- Run `mv fastapi.env aictx.env` before restarting (gitignored, must be done manually)

---
*Phase: 09-rename*
*Completed: 2026-03-13*
