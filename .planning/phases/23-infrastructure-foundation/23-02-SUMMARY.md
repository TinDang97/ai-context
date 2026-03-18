---
phase: 23-infrastructure-foundation
plan: 02
subsystem: observability
tags: [structlog, loki, alloy, grafana, docker-compose, json-logging, log-aggregation, contextvars, x-request-id]

# Dependency graph
requires:
  - "23-01: structlog + asgi-correlation-id installed; CorrelationIdMiddleware binds request_id to contextvars"
provides:
  - "structlog configured with JSONRenderer, merge_contextvars processor, ISO 8601 timestamps in logging_config.py"
  - "configure_logging() called at FastAPI lifespan startup before all other initialization"
  - "Loki single-binary mode config (auth_enabled: false, tsdb store, filesystem storage)"
  - "Grafana Alloy HCL config collecting all Docker container stdout/stderr via loki.source.docker"
  - "Grafana auto-provisioned Loki datasource (type: loki, isDefault: true)"
  - "Loki, Alloy, Grafana services in docker-compose.yml with healthchecks and named volumes"
  - "Grafana routed via Traefik at /grafana path"
  - "18 passing infrastructure + logging tests"
affects:
  - "23-03: log output available for CI test assertions; structured logging foundation in place"
  - "24-auth: all authentication log events will include request_id for end-to-end tracing"
  - "production: all Docker container logs aggregated in Grafana within 30s of emission"

# Tech tracking
tech-stack:
  added:
    - "grafana/loki:3.6.7 — log aggregation, single-binary mode"
    - "grafana/alloy:latest — Docker log collection (official Promtail replacement)"
    - "grafana/grafana:12.4.0 — log search and filtering UI"
  patterns:
    - "structlog configure() called once in lifespan; merge_contextvars processor propagates request_id from asgi-correlation-id"
    - "PrintLoggerFactory used (not stdlib) — add_logger_name processor removed (PrintLogger has no .name attribute)"
    - "force=True in logging.basicConfig — ensures reconfiguration even if root logger already has handlers"
    - "Alloy HCL: discovery.docker -> discovery.relabel -> loki.source.docker -> loki.write pipeline"
    - "Loki volume config: config YAML tracked in git; runtime data dirs (chunks, rules, index) gitignored"
    - "Grafana routed through Traefik with PathPrefix /grafana + sec-headers@docker middleware"

key-files:
  created:
    - "fastapi/logging_config.py — configure_logging() with structlog JSONRenderer, merge_contextvars, TimeStamper(fmt='iso'), force=True stdlib redirect"
    - "fastapi/tests/test_logging.py — 3 unit tests: JSON output shape, request_id contextvars, stdlib compatibility"
    - "alloy/config.alloy — Alloy HCL: discovery.docker, discovery.relabel (container/service labels), loki.source.docker, loki.write to http://loki:3100"
    - "data/loki/loki-config.yaml — Loki single-binary config: auth_enabled=false, tsdb store, 168h sample age limit"
    - "data/grafana/provisioning/datasources/loki.yaml — auto-provisioned Loki datasource"
  modified:
    - "fastapi/main.py — from logging_config import configure_logging; configure_logging() as first statement in lifespan"
    - "docker-compose.yml — loki, alloy, grafana services added; loki-data, alloy-data, grafana-data named volumes added"
    - "fastapi/tests/test_infrastructure.py — 6 observability tests appended: loki/alloy/grafana service checks, alloy HCL content, loki config content, grafana datasource content"
    - ".gitignore — replaced data/ blanket ignore with targeted ignores for runtime data dirs; config YAML files now tracked"

key-decisions:
  - "drop add_logger_name processor — PrintLoggerFactory produces PrintLogger with no .name attribute; logger name omitted from output (structlog native loggers don't have stdlib names)"
  - "force=True in logging.basicConfig — prevents no-op when called multiple times (e.g., in test suite where configure_logging() is called per test)"
  - ".gitignore updated to track config files — data/ was blanket-ignored for runtime data; loki-config.yaml and grafana datasource YAML are config (not data) and must be version-controlled"
  - "Grafana routed via Traefik /grafana path — consistent with Traefik label pattern established in 23-01; all internal services (Loki, Alloy) not externally routed"
  - "alloy-data named volume (not bind mount) — Alloy positions file persisted in Docker volume; avoids permission issues on Linux hosts"

requirements-completed: [OBS-01, OBS-02, OBS-03]

# Metrics
duration: 4min
completed: 2026-03-18
---

# Phase 23 Plan 02: Observability Stack Summary

**structlog JSON logging with request_id via contextvars, Grafana Alloy collecting all Docker container logs into Loki, Grafana auto-provisioned with Loki as default datasource**

## Performance

- **Duration:** ~4 min
- **Started:** 2026-03-18T01:45:16Z
- **Completed:** 2026-03-18T01:49:38Z
- **Tasks:** 2
- **Files modified:** 7 (created: 5, modified: 2)

## Accomplishments

- Created `fastapi/logging_config.py` with `configure_logging()`: structlog processor pipeline with `merge_contextvars` (request_id from asgi-correlation-id), `add_log_level`, `TimeStamper(fmt="iso")`, and `JSONRenderer` — produces `{"event":..., "level":..., "timestamp":..., "request_id":...}` JSON lines
- Integrated `configure_logging()` as first call in FastAPI lifespan — all uvicorn/SQLAlchemy/httpx logs are structured JSON from process start
- Created `alloy/config.alloy`: Alloy HCL pipeline — `discovery.docker` discovers all containers, `discovery.relabel` adds `container` and `service` labels, `loki.source.docker` collects stdout/stderr, `loki.write` pushes to `http://loki:3100/loki/api/v1/push`
- Created `data/loki/loki-config.yaml`: Loki single-binary mode with auth disabled, tsdb store, filesystem storage, 168h reject-old-samples limit
- Created `data/grafana/provisioning/datasources/loki.yaml`: Grafana auto-provisions Loki datasource as default on startup — no manual configuration required
- Added loki, alloy, grafana services to `docker-compose.yml` with proper healthchecks, named volumes, and Grafana Traefik routing at `/grafana`
- Wrote 3 structlog unit tests (JSON shape, request_id propagation, stdlib compat) and 6 infrastructure tests (service existence, config file content validation)
- Updated `.gitignore` to track config YAML files while ignoring runtime data directories

## Task Commits

Each task was committed atomically:

1. **Task 1: Configure structlog JSON logging** - `2a9f638` (feat)
2. **Task 2: Add Loki + Alloy + Grafana to docker-compose** - `6baf3e9` (feat)

**Plan metadata:** _(final docs commit — see below)_

## Files Created/Modified

- `fastapi/logging_config.py` — structlog configure() with JSONRenderer, merge_contextvars, force=True stdlib redirect (new)
- `fastapi/main.py` — configure_logging() called first in lifespan
- `fastapi/tests/test_logging.py` — 3 structlog unit tests (new)
- `fastapi/tests/test_infrastructure.py` — 6 observability infrastructure tests appended
- `alloy/config.alloy` — Alloy HCL config for Docker log collection (new)
- `data/loki/loki-config.yaml` — Loki single-binary config (new)
- `data/grafana/provisioning/datasources/loki.yaml` — Grafana Loki datasource (new)
- `docker-compose.yml` — loki, alloy, grafana services + named volumes
- `.gitignore` — targeted runtime data ignores (replaces blanket data/)

## Decisions Made

- Dropped `add_logger_name` processor — `structlog.PrintLoggerFactory` produces `PrintLogger` objects that have no `.name` attribute; `add_logger_name` raises `AttributeError` at runtime. Logger name is omitted from JSON output. Native structlog loggers don't use stdlib naming conventions.
- Added `force=True` to `logging.basicConfig` — Python's `basicConfig` is a no-op when the root logger already has handlers. Without `force=True`, calling `configure_logging()` a second time (e.g., in repeated test calls) leaves stale handlers. `force=True` ensures deterministic behavior on every call.
- Updated `.gitignore` from blanket `data/` ignore to targeted runtime data directory ignores — `data/loki/loki-config.yaml` and `data/grafana/provisioning/**` are configuration artifacts that must be version-controlled. Runtime data (chunks, rules, index, postgres, redis) remains ignored.
- Grafana routed through Traefik at `/grafana` with sec-headers middleware — consistent with Traefik label pattern from 23-01; maintains single ingress point for all external traffic.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Removed `add_logger_name` processor — incompatible with PrintLoggerFactory**
- **Found during:** Task 1 GREEN phase
- **Issue:** `structlog.stdlib.add_logger_name` processor reads `logger.name` attribute but `structlog.PrintLogger` (created by `PrintLoggerFactory`) has no `.name` attribute — raises `AttributeError: 'PrintLogger' object has no attribute 'name'`
- **Fix:** Removed `structlog.stdlib.add_logger_name` from processor pipeline. Logger name field omitted from JSON output (not required by any acceptance criteria).
- **Files modified:** `fastapi/logging_config.py`
- **Commit:** `2a9f638`

**2. [Rule 1 - Bug] Added `force=True` to `logging.basicConfig`**
- **Found during:** Task 1 GREEN phase (third test failure)
- **Issue:** `logging.basicConfig` is a no-op if the root logger already has handlers. When three tests call `configure_logging()` in sequence, the second and third calls skip the stdlib handler setup. The third test (`test_stdlib_logging_json_output`) found empty captured output because no handler was attached.
- **Fix:** Added `force=True` parameter to `logging.basicConfig` call to ensure reconfiguration on every invocation.
- **Files modified:** `fastapi/logging_config.py`
- **Commit:** `2a9f638`

**3. [Rule 3 - Blocking] Updated `.gitignore` to allow tracking config files in data/**
- **Found during:** Task 2 commit phase
- **Issue:** The blanket `data/` entry in `.gitignore` prevented staging `data/loki/loki-config.yaml` and `data/grafana/provisioning/datasources/loki.yaml` — git refused with "paths are ignored by .gitignore"
- **Fix:** Replaced `data/` with targeted runtime data subdirectory ignores (`data/postgres/`, `data/redis/`, `data/langflow/`, `data/ollama/`, `data/alloy/`, `data/loki/chunks/`, `data/loki/rules/`, `data/loki/index/`, `data/loki/cache/`, `data/grafana/data/`). Config YAML files in `data/loki/` and `data/grafana/provisioning/` are now tracked.
- **Files modified:** `.gitignore`
- **Commit:** `6baf3e9`

## Self-Check

Files created/modified verification:
- [x] `fastapi/logging_config.py` — FOUND
- [x] `fastapi/tests/test_logging.py` — FOUND
- [x] `alloy/config.alloy` — FOUND
- [x] `data/loki/loki-config.yaml` — FOUND
- [x] `data/grafana/provisioning/datasources/loki.yaml` — FOUND
- [x] 18 tests passing (`uv run pytest tests/test_logging.py tests/test_infrastructure.py`)

Commits verified:
- [x] `2a9f638` — Task 1 feat commit
- [x] `6baf3e9` — Task 2 feat commit

## Self-Check: PASSED

---
*Phase: 23-infrastructure-foundation*
*Completed: 2026-03-18*
