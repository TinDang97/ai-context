# Pitfalls Research

**Domain:** Enterprise Foundation — Adding Supabase Auth, RBAC/RLS, Observability, API Security, CI/CD, and TLS to an existing FastAPI/Next.js/PostgreSQL self-hosted platform (v2.0)
**Researched:** 2026-03-17
**Confidence:** HIGH (Supabase official docs verified; RLS footguns verified via bytebase.com post-mortem; GoTrue architecture verified via supabase/auth GitHub; SSE/JWT gap verified via W3C spec; Nginx SSE buffering verified; RLS+pooling verified via pgbouncer docs; community discussion verified via GitHub orgs/supabase/discussions/39820)

---

## Critical Pitfalls

### Pitfall 1: Full Supabase Self-Hosted Adds 11 Containers to an Already 9-Container Stack

**What goes wrong:**
The project currently runs 9 containers. Full Supabase self-hosted adds: `studio`, `kong`, `auth` (GoTrue), `rest` (PostgREST), `realtime`, `storage`, `imgproxy`, `meta`, `supavisor`, `analytics` (Logflare), and `vector` — 11 additional containers. Adding the observability stack (Prometheus, Loki, Grafana, Promtail, Node Exporter) adds 5 more. Total: 25 containers on a single host.

On a 16GB RAM machine, Supabase alone at startup requires ~4GB RAM (confirmed by official docs). Combined with the existing stack consuming ~4-6GB and the observability stack consuming ~2-3GB, the machine is at or past its limit at idle — before handling any real traffic. The `analytics` (Logflare) service is specifically documented by community users as the worst offender: excessive CPU, RAM consumption, and frequent startup failures (verified: GitHub orgs/supabase/discussions/39820).

**Why it happens:**
Teams install Supabase self-hosted using the official `docker-compose.yml` unchanged because that is the path documented. They only need GoTrue for JWT auth + RLS, but the docker-compose bundles PostgREST, Realtime, Storage, Studio, and the analytics pipeline as defaults. It is not obvious which services can be safely removed without breaking the auth flow.

**How to avoid:**
Run the minimum viable Supabase subset. For this project, the only required Supabase components are:
- `auth` (GoTrue) — JWT issuance and user management
- `kong` — required as the API gateway that GoTrue uses for routing (GoTrue exposes on port 9999 internally; Kong routes `/auth/v1/*` externally)
- `db` (postgres) — GoTrue requires its `auth` schema in a PostgreSQL database

Explicitly remove from docker-compose.yml before first deployment: `studio`, `realtime`, `storage`, `imgproxy`, `meta`, `supavisor`, `analytics`, `vector`. Test that `auth` container starts cleanly with only `kong` and the existing PostgreSQL instance (not a second Postgres — GoTrue can be pointed at the existing project database by configuring its schema). Add resource limits via Docker Compose `deploy.resources.limits` for every container: without limits, one OOM container can cascade and take down the whole stack.

**Warning signs:**
- `docker stats` showing total memory allocation approaching 12GB at idle on a 16GB host
- `supabase-analytics` container restarting repeatedly in `docker compose ps`
- All containers up but host swap usage visible in `free -h` output
- First `docker compose up` takes >5 minutes to stabilize (healthchecks failing on analytics)

**Phase to address:**
Auth Foundation phase — define the stripped-down Supabase compose file before standing up any services. Do not use the upstream `docker-compose.yml` unmodified.

---

### Pitfall 2: GoTrue Requires Kong — Cannot Be Run Completely Standalone

**What goes wrong:**
GoTrue (supabase/auth) is the only auth component needed, but it is not truly standalone. By default it expects to be accessed via Kong at `http://kong:8000/auth/v1/*`. Kong handles JWT validation headers and routes the `/auth/v1/` prefix. Running GoTrue on port 9999 directly (bypassing Kong) works but requires manually configuring `GOTRUE_SITE_URL`, `GOTRUE_JWT_SECRET`, and the SMTP settings without the Kong wrapper. The official self-hosting guide only documents the Kong-fronted path.

More critically: GoTrue requires a PostgreSQL database with the `auth` schema pre-populated via its own migrations. Running GoTrue against the existing project Postgres is possible but carries risk: Supabase manages `auth.*` schema migrations internally. When you upgrade GoTrue's Docker image version, it auto-runs migrations against the `auth` schema. If the GoTrue version in docker-compose drifts from the migrations shipped in the image, the auth container fails to start and blocks authentication for the entire platform.

**Why it happens:**
The assumption is "just use GoTrue = just one container." In practice GoTrue + Kong is the minimum supported pair, and attaching GoTrue to an existing PostgreSQL adds a schema migration dependency that is opaque (no changelog for `auth.*` migrations in the standard self-hosting docs).

**How to avoid:**
Two viable paths:
1. **Minimum Supabase (auth + kong + existing postgres):** Configure GoTrue to use the existing `aictx` PostgreSQL instance by setting `GOTRUE_DB_DRIVER=postgres` and `GOTRUE_DB_DATABASE_URL` pointing at `postgresql://postgres:pass@db:5432/aictx`. GoTrue creates the `auth` schema on first start. Pin the GoTrue Docker image to a specific version tag (not `latest`) in docker-compose and document the version. When upgrading, test the migration in a separate Postgres volume before production.

2. **Alternative — Logto (OIDC, ~2 containers):** Logto is a modern OIDC/OAuth2 provider with a single `logto` container + PostgreSQL. It provides JWT issuance, RBAC, and OIDC discovery endpoint. Smaller footprint than Supabase, but losing RLS integration means building RBAC manually in FastAPI middleware instead. Appropriate if Supabase RLS is not being used.

**Warning signs:**
- GoTrue container in `Restarting` loop with `migration failed` in logs
- Kong container starts but returns 503 on `/auth/v1/` (GoTrue not healthy yet)
- `auth` schema missing from the PostgreSQL database after GoTrue crash

**Phase to address:**
Auth Foundation phase — pin GoTrue version, document migration dependency, and test auth schema creation against the existing database before any feature work begins.

---

### Pitfall 3: RLS SET SESSION Leaks Tenant Context Across Connection Pool

**What goes wrong:**
The standard approach for RLS context injection in SQLAlchemy is to run `SET app.current_user_id = 'uuid'` before queries. Using `SET` (which defaults to `SET SESSION`) with any connection pooler (including SQLAlchemy's own built-in pool) poisons the connection: when the connection is returned to the pool after a request, the next request on the same connection inherits the previous user's `app.current_user_id`. User A's request inadvertently sees User B's rows if the pool hands User B the same connection that User A previously used.

This is catastrophic in a multi-tenant context. It is also silent — no error is raised. The wrong data is returned and stored without any indication that cross-tenant access has occurred.

**Why it happens:**
Developers read examples showing `session.execute(text("SET app.current_user_id = :uid"), {"uid": user_id})` and don't qualify it with `LOCAL`. The difference between `SET` and `SET LOCAL` is a single word and easy to miss, especially when copying patterns from tutorials that run on single-connection test databases where the issue never surfaces.

**How to avoid:**
Always use `SET LOCAL` inside a transaction. In SQLAlchemy async, implement via the `after_begin` event listener on the session factory:

```python
from sqlalchemy import event, text

@event.listens_for(async_session_factory.sync_session_class, "after_begin")
def set_rls_context(session, transaction, connection):
    # This fires INSIDE the transaction — SET LOCAL scoped to this tx only
    connection.execute(text("SET LOCAL app.current_user_id = :uid"), {"uid": session.info.get("user_id", "")})
```

Inject `user_id` into `session.info` before executing queries. `SET LOCAL` is automatically reset when the transaction ends (commit or rollback), so the connection returns to the pool clean. Add an integration test that verifies: two concurrent requests with different user IDs do not see each other's rows even when using the same SQLAlchemy engine connection pool.

**Warning signs:**
- Any `SET app.*` statement without the `LOCAL` keyword in the codebase
- Test: query as User A, return connection to pool, query as User B without setting context, observe User B sees User A's rows
- SQLAlchemy `after_begin` event listener not present in the codebase (means RLS context is set imperatively per-request, risking missed calls)
- `pg_stat_activity` showing `application_name` with user identifiers that change mid-session

**Phase to address:**
Auth Foundation / RLS implementation phase — the `SET LOCAL` pattern must be established before any RLS policies are applied. Enabling RLS without correct context injection silently blocks all queries (returns empty results, not errors).

---

### Pitfall 4: RLS Enabled on Tables Locks Out Alembic Migrations and Background Workers

**What goes wrong:**
When RLS is enabled on `customer_profiles`, `conversation_meta`, `assist_notifications`, and other core tables, Alembic migration scripts that connect as the application user (not a superuser) will fail with "permission denied" or silently operate on 0 rows if a `USING` clause blocks them. Procrastinate background workers running as the same application database role will fail to read or write rows they previously accessed freely.

PostgreSQL's default behavior: superusers bypass RLS. Table owners bypass RLS unless `FORCE ROW LEVEL SECURITY` is set. If the application runs as a role that is also the table owner (common in development setups where the app connects as `postgres`), all RLS policies are silently bypassed during development. The platform appears to work correctly until deployed with a restricted role in production — at which point all queries return empty or fail.

**Why it happens:**
Two failure modes:
1. Development uses `postgres` superuser for everything. RLS policies are written and tested but never actually enforced during development (superusers bypass RLS). Production uses a restricted role. Production fails, development was always working.
2. RLS policies are correct for interactive user requests but don't account for the application's service role (background workers, Procrastinate tasks, Alembic migrations) which need unfiltered table access.

**How to avoid:**
Create three distinct PostgreSQL roles:
- `aictx_admin` — superuser equivalent, used only by Alembic migrations. Never used by the application at runtime.
- `aictx_service` — BYPASSRLS privilege, used by Procrastinate workers and internal background tasks that legitimately need unfiltered access.
- `aictx_user` — regular role, subject to all RLS policies. Used by all request-handling paths.

Apply `ALTER TABLE ... FORCE ROW LEVEL SECURITY` to all RLS-protected tables. Test all RLS policies specifically with `aictx_user` (not `postgres`). Run Alembic migrations with `aictx_admin` credentials in both CI and production. The Alembic database URL in `.env` must point to `aictx_admin`, not the application's `aictx_user`.

**Warning signs:**
- Development setup connects to PostgreSQL as `postgres` or any superuser role
- `ALTER TABLE ... FORCE ROW LEVEL SECURITY` not present in migration scripts
- Alembic `env.py` uses the same `DATABASE_URL` as the FastAPI application
- Procrastinate worker tasks that run as `aictx_user` return empty results from tables they previously accessed

**Phase to address:**
Auth Foundation / RLS implementation phase — role separation must be established as part of the initial schema migration before any RLS policies are applied.

---

### Pitfall 5: JWT Validation Blocks the Async Event Loop in FastAPI Middleware

**What goes wrong:**
JWT verification libraries (e.g., `python-jose`, `PyJWT`) perform signature verification synchronously. When implemented as a FastAPI middleware (not a dependency), the sync verification code runs on the event loop thread, blocking all concurrent requests for the duration of the cryptographic operation (~0.5-2ms per token). At low load this is imperceptible, but under concurrent SSE connections (each SSE stream holds an open connection that passes through middleware on establishment), the cumulative blocking is measurable. More critically, if JWKS endpoint fetching is done synchronously in middleware (fetching Supabase's public key from `/.well-known/jwks.json` to verify RS256 tokens), the HTTP request to the JWKS endpoint blocks the event loop until the key is fetched — typically 50-200ms. During a JWKS fetch, all other requests on the FastAPI process wait.

**Why it happens:**
Middleware in FastAPI/Starlette runs for every request in the async chain but does not automatically run in a thread pool executor. Developers add `import jose; jose.jwt.decode(token, key)` directly in `async def dispatch(request, call_next)` without wrapping it in `asyncio.run_in_executor`. JWKS caching is an afterthought — first implementation fetches the JWKS URL on every request.

**How to avoid:**
- Cache the JWKS key in module-level state at application startup. Refresh only when a signature verification fails with `InvalidSignatureError` (lazy refresh pattern). Never fetch JWKS on every request.
- Use `python-jose` via `await asyncio.get_event_loop().run_in_executor(None, jose.jwt.decode, token, key, algorithms)` or use an async-native JWT library.
- Implement JWT verification as a FastAPI `Depends` dependency (not middleware) so it only runs on protected endpoints and is integrated into FastAPI's async execution model.
- Pre-compute the decoded HMAC/RS256 key object at startup; pass the key object (not the raw PEM string) to the decode function to avoid key parsing overhead per request.

**Warning signs:**
- `await asyncio.get_event_loop().run_in_executor(None, ...)` absent from any JWT decode call
- JWKS URL is fetched via `requests.get()` (sync) anywhere in the middleware
- FastAPI process latency spikes visible in Langfuse traces during periods of high concurrent connections
- JWKS fetch appears in request traces with 100-200ms duration

**Phase to address:**
Auth Foundation phase — JWKS caching and async-safe verification must be implemented from the first version of the JWT middleware. Do not defer as an optimization.

---

### Pitfall 6: SSE Connections Cannot Use Authorization Headers — Token-in-URL Leaks to Logs

**What goes wrong:**
The native browser `EventSource` API (W3C spec) does not support custom headers. This means `Authorization: Bearer <token>` cannot be sent with SSE connections. The two common workarounds each introduce a specific vulnerability:

1. **Token in URL query parameter** (`/api/v1/assist/stream?token=eyJ...`): The token appears in server access logs, nginx logs, browser history, and any intermediate proxy logs. JWT tokens are long-lived credentials — log exposure is a real attack surface. This is the most common workaround and the most problematic.

2. **Cookie-based auth for SSE**: Set a `HttpOnly; SameSite=Strict; Secure` cookie after login for use with SSE connections. This is the correct approach but requires the FastAPI SSE endpoint to read from the cookie instead of the Authorization header, which is a different auth path from all other API endpoints.

**Why it happens:**
The EventSource limitation is non-obvious. Developers discover it only when implementing SSE auth and reach for the simplest workaround (query param). The cookie approach requires understanding the difference between CORS credential modes and complicates the CORS configuration.

**How to avoid:**
Use short-lived one-time SSE tickets:
1. Client calls `POST /api/v1/auth/sse-ticket` with the Bearer token in the Authorization header. Server validates the JWT, issues a short-lived (30-60 second TTL) opaque ticket stored in `kv_cache` (PostgreSQL UNLOGGED table already exists for this purpose). Returns `{"ticket": "opaque-uuid"}`.
2. Client opens `EventSource("/api/v1/assist/{id}/stream?ticket=opaque-uuid")`. Server validates the ticket on SSE connection establishment, retrieves the associated user identity, then deletes the ticket (one-time use).
3. The ticket in the URL is short-lived and single-use — even if logged, it is useless within seconds of use.

Alternatively: use the `@microsoft/fetch-event-source` polyfill for the Next.js frontend, which supports custom headers via `fetch` instead of `EventSource`. This approach works for browser clients and is already partially applicable since the dashboard uses Next.js (not a constraint-limited embedded context).

**Warning signs:**
- `EventSource` instantiated with a URL that contains `?token=` or `?jwt=` in production code
- nginx access logs contain JWT tokens (inspect with `grep "eyJ" access.log`)
- `document.cookie` not set for any auth-related cookie after login (cookie approach not implemented)
- No `POST /auth/sse-ticket` endpoint (ticket approach not implemented)

**Phase to address:**
Auth Foundation phase — the SSE authentication strategy must be decided before building any authenticated SSE endpoint. Retrofitting SSE auth after building 3 SSE streams is significantly more expensive.

---

### Pitfall 7: Big-Bang Auth Rollout Breaks Existing API Consumers (Langflow Callbacks, Chatwoot Webhooks)

**What goes wrong:**
The platform currently has zero authentication on REST endpoints. Several internal callers depend on this:
- Langflow callbacks call `/api/v1/langflow/callback` with only `Authorization: Bearer {LANGFLOW_CALLBACK_SECRET}` (a static bearer token, not a JWT)
- Chatwoot webhooks call `/api/v1/ingest/webhook` with HMAC verification only — no JWT
- The Next.js dashboard calls `/api/v1/conversations`, `/api/v1/analytics`, etc. with no auth headers

If a middleware is added that requires a valid Supabase JWT on all requests, all three callers break simultaneously on deploy. Because these callers are running inside Docker Compose (Langflow, Chatwoot) or are the frontend (Next.js), the breakage is total: the entire platform stops working.

**Why it happens:**
Auth is added as middleware applied globally to the FastAPI app. The developer adds `app.add_middleware(JWTAuthMiddleware)` and deploys. The Langflow callback suddenly returns 401. The Chatwoot webhook stops processing. The dashboard shows empty data.

**How to avoid:**
Implement a route-exempt list in the JWT middleware. The middleware reads a configurable set of paths that bypass JWT verification. On initial deploy, set `AUTH_EXEMPT_PATHS = ["/api/v1/ingest/webhook", "/api/v1/langflow/callback", "/api/v1/health"]`. Gradually add paths to the protected list as each caller is updated. The migration sequence:
1. Deploy JWT middleware with `AUTH_REQUIRED=false` env flag (middleware validates tokens when present but does not reject missing tokens — "permissive mode")
2. Update Next.js dashboard to send Supabase JWT on all API calls
3. Test dashboard functionality with real tokens
4. Switch `AUTH_REQUIRED=true` (now rejects missing tokens, but webhook/callback exemptions remain)
5. Update Langflow callback to use a service JWT (long-lived service token from Supabase)
6. Remove exemptions one by one after each caller is updated

**Warning signs:**
- JWT middleware applied at app level with no exempt paths
- `AUTH_REQUIRED` feature flag absent from the configuration
- Chatwoot webhook endpoint and JWT validation both active simultaneously without a plan for HMAC-only callers
- Langflow callback returning 401 in logs during the auth migration

**Phase to address:**
Auth Foundation phase — the exempt-path list and `AUTH_REQUIRED` flag are prerequisites to any deployment of JWT middleware. Do not deploy auth as a big-bang change.

---

### Pitfall 8: Supabase Auth Schema Migrations Conflict With Alembic When Both Manage the Same PostgreSQL Instance

**What goes wrong:**
The existing project uses Alembic for all schema changes. GoTrue (supabase/auth) manages its own `auth.*` schema via internal Go migration code that runs at container startup. When GoTrue runs its migrations, it modifies the `auth` schema in the same PostgreSQL instance that Alembic manages.

Two specific conflicts:
1. GoTrue creates its own `migrations` tracking table (`auth.schema_migrations`) separate from Alembic's `alembic_version`. If a GoTrue upgrade runs migrations that fail mid-way (e.g., due to a permission error), the `auth.schema_migrations` table may be in a partially-applied state that blocks subsequent GoTrue startup — with no way to fix it via Alembic since Alembic has no visibility into `auth.*` schema.
2. If Alembic ever needs to query or reference `auth.users` (e.g., to add a foreign key from `customer_profiles.user_id -> auth.users.id`), Alembic migration scripts must account for the fact that the `auth.users` table was created by GoTrue, not Alembic. Alembic's `--autogenerate` will attempt to drop or recreate tables it finds in the migration-managed schema that it didn't create — potentially including `auth.users` if schema detection is misconfigured.

**Why it happens:**
GoTrue's migration model is opaque to Alembic. The two systems operate independently on the same PostgreSQL instance without any coordination mechanism. Developers assume Alembic manages all schema changes and are unaware that GoTrue modifies `auth.*` on every startup.

**How to avoid:**
- Constrain Alembic's schema scan to the `public` schema only. In `alembic.ini` and `env.py`, set `include_schemas = False` or explicitly restrict to `['public']`. This prevents Alembic from detecting (and attempting to manage) the `auth` schema.
- Never add Alembic migrations that reference `auth.*` tables directly. Instead, create a `user_accounts` table in the `public` schema that stores a `supabase_user_id UUID REFERENCES auth.users(id)` — the cross-schema reference is read-only from Alembic's perspective.
- Pin GoTrue Docker image to a specific version tag. Before upgrading the GoTrue version, run the new container against a test database copy and verify all `auth.*` migrations succeed before upgrading production.
- Add a healthcheck script that verifies the GoTrue `auth.schema_migrations` state matches the expected version after each deployment.

**Warning signs:**
- Alembic `--autogenerate` detecting tables in the `auth` schema and generating DROP TABLE statements
- GoTrue container logs showing `migration failed` or `migration already applied in wrong state`
- `auth.schema_migrations` table missing after GoTrue container crash + restart
- Foreign keys from `public.*` tables directly referencing `auth.users` created via Alembic migrations

**Phase to address:**
Auth Foundation phase — Alembic schema restriction must be in place before GoTrue first starts against the production database.

---

### Pitfall 9: Prometheus Label Cardinality Explosion From FastAPI Route Parameters

**What goes wrong:**
If Prometheus metrics include dynamic route parameters as labels (e.g., `endpoint="/api/v1/assist/{conversation_id}/stream"` labeled with the actual conversation ID value), each unique conversation ID creates a new time series. With 1,000 conversations, 1,000 time series are created for a single metric. With 10 metrics instrumented this way, Prometheus's memory usage balloons to several GB and query performance degrades severely. This is the "cardinality explosion" problem — Prometheus stores all unique label combinations as separate time series in memory.

The same problem affects Loki if log lines include conversation IDs, user IDs, or request IDs as labels (rather than as log content).

**Why it happens:**
Developers instrument FastAPI endpoints by passing `request.url.path` directly as a Prometheus label, which includes the resolved path with actual IDs. Or they add `user_id` as a Prometheus label for per-user request counting. Each unique ID value explodes cardinality.

**How to avoid:**
- For Prometheus: use the **route template** as the label, not the resolved path. FastAPI provides `request.scope["path"]` (resolved) and `request.scope["route"].path` (template: `/api/v1/assist/{conversation_id}/stream`). Always use the template. Never use user IDs, conversation IDs, or request IDs as Prometheus label values.
- For Loki: use only structural labels (`service_name`, `environment`, `log_level`). Put conversation IDs, user IDs, and request IDs in the log message body, not as Loki labels. Query them with `|= "conversation_id=abc"` filter expressions, not label matchers.
- On a 16GB host: configure Prometheus with `--storage.tsdb.retention.time=7d` and `--query.max-samples=5000000` to cap memory usage. Allocate max 512MB to Prometheus via Docker resource limits. If metrics exceed this, the configuration has a cardinality problem.

**Warning signs:**
- `prometheus_http_request_duration_seconds` metric has thousands of distinct `handler` label values (visible in Prometheus UI → Status → TSDB Status)
- Prometheus container memory usage exceeds 1GB on a single-host development stack
- `topk(10, count by(__name__)({__name__=~".+"}))` Prometheus query returns metrics with >10,000 series
- Loki stream count visible via `sum(count_over_time({service="aictx"}[1h]))` growing faster than request rate

**Phase to address:**
Observability phase — label design must be reviewed before any metrics are deployed to production. Fix cardinality before enabling scraping on all containers.

---

### Pitfall 10: Traefik/Caddy SSE Buffering Requires Explicit Configuration — Not Plug-and-Play

**What goes wrong:**
The project currently uses Nginx with explicit `proxy_buffering off` and `X-Accel-Buffering: no` for SSE streams (already solved in v1.3). If the reverse proxy is migrated to Traefik or Caddy for TLS termination and automatic certificate management, SSE buffering must be explicitly reconfigured.

Traefik: the `buffering` middleware buffers responses by default. A Traefik deployment without explicitly disabling response buffering causes SSE events to queue in Traefik's memory and release in bursts, breaking the real-time assist UX. Reported in the Traefik community forum for v2 and v3 (confirmed in search results). Caddy requires `flush_interval -1` in the reverse_proxy directive.

Additionally, Traefik's default 100-second HTTP timeout kills long-lived SSE connections that idle between events. SSE connections that sit open for 10 minutes (waiting for the next assist notification) will be terminated by Traefik's default read timeout.

**Why it happens:**
Documentation for Traefik and Caddy focuses on HTTP/1.1 reverse proxying for standard request-response patterns. SSE is a long-lived HTTP/1.1 connection that requires immediate flush semantics, which must be explicitly opted into. The Nginx configuration knowledge from v1.3 does not translate automatically to the new proxy.

**How to avoid:**
If migrating to Traefik: disable the buffering middleware for the aictx service, and set `readTimeout` and `responseHeaderTimeout` to 0 (infinite) for the aictx router. In Traefik labels:
```yaml
- "traefik.http.middlewares.nobuffer.buffering.maxRequestBodyBytes=0"
- "traefik.http.routers.aictx-sse.middlewares=nobuffer"
```
If migrating to Caddy: add `flush_interval -1` to the `reverse_proxy` block for `/api/v1/assist/*/stream` and `/api/v1/team/*/stream`.

If keeping Nginx: no change needed. The existing configuration already handles SSE correctly. The migration to Traefik/Caddy is a net cost, not a net gain, unless ACME (automatic TLS) is the specific driver.

**Warning signs:**
- SSE events arrive in bursts (5-10 events at once) instead of individually after migrating to Traefik/Caddy
- SSE connections dropped after ~100 seconds in Traefik (default timeout)
- New proxy in place but `X-Accel-Buffering` header no longer present in responses (Traefik strips unknown headers)
- Caddy access logs showing `context deadline exceeded` for SSE endpoint connections

**Phase to address:**
Reverse Proxy / TLS phase — SSE buffering and timeout configuration must be tested against the existing SSE endpoints before cutover. Use a canary deployment: run new proxy alongside Nginx, route a single SSE endpoint through it first, verify event delivery before full cutover.

---

### Pitfall 11: Docker-in-Docker CI Requires Privileged Mode — Security and Volume Mount Conflicts

**What goes wrong:**
Using Docker-in-Docker (DinD) for CI pipelines (building and testing Docker images within a GitHub Actions self-hosted runner that is itself a Docker container) requires `--privileged` mode. Privileged containers have root access to the host kernel. On a self-hosted machine that also runs the production stack, a misconfigured or compromised CI runner can directly access and modify production containers and volumes.

Additionally, Docker volume mounts from a DinD container use the outer container's filesystem paths, not the host's. A common symptom: CI pipeline mounts `$(pwd):/workspace` expecting the build context, but inside the DinD container `$(pwd)` resolves to the outer container's path, not the host path. Build context is empty or incorrect, causing silent failures in Docker builds.

**Why it happens:**
Self-hosted GitHub Actions runners are commonly deployed as Docker containers for isolation. DinD is the standard approach for running Docker builds within those containers. Developers follow DinD setup tutorials without considering that the CI runner shares a host with production services.

**How to avoid:**
Prefer Docker socket mounting (`-v /var/run/docker.sock:/var/run/docker.sock`) over true DinD. The Docker socket approach avoids `--privileged` mode and shares the host Docker daemon. Security tradeoff: any CI job with socket access can interact with all containers on the host. Mitigate by using rootless Docker or by running the self-hosted runner VM separately from the production stack (recommended: separate runner VM or use GitHub-hosted runners with GHCR for image caching).

For volume mounts in socket-mounted CI: always use `DOCKER_HOST` and `--volumes-from` patterns that reference the runner container itself, or use `docker buildx build` with `--file` and explicit build context paths rather than relying on `$(pwd)` resolution.

**Warning signs:**
- GitHub Actions self-hosted runner configured with `--privileged` flag
- Runner container and production containers on the same Docker network
- CI job `docker build` completes but produces empty images (build context missing due to path resolution)
- Production containers visible in `docker ps` from within a CI job (socket exposure to runner)

**Phase to address:**
CI/CD phase — define runner isolation boundaries before any CI pipeline is operational. Do not share the Docker socket between CI and production on the same host without explicit network isolation.

---

### Pitfall 12: CORS Wildcard Combined With Credentials Mode Breaks Browser Fetch

**What goes wrong:**
When adding CORS middleware to FastAPI, setting `allow_origins=["*"]` with `allow_credentials=True` is rejected by all browsers with `CORS error: The value of the 'Access-Control-Allow-Origin' header in the response must not be the wildcard '*' when the request's credentials mode is 'include'`. This silently breaks the Next.js dashboard and any browser-based API client that sends cookies or Authorization headers.

The project will use Supabase Auth, which issues JWTs that the Next.js frontend sends via `Authorization: Bearer`. If `allow_credentials=True` is set (required for cookie-based SSE auth — see Pitfall 6), the CORS middleware must list explicit origins, not `*`.

**Why it happens:**
Tutorial examples show `allow_origins=["*"]` as a quick-start configuration. Developers add `allow_credentials=True` when enabling cookie auth without understanding the browser spec incompatibility between wildcard origins and credentials mode.

**How to avoid:**
Set `allow_origins` explicitly: `allow_origins=["http://localhost:3000", "https://yourdomain.com"]` and load from environment variables (`CORS_ALLOWED_ORIGINS` as a comma-separated list). Never use `allow_origins=["*"]` in production. In FastAPI:
```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,  # From env, never "*"
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
```

**Warning signs:**
- `allow_origins=["*"]` and `allow_credentials=True` present simultaneously in any FastAPI middleware configuration
- Browser console shows `CORS error` after adding credentials to requests
- Dashboard API calls work in Postman (no CORS) but fail in the browser

**Phase to address:**
API Security phase — CORS configuration must be verified with the browser at the same time credentials are added. Test in the browser, not just with curl or Postman.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Run full Supabase docker-compose unchanged | Zero config effort | 11 extra containers; analytics service causes OOM on 16GB host | Never — always strip to auth+kong minimum |
| Use `SET` instead of `SET LOCAL` for RLS context | Save one word | Cross-user data leakage via connection pool; catastrophic in multi-tenant context | Never |
| Apply JWT middleware globally with no exempt paths | Simpler code | Big-bang breakage of Langflow callbacks and Chatwoot webhooks on deploy | Never — always implement exempt list and permissive mode first |
| JWT token in SSE URL query parameter | Simplest SSE auth workaround | Token in server logs, browser history, and proxy logs indefinitely | Development only; never in production |
| Prometheus labels with conversation/user IDs | Fine-grained observability | Cardinality explosion; Prometheus OOM on 16GB host | Never — use route templates, not dynamic IDs |
| Docker socket mount for CI on production host | Easy DinD without privileged mode | CI jobs can interact with all production containers | Only if runner is network-isolated from production; prefer separate host |
| Alembic managing full database including `auth.*` | Single migration tool | Alembic autogenerate drops GoTrue-managed tables; two migration systems fight | Never — explicitly restrict Alembic to `public` schema |
| GoTrue pointing at `latest` image tag | Always gets new features | GoTrue migration failure on unplanned upgrades; auth outage | Never — always pin version tags |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| GoTrue + Existing PostgreSQL | Running GoTrue with its own Postgres container (adding a second database) | Configure `GOTRUE_DB_DATABASE_URL` to use the existing aictx PostgreSQL instance; GoTrue creates `auth` schema on first start |
| SQLAlchemy Async + RLS | `SET app.current_user_id` without `LOCAL` keyword | Use `SET LOCAL` inside `after_begin` event listener; context resets automatically on transaction end |
| Alembic + GoTrue auth schema | `--autogenerate` detecting `auth.*` tables | Restrict Alembic to `public` schema in `env.py`; never auto-generate against the full database |
| FastAPI + CORS + Credentials | `allow_origins=["*"]` with `allow_credentials=True` | Use explicit origin list from environment variable; `*` + credentials is rejected by all browsers |
| EventSource + JWT | Authorization header in EventSource constructor | Use short-lived SSE tickets via `POST /auth/sse-ticket` or use `@microsoft/fetch-event-source` polyfill |
| Traefik/Caddy + SSE | Default proxy buffering breaks real-time events | Disable buffering middleware; set `flush_interval -1` in Caddy; set `readTimeout=0` in Traefik |
| Prometheus + FastAPI | Using resolved URL path as metric label | Use route template from `request.scope["route"].path`; never include dynamic IDs in labels |
| GoTrue JWT + FastAPI | Fetching JWKS URL on every request in middleware | Cache JWKS key at startup; refresh only on signature verification failure |

---

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Unbounded Prometheus time series from route labels | Prometheus memory >1GB; slow query response | Use route templates; never use IDs as labels | At >100 unique conversation IDs scraped |
| JWKS fetch per request in JWT middleware | p99 latency spike of 50-200ms per request | Cache JWKS at startup; lazy refresh only on failure | At >10 concurrent users |
| Full Supabase stack at idle on 16GB host | Swap usage >2GB; OOM kills on analytics container | Strip to auth+kong minimum; set Docker resource limits | At container start — immediate |
| Loki high-cardinality labels (conversation_id as label) | Loki memory >2GB; log query timeouts | Use structural labels only; IDs in log message body | At >1,000 unique label values |
| RLS policy with non-LEAKPROOF function in USING clause | Table scan on every query; 10-100x slowdown | Index RLS policy columns; use LEAKPROOF functions | At >10,000 rows in policy-protected tables |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| JWT token in SSE URL query parameter | Token persists in nginx/proxy logs, browser history, referrer headers | Short-lived SSE ticket pattern via `POST /auth/sse-ticket` endpoint |
| `SET` instead of `SET LOCAL` for RLS context | Cross-user data leakage through connection pool reuse | `SET LOCAL` always; enforced via `after_begin` event listener |
| RLS without `FORCE ROW LEVEL SECURITY` | Table owner bypasses RLS silently; development always works, production fails | `ALTER TABLE ... FORCE ROW LEVEL SECURITY` on all protected tables |
| Alembic running as superuser in production | Alembic migrations bypass RLS; no enforcement on schema changes | Separate `aictx_admin` role for migrations; `aictx_user` for app runtime |
| GoTrue default credentials in `.env` (`ANON_KEY`, `SERVICE_ROLE_KEY` unchanged from example) | Any attacker with the known default keys has full database access | Regenerate all Supabase keys via `openssl rand -base64 32`; verify `.env` differs from `.env.example` |
| Docker CI runner sharing host with production | CI job can `docker exec` into production containers | Separate runner VM; or use rootless Docker with namespace isolation |
| `allow_origins=["*"]` with credentials | CORS policy bypass in some non-browser clients; browser blocks credentials | Explicit origin list from env; never wildcard in production |

---

## UX Pitfalls

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Auth token expiry during active agent session (default 1-hour JWT) | Agent assist panel goes blank mid-conversation when token expires; SSE stream silently drops | Use Supabase's automatic refresh token rotation; proactively refresh tokens in the Next.js client 5 minutes before expiry using `supabase.auth.onAuthStateChange` |
| Login redirect loop when Supabase auth is down | Agents cannot access the platform; no error message, just endless redirect | Detect auth service unavailability (401 vs 503) and show explicit "Authentication service unavailable" message with retry |
| RBAC role shown correctly in UI but not enforced by API | Managers see agent view; agents see manager data | RLS must enforce roles independently; UI role display is cosmetic — always verify with API-level tests |
| No graceful degradation when JWT middleware rejects a valid token due to clock skew | API returns 401; user appears logged out despite valid session | Add 30-second clock skew tolerance in JWT `nbf`/`exp` validation; log skew detection for ops visibility |

---

## "Looks Done But Isn't" Checklist

- [ ] **RLS enabled:** Table has policies and `ENABLE ROW LEVEL SECURITY` — verify `ALTER TABLE ... FORCE ROW LEVEL SECURITY` also applied; verify policies tested specifically as `aictx_user` role (not superuser)
- [ ] **JWT middleware deployed:** Returns 401 for invalid tokens — verify existing Langflow callbacks and Chatwoot webhooks still return 200 (exempt path list is active)
- [ ] **SSE authentication:** SSE endpoint requires auth — verify JWT token is NOT in the URL query string (`grep -r "EventSource.*token=" widget/`)
- [ ] **Alembic + GoTrue:** Database migrations run — verify Alembic's schema scan is restricted to `public`; run `alembic check` and confirm no `auth.*` table appears in migration output
- [ ] **Supabase self-hosted:** `docker compose up` succeeds — verify total container count; verify `supabase-analytics` is removed or not running; verify `docker stats` shows idle RAM usage below 12GB
- [ ] **Prometheus running:** Metrics visible in Grafana — verify `prometheus_http_request_duration_seconds` handler label values are route templates (e.g., `/api/v1/assist/{conversation_id}/stream`), not resolved paths
- [ ] **CORS configured:** API calls succeed from browser — verify `allow_origins` does not contain `"*"` when `allow_credentials=True`; test from browser (not curl)
- [ ] **TLS termination:** HTTPS works — verify SSE connections over HTTPS do not buffer; test with actual EventSource from browser, not curl
- [ ] **GoTrue version pinned:** Auth container starts — verify docker-compose uses a version tag (not `latest`) for `supabase/auth`
- [ ] **Role separation:** Three PostgreSQL roles created — verify Alembic connection uses `aictx_admin` URL; verify Procrastinate worker uses `aictx_service`; verify request handlers use `aictx_user`

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Full Supabase stack OOM on production host | HIGH | Stop analytics+realtime+storage+imgproxy containers; add Docker resource limits; restart stack; monitor with `docker stats` |
| RLS context leak via SET (not SET LOCAL) | HIGH | Deploy SET LOCAL fix immediately; audit connection pool for leaked contexts; force pool reconnect by restarting FastAPI; notify affected users of potential data exposure |
| JWT middleware big-bang breakage | HIGH | Rollback middleware deploy; add exempt paths; enable `AUTH_REQUIRED=false` permissive mode; re-deploy; migrate callers incrementally |
| Alembic drops GoTrue auth tables | CRITICAL | Restore from most recent database backup; pin GoTrue version before restart; add Alembic schema restriction before next migration; never run `--autogenerate` without review |
| Prometheus cardinality explosion | MEDIUM | Stop Prometheus; clear TSDB storage (`rm -rf /prometheus/data`); fix label configuration; restart with correct route template labels; data loss acceptable (metrics are ephemeral) |
| SSE token-in-URL logs exposure | MEDIUM | Invalidate all affected tokens (force logout all users); rotate JWT signing secret; implement SSE ticket pattern; purge log files containing tokens |
| GoTrue migration failure on upgrade | HIGH | Pin to previous working version; restore `auth.*` schema from backup; test upgrade on copy of database before retrying; never upgrade GoTrue with zero downtime tolerance |

---

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| Full Supabase container bloat | Auth Foundation | `docker compose ps` shows auth+kong+existing services only; `docker stats` idle RAM <12GB |
| RLS SET vs SET LOCAL context leak | Auth/RLS phase | Integration test: two concurrent users via connection pool; verify no cross-user row access |
| Alembic + GoTrue schema conflict | Auth Foundation (first migration) | `alembic check` shows no `auth.*` tables; GoTrue starts successfully; `alembic_version` and `auth.schema_migrations` both populated |
| JWT middleware big-bang breakage | Auth Foundation (middleware rollout) | Chatwoot webhook returns 200 after middleware deploy; Langflow callback returns 200 |
| SSE + JWT (EventSource header limitation) | Auth Foundation (SSE auth design) | No `?token=` in any EventSource URL in production build; SSE ticket endpoint responds in <50ms |
| Prometheus cardinality explosion | Observability phase | `prometheus_http_requests_total` has <50 distinct handler label values after 1 week; Prometheus RAM <512MB |
| Traefik/Caddy SSE buffering | Reverse Proxy/TLS phase | Canary test: single SSE endpoint through new proxy delivers events individually within 1s of NOTIFY |
| Docker CI on production host | CI/CD phase | CI runner container cannot `docker exec` into production containers; verified by failed exec attempt in CI pipeline |
| CORS + credentials wildcard | API Security phase | Browser (not curl) successfully calls API with `Authorization` header; no CORS console errors |
| GoTrue upgrade migration failure | Each GoTrue version bump | Upgrade tested on database copy; `auth.schema_migrations` matches expected version before production deploy |

---

## Sources

- [Supabase Self-Hosting with Docker — Official Docs](https://supabase.com/docs/guides/self-hosting/docker)
- [Supabase self-hosted resource usage community discussion — GitHub orgs/supabase/discussions/26159](https://github.com/orgs/supabase/discussions/26159)
- [Supabase self-hosting: what's working (and what's not) — GitHub orgs/supabase/discussions/39820](https://github.com/orgs/supabase/discussions/39820)
- [supabase/auth (GoTrue) GitHub repository — container dependencies documented](https://github.com/supabase/auth)
- [Supabase Auth Architecture — Official Docs](https://supabase.com/docs/guides/auth/architecture)
- [Common Postgres Row-Level-Security footguns — bytebase.com](https://www.bytebase.com/blog/postgres-row-level-security-footguns/)
- [Postgres RLS Implementation Guide — permit.io](https://www.permit.io/blog/postgres-rls-implementation-guide)
- [Using Row-Level Security In SQLAlchemy — atlasgo.io](https://atlasgo.io/guides/orms/sqlalchemy/row-level-security)
- [PgBouncer transaction pooling + SET LOCAL requirement — pgbouncer.org](https://www.pgbouncer.org/features.html)
- [PostgreSQL Connection Pooling PgBouncer pitfalls — scalegrid.io](https://scalegrid.io/blog/postgresql-connection-pooling-part-2-pgbouncer/)
- [How to Configure Server-Sent Events Through Nginx — oneuptime.com, 2025](https://oneuptime.com/blog/post/2025-12-16-server-sent-events-nginx/view)
- [Traefik SSE proxying community issues — traefik.io forum](https://community.traefik.io/t/help-with-proxying-a-server-sent-event/25812)
- [Caddy flush_interval for SSE — caddy.community](https://caddy.community/t/server-sent-events-buffering-with-reverse_proxy/11722)
- [How to manage high cardinality metrics in Prometheus — Grafana Labs](https://grafana.com/blog/2022/10/20/how-to-manage-high-cardinality-metrics-in-prometheus-and-kubernetes/)
- [Optimize Loki Label Cardinality — oneuptime.com, 2026](https://oneuptime.com/blog/post/2026-01-21-loki-label-cardinality/view)
- [GitHub Actions self-hosted runner Docker pitfalls — warpbuild.com](https://www.warpbuild.com/blog/self-hosting-github-actions)
- [FastAPI CORS documentation — fastapi.tiangolo.com](https://fastapi.tiangolo.com/tutorial/cors/)
- [Supabase self-hosted upgrade complexity (PostgreSQL 15 to 17) — GitHub orgs/supabase/discussions/36903](https://github.com/orgs/supabase/discussions/36903)
- [IAM Solutions Compared: Ory Kratos, Keycloak, Auth0, Supabase — LeanCode](https://leancode.co/blog/identity-management-solutions-part-2-the-choice)
- Direct codebase analysis: `fastapi/services/pg_notify.py`, `fastapi/routers/assist.py`, `fastapi/tasks/`, `docker-compose.yml`, `nginx/`, `fastapi/alembic/`

---
*Pitfalls research for: AI Context Platform v2.0 — Enterprise Foundation (Supabase Auth, RLS, Observability, API Security, CI/CD, TLS)*
*Researched: 2026-03-17*
