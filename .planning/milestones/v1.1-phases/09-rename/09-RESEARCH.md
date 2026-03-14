# Phase 9: Rename - Research

**Researched:** 2026-03-13
**Domain:** Docker Compose service renaming, nginx upstream config, infrastructure-as-code tests
**Confidence:** HIGH

## Summary

Phase 9 is a pure infrastructure rename — no application code changes, no schema migrations. The goal is to replace the service names `fastapi` and `widget` (Docker Compose service keys) with `aictx` and `dashboard` respectively, and propagate those names consistently across nginx upstreams, smoke test scripts, Makefile targets, and the infrastructure test assertions that verify configuration correctness.

Docker Compose service names function as DNS hostnames on the internal bridge network. Renaming a service key in `docker-compose.yml` automatically changes the DNS name other containers use to reach it. This means nginx.conf's `upstream` blocks must be updated atomically with the compose rename, or the stack will produce 502 errors until both files are in sync.

The directory structure (`fastapi/`, `widget/`) is NOT renamed — both Dockerfiles reference relative paths and Python imports are internal to those directories. Only service-level identifiers change: compose service keys, nginx upstream names, smoke test service lists, and Makefile exec targets. The infrastructure test in `test_infrastructure.py` hardcodes `proxy_pass http://fastapi_app` and must be updated to match the new nginx upstream name.

**Primary recommendation:** Rename both services atomically in a single commit covering docker-compose.yml, nginx/nginx.conf, scripts/smoke-test-stack.sh, fastapi/scripts/smoke-test-stack.sh, Makefile, and fastapi/tests/test_infrastructure.py — then validate with `docker compose up -d && curl http://localhost/health`.

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| RENAME-01 | Rename `fastapi/` directory and Docker service to `aictx` across all config files (docker-compose, nginx, env files, imports) | Inventory below maps every occurrence. Directories are NOT renamed; only service keys, upstream names, and exec targets change. `fastapi.env` / `fastapi.env.example` are referenced by `env_file:` in compose — they must be renamed too or the `env_file:` values updated. |
| RENAME-02 | Rename `widget/` directory and Docker service to `dashboard` across all config files (docker-compose, nginx, healthchecks) | `widget` healthcheck in Dockerfile uses the path `/widget`, which is a URL path — that stays. Only the compose service key `widget` → `dashboard` and nginx upstream `widget_app` → `dashboard_app` change. |
</phase_requirements>

## Standard Stack

### Core
| Tool | Version | Purpose | Why Standard |
|------|---------|---------|--------------|
| Docker Compose | v2 (compose v2 CLI) | Service orchestration | Already in use; `docker compose` (not `docker-compose`) syntax confirmed in Makefile and scripts |
| nginx | 1.25-alpine | Reverse proxy / upstream routing | Already in use |
| pytest | (existing) | Infrastructure-as-code tests | Already in use via `make test` → `docker compose exec fastapi pytest tests/ -x -q` |

### Supporting
| Tool | Purpose | When to Use |
|------|---------|-------------|
| `docker compose ps` | Verify service health post-rename | After `docker compose up -d` |
| `curl http://localhost/health` | Smoke test the nginx → aictx path | Phase success gate |

## Architecture Patterns

### Complete File Inventory

Every file with a reference that must change:

```
docker-compose.yml          — service keys: fastapi, fastapi-worker, fastapi-assist-worker, fastapi-crm-worker, widget
                              build paths: ./fastapi (unchanged), ./widget (unchanged)
                              env_file values: fastapi.env (must rename file or update value)
                              depends_on keys: fastapi, widget (inside nginx service block)

nginx/nginx.conf            — upstream block names and server directives:
                              upstream fastapi_app { server fastapi:8000; }
                              upstream widget_app  { server widget:3000;  }
                              all proxy_pass references to http://fastapi_app
                              proxy_pass reference to http://widget_app

Makefile                    — line 25: docker compose exec fastapi pytest tests/ -x -q

scripts/smoke-test-stack.sh — line 40: SERVICES array contains "fastapi"
                              line 68: docker compose exec fastapi curl ...
                              line 81: docker compose exec fastapi curl ...

fastapi/scripts/smoke-test-stack.sh — same exec references on lines 82, 95

fastapi/tests/test_infrastructure.py — line 21: asserts "proxy_pass http://fastapi_app"
                                        line 22: assertion error message mentions fastapi_app
```

Files that do NOT need changes:
```
fastapi/Dockerfile          — no service-name references, only internal CMD
widget/Dockerfile           — healthcheck uses URL path /widget (unchanged), not service name
fastapi.env / fastapi.env.example — no service-name references (only DB/Redis/Langflow URLs)
chatwoot.env.example        — no references
pyproject.toml              — package name "ai-context-fastapi" is internal, not a routing artifact
docs/                       — documentation only, no operational impact
```

### Rename Mapping

| Old Name | New Name | Scope |
|----------|----------|-------|
| `fastapi` (compose service key) | `aictx` | docker-compose.yml |
| `fastapi-worker` | `aictx-worker` | docker-compose.yml |
| `fastapi-assist-worker` | `aictx-assist-worker` | docker-compose.yml |
| `fastapi-crm-worker` | `aictx-crm-worker` | docker-compose.yml |
| `widget` (compose service key) | `dashboard` | docker-compose.yml |
| `fastapi_app` (nginx upstream) | `aictx_app` | nginx/nginx.conf |
| `widget_app` (nginx upstream) | `dashboard_app` | nginx/nginx.conf |
| `fastapi:8000` (nginx server) | `aictx:8000` | nginx/nginx.conf |
| `widget:3000` (nginx server) | `dashboard:3000` | nginx/nginx.conf |
| `fastapi.env` (env_file value) | `aictx.env` | docker-compose.yml + file rename |
| `docker compose exec fastapi` | `docker compose exec aictx` | Makefile, both smoke-test scripts |
| `"fastapi"` in SERVICES array | `"aictx"` | scripts/smoke-test-stack.sh |
| `"proxy_pass http://fastapi_app"` assert | `"proxy_pass http://aictx_app"` | test_infrastructure.py |

### env_file Rename Decision

`fastapi.env` and `fastapi.env.example` are loaded via `env_file: fastapi.env` in docker-compose.yml. Two valid approaches:

1. **Rename files to `aictx.env` / `aictx.env.example`** and update `env_file:` references — cleaner, zero mixed-state
2. **Keep file names, update only the service keys** — avoids git history disruption for the env file

Option 1 is the clean approach consistent with the success criteria ("zero hits" on `fastapi` in config files). The env file itself contains no service-name references (`LANGFLOW_API_URL`, `DATABASE_URL`, etc. — all use DNS names of other services that are not being renamed here).

### Pattern: Atomic Rename + Test Update

All renames go in one commit. The test in `test_infrastructure.py` must be updated in the same commit, because:
- The test runs against `nginx/nginx.conf`
- After renaming the upstream to `aictx_app`, the old assertion `"proxy_pass http://fastapi_app"` fails
- The updated assertion must be `"proxy_pass http://aictx_app"` to pass

### Anti-Patterns to Avoid

- **Partial rename:** Updating docker-compose.yml but not nginx.conf creates a split-brain state where Docker DNS resolves `aictx:8000` but nginx still points to `fastapi:8000` — the upstream is dead, all proxied requests return 502.
- **Renaming source directories:** `fastapi/` and `widget/` are not renamed. The `build:` context in docker-compose.yml stays `./fastapi` and `./widget`. Renaming them is out of scope per RENAME-01/02 language ("Docker service to `aictx`") and would require updating all Python import paths.
- **Forgetting worker services:** `fastapi-worker`, `fastapi-assist-worker`, `fastapi-crm-worker` all use `build: ./fastapi` and `env_file: fastapi.env` — they must be renamed in the compose file even though they're not proxied by nginx.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Verifying rename completeness | Custom grep script | `grep -r "fastapi\|widget" docker-compose.yml nginx/nginx.conf Makefile scripts/ fastapi/tests/test_infrastructure.py` | Single command gives the ground truth; zero hits = done |
| Smoke testing post-rename | New test framework | Existing `scripts/smoke-test-stack.sh` (after updating it) | Already validates all six health checks |

## Common Pitfalls

### Pitfall 1: nginx DNS Resolution Race
**What goes wrong:** After renaming, `docker compose up -d` rebuilds the proxy network. If nginx starts before `aictx` is healthy, the upstream `aictx:8000` fails DNS resolution and nginx marks the upstream down, causing persistent 502.
**Why it happens:** nginx resolves upstreams at startup. If the container isn't yet on the network, the name doesn't resolve.
**How to avoid:** The existing `depends_on: aictx: condition: service_healthy` in the nginx service block prevents this — but only if the `aictx` service key in depends_on is updated atomically with the service key rename.
**Warning signs:** `curl http://localhost/health` returns 502 immediately after `docker compose up -d`; `docker compose logs nginx` shows upstream not found.

### Pitfall 2: Container Name vs Service Name
**What goes wrong:** Smoke tests use `docker inspect ai-context-fastapi-1` (container name, auto-derived from project + service + index). After rename, the container is `ai-context-aictx-1`.
**Why it happens:** Docker auto-names containers as `{project}_{service}_1` (v1) or `{project}-{service}-1` (v2). The service name change cascades to the container name.
**How to avoid:** Update the SERVICES array in `scripts/smoke-test-stack.sh` from `"fastapi"` to `"aictx"`. The script uses `ai-context-${svc}-1` format — this will automatically resolve to the correct container name.
**Warning signs:** Smoke test Check 1 fails with "missing" health for `ai-context-fastapi-1` even though stack is running.

### Pitfall 3: Test Assertion Mismatch
**What goes wrong:** `test_infrastructure.py::test_nginx_webhook_location` fails after nginx.conf is updated because the assertion checks for `"proxy_pass http://fastapi_app"`.
**Why it happens:** The test was written to verify the current nginx config. It's a correctness guard, not a name-agnostic check.
**How to avoid:** Update both the assertion string and the error message in `test_infrastructure.py` in the same commit as nginx.conf changes.
**Warning signs:** `make test` fails on `test_infrastructure.py` post-rename.

### Pitfall 4: Duplicate smoke-test-stack.sh
**What goes wrong:** There are two copies of the smoke test: `scripts/smoke-test-stack.sh` (project root) and `fastapi/scripts/smoke-test-stack.sh`. Only updating one leaves the other with stale `exec fastapi` calls.
**Why it happens:** The file was copied at some point without consolidating references.
**How to avoid:** Update both copies atomically. Note that the root-level `scripts/smoke-test-stack.sh` is the canonical version (used by `make test` context is `docker compose exec fastapi pytest`); the `fastapi/scripts/` copy may be legacy.
**Warning signs:** Running smoke test from `fastapi/scripts/` fails while root-level version passes.

## Code Examples

### docker-compose.yml service key rename pattern
```yaml
# Before
  fastapi:
    build: ./fastapi
    env_file: fastapi.env
    depends_on: ...

# After
  aictx:
    build: ./fastapi          # build context stays — directory not renamed
    env_file: aictx.env       # file renamed from fastapi.env
    depends_on: ...
```

### nginx.conf upstream rename pattern
```nginx
# Before
upstream fastapi_app {
    server fastapi:8000;
}
upstream widget_app {
    server widget:3000;
}

# After
upstream aictx_app {
    server aictx:8000;
}
upstream dashboard_app {
    server dashboard:3000;
}
```

### nginx.conf proxy_pass update (all occurrences)
```nginx
# Before: proxy_pass http://fastapi_app;
# After:  proxy_pass http://aictx_app;

# Before: proxy_pass http://widget_app;
# After:  proxy_pass http://dashboard_app;
```

### Makefile exec target update
```makefile
# Before
test:
    docker compose exec fastapi pytest tests/ -x -q

# After
test:
    docker compose exec aictx pytest tests/ -x -q
```

### test_infrastructure.py assertion update
```python
# Before
assert "proxy_pass http://fastapi_app" in content, (
    "nginx.conf /api/v1/webhooks/ block must proxy_pass to http://fastapi_app"
)

# After
assert "proxy_pass http://aictx_app" in content, (
    "nginx.conf /api/v1/webhooks/ block must proxy_pass to http://aictx_app"
)
```

### smoke-test-stack.sh SERVICES array update
```bash
# Before
SERVICES=("chatwoot" "chatwoot-sidekiq" "fastapi" "langflow" "nginx" "postgres" "redis")

# After
SERVICES=("chatwoot" "chatwoot-sidekiq" "aictx" "langflow" "nginx" "postgres" "redis")
```

### smoke-test-stack.sh exec call update
```bash
# Before
LANGFLOW_INTERNAL_STATUS=$(docker compose exec fastapi curl ...)

# After
LANGFLOW_INTERNAL_STATUS=$(docker compose exec aictx curl ...)
```

## State of the Art

| Old Approach | Current Approach | Impact |
|--------------|------------------|--------|
| Rename directories + service keys | Rename service keys only, keep `fastapi/` and `widget/` directories | Avoids Python import churn; all application code stays untouched |

**Not deprecated:**
- docker-compose v2 syntax (`docker compose` not `docker-compose`) is already used throughout — no changes needed.

## Open Questions

1. **`fastapi.env` (live) vs `fastapi.env.example`**
   - What we know: `fastapi.env` is in `.gitignore` (standard practice) and contains live secrets; `fastapi.env.example` is tracked
   - What's unclear: Whether `fastapi.env` exists on the host running the stack — if it does, renaming it requires operator coordination
   - Recommendation: Rename `fastapi.env.example` → `aictx.env.example` in git; document in plan that operator must also `mv fastapi.env aictx.env` before `docker compose up`. The live `fastapi.env` exists per git status (`fastapi.env` not listed as untracked, so it exists on disk).

2. **`widget` directory and `dashboard` directory naming**
   - What we know: RENAME-02 says rename the Docker service to `dashboard`; the directory stays `widget/`
   - What's unclear: Whether the Next.js app at `widget/` will ever need to serve at a `/dashboard` path (Phase 11 context)
   - Recommendation: Keep the directory as `widget/` for this phase. Phase 11 owns the URL path routing for `/dashboard`.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest (existing, inside `fastapi/` container) |
| Config file | `fastapi/pyproject.toml` |
| Quick run command | `docker compose exec aictx pytest tests/test_infrastructure.py -x -q` |
| Full suite command | `docker compose exec aictx pytest tests/ -x -q` (also `make test`) |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| RENAME-01 | nginx upstream points to `aictx:8000` | unit (config parse) | `docker compose exec aictx pytest tests/test_infrastructure.py -x -q` | Yes (needs assertion update) |
| RENAME-02 | no remaining `fastapi` or `widget` service refs in key files | smoke (grep gate) | `grep -r "fastapi\|widget" docker-compose.yml nginx/nginx.conf Makefile scripts/smoke-test-stack.sh` | N/A — grep command |
| RENAME-01 + RENAME-02 | stack health end-to-end | smoke | `curl http://localhost/health` returns 200 | N/A — runtime check |

### Sampling Rate
- **Per task commit:** `docker compose exec aictx pytest tests/test_infrastructure.py -x -q`
- **Per wave merge:** `docker compose exec aictx pytest tests/ -x -q`
- **Phase gate:** Full suite green + `curl http://localhost/health` 200 + grep returns zero hits

### Wave 0 Gaps

None — existing test infrastructure covers all phase requirements. The only required change is updating the assertion string in `fastapi/tests/test_infrastructure.py` to match the renamed nginx upstream.

## Sources

### Primary (HIGH confidence)
- Direct file inspection of `/docker-compose.yml` — full service inventory confirmed
- Direct file inspection of `/nginx/nginx.conf` — all upstream/proxy_pass references confirmed
- Direct file inspection of `/Makefile` — exec target confirmed
- Direct file inspection of `/scripts/smoke-test-stack.sh` — SERVICES array and exec calls confirmed
- Direct file inspection of `/fastapi/scripts/smoke-test-stack.sh` — duplicate exec calls confirmed
- Direct file inspection of `/fastapi/tests/test_infrastructure.py` — assertion string confirmed

### Secondary (MEDIUM confidence)
- Docker Compose v2 DNS behavior: service key = DNS hostname on bridge network (standard, well-documented behavior — HIGH confidence from operational knowledge of Docker networking)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all files inspected directly, no inference
- Architecture: HIGH — complete file inventory from direct inspection
- Pitfalls: HIGH — derived from actual file contents and Docker Compose DNS mechanics

**Research date:** 2026-03-13
**Valid until:** 2026-06-13 (stable — no third-party library versions at risk of changing)
