# Phase 1: Infrastructure - Context

**Gathered:** 2026-03-12
**Status:** Ready for planning

<domain>
## Phase Boundary

The complete self-hosted stack is running from a single `docker compose up` command. All services (Chatwoot, Langflow, PostgreSQL, Redis, FastAPI, Nginx) pass health checks. Langflow is hardened against known CVEs and isolated from external access. The Chatwoot Dashboard App iframe embedding mechanism is validated via a spike before any UI work begins.

</domain>

<decisions>
## Implementation Decisions

### Service Topology
- Nginx is the single external gateway — only container with exposed ports
- All other services (Chatwoot, Langflow, FastAPI) are internal-only, accessed through Nginx routes
- Data persistence via bind mounts to `./data` (e.g., `./data/postgres`, `./data/redis`) — visible in project tree for inspection/backup
- Single PostgreSQL instance with separate databases per service: `chatwoot_db`, `langflow_db`, `app_db`
- Docker native health checks on each service with `depends_on: condition: service_healthy` for startup ordering

### Langflow Hardening
- Langflow container has NO exposed ports — only reachable from internal Docker network
- Nginx does NOT proxy to Langflow — only FastAPI talks to it
- Defense in depth: network isolation AND Langflow API key required for all endpoints
- FastAPI stores the Langflow API key in its environment variables
- PostgreSQL backend from day one (shared instance, `langflow_db`) — no SQLite, avoiding irreversible migration pain
- Developer access to Langflow UI via temporary port forward (`docker compose port` or make target) — no permanent exposure

### Dashboard App Spike
- Minimal test page served by FastAPI at `/spike/dashboard` — static HTML that logs postMessage events
- Acceptance bar (all four must pass):
  1. postMessage received and logged from Chatwoot with conversation context
  2. Iframe resizes correctly to sidebar dimensions without scrollbars/overflow
  3. Context injection proven — test page reads and displays conversation/contact data from postMessage payload
  4. If any fails, document the limitation and the browser extension fallback path
- Chatwoot Dashboard App creation steps documented as a manual guide — no seed script or API automation
- Spike route (`/spike/dashboard`) can be removed after Phase 4 widget is built

### Dev Workflow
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

</decisions>

<specifics>
## Specific Ideas

No specific requirements — open to standard approaches for Docker Compose infrastructure.

</specifics>

<code_context>
## Existing Code Insights

### Reusable Assets
- None — greenfield project with no existing code

### Established Patterns
- None — patterns will be established by this phase

### Integration Points
- FastAPI is the central application service — connects to PostgreSQL, Redis, Langflow, and serves the spike test page
- Nginx reverse proxy routes external traffic to Chatwoot and FastAPI
- Langflow connects to PostgreSQL (langflow_db) and is called only by FastAPI

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 01-infrastructure*
*Context gathered: 2026-03-12*
