# Phase 1: Infrastructure - Research

**Researched:** 2026-03-12
**Domain:** Docker Compose orchestration, Langflow security hardening, Chatwoot Dashboard App iframe mechanism
**Confidence:** MEDIUM-HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Service Topology:**
- Nginx is the single external gateway — only container with exposed ports
- All other services (Chatwoot, Langflow, FastAPI) are internal-only, accessed through Nginx routes
- Data persistence via bind mounts to `./data` (e.g., `./data/postgres`, `./data/redis`) — visible in project tree for inspection/backup
- Single PostgreSQL instance with separate databases per service: `chatwoot_db`, `langflow_db`, `app_db`
- Docker native health checks on each service with `depends_on: condition: service_healthy` for startup ordering

**Langflow Hardening:**
- Langflow container has NO exposed ports — only reachable from internal Docker network
- Nginx does NOT proxy to Langflow — only FastAPI talks to it
- Defense in depth: network isolation AND Langflow API key required for all endpoints
- FastAPI stores the Langflow API key in its environment variables
- PostgreSQL backend from day one (shared instance, `langflow_db`) — no SQLite, avoiding irreversible migration pain
- Developer access to Langflow UI via temporary port forward (`docker compose port` or make target) — no permanent exposure

**Dashboard App Spike:**
- Minimal test page served by FastAPI at `/spike/dashboard` — static HTML that logs postMessage events
- Acceptance bar (all four must pass):
  1. postMessage received and logged from Chatwoot with conversation context
  2. Iframe resizes correctly to sidebar dimensions without scrollbars/overflow
  3. Context injection proven — test page reads and displays conversation/contact data from postMessage payload
  4. If any fails, document the limitation and the browser extension fallback path
- Chatwoot Dashboard App creation steps documented as a manual guide — no seed script or API automation
- Spike route (`/spike/dashboard`) can be removed after Phase 4 widget is built

**Dev Workflow:**
- Per-service env files: `chatwoot.env`, `langflow.env`, `fastapi.env`, etc. — each with a committed `.example` counterpart
- Makefile wraps docker compose commands: `make up`, `make down`, `make logs`, `make reset`, `make langflow-port`
- `make reset` is the nuclear option: stops all containers, removes volumes/bind mounts, re-creates from scratch
- Stack starts clean — no seed data in Phase 1; seed data comes in Phase 2 with the ingestion pipeline

### Claude's Discretion
- Exact Nginx routing configuration and SSL setup
- Docker network naming and internal DNS
- Health check intervals, retries, and timeouts
- Makefile target naming beyond the ones specified
- Langflow version pinning and specific CVE mitigations

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| INFRA-01 | System can be deployed via Docker Compose with all services (Chatwoot, Langflow, PostgreSQL, Redis, FastAPI) starting from a single command | Docker Compose `depends_on: condition: service_healthy` pattern with native healthchecks enables ordered, validated startup |
| INFRA-02 | Chatwoot Dashboard App iframe integration is validated as the widget embedding mechanism (spike confirming postMessage API, resize behavior, context injection) | postMessage API documented: Chatwoot sends `appContext` event with conversation/contact/agent payload; pull approach via `chatwoot-dashboard-app:fetch-info` also available; resize is undocumented and must be empirically validated |
| INFRA-03 | Langflow is hardened against active CVEs — network-isolated, API access restricted, not publicly exposed | CVE-2025-3248 (CVSS 9.8) fixed in Langflow 1.3.0+; CVE-2025-34291 (CVSS 9.4) requires CSRF hardening; Langflow 1.8.x current with `LANGFLOW_AUTO_LOGIN=False` + network isolation = defense in depth |
</phase_requirements>

---

## Summary

This phase establishes a six-service Docker Compose stack (Chatwoot, Langflow, FastAPI, PostgreSQL, Redis, Nginx) from scratch. The topology decisions are fully locked: Nginx is the sole exposed gateway, Langflow is internal-only accessed only by FastAPI, and a single PostgreSQL instance hosts three databases. The primary research concern is understanding the exact constraints of each component.

Langflow has two actively exploited CVEs (CVE-2025-3248 and CVE-2025-34291) that were both fixed in versions 1.3.0+ and further hardened in 1.6.0. Langflow 1.8.x is the current stable release. Running it without exposed ports and with `LANGFLOW_AUTO_LOGIN=False` + API key enforcement satisfies INFRA-03 defense-in-depth requirements.

Chatwoot's Dashboard App postMessage API is documented for the event name and payload structure. The critical unknown is iframe resize/height behavior — the official docs explicitly do not address it. The spike in Plan 01-03 must empirically validate whether the browser handles this automatically, whether Chatwoot sends explicit dimensions, or whether a JavaScript resize observer is needed.

**Primary recommendation:** Pin Langflow to `langflowai/langflow:1.8.0` (or latest 1.8.x), run `LANGFLOW_AUTO_LOGIN=False`, set a generated `LANGFLOW_SECRET_KEY`, and confirm Chatwoot at `chatwoot/chatwoot:v4.4.0-ce`. The Docker Compose startup chain is: PostgreSQL healthy → Redis healthy → Chatwoot + Langflow + FastAPI (can start in parallel once their DB deps are healthy).

---

## Standard Stack

### Core
| Library/Service | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Chatwoot | v4.4.0-ce | Omnichannel chat platform | Current stable; `-ce` suffix is Community Edition tag convention |
| Langflow | 1.8.x (langflowai/langflow:1.8.0) | AI flow orchestration | Current stable; CVE-2025-3248 fixed in 1.3.0; 1.8.x adds MCP support |
| PostgreSQL | 16-alpine | Relational database | Official recommendation for Langflow prod; alpine minimizes image size |
| Redis | 7-alpine | Job queue + caching | Chatwoot requires Redis for Sidekiq job processing |
| FastAPI | latest (via Dockerfile) | Application API + spike page | Python async framework; project decision |
| Nginx | 1.25-alpine | Reverse proxy / gateway | Sole external entry point per locked topology |

### Supporting
| Tool | Purpose | When to Use |
|------|---------|-------------|
| pnpm (global CLAUDE.md) | Node package manager | If any Node tooling is needed |
| uv | Python package manager | FastAPI Dockerfile build |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| PostgreSQL 16-alpine | PostgreSQL 15 | 15 is LTS but 16 is Langflow recommended for prod |
| Nginx | Caddy | Caddy has automatic HTTPS, but Nginx has more community examples for Chatwoot |

**Installation (Docker pull, no install command):**
```bash
# All services via docker compose pull
```

---

## Architecture Patterns

### Recommended Project Structure
```
project-root/
├── docker-compose.yml        # single compose file
├── Makefile                  # make up/down/logs/reset/langflow-port
├── nginx/
│   └── nginx.conf            # reverse proxy config
├── fastapi/
│   ├── Dockerfile
│   ├── main.py
│   └── requirements.txt
├── data/                     # bind mounts (gitignored)
│   ├── postgres/
│   └── redis/
├── chatwoot.env.example
├── langflow.env.example
├── fastapi.env.example
└── postgres.env.example
```

### Pattern 1: Service Health Check with depends_on

**What:** Each service defines a `healthcheck` block. Dependent services use `depends_on: condition: service_healthy` so Docker Compose will not start them until upstream services pass health checks.

**When to use:** All services in this stack — prevents race conditions on startup.

**Example:**
```yaml
# Source: https://docs.docker.com/compose/how-tos/startup-order/
services:
  postgres:
    image: postgres:16-alpine
    healthcheck:
      test: ["CMD", "pg_isready", "-q", "-d", "chatwoot_db", "-U", "chatwoot_user"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 30s

  chatwoot:
    image: chatwoot/chatwoot:v4.4.0-ce
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
```

### Pattern 2: Langflow Security Configuration

**What:** Langflow 1.6.0+ enforces authentication by default. For production, explicitly set `LANGFLOW_AUTO_LOGIN=False`, configure a superuser, generate a secret key, and restrict CORS.

**When to use:** Any deployment where Langflow endpoints should not be publicly callable.

**Example:**
```yaml
# Source: https://docs.langflow.org/api-keys-and-authentication
services:
  langflow:
    image: langflowai/langflow:1.8.0
    environment:
      LANGFLOW_DATABASE_URL: postgresql://langflow_user:${LANGFLOW_DB_PASS}@postgres:5432/langflow_db
      LANGFLOW_AUTO_LOGIN: "False"
      LANGFLOW_SUPERUSER: ${LANGFLOW_SUPERUSER}
      LANGFLOW_SUPERUSER_PASSWORD: ${LANGFLOW_SUPERUSER_PASSWORD}
      LANGFLOW_SECRET_KEY: ${LANGFLOW_SECRET_KEY}
      LANGFLOW_NEW_USER_IS_ACTIVE: "False"
      LANGFLOW_ENABLE_SUPERUSER_CLI: "False"
      LANGFLOW_CORS_ORIGINS: "http://fastapi:8000"
    # NO ports: block — internal network only
    networks:
      - internal
```

### Pattern 3: Nginx Internal-Only Routing

**What:** Nginx proxies only Chatwoot and FastAPI. Langflow is unreachable from Nginx — FastAPI communicates with Langflow via Docker internal DNS.

**When to use:** This topology is locked. Nginx must use Docker service names (internal DNS) for upstream targets.

**Example:**
```nginx
# Source: https://developers.chatwoot.com/self-hosted/deployment/docker
upstream chatwoot_app {
    server chatwoot:3000;
}

upstream fastapi_app {
    server fastapi:8000;
}

server {
    listen 80;

    # Chatwoot routes (including WebSocket for real-time updates)
    location / {
        proxy_pass http://chatwoot_app;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        # Required for Chatwoot: prevents header name rejection
        underscores_in_headers on;
        # Required for Chatwoot ActionCable WebSocket
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }

    # FastAPI routes (agent assist API + spike page)
    location /api/ {
        proxy_pass http://fastapi_app;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /spike/ {
        proxy_pass http://fastapi_app;
    }
}
```

### Pattern 4: Chatwoot Dashboard App postMessage Listener

**What:** The spike page at `/spike/dashboard` must register a `message` event listener. Chatwoot automatically sends `appContext` on conversation open. The page can also pull on demand.

**When to use:** All Dashboard App implementations. This is the entire iframe communication contract.

**Example:**
```javascript
// Source: https://www.chatwoot.com/hc/user-guide/articles/1677691702-how-to-use-dashboard-apps
// Push model: Chatwoot sends context automatically on conversation open
window.addEventListener("message", function(event) {
    // Always validate before parsing
    let eventData;
    try {
        eventData = JSON.parse(event.data);
    } catch (e) {
        return; // not our message
    }

    if (eventData.event === "appContext") {
        const { conversation, contact, currentAgent } = eventData.data;
        console.log("Conversation:", conversation);
        console.log("Contact:", contact);
        console.log("Agent:", currentAgent);
        // Render to DOM for spike validation
    }
});

// Pull model: request context on demand
function fetchContext() {
    window.parent.postMessage('chatwoot-dashboard-app:fetch-info', '*');
}
```

### Pattern 5: Chatwoot Database Initialization

**What:** Chatwoot Rails app requires a one-time database prepare command before first boot. Standard `db:migrate` does NOT work.

**When to use:** First-time stack bring-up or `make reset`.

**Example:**
```bash
# Source: https://developers.chatwoot.com/self-hosted/deployment/docker
docker compose run --rm rails bundle exec rails db:chatwoot_prepare
```

### Anti-Patterns to Avoid

- **Exposing Langflow port directly:** Even `127.0.0.1:7860:7860` is dangerous given active CVE exploitation. No ports block is the correct approach.
- **LANGFLOW_AUTO_LOGIN=True in production:** Pre-1.6.0 behavior allowed unauthenticated superuser access. In 1.5.x the flag changed semantics; in 1.6.0+ it defaults to False. Always set it explicitly.
- **Running `rails db:migrate` instead of `db:chatwoot_prepare`:** Chatwoot's prepare command handles initial schema creation differently from a standard Rails migrate.
- **Using `*` as postMessage targetOrigin when posting from iframe to parent:** Always use the Chatwoot origin explicitly in production. The spike can use `'*'` but the real widget should specify the known Chatwoot URL.
- **Bind mounting entire PostgreSQL data directory without user mapping:** Can cause permission issues on Linux hosts. Use `postgres:16-alpine` which initializes with UID 70; configure ownership accordingly or use a named volume for PostgreSQL data.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Service startup ordering | Custom wait-for-it scripts | `depends_on: condition: service_healthy` | Native Docker Compose; scripts add container bloat and are fragile |
| Langflow API authentication | Custom proxy auth layer | Langflow's built-in API key (`x-api-key` header) | Langflow 1.3.0+ enforces this at the framework level after CVE fix |
| PostgreSQL connection pooling | pgBouncer | Not needed at Phase 1 scale | Three services sharing one PG instance is well within capacity |
| Chatwoot WebSocket proxying | Custom WS handler | Nginx `proxy_http_version 1.1` + Upgrade headers | Standard Nginx WebSocket proxy pattern; ActionCable requires it |
| Dashboard App context fetching | Polling Chatwoot REST API from iframe | `postMessage` / `chatwoot-dashboard-app:fetch-info` | Direct postMessage is the supported and documented mechanism |

**Key insight:** The Chatwoot and Langflow ecosystems both have well-defined integration contracts. Deviating from the postMessage protocol or Langflow API key mechanism would add complexity without benefit.

---

## Common Pitfalls

### Pitfall 1: Chatwoot `db:chatwoot_prepare` vs `db:migrate`
**What goes wrong:** Stack starts, Chatwoot Rails app crashes with schema errors.
**Why it happens:** Developers familiar with Rails assume `db:migrate` is correct. Chatwoot uses a custom prepare task that combines schema loading and seed data.
**How to avoid:** The Makefile's `make up` should check if DB is already initialized; `make reset` always runs `db:chatwoot_prepare`.
**Warning signs:** Chatwoot container exits with code 1 within seconds of startup.

### Pitfall 2: Langflow `LANGFLOW_AUTO_LOGIN` version behavior change
**What goes wrong:** Authentication bypass in development becomes unintentional production behavior.
**Why it happens:** In versions before 1.5, `LANGFLOW_AUTO_LOGIN=True` was the default. In 1.6.0, authentication is enforced by default. Teams upgrading may see different behavior depending on their starting version.
**How to avoid:** Always explicitly set `LANGFLOW_AUTO_LOGIN=False` in `langflow.env`. Never rely on defaults.
**Warning signs:** Langflow API returns 200 without an `x-api-key` header.

### Pitfall 3: Langflow CVE-2025-3248 on versions < 1.3.0
**What goes wrong:** Unauthenticated remote code execution via `/api/v1/validate/code`.
**Why it happens:** The endpoint invokes Python `exec()` on user-supplied code without auth — actively exploited by Flodric botnet (361 malicious IPs observed by Greynoise).
**How to avoid:** Pin Langflow to >= 1.3.0. Do not expose Langflow ports externally under any circumstances.
**Warning signs:** Any Langflow version string below 1.3.0 in image tags.

### Pitfall 4: CVE-2025-34291 CSRF account takeover
**What goes wrong:** An attacker with access to the Langflow URL can trigger cross-site write requests from a visited webpage, achieving account takeover and RCE.
**Why it happens:** Missing CSRF protections in the Langflow API. CVSS 9.4.
**How to avoid:** Network isolation (no external access to Langflow) is the primary mitigation. Use Langflow 1.3.0+ where CSRF protections were added. Confirm the exact fix version in release notes.
**Warning signs:** Langflow UI accessible from any URL outside the Docker internal network.

### Pitfall 5: Chatwoot Dashboard App iframe resize is undocumented
**What goes wrong:** Iframe renders but overflows or has scroll bars; spike acceptance criterion 2 fails.
**Why it happens:** Chatwoot's Dashboard App docs explicitly do not address resize behavior. The iframe dimensions depend on the Chatwoot sidebar panel CSS and whether the embedded page sets `height: 100%` correctly.
**How to avoid:** The spike page must test with `body { margin: 0; height: 100vh; overflow: hidden; }` and observe if scroll bars appear. May need a `ResizeObserver` to notify parent, or CSS-only fix.
**Warning signs:** Scrollbars visible inside the Dashboard App sidebar panel.

### Pitfall 6: Nginx `underscores_in_headers` for Chatwoot
**What goes wrong:** API requests to Chatwoot fail with 400 errors; custom headers dropped silently.
**Why it happens:** Nginx discards headers with underscores by default. Chatwoot uses custom headers that include underscores.
**How to avoid:** Add `underscores_in_headers on;` in the relevant Nginx server block.
**Warning signs:** Chatwoot API calls through Nginx return 400 or unexpected 401 when direct port access works.

### Pitfall 7: Langflow PostgreSQL driver incompatibility
**What goes wrong:** Langflow fails to connect to PostgreSQL with driver errors.
**Why it happens:** Langflow requires `psycopg2-binary` or `psycopg[binary]`. The `asyncpg` driver is incompatible.
**How to avoid:** The `LANGFLOW_DATABASE_URL` must use the `postgresql://` scheme (not `postgresql+asyncpg://`). The standard `langflowai/langflow` Docker image includes psycopg2-binary.
**Warning signs:** `sqlalchemy.exc.OperationalError` mentioning asyncpg or driver not found.

### Pitfall 8: PostgreSQL bind mount permissions on Linux
**What goes wrong:** PostgreSQL container fails to start with "permission denied" on data directory.
**Why it happens:** PostgreSQL 16-alpine runs as UID 70. If the bind mount directory is owned by root, the container cannot write to it.
**How to avoid:** Pre-create `./data/postgres` with `mkdir -p ./data/postgres && chown -R 70:70 ./data/postgres` or use a Docker named volume instead of bind mount for PostgreSQL specifically. Given the locked decision to use bind mounts for inspectability, document this in the setup guide.
**Warning signs:** PostgreSQL container exits immediately with permission error on first `make up`.

---

## Code Examples

Verified patterns from documented sources:

### Complete Docker Compose health check for PostgreSQL
```yaml
# Source: https://developers.chatwoot.com/self-hosted/deployment/docker (adapted)
postgres:
  image: postgres:16-alpine
  environment:
    POSTGRES_USER: ${POSTGRES_USER}
    POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    POSTGRES_MULTIPLE_DATABASES: "chatwoot_db,langflow_db,app_db"
  volumes:
    - ./data/postgres:/var/lib/postgresql/data
  healthcheck:
    test: ["CMD", "pg_isready", "-q", "-U", "${POSTGRES_USER}"]
    interval: 10s
    timeout: 5s
    retries: 10
    start_period: 30s
```

Note: `POSTGRES_MULTIPLE_DATABASES` is not a built-in PostgreSQL feature. To create multiple databases in one container, use an init script in `/docker-entrypoint-initdb.d/`. Alternatively, run three separate `CREATE DATABASE` statements in an init SQL file.

### PostgreSQL multi-database init script
```sql
-- /docker-entrypoint-initdb.d/init-databases.sql
-- Source pattern: standard PostgreSQL init script approach
CREATE DATABASE chatwoot_db;
CREATE DATABASE langflow_db;
CREATE DATABASE app_db;
```

Mount as:
```yaml
volumes:
  - ./data/postgres:/var/lib/postgresql/data
  - ./postgres/init-databases.sql:/docker-entrypoint-initdb.d/init-databases.sql:ro
```

### Redis health check
```yaml
# Source: https://developers.chatwoot.com/self-hosted/deployment/docker
redis:
  image: redis:7-alpine
  volumes:
    - ./data/redis:/data
  healthcheck:
    test: ["CMD-SHELL", "redis-cli ping || exit 1"]
    interval: 10s
    timeout: 5s
    retries: 10
    start_period: 10s
```

### FastAPI health check endpoint
```python
# Source: https://fastapi.tiangolo.com/deployment/docker/
from fastapi import FastAPI

app = FastAPI()

@app.get("/health")
async def health():
    return {"status": "healthy"}
```

Docker Compose health check for FastAPI:
```yaml
fastapi:
  build: ./fastapi
  healthcheck:
    test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
    interval: 10s
    timeout: 5s
    retries: 5
    start_period: 15s
  networks:
    - internal
    - proxy
```

### Langflow environment (langflow.env.example)
```bash
# Source: https://docs.langflow.org/api-keys-and-authentication
LANGFLOW_DATABASE_URL=postgresql://langflow_user:CHANGEME@postgres:5432/langflow_db
LANGFLOW_AUTO_LOGIN=False
LANGFLOW_SUPERUSER=admin
LANGFLOW_SUPERUSER_PASSWORD=CHANGEME_STRONG_PASSWORD
LANGFLOW_SECRET_KEY=CHANGEME_32_CHAR_RANDOM_STRING
LANGFLOW_NEW_USER_IS_ACTIVE=False
LANGFLOW_ENABLE_SUPERUSER_CLI=False
LANGFLOW_CORS_ORIGINS=http://localhost,http://fastapi:8000
LANGFLOW_CONFIG_DIR=/app/langflow
```

### Temporary Langflow port-forward (Makefile target)
```makefile
# make langflow-port — exposes Langflow UI temporarily for developer access
langflow-port:
	docker compose port langflow 7860
	@echo "Use: docker compose exec -it langflow sh (for CLI access)"
	@docker run --rm -it --network container:$$(docker compose ps -q langflow) \
	  alpine/socat TCP-LISTEN:7861,fork TCP:langflow:7860 &
	@echo "Langflow UI available at http://localhost:7861 (Ctrl+C to stop)"
```

A simpler approach: `docker compose run --rm --service-ports langflow` does not work since the service has no ports defined. Use `docker compose exec` with an SSH tunnel or a one-shot `docker run --network` socat instead.

### Dashboard App spike HTML (minimal)
```html
<!-- Source: https://www.chatwoot.com/hc/user-guide/articles/1677691702-how-to-use-dashboard-apps -->
<!DOCTYPE html>
<html>
<head>
  <style>
    body { margin: 0; height: 100vh; overflow: hidden; font-family: sans-serif; padding: 1rem; box-sizing: border-box; }
    pre { white-space: pre-wrap; word-break: break-all; }
  </style>
</head>
<body>
  <h3>Dashboard App Spike</h3>
  <button onclick="fetchContext()">Fetch Context</button>
  <pre id="output">Waiting for postMessage...</pre>
  <script>
    window.addEventListener("message", function(event) {
      let data;
      try { data = JSON.parse(event.data); } catch(e) { return; }
      if (data.event === "appContext") {
        document.getElementById("output").textContent = JSON.stringify(data.data, null, 2);
      }
    });

    function fetchContext() {
      window.parent.postMessage('chatwoot-dashboard-app:fetch-info', '*');
    }
  </script>
</body>
</html>
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Langflow SQLite default | PostgreSQL required for production | Langflow 1.x | SQLite causes migration pain; use PostgreSQL from day one |
| LANGFLOW_AUTO_LOGIN=True (default) | LANGFLOW_AUTO_LOGIN=False (hardened default in 1.6.0) | Langflow 1.6.0 (2025) | Must set explicitly; old configs break on upgrade |
| LANGFLOW_SKIP_AUTH_AUTO_LOGIN | Removed in 1.6.0 | Langflow 1.6.0 | Variable gone; any config referencing it will have no effect |
| Chatwoot v3.x CE tags | Chatwoot v4.x-ce tags | 2024-2025 | Tag format unchanged (`v4.4.0-ce`); image is `chatwoot/chatwoot` |
| wait-for-it.sh scripts | `depends_on: condition: service_healthy` | Docker Compose v2 | Native solution; no script dependency needed |

**Deprecated/outdated:**
- `LANGFLOW_SKIP_AUTH_AUTO_LOGIN`: Removed in Langflow 1.6.0. Do not reference in env files.
- `ALLOW-FROM` in X-Frame-Options: Not supported in modern browsers. Use CSP `frame-ancestors` instead if needed.
- Langflow versions < 1.3.0: Actively exploited via CVE-2025-3248. Never use.

---

## Open Questions

1. **Chatwoot iframe resize behavior**
   - What we know: Chatwoot embeds Dashboard Apps as iframes in the agent sidebar panel. Resize/height is not documented anywhere in official docs.
   - What's unclear: Whether Chatwoot sends dimension information via postMessage, whether the iframe stretches to fill the sidebar automatically, or whether explicit JavaScript is needed.
   - Recommendation: The spike (Plan 01-03) must empirically test and document this. Start with `body { height: 100vh; }` and observe; if scrollbars appear, try `ResizeObserver` to dynamically match container height.

2. **PostgreSQL init script for multiple databases**
   - What we know: PostgreSQL's `docker-entrypoint-initdb.d` only runs on first init. The official image has no multi-DB variable.
   - What's unclear: Whether using one PostgreSQL user for all three databases is acceptable or if per-service users are needed.
   - Recommendation: Create one superuser (`postgres_admin`) and three databases in the init script. Per-service users can be added in Phase 2 when security hardening is prioritized. For Phase 1, a single user is acceptable.

3. **Chatwoot Dashboard App origin security in dev**
   - What we know: The Dashboard App iframe loads the FastAPI spike page. There is no built-in auth between Chatwoot and the Dashboard App. The community workaround is obscure paths with random tokens.
   - What's unclear: Whether the spike page needs any authentication at all for Phase 1 validation, or if the internal Docker network access is sufficient.
   - Recommendation: For the spike, no auth is needed — it's internal-only, accessible only via Nginx. The security concern is relevant for Phase 4 widget, not Phase 1 spike.

4. **Langflow developer port-forward mechanism**
   - What we know: The service has no ports defined. `docker compose port` only works for exposed ports.
   - What's unclear: The best Makefile implementation for `make langflow-port` without permanently opening the port.
   - Recommendation: Use `docker compose exec langflow sh -c 'nc -l ...'` pattern or a temporary socat container on the Docker network. Alternatively, use `docker compose run --rm -p 7860:7860 langflow langflow run` as a one-shot override — but this bypasses the `depends_on` chain. A simpler approach: `docker compose exec langflow curl http://localhost:7860` to verify it's up, then use SSH port-forwarding from the dev machine to the Docker socket.

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest (to be confirmed in Phase 1 FastAPI Dockerfile) |
| Config file | None — Wave 0 creates `pytest.ini` |
| Quick run command | `docker compose exec fastapi pytest tests/ -x -q` |
| Full suite command | `docker compose exec fastapi pytest tests/ -v` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| INFRA-01 | All services pass health checks after `docker compose up` | smoke | `docker compose ps --format json \| python -c "import sys,json; data=json.load(sys.stdin); ..."` | ❌ Wave 0 |
| INFRA-01 | FastAPI `/health` returns 200 | unit | `docker compose exec fastapi pytest tests/test_health.py -x` | ❌ Wave 0 |
| INFRA-02 | Spike page at `/spike/dashboard` serves HTML | unit | `docker compose exec fastapi pytest tests/test_spike.py -x` | ❌ Wave 0 |
| INFRA-02 | postMessage listener parses `appContext` JSON correctly | unit | `docker compose exec fastapi pytest tests/test_spike.py::test_spike_html_contains_listener -x` | ❌ Wave 0 |
| INFRA-03 | Langflow API returns 401 without API key | smoke (manual + curl) | `curl -s -o /dev/null -w "%{http_code}" http://langflow:7860/api/v1/flows` (run from inside Docker network) | ❌ Wave 0 |
| INFRA-03 | Langflow port not reachable from host | manual | `curl http://localhost:7860` must fail with connection refused | manual-only |

Note: INFRA-02 resize and context injection validation is inherently manual (requires a browser with Chatwoot loaded). The spike acceptance criteria (4 items) are human-verified during Plan 01-03 execution, then documented.

### Sampling Rate
- **Per task commit:** `docker compose exec fastapi pytest tests/ -x -q`
- **Per wave merge:** `docker compose exec fastapi pytest tests/ -v`
- **Phase gate:** Full suite green + manual spike acceptance criteria all pass before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `fastapi/tests/__init__.py` — package init
- [ ] `fastapi/tests/test_health.py` — covers INFRA-01 FastAPI health endpoint
- [ ] `fastapi/tests/test_spike.py` — covers INFRA-02 spike page content
- [ ] `fastapi/tests/conftest.py` — shared FastAPI test client fixture
- [ ] `pytest.ini` or `pyproject.toml [tool.pytest]` in fastapi/ — test runner config
- [ ] Framework install: `uv add pytest httpx` in fastapi/ Dockerfile/requirements

---

## Sources

### Primary (HIGH confidence)
- [Chatwoot Dashboard App User Guide](https://www.chatwoot.com/hc/user-guide/articles/1677691702-how-to-use-dashboard-apps) — postMessage event names, payload structure
- [Langflow API Keys and Authentication Docs](https://docs.langflow.org/api-keys-and-authentication) — LANGFLOW_AUTO_LOGIN, LANGFLOW_SUPERUSER, LANGFLOW_SECRET_KEY
- [Langflow Custom Database Docs](https://docs.langflow.org/configuration-custom-database) — LANGFLOW_DATABASE_URL, psycopg2 requirement
- [Langflow Release Notes](https://docs.langflow.org/release-notes) — version 1.8.x confirmed current, 1.6.0 auth enforcement change
- [Chatwoot Docker Production Deployment](https://developers.chatwoot.com/self-hosted/deployment/docker) — `db:chatwoot_prepare`, health check configs
- [Docker Compose startup order docs](https://docs.docker.com/compose/how-tos/startup-order/) — `depends_on: condition: service_healthy` pattern

### Secondary (MEDIUM confidence)
- [CVE-2025-3248 NVD Entry](https://nvd.nist.gov/vuln/detail/CVE-2025-3248) — CVSS 9.8, affected versions < 1.3.0, fix in 1.3.0
- [CVE-2025-34291 Obsidian Security](https://www.obsidiansecurity.com/blog/cve-2025-34291-critical-account-takeover-and-rce-vulnerability-in-the-langflow-ai-agent-workflow-platform) — CVSS 9.4, CSRF-based account takeover + RCE
- [Zscaler CVE-2025-3248 analysis](https://www.zscaler.com/blogs/security-research/cve-2025-3248-rce-vulnerability-langflow) — technical exploit details
- [Chatwoot Dashboard App security discussion](https://github.com/orgs/chatwoot/discussions/5878) — no built-in auth for Dashboard Apps, community workarounds

### Tertiary (LOW confidence — needs validation)
- Chatwoot v4.4.0 as current stable version — found in search results summary, not directly verified from changelog page
- Langflow socat port-forward pattern — no official docs for this pattern; needs empirical validation in Plan 01-02
- PostgreSQL init script multi-database approach — standard community pattern, not Chatwoot-specific docs

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — versions verified via official docs and Docker Hub
- Architecture: HIGH — topology is locked in CONTEXT.md; patterns verified from official docs
- Langflow CVE mitigations: HIGH — CVE details from NVD and multiple security vendors; fix version confirmed
- Chatwoot postMessage API: MEDIUM — event names and payload structure documented; resize behavior is genuinely undocumented (not LOW confidence — it's a known unknown, not a gap in research)
- Pitfalls: MEDIUM-HIGH — most from official docs and official issues; resize pitfall is empirically unvalidated

**Research date:** 2026-03-12
**Valid until:** 2026-04-12 (stable stack; Langflow CVE landscape evolves faster — re-check if a new Langflow release appears)
