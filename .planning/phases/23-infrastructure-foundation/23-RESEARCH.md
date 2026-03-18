# Phase 23: Infrastructure Foundation - Research

**Researched:** 2026-03-18
**Domain:** Traefik v3, structlog, Loki + Alloy, Grafana, GitHub Actions, Pydantic BaseSettings, cursor pagination, error envelopes, typography
**Confidence:** HIGH (all major decisions verified against official docs or current community sources)

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| INFRA-01 | Traefik replaces Nginx as reverse proxy with equivalent routing | Routing equivalence map in Architecture Patterns section; Docker label syntax verified |
| INFRA-02 | Auto-TLS via Let's Encrypt (ACME) with certificate auto-renewal | Traefik ACME config with httpChallenge verified from official docs |
| INFRA-03 | Security headers (CSP, HSTS, X-Frame-Options, X-Content-Type-Options) on all responses | Traefik headers middleware label syntax documented in Code Examples |
| INFRA-04 | CORS middleware with explicit origin allowlist in FastAPI | FastAPI CORSMiddleware pattern with env-var allowlist documented |
| INFRA-05 | X-Request-ID propagated across all log entries for correlation | asgi-correlation-id + structlog contextvars integration documented |
| OBS-01 | FastAPI structured JSON logging via structlog | structlog configuration pattern with contextvars processor documented |
| OBS-02 | Loki + Alloy log aggregation for all Docker containers | loki.source.docker HCL config with discovery.docker verified from official Grafana docs |
| OBS-03 | Grafana dashboard for log search and filtering | Grafana Loki datasource + LogQL query patterns documented |
| CICD-01 | GitHub Actions: lint + type-check + test on pull request | Full workflow with pytest + uv + vitest + pnpm documented |
| CICD-02 | GitHub Actions: Docker image build + push to GHCR on merge | docker/build-push-action with GITHUB_TOKEN to GHCR documented |
| API-01 | Pydantic BaseSettings validates all required env vars at startup (fail-fast) | pydantic-settings v2 pattern with model_validator documented |
| API-02 | Cursor-based pagination on /api/v1/conversations endpoint | Keyset cursor pagination with opaque base64 token documented |
| API-03 | Standardized error response envelope with error codes on all endpoints | Custom exception_handler pattern with ErrorEnvelope model documented |
| DESIGN-01 | Dashboard typography switched to clean, readable font optimized for extended agent work sessions | Inter font replacement for Geist Sans via next/font/google documented |
</phase_requirements>

---

## Summary

Phase 23 is an infrastructure foundation layer added on top of a working v1.3 platform. The platform currently runs 9 Docker containers with Nginx as reverse proxy, no HTTPS, no structured logging, no CI/CD, and env vars validated only at runtime. This phase delivers 14 requirements across 3 plans with zero auth behavior change — all existing endpoints must work identically before and after.

The work divides cleanly: Plan 23-01 swaps Nginx for Traefik (routing equivalence + TLS + security headers + CORS + X-Request-ID). Plan 23-02 adds the observability stack (structlog in FastAPI, Loki + Alloy for Docker log collection, Grafana dashboard). Plan 23-03 adds the CI/CD pipeline and three API improvements (BaseSettings, cursor pagination, error envelope) plus the typography update.

The single highest-risk item is Traefik + SSE: the existing `/api/v1/assist/{id}/stream` endpoint uses sse-starlette and has no buffering disabled configuration. Traefik does NOT buffer by default for chunked transfer encoding (SSE) — this is verified correct behavior. The risk is the Nginx `proxy_read_timeout 86400` on Chatwoot WebSocket: Traefik must be configured with equivalent timeout for WebSocket connections on the root route. All other routing is straightforward path prefix mapping.

**Primary recommendation:** Execute plans in order (23-01 → 23-02 → 23-03), verify each plan's routing/logging/test gate before starting the next. Traefik routing smoke tests must pass before adding observability. Never merge 23-01 to main without a verified SSE stream test.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| traefik | v3.6 (`traefik:v3.6`) | Reverse proxy, TLS, security headers, routing | Built-in ACME, Docker label routing, composable middleware; rate limiting built-in without plugin |
| structlog | 25.5.0 | Structured JSON logging | Native asyncio support, OTel trace ID injection, processor pipeline for PII redaction |
| grafana/alloy | v1.x latest (`grafana/alloy:latest`) | Docker log collection + OTel collector | Official Promtail replacement; HCL config; loki.source.docker component handles all containers |
| grafana/loki | 3.6.7 (`grafana/loki:3.6.7`) | Log aggregation | Indexes labels only — 200MB RAM vs ELK's 1-4GB; push model fits Docker stdout |
| grafana/grafana | 12.4.0 (`grafana/grafana:12.4.0`) | Log + metrics dashboard | Single UI for Loki and Prometheus datasources |
| asgi-correlation-id | latest | X-Request-ID middleware for FastAPI/Starlette | Generates/reads request correlation IDs, binds to structlog context automatically |
| pydantic-settings | 2.x (included with pydantic v2) | BaseSettings for env var validation | Fail-fast at startup; reads from env + .env file; type-coercion |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| Inter (next/font/google) | system | Dashboard typography | Replace Geist Sans for improved readability in extended agent sessions |
| prometheus-fastapi-instrumentator | 7.x | FastAPI /metrics endpoint | Auto-instruments all routes; needed if Prometheus is added (v2.1 scope) |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Traefik v3 | Caddy | Caddy has no built-in rate limiting; requires custom Docker build with caddy-ratelimit plugin |
| Alloy | Promtail | Promtail deprecated by Grafana Labs 2024; Alloy is the official replacement |
| asgi-correlation-id | Custom middleware | asgi-correlation-id handles UUID generation, header reading, and contextvars binding in one line |
| Inter | Geist Sans (keep) | Geist Sans is optimized for Vercel marketing; Inter is designed for screen readability at UI density |
| pydantic-settings BaseSettings | Custom validator | BaseSettings integrates with existing pydantic models, reads .env, zero boilerplate |

**Installation (new dependencies for Phase 23):**
```bash
# Python — from fastapi/ directory
uv add structlog asgi-correlation-id pydantic-settings

# Node — typography only (Inter is from next/font/google, no npm package needed)
# No new npm packages required for Plan 23-03
```

---

## Architecture Patterns

### Recommended Project Structure

New files/directories for Phase 23:

```
.github/
└── workflows/
    └── ci.yml                    # CICD-01 + CICD-02

fastapi/
├── logging_config.py             # OBS-01 — structlog configuration
├── dependencies/
│   └── settings.py               # API-01 — Pydantic BaseSettings
├── middleware/
│   └── correlation.py            # INFRA-05 — X-Request-ID binding (or via asgi-correlation-id)
└── routers/
    └── conversations.py          # API-02 — cursor pagination added to list endpoint

data/
├── loki/                         # OBS-02 — Loki storage volume
├── grafana/                      # OBS-03 — Grafana provisioning + data
└── alloy/                        # OBS-02 — Alloy positions file

alloy/
└── config.alloy                  # OBS-02 — Alloy HCL configuration

docker-compose.yml                # INFRA-01 — Traefik replaces Nginx; Loki+Alloy+Grafana added
```

### Pattern 1: Traefik Docker Label Routing

**What:** Docker labels on each service replace nginx.conf. Traefik reads labels at runtime.
**When to use:** Every service that needs to be routable through Traefik.

```yaml
# Traefik service definition (replaces nginx container)
traefik:
  image: traefik:v3.6
  command:
    - --api.dashboard=true
    - --api.insecure=false
    - --providers.docker=true
    - --providers.docker.exposedbydefault=false
    - --entrypoints.web.address=:80
    - --entrypoints.websecure.address=:443
    - --entrypoints.web.http.redirections.entrypoint.to=websecure
    - --entrypoints.web.http.redirections.entrypoint.scheme=https
    - --certificatesresolvers.letsencrypt.acme.httpchallenge=true
    - --certificatesresolvers.letsencrypt.acme.httpchallenge.entrypoint=web
    - --certificatesresolvers.letsencrypt.acme.email=${ACME_EMAIL}
    - --certificatesresolvers.letsencrypt.acme.storage=/letsencrypt/acme.json
    - --log.level=INFO
  volumes:
    - /var/run/docker.sock:/var/run/docker.sock:ro
    - letsencrypt:/letsencrypt
  ports:
    - "80:80"
    - "443:443"
  networks:
    - proxy
  restart: unless-stopped
```

```yaml
# FastAPI service — labels define routing
aictx:
  labels:
    - "traefik.enable=true"
    - "traefik.http.routers.aictx.rule=Host(`${DOMAIN}`) && (PathPrefix(`/api`) || PathPrefix(`/health`) || PathPrefix(`/spike`))"
    - "traefik.http.routers.aictx.entrypoints=websecure"
    - "traefik.http.routers.aictx.tls.certresolver=letsencrypt"
    - "traefik.http.routers.aictx.middlewares=sec-headers@docker,cors-headers@docker"
    - "traefik.http.services.aictx.loadbalancer.server.port=8000"
```

**Nginx-to-Traefik routing equivalence (from nginx.conf):**

| Nginx location | Traefik label rule | Target port |
|---------------|-------------------|-------------|
| `/health`, `/api/v1/assist/`, `/api/v1/webhooks/`, `/api/v1/conversations`, `/api/v1/analytics`, `/api/v1/health`, `/spike/` | `PathPrefix('/api') \|\| PathPrefix('/health') \|\| PathPrefix('/spike')` | aictx:8000 |
| `/widget/` (with rewrite stripping `/widget` prefix) | `PathPrefix('/widget') \|\| PathPrefix('/dashboard') \|\| PathPrefix('/_next')` | dashboard:3000 |
| `/dashboard`, `/_next/` | Same router as above | dashboard:3000 |
| `/` (WebSocket Chatwoot) | Catch-all with priority 0 | chatwoot:3000 |

**Critical Chatwoot WebSocket labels:**
```yaml
chatwoot:
  labels:
    - "traefik.enable=true"
    - "traefik.http.routers.chatwoot.rule=Host(`${DOMAIN}`)"
    - "traefik.http.routers.chatwoot.priority=1"
    - "traefik.http.routers.chatwoot.entrypoints=websecure"
    - "traefik.http.routers.chatwoot.tls.certresolver=letsencrypt"
    - "traefik.http.services.chatwoot.loadbalancer.server.port=3000"
    # WebSocket: Traefik handles upgrades automatically for HTTP/1.1 — no special label required
```

**Widget path prefix strip (replaces Nginx rewrite):**
```yaml
dashboard:
  labels:
    - "traefik.enable=true"
    - "traefik.http.routers.dashboard.rule=Host(`${DOMAIN}`) && (PathPrefix(`/widget`) || PathPrefix(`/dashboard`) || PathPrefix(`/_next`))"
    - "traefik.http.routers.dashboard.entrypoints=websecure"
    - "traefik.http.routers.dashboard.tls.certresolver=letsencrypt"
    - "traefik.http.routers.dashboard.middlewares=strip-widget@docker,sec-headers@docker"
    - "traefik.http.services.dashboard.loadbalancer.server.port=3000"
    - "traefik.http.middlewares.strip-widget.stripprefixregex.regex=/widget"
```

### Pattern 2: Security Headers Middleware

**What:** Reusable Traefik middleware defined once, applied to all routers.

```yaml
# Define on traefik service or any service with traefik.enable=true
labels:
  - "traefik.http.middlewares.sec-headers.headers.contentTypeNosniff=true"
  - "traefik.http.middlewares.sec-headers.headers.browserXssFilter=true"
  - "traefik.http.middlewares.sec-headers.headers.forceSTSHeader=true"
  - "traefik.http.middlewares.sec-headers.headers.stsSeconds=31536000"
  - "traefik.http.middlewares.sec-headers.headers.stsIncludeSubdomains=true"
  - "traefik.http.middlewares.sec-headers.headers.frameDeny=true"
  - "traefik.http.middlewares.sec-headers.headers.contentSecurityPolicy=default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'"
```

### Pattern 3: structlog Configuration with X-Request-ID

**What:** JSON structured logging with request correlation ID propagated from Traefik's X-Request-ID header.

```python
# fastapi/logging_config.py
import logging
import structlog

def configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.stdlib.add_logger_name,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.ExceptionRenderer(),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
    )
    # Redirect stdlib logging through structlog
    logging.basicConfig(
        format="%(message)s",
        handlers=[logging.StreamHandler()],
        level=logging.INFO,
    )
```

```python
# main.py — integrate asgi-correlation-id + structlog context binding
from asgi_correlation_id import CorrelationIdMiddleware
from asgi_correlation_id import correlation_id
import structlog

app.add_middleware(CorrelationIdMiddleware)  # Reads/generates X-Request-ID

@app.middleware("http")
async def bind_request_id_to_log(request: Request, call_next):
    # Bind correlation ID to structlog context for this request
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=correlation_id.get())
    response = await call_next(request)
    return response
```

### Pattern 4: Grafana Alloy Docker Log Collection

**What:** Single Alloy container scrapes all Docker container stdout/stderr and ships to Loki.

```hcl
# alloy/config.alloy
discovery.docker "all" {
  host = "unix:///var/run/docker.sock"
}

discovery.relabel "docker_labels" {
  targets = discovery.docker.all.targets
  rule {
    source_labels = ["__meta_docker_container_name"]
    target_label  = "container"
  }
  rule {
    source_labels = ["__meta_docker_compose_service"]
    target_label  = "service"
  }
}

loki.source.docker "default" {
  host       = "unix:///var/run/docker.sock"
  targets    = discovery.relabel.docker_labels.output
  forward_to = [loki.write.local.receiver]
  labels     = {"job" = "docker"}
}

loki.write "local" {
  endpoint {
    url = "http://loki:3100/loki/api/v1/push"
  }
}
```

```yaml
# docker-compose.yml — Alloy service
alloy:
  image: grafana/alloy:latest
  volumes:
    - ./alloy/config.alloy:/etc/alloy/config.alloy:ro
    - /var/run/docker.sock:/var/run/docker.sock:ro
    - ./data/alloy:/var/lib/alloy/data
  command: run /etc/alloy/config.alloy
  networks:
    - internal
  restart: unless-stopped
```

### Pattern 5: Pydantic BaseSettings (API-01)

**What:** Fail-fast startup validation — application refuses to start if required env vars are missing or invalid.

```python
# fastapi/dependencies/settings.py
from functools import lru_cache
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Required — no defaults — will raise ValidationError at startup if missing
    database_url: str
    chatwoot_webhook_secret: str
    google_api_key: str

    # Optional with defaults
    langflow_api_url: str = "http://langflow:7860"
    langflow_api_key: str = ""
    ollama_extraction_url: str = ""
    environment: str = "production"

    @model_validator(mode="after")
    def validate_database_url(self) -> "Settings":
        if not self.database_url.startswith(("postgresql://", "postgresql+asyncpg://")):
            raise ValueError("DATABASE_URL must be a PostgreSQL connection string")
        return self

@lru_cache
def get_settings() -> Settings:
    return Settings()  # Raises ValidationError immediately if env vars missing
```

```python
# main.py — trigger validation at startup
from dependencies.settings import get_settings

@asynccontextmanager
async def lifespan(app: FastAPI):
    get_settings()  # Fail-fast: raises if any required env var missing
    # ... rest of lifespan
```

### Pattern 6: Cursor Pagination (API-02)

**What:** Keyset (cursor) pagination on `GET /api/v1/conversations`. Cursor encodes the last seen `last_activity` timestamp + `conversation_id` as a base64 opaque token. Avoids OFFSET which degrades at scale.

```python
# In conversations.py
import base64
import json
from typing import Optional

class PaginatedConversations(BaseModel):
    items: list[ConversationItem]
    next_cursor: str | None  # None means no more pages

def encode_cursor(last_activity: str, conversation_id: str) -> str:
    payload = json.dumps({"la": last_activity, "cid": conversation_id})
    return base64.urlsafe_b64encode(payload.encode()).decode()

def decode_cursor(cursor: str) -> tuple[str, str]:
    payload = json.loads(base64.urlsafe_b64decode(cursor.encode()))
    return payload["la"], payload["cid"]

@router.get("", response_model=PaginatedConversations)
async def list_conversations(
    limit: int = 50,
    cursor: Optional[str] = None,
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedConversations:
    # Keyset: WHERE (last_activity, conversation_id) < (cursor_la, cursor_cid)
    # ORDER BY last_activity DESC, conversation_id DESC
    # LIMIT limit + 1 (to detect if there's a next page)
    ...
```

**Note:** The existing `list_conversations` endpoint fetches ALL rows then sorts in Python — this is an N+1 per conversation. The cursor pagination rewrite must also fix this to a single query with a proper ORDER BY and keyset filter.

### Pattern 7: Error Envelope (API-03)

**What:** All error responses return a consistent JSON envelope. Overrides FastAPI's default HTTPException response format.

```python
# fastapi/schemas/errors.py
from pydantic import BaseModel

class ErrorEnvelope(BaseModel):
    error: str          # machine-readable code e.g. "NOT_FOUND", "VALIDATION_ERROR"
    message: str        # human-readable description
    detail: dict | None = None  # optional structured extra info

# main.py — register custom exception handlers
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorEnvelope(
            error=_status_to_code(exc.status_code),
            message=exc.detail,
        ).model_dump(),
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content=ErrorEnvelope(
            error="VALIDATION_ERROR",
            message="Request validation failed",
            detail={"errors": exc.errors()},
        ).model_dump(),
    )

def _status_to_code(status: int) -> str:
    return {404: "NOT_FOUND", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 500: "INTERNAL_ERROR"}.get(status, "ERROR")
```

### Pattern 8: Typography Update (DESIGN-01)

**What:** Replace Geist Sans with Inter in `widget/app/layout.tsx`. Inter is designed for screen readability at UI density — tall x-height improves mixed-case legibility in agent workspaces.

```typescript
// widget/app/layout.tsx — replace Geist import with Inter
import { Inter, Geist_Mono } from "next/font/google";

const inter = Inter({
  variable: "--font-sans",
  subsets: ["latin"],
  display: "swap",
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

// Apply: className={`${inter.variable} ${geistMono.variable} antialiased`}
```

The CSS variable `--font-sans` already mapped in `globals.css` as `--font-sans: var(--font-sans)` — no CSS changes needed. Just swap the font import and variable name.

### Pattern 9: GitHub Actions CI/CD

**What:** Two-job workflow: (1) lint + type-check + test on PR, (2) Docker build + push to GHCR on merge to main.

```yaml
# .github/workflows/ci.yml
name: CI
on:
  push:
    branches: [main]
  pull_request:

jobs:
  backend:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_PASSWORD: test
          POSTGRES_USER: postgres_admin
          POSTGRES_DB: app_db
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uv sync --dev
        working-directory: fastapi
      - run: uv run ruff check .
        working-directory: fastapi
      - run: uv run mypy . --ignore-missing-imports
        working-directory: fastapi
      - run: uv run pytest tests/ -x --tb=short
        working-directory: fastapi
        env:
          DATABASE_URL: postgresql+asyncpg://postgres_admin:test@localhost:5432/app_db

  frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: pnpm/action-setup@v4
        with:
          version: latest
      - uses: actions/setup-node@v4
        with:
          node-version: '20'
          cache: 'pnpm'
          cache-dependency-path: widget/pnpm-lock.yaml
      - run: pnpm install
        working-directory: widget
      - run: pnpm type-check
        working-directory: widget
      - run: pnpm build
        working-directory: widget

  docker-build:
    runs-on: ubuntu-latest
    needs: [backend, frontend]
    if: github.ref == 'refs/heads/main'
    permissions:
      contents: read
      packages: write
    steps:
      - uses: actions/checkout@v4
      - uses: docker/login-action@v3
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}
      - uses: docker/build-push-action@v6
        with:
          context: ./fastapi
          push: true
          tags: ghcr.io/${{ github.repository }}/aictx:${{ github.sha }}
```

**Note:** `pnpm type-check` script must exist in `widget/package.json`. Current `package.json` has `"type-check": "tsc --noEmit"` — verify this is present or add it. Current scripts only show `lint`, `test`, `build`, `dev`, `start` — `type-check` must be added.

### Anti-Patterns to Avoid

- **Nginx kept alongside Traefik**: Remove the Nginx service entirely from docker-compose. Two reverse proxies on the same ports will conflict.
- **Alloy YAML config**: Alloy uses `.alloy` HCL format, not YAML. `grafana/promtail` config format is completely different.
- **structlog `SET` without merge_contextvars**: Without the `merge_contextvars` processor, bound context vars (request_id) do not appear in log output.
- **Buffering middleware applied to SSE routes**: Do NOT apply Traefik's buffering middleware to the aictx service. Traefik passes chunked transfer encoding through without buffering by default — no action required for SSE.
- **CORS wildcard with credentials**: `allow_origins=["*"]` + `allow_credentials=True` is rejected by browsers. Use explicit origin list from env var.
- **pydantic-settings import from pydantic**: `from pydantic import BaseSettings` is Pydantic v1. Use `from pydantic_settings import BaseSettings` (separate package in v2).

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| X-Request-ID middleware | Custom Starlette middleware | `asgi-correlation-id` | Handles UUID generation, header read/write, and contextvars binding; tested against FastAPI async context propagation quirks |
| Docker log collection | Custom Filebeat/Fluentd config | Grafana Alloy with `loki.source.docker` | Official Grafana-supported component; positions file for restart recovery; auto-deduplicates same container ID |
| Structured log formatting | Custom JSONFormatter subclass | `structlog` with `JSONRenderer` | stdlib JSONFormatter loses async context; structlog processor pipeline handles async context vars natively |
| Env var validation | Custom `os.environ.get()` checks in main.py | `pydantic-settings` BaseSettings | BaseSettings reads .env, type-coerces, validates, and raises `ValidationError` with field-level detail at startup |
| HTTPS certificate management | Certbot + cron + nginx reload | Traefik ACME | Traefik auto-renews, no cron, no container restart |
| Cursor encoding/decoding | Custom serialization format | base64 JSON (standard pattern) | Simple, URL-safe, opaque to clients, includes all keyset fields |

**Key insight:** Every "don't hand-roll" item in this phase has been solved by battle-tested libraries. The risk of custom implementations is async context propagation bugs (logging), certificate renewal gaps (TLS), and cursor format breakage on special characters (pagination).

---

## Common Pitfalls

### Pitfall 1: Traefik SSE Buffering — Misconception

**What goes wrong:** Developers add `buffering` middleware to Traefik service thinking it's required for streaming, which actually BREAKS SSE by causing Traefik to buffer the response before forwarding.

**Why it happens:** Nginx requires explicit `proxy_buffering off; X-Accel-Buffering no;` for SSE. Developers apply the same logic to Traefik.

**How to avoid:** Do nothing. Traefik passes chunked transfer encoding (which SSE uses) through without buffering by default. The only configuration needed for SSE is ensuring the upstream FastAPI service returns `Content-Type: text/event-stream` — sse-starlette already does this. Verify with `curl -N https://domain/api/v1/assist/{id}/stream` and confirm events arrive immediately.

**Warning signs:** SSE events arrive in batches instead of individually, or the stream hangs until the server closes. If this happens, check whether any buffering middleware is accidentally applied.

### Pitfall 2: Traefik Router Priority Conflicts

**What goes wrong:** The catch-all Chatwoot router (`Host(\`domain\`)` with no PathPrefix) matches before more specific routers, causing all traffic to go to Chatwoot.

**Why it happens:** Traefik assigns router priority based on rule length by default. A longer rule (with PathPrefix) wins over a shorter rule. But with multiple services, explicit priority must be set on the catch-all.

**How to avoid:** Set `traefik.http.routers.chatwoot.priority=1` on the catch-all. All other routers with PathPrefix rules will have higher computed priority automatically. Verify with Traefik dashboard (`http://localhost:8080`) that each route resolves to the correct service.

**Warning signs:** `/api/v1/webhooks/` returns Chatwoot HTML; Chatwoot dashboard accessible at `/dashboard`.

### Pitfall 3: Nginx `proxy_read_timeout 86400` for Chatwoot WebSocket

**What goes wrong:** Chatwoot uses WebSocket (ActionCable) for real-time features. Nginx had `proxy_read_timeout 86400`. Traefik's default HTTP response timeout (0 = no timeout) should be fine, but WebSocket connections may be closed if the Traefik service has an explicit `readTimeout`.

**Why it happens:** Traefik's default transport timeout is 0 (no timeout) for HTTP but may interact with idle connection timeouts. Chatwoot WebSocket needs long-lived connections.

**How to avoid:** Do not set `readTimeout` on the Chatwoot service labels. Traefik's default (no timeout) matches Nginx's explicit 86400. Test Chatwoot WebSocket by confirming real-time messaging works after the Traefik cutover.

**Warning signs:** Chatwoot WebSocket disconnects every 60 seconds; agents see "connection lost" banners.

### Pitfall 4: pydantic-settings is a Separate Package

**What goes wrong:** `from pydantic import BaseSettings` raises `ImportError` with Pydantic v2 (v2 moved BaseSettings to a separate package).

**Why it happens:** Pydantic v1 examples are pervasive online. The project uses `pydantic>=2.9.0` which does not include BaseSettings.

**How to avoid:** `uv add pydantic-settings`. Import as `from pydantic_settings import BaseSettings, SettingsConfigDict`. No other changes needed — the API is compatible with Pydantic v2 models.

### Pitfall 5: Alloy Config Uses HCL, Not YAML

**What goes wrong:** Copying a Promtail YAML config and using it for Alloy results in a parse error at startup. `grafana/alloy` refuses to load YAML.

**Why it happens:** Promtail (deprecated) used YAML. Alloy uses River/HCL (`.alloy` file extension). Both scrape Docker logs but the config format is completely different.

**How to avoid:** Use the HCL config pattern in Code Examples. The file must end in `.alloy`. Mount it as `/etc/alloy/config.alloy`. Start the alloy container with `command: run /etc/alloy/config.alloy`.

### Pitfall 6: CI PostgreSQL user must match test expectations

**What goes wrong:** The CI `postgres` service uses `POSTGRES_USER=postgres` by default, but the project's conftest.py and DB engine use `postgres_admin` as the username. Tests fail with authentication errors in CI.

**Why it happens:** Default GitHub Actions `postgres` service image uses `postgres` user. The project's `postgres.env` specifies `POSTGRES_USER=postgres_admin`.

**How to avoid:** Set `POSTGRES_USER: postgres_admin` in the GitHub Actions `services.postgres.env` block. Set `DATABASE_URL` in the test step env to use `postgres_admin` as the user.

### Pitfall 7: Widget type-check script missing

**What goes wrong:** `pnpm type-check` fails in CI with "Missing script: type-check".

**Why it happens:** Current `widget/package.json` does not have a `type-check` script. Next.js projects often omit it, using `next build` (which does type checking) instead.

**How to avoid:** Add `"type-check": "tsc --noEmit"` to `widget/package.json` scripts before adding CI. Alternatively use `"type-check": "next build"` which also validates types — but is slower. `tsc --noEmit` is faster and preferred for CI.

### Pitfall 8: X-Request-ID vs Correlation-ID Header Name

**What goes wrong:** Traefik injects `X-Request-Id` (lowercase `d`) in some versions. asgi-correlation-id reads `X-Correlation-ID` by default. The header names may not match.

**Why it happens:** Different conventions exist. asgi-correlation-id is configurable.

**How to avoid:** Configure asgi-correlation-id to read from `X-Request-Id` to match Traefik's injection: `CorrelationIdMiddleware(header_name='X-Request-Id')`. Log both the inbound `X-Request-Id` (from Traefik) and emit the same value in responses.

---

## Code Examples

Verified patterns from official sources and confirmed working:

### Loki Single-Binary Mode Config

```yaml
# data/loki/loki-config.yaml
auth_enabled: false

server:
  http_listen_port: 3100

common:
  instance_addr: 127.0.0.1
  path_prefix: /loki
  storage:
    filesystem:
      chunks_directory: /loki/chunks
      rules_directory: /loki/rules
  replication_factor: 1
  ring:
    kvstore:
      store: inmemory

schema_config:
  configs:
    - from: 2020-10-24
      store: tsdb
      object_store: filesystem
      schema: v13
      index:
        prefix: index_
        period: 24h

limits_config:
  reject_old_samples: true
  reject_old_samples_max_age: 168h
```

### Grafana Provisioning (Auto-configure Loki datasource)

```yaml
# data/grafana/provisioning/datasources/loki.yaml
apiVersion: 1
datasources:
  - name: Loki
    type: loki
    access: proxy
    url: http://loki:3100
    isDefault: true
    editable: true
```

### FastAPI CORS with Explicit Allowlist

```python
# main.py
from fastapi.middleware.cors import CORSMiddleware
import os

origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,  # Never ["*"] — browsers reject wildcard + credentials
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
```

### Traefik HTTP-to-HTTPS Global Redirect

Configure on entrypoint (in command args), not per-service:
```yaml
command:
  - --entrypoints.web.http.redirections.entrypoint.to=websecure
  - --entrypoints.web.http.redirections.entrypoint.scheme=https
  - --entrypoints.web.http.redirections.entrypoint.permanent=true
```

This applies globally — every HTTP request redirects to HTTPS automatically. No per-service middleware needed.

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Nginx + Certbot cron for TLS | Traefik ACME (automatic) | Traefik v1.x (2017) | Zero-maintenance cert renewal |
| Promtail for log collection | Grafana Alloy | 2024 | Promtail deprecated; Alloy supports OTel + Loki in one agent |
| `grafana/agent` | Grafana Alloy | 2024 | Agent deprecated in favor of Alloy |
| `pydantic.BaseSettings` | `pydantic_settings.BaseSettings` | Pydantic v2 (2023) | Separate package required |
| `@supabase/auth-helpers-nextjs` | `@supabase/ssr` | 2024 | Legacy package deprecated; breaks Next.js App Router Server Components |
| `python-jose` | `pyjwt[crypto]` | 2022 (CVE) | python-jose abandoned with known CVE |
| OFFSET pagination | Cursor/keyset pagination | Best practice | OFFSET degrades O(n) at scale; cursor is O(log n) |

**Deprecated/outdated:**
- `grafana/promtail`: Deprecated 2024 — use `grafana/alloy`
- `grafana/agent`: Deprecated 2024 — use `grafana/alloy`
- Nginx for reverse proxy (in this project): Replaced by Traefik (no auto-TLS, no composable middleware)
- Geist Sans: Replaced by Inter (DESIGN-01) — Geist is Vercel's brand font, not optimized for agent workspace density

---

## Open Questions

1. **`pnpm type-check` script in widget/package.json**
   - What we know: Current `package.json` has `lint`, `test`, `build`, `dev`, `start` but NOT `type-check`
   - What's unclear: Whether `next build` (which type-checks) is preferred over `tsc --noEmit` for CI speed
   - Recommendation: Add `"type-check": "tsc --noEmit"` — faster, dedicated, standard TypeScript pattern

2. **ACME HTTP Challenge vs DNS Challenge**
   - What we know: HTTP challenge requires port 80 accessible from internet; DNS challenge works behind firewall
   - What's unclear: Whether the production deployment has port 80 publicly accessible
   - Recommendation: Use HTTP challenge (simpler); document DNS challenge alternative in env.example for air-gapped deployments

3. **test_infrastructure.py update for Traefik**
   - What we know: `fastapi/tests/test_infrastructure.py` currently parses nginx.conf and will fail after Nginx is removed
   - What's unclear: Whether to replace with docker-compose.yml parsing or Traefik-specific routing checks
   - Recommendation: Replace `test_nginx_webhook_location` with `test_traefik_routing_config` that parses docker-compose.yml labels

4. **Langflow direct port exposure**
   - What we know: Current `docker-compose.yml` exposes Langflow on `ports: ["7860:7860"]` directly (bypassing Nginx)
   - What's unclear: Whether to route Langflow through Traefik or keep direct port exposure
   - Recommendation: Keep direct port 7860 exposure unchanged — no requirement to route Langflow through Traefik in Phase 23

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 8.3+ (backend), vitest 4.x (frontend) |
| Config file | `fastapi/pyproject.toml` (pytest), `widget/` (vitest via package.json) |
| Quick run command (backend) | `cd fastapi && uv run pytest tests/ -x --tb=short -q` |
| Quick run command (frontend) | `cd widget && pnpm test` |
| Full suite command | Both above in sequence |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| INFRA-01 | Traefik docker-compose has correct routing labels | unit (config parse) | `pytest tests/test_infrastructure.py -x` | Partially (nginx test exists, must update) |
| INFRA-02 | docker-compose.yml contains ACME certresolver config | unit (config parse) | `pytest tests/test_infrastructure.py -x` | ❌ Wave 0 |
| INFRA-03 | Security headers labels in docker-compose | unit (config parse) | `pytest tests/test_infrastructure.py -x` | ❌ Wave 0 |
| INFRA-04 | CORS origins read from env var, not wildcard | unit | `pytest tests/test_infrastructure.py -x` | ❌ Wave 0 |
| INFRA-05 | X-Request-ID appears in log output | unit | `pytest tests/test_logging.py -x` | ❌ Wave 0 |
| OBS-01 | structlog outputs JSON with request_id field | unit | `pytest tests/test_logging.py -x` | ❌ Wave 0 |
| OBS-02 | alloy/config.alloy parses with valid HCL structure | unit (file read) | `pytest tests/test_infrastructure.py -x` | ❌ Wave 0 |
| OBS-03 | Grafana provisioning datasource file exists | unit (file read) | `pytest tests/test_infrastructure.py -x` | ❌ Wave 0 |
| CICD-01 | .github/workflows/ci.yml has lint+test jobs | unit (YAML parse) | `pytest tests/test_infrastructure.py -x` | ❌ Wave 0 |
| CICD-02 | ci.yml has docker-build job with GHCR push | unit (YAML parse) | `pytest tests/test_infrastructure.py -x` | ❌ Wave 0 |
| API-01 | Missing required env var raises ValidationError at startup | unit | `pytest tests/test_settings.py -x` | ❌ Wave 0 |
| API-02 | GET /api/v1/conversations?cursor=X returns paginated response | unit | `pytest tests/test_conversations_router.py -x` | Exists (needs cursor test added) |
| API-03 | HTTPException returns ErrorEnvelope JSON shape | unit | `pytest tests/test_error_envelope.py -x` | ❌ Wave 0 |
| DESIGN-01 | layout.tsx uses Inter font variable | unit (file parse) | `pytest tests/test_infrastructure.py -x` | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** `cd fastapi && uv run pytest tests/ -x --tb=short -q`
- **Per wave merge:** Full backend + frontend suite
- **Phase gate:** Both suites green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `fastapi/tests/test_logging.py` — covers OBS-01, INFRA-05: structlog JSON output with request_id
- [ ] `fastapi/tests/test_settings.py` — covers API-01: BaseSettings fail-fast validation
- [ ] `fastapi/tests/test_error_envelope.py` — covers API-03: ErrorEnvelope shape on HTTPException
- [ ] `fastapi/tests/test_infrastructure.py` — update existing nginx test + add Traefik, ACME, Alloy, CI YAML tests
- [ ] `widget/package.json` — add `"type-check": "tsc --noEmit"` script for CICD-01

---

## Sources

### Primary (HIGH confidence)

- [Traefik official Docker labels docs](https://doc.traefik.io/traefik/reference/routing-configuration/other-providers/docker/) — router/service/middleware label syntax verified
- [Grafana Alloy loki.source.docker reference](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.docker/) — HCL config syntax verified from official Grafana docs
- [Grafana Alloy Docker monitoring guide](https://grafana.com/docs/alloy/latest/monitor/monitor-docker-containers/) — discovery.docker + loki.source.docker integration
- [pydantic-settings docs](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) — BaseSettings v2 API, model_config, model_validator
- [structlog contextvars docs](https://www.structlog.org/en/latest/contextvars.html) — merge_contextvars processor, bind_contextvars usage
- [asgi-correlation-id GitHub](https://github.com/snok/asgi-correlation-id) — CorrelationIdMiddleware, header_name config
- [Next.js font optimization docs](https://nextjs.org/docs/app/getting-started/fonts) — Inter from next/font/google, variable CSS usage
- [Docker build-push-action GitHub](https://github.com/docker/build-push-action) — GHCR push with GITHUB_TOKEN
- [astral-sh/setup-uv GitHub Action](https://github.com/astral-sh/setup-uv) — uv sync + uv run in CI

### Secondary (MEDIUM confidence)

- [Traefik SSE community forum](https://community.traefik.io/t/help-with-proxying-a-server-sent-event/25812) — SSE works without special Traefik config; mixed-content scheme must match
- [FastAPI cursor pagination guide](https://www.slingacademy.com/article/fastapi-sqlalchemy-using-cursor-based-pagination/) — keyset pagination pattern with encode/decode
- [structlog FastAPI integration guide](https://www.angelospanag.me/blog/structured-logging-using-structlog-and-fastapi) — processor pipeline for FastAPI
- [Grafana Alloy + Loki Docker guide](https://kycha-blog.org/posts/practical-guide-grafana-alloy-loki-docker) — practical Docker Compose setup verified working

### Tertiary (LOW confidence, flag for validation)

- Traefik default WebSocket timeout behavior — documented as "no timeout" but should be explicitly verified against Chatwoot ActionCable in staging before production cutover

---

## Metadata

**Confidence breakdown:**

- INFRA-01 (Traefik routing): HIGH — Docker label syntax verified from official docs; routing equivalence map derived from actual nginx.conf in repo
- INFRA-02 (ACME TLS): HIGH — Traefik ACME config is stable, well-documented, widely deployed
- INFRA-03 (security headers): HIGH — headers middleware label syntax verified
- INFRA-04 (CORS): HIGH — FastAPI CORSMiddleware is official and unchanged
- INFRA-05 (X-Request-ID): HIGH — asgi-correlation-id is official recommended library; structlog contextvars integration verified
- OBS-01 (structlog): HIGH — structlog 25.5.0 verified; processor pipeline is stable API
- OBS-02 (Loki + Alloy): HIGH — loki.source.docker HCL verified from official Grafana docs; Alloy v1.x stable
- OBS-03 (Grafana): HIGH — Loki datasource provisioning is stable and simple
- CICD-01/02 (GitHub Actions): HIGH — standard pattern with verified action versions
- API-01 (BaseSettings): HIGH — pydantic-settings v2 verified; import path confirmed
- API-02 (cursor pagination): MEDIUM — keyset cursor is correct approach; implementation details must handle the existing N+1 in list_conversations correctly
- API-03 (error envelope): HIGH — custom exception_handler pattern is standard FastAPI
- DESIGN-01 (Inter font): HIGH — next/font/google import is official Next.js pattern; CSS variable already mapped

**Research date:** 2026-03-18
**Valid until:** 2026-06-18 (90 days — all components are stable releases)
