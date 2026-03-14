# Phase 13: Nginx & Integration Fixes - Research

**Researched:** 2026-03-14
**Domain:** Nginx configuration, Python type annotations, shell scripting, file cleanup
**Confidence:** HIGH

---

## Summary

Phase 13 is a targeted gap-closure phase with four discrete, well-understood fixes identified by the v1.1 milestone audit. Each fix is surgical — no new architectural patterns are introduced. The changes are: one nginx `location` block addition, three Python type annotation changes from `int` to `str`, one shell array element addition, and one file deletion.

The root cause of DASH-03's partial status is a missing `location /api/v1/analytics` block in `nginx/nginx.conf`. Without it, browser requests from `useAnalytics` fall through to the Chatwoot catch-all `location /` block, which proxies to `chatwoot_app` instead of `aictx_app`. All other fixes are infrastructure hygiene items that were deferred during phase execution.

No dependencies on external libraries are needed. All changes are verifiable with `curl` (nginx), `pytest` (type annotation regression), `grep` (smoke-test script), and a `ls` or file existence check (fastapi.env cleanup).

**Primary recommendation:** Address the four gaps in a single wave in dependency order: (1) nginx location block, (2) type annotations, (3) smoke-test script, (4) orphan file deletion.

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| DASH-03 (gap closure) | Manager analytics volume and sentiment trend views fully wired end-to-end including nginx proxy routing | Fix 1 (nginx location block) closes the integration gap that caused the partial status; fixes 2–4 are co-located infrastructure cleanup that constitute the full gap closure scope |
</phase_requirements>

---

## Standard Stack

### Core — No New Dependencies

All fixes use already-installed tools:

| Tool | Version | Purpose |
|------|---------|---------|
| nginx | existing in Docker stack | Reverse proxy configuration |
| Python 3.12 | existing | Type annotation update |
| pytest + pytest-asyncio | existing (`fastapi/pyproject.toml`) | Test validation |
| bash | existing | Smoke-test script update |

**Installation:** None required. Zero new packages.

---

## Architecture Patterns

### Fix 1: Nginx Location Block Addition

**What:** Add `location /api/v1/analytics` block to `nginx/nginx.conf` that proxies to `aictx_app`.

**Location in file:** Insert between the existing `/api/v1/conversations` block (line 45–47) and the `/spike/` block (line 49–51). Ordering is conventional — more specific paths first.

**Pattern — existing blocks to follow:**

```nginx
# Source: nginx/nginx.conf (current file, lines 45-47)
location /api/v1/conversations {
    proxy_pass http://aictx_app;
}
```

**New block to add:**

```nginx
location /api/v1/analytics {
    proxy_pass http://aictx_app;
}
```

**Why no trailing slash:** The existing `/api/v1/conversations` block uses no trailing slash. The analytics endpoint at `/api/v1/analytics` also has no sub-paths (single endpoint), so `location /api/v1/analytics` without trailing slash is correct — it matches the exact prefix. A trailing slash (`/api/v1/analytics/`) would miss the bare path.

**No SSE buffering headers needed:** The analytics endpoint returns a standard JSON response, not a streaming SSE response. Only the `/api/v1/assist/` block requires `proxy_buffering off` / `X-Accel-Buffering: no`. The analytics block needs only `proxy_pass`.

**Nginx reload:** In the Docker stack, nginx picks up config changes on container restart (`docker compose restart nginx`) or via `docker compose exec nginx nginx -s reload`. The smoke test validates the fix by curling through nginx.

### Fix 2: Python Type Annotation Changes (int -> str)

**What:** Change `conversation_id: int` to `conversation_id: str` in three files:
- `fastapi/tasks/assist.py` — function signatures on `generate_assist` and `_run_assist`
- `fastapi/routers/assist.py` — path parameter on `get_context_card` and `stream_assist`
- `fastapi/services/sse_hub.py` — parameter on `assist_event_generator`

**Pattern — current code in `fastapi/tasks/assist.py` (lines 38, 56):**
```python
def generate_assist(self, conversation_id: int, contact_id: int, trace_id: str | None = None) -> None:
async def _run_assist(task, conversation_id: int, contact_id: int, trace_id: str | None = None) -> None:
```

**Pattern — current code in `fastapi/routers/assist.py` (lines 46, 81):**
```python
async def get_context_card(conversation_id: int) -> ContextCardResponse:
async def stream_assist(conversation_id: int, ...) -> EventSourceResponse:
```

**Pattern — current code in `fastapi/services/sse_hub.py` (lines 27-28):**
```python
async def assist_event_generator(
    conversation_id: int,
```

**Target — all three become:**
```python
conversation_id: str
```

**contact_id scope:** `contact_id: int` in `tasks/assist.py` and `_run_assist` is NOT changed in this phase — the audit only flags `conversation_id`. `contact_id` remains int because it is resolved from Redis (always numeric in the current data model).

**Functional impact:** These are annotation-only changes at this layer. The Redis key construction (`f"assist:{conversation_id}"`) and format strings already work with str. FastAPI path parameters declared as `str` accept any URL segment — non-numeric platform IDs will no longer 422. Existing tests that pass integer conversation IDs as strings in URLs (`/api/v1/assist/7/context`) continue to pass because HTTP path params are always strings on the wire.

**Existing test coverage:**
- `fastapi/tests/test_assist_router.py` — tests pass integer IDs as strings already; no test changes needed
- `fastapi/tests/test_assist_router_sse.py` — same pattern
- `fastapi/tests/test_sse_hub.py` — uses `_redis_override` injection; int/str is irrelevant to test behavior
- `fastapi/tests/test_assist_task.py` — Celery task tests; changing annotation does not break any mock

**New tests required:** Add at least one test per changed file verifying that a non-numeric string ID (e.g., `"twilio-abc123"`) passes through without error. This satisfies the CLAUDE.md requirement to write unit tests for all changes and directly validates the audit concern.

### Fix 3: Smoke-Test Script — Add `dashboard` to SERVICES

**What:** Edit `scripts/smoke-test-stack.sh` line 40 to add `dashboard` to the SERVICES array.

**Current (line 40):**
```bash
SERVICES=("chatwoot" "chatwoot-sidekiq" "aictx" "langflow" "nginx" "postgres" "redis")
```

**Target:**
```bash
SERVICES=("chatwoot" "chatwoot-sidekiq" "aictx" "langflow" "nginx" "postgres" "redis" "dashboard")
```

**Docker container naming convention:** The script derives container names as `ai-context-${svc}-1`. Adding `dashboard` produces `ai-context-dashboard-1`, which matches the Docker Compose service name established in Phase 9 (RENAME-02).

**No other script changes needed.** The health-check loop on lines 41–50 is generic — it handles the new entry automatically.

### Fix 4: Delete `fastapi.env` Orphan File

**What:** Remove `fastapi.env` from the project root. The file contains stale env vars that are now covered by `aictx.env` (the canonical env file since Phase 9 RENAME-01).

**File content (confirmed):**
```
LANGFLOW_API_URL=http://langflow:7860
LANGFLOW_API_KEY=CHANGEME_LANGFLOW_API_KEY
DATABASE_URL=postgresql://postgres_admin:CHANGEME_STRONG_PASSWORD@postgres:5432/app_db
REDIS_URL=redis://redis:6379
```

**Why safe to delete:** `aictx.env` superseded `fastapi.env` during the rename phase. No docker-compose service references `fastapi.env` as an `env_file:` entry. Deleting it eliminates confusion and prevents accidental use of a stale file.

**Verification:** `ls fastapi.env` should return "no such file" after deletion.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead |
|---------|-------------|-------------|
| Nginx config reload in Docker | Custom reload script | `docker compose exec nginx nginx -s reload` or container restart |
| Type validation for string IDs | Custom validator | FastAPI path param `str` type handles it natively |

---

## Common Pitfalls

### Pitfall 1: Trailing Slash in nginx location

**What goes wrong:** Adding `location /api/v1/analytics/` (trailing slash) instead of `location /api/v1/analytics`. The endpoint is `GET /api/v1/analytics` with no trailing slash. A `location /api/v1/analytics/` block does NOT match the bare path.

**How to avoid:** Match the exact path. Look at `GET /api/v1/analytics` in `fastapi/routers/analytics.py` line 60 — no trailing slash. The location block must match that.

**Verification:** `curl http://localhost/api/v1/analytics` must return 200, not a Chatwoot HTML response.

### Pitfall 2: Changing contact_id type annotation alongside conversation_id

**What goes wrong:** Changing `contact_id: int` to `contact_id: str` in `tasks/assist.py` when only `conversation_id` is in scope. `contact_id` is always resolved from Redis as a numeric value and passed to DB queries expecting an integer foreign key.

**How to avoid:** Only change `conversation_id` annotations. Leave `contact_id: int` unchanged.

### Pitfall 3: nginx config not reloaded after edit

**What goes wrong:** Editing `nginx/nginx.conf` on disk but the running container still serves the old config.

**How to avoid:** After editing, run `docker compose restart nginx` or `docker compose exec nginx nginx -s reload`. Verify with `curl`.

### Pitfall 4: fastapi.env still in git after file deletion

**What goes wrong:** `rm fastapi.env` removes the file locally but the smoke-test success criterion says "fastapi.env no longer exists on disk" — this is about the working copy, not git history. However, it should also be removed from git tracking if committed.

**How to avoid:** Use `git rm fastapi.env` (if tracked) or verify with `git status` whether it was tracked. Given it appears in the current filesystem with sensitive-looking values, check whether it is in `.gitignore` or tracked.

---

## Code Examples

### nginx location block (Fix 1)

```nginx
# Source: nginx/nginx.conf — add after line 47 (after /api/v1/conversations block)
location /api/v1/analytics {
    proxy_pass http://aictx_app;
}
```

### Python type annotation change pattern (Fix 2)

```python
# Before (fastapi/tasks/assist.py line 38)
def generate_assist(self, conversation_id: int, contact_id: int, trace_id: str | None = None) -> None:

# After
def generate_assist(self, conversation_id: str, contact_id: int, trace_id: str | None = None) -> None:
```

```python
# Before (fastapi/routers/assist.py line 46)
async def get_context_card(conversation_id: int) -> ContextCardResponse:

# After
async def get_context_card(conversation_id: str) -> ContextCardResponse:
```

```python
# Before (fastapi/services/sse_hub.py line 28)
    conversation_id: int,

# After
    conversation_id: str,
```

### Non-numeric ID test pattern (new tests for Fix 2)

```python
# Pattern: test that string platform IDs (e.g. "twilio-abc123") are accepted
@pytest.mark.asyncio
async def test_context_card_accepts_string_conversation_id(mock_card):
    """conversation_id accepts non-numeric platform IDs — no 422."""
    with patch("routers.assist.get_redis_client") as mock_redis_ctx:
        fake_redis = AsyncMock()
        fake_redis.get.return_value = None
        fake_redis.hget = AsyncMock(return_value=None)
        mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_redis)
        mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)
        with patch("routers.assist.build_context_card", new=AsyncMock(return_value=mock_card)):
            with patch("routers.assist.get_async_session") as mock_session_ctx:
                fake_session = AsyncMock()
                mock_session_ctx.return_value.__aenter__ = AsyncMock(return_value=fake_session)
                mock_session_ctx.return_value.__aexit__ = AsyncMock(return_value=False)
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                    response = await ac.get("/api/v1/assist/twilio-abc123/context")
    assert response.status_code == 200  # previously 422 with int annotation
```

### Smoke-test SERVICES array (Fix 3)

```bash
# Before (scripts/smoke-test-stack.sh line 40)
SERVICES=("chatwoot" "chatwoot-sidekiq" "aictx" "langflow" "nginx" "postgres" "redis")

# After
SERVICES=("chatwoot" "chatwoot-sidekiq" "aictx" "langflow" "nginx" "postgres" "redis" "dashboard")
```

---

## State of the Art

| Old Approach | Current Approach | Impact |
|--------------|-----------------|--------|
| `conversation_id: int` path params (Chatwoot-only assumption) | `conversation_id: str` (platform-agnostic) | Non-numeric IDs (Twilio, Langflow, etc.) no longer 422 |
| `fastapi.env` (pre-rename artifact) | `aictx.env` (canonical since Phase 9) | Single source of truth for FastAPI env vars |

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 8.3+ with pytest-asyncio 0.25+ |
| Config file | `fastapi/pyproject.toml` (`[tool.pytest.ini_options]`) |
| Quick run command | `cd fastapi && uv run pytest tests/test_assist_router.py tests/test_sse_hub.py tests/test_assist_task.py -x` |
| Full suite command | `cd fastapi && uv run pytest` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DASH-03 | nginx proxies `/api/v1/analytics` to aictx_app | smoke/manual | `curl http://localhost/api/v1/analytics` returns 200 | manual only — requires running stack |
| DASH-03 | `conversation_id: str` in `routers/assist.py` — non-numeric IDs accepted | unit | `cd fastapi && uv run pytest tests/test_assist_router.py -x` | ❌ new test needed |
| DASH-03 | `conversation_id: str` in `tasks/assist.py` — task callable with string ID | unit | `cd fastapi && uv run pytest tests/test_assist_task.py -x` | ❌ new test needed |
| DASH-03 | `conversation_id: str` in `services/sse_hub.py` — generator accepts string channel | unit | `cd fastapi && uv run pytest tests/test_sse_hub.py -x` | ❌ new test needed |
| DASH-03 | `dashboard` service in smoke-test SERVICES array | static check | `grep "dashboard" scripts/smoke-test-stack.sh` | ✅ after fix |
| DASH-03 | `fastapi.env` does not exist | static check | `ls fastapi.env` returns error | ✅ after deletion |

### Sampling Rate

- **Per task commit:** `cd fastapi && uv run pytest tests/test_assist_router.py tests/test_sse_hub.py tests/test_assist_task.py -x`
- **Per wave merge:** `cd fastapi && uv run pytest`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `fastapi/tests/test_assist_router.py` — add `test_context_card_accepts_string_conversation_id` and `test_stream_accepts_string_conversation_id`
- [ ] `fastapi/tests/test_sse_hub.py` — add `test_assist_event_generator_accepts_string_id`
- [ ] `fastapi/tests/test_assist_task.py` — add `test_generate_assist_accepts_string_id`

---

## Open Questions

1. **Is `fastapi.env` tracked by git?**
   - What we know: The file exists on disk. It appeared in `git status` as no modification shown (not in the untracked or modified list in the snapshot — but it exists at `ls`).
   - What's unclear: Whether it is `.gitignore`d or already committed.
   - Recommendation: Run `git ls-files fastapi.env` before deletion. If tracked, use `git rm fastapi.env`. If untracked/ignored, use `rm fastapi.env`.

2. **nginx reload — restart vs signal**
   - What we know: Both `docker compose restart nginx` and `docker compose exec nginx nginx -s reload` work.
   - What's unclear: Whether the project has a `make` target for this.
   - Recommendation: Use `docker compose restart nginx` — simpler and always correct. The smoke test verifies the result.

---

## Sources

### Primary (HIGH confidence)

- Direct file inspection: `nginx/nginx.conf` — confirmed missing `location /api/v1/analytics` block
- Direct file inspection: `fastapi/tasks/assist.py` lines 38, 56 — confirmed `conversation_id: int`
- Direct file inspection: `fastapi/routers/assist.py` lines 46, 81 — confirmed `conversation_id: int`
- Direct file inspection: `fastapi/services/sse_hub.py` line 28 — confirmed `conversation_id: int`
- Direct file inspection: `scripts/smoke-test-stack.sh` line 40 — confirmed `dashboard` absent from SERVICES
- Direct file inspection: `fastapi.env` — confirmed file exists with stale content
- Direct file inspection: `.planning/v1.1-MILESTONE-AUDIT.md` — authoritative gap description
- Direct file inspection: `fastapi/tests/test_analytics_router.py` — confirmed test infrastructure exists
- Direct file inspection: `fastapi/pyproject.toml` — confirmed pytest config and versions

### Secondary (MEDIUM confidence)

- `fastapi/routers/analytics.py` line 60 — `GET /api/v1/analytics` (no trailing slash) — informs nginx location block format

---

## Metadata

**Confidence breakdown:**
- Fix scope: HIGH — all four gaps confirmed by direct file inspection
- nginx location syntax: HIGH — pattern confirmed from existing blocks in same file
- Python annotation changes: HIGH — type is unambiguous, existing test patterns clear
- Shell script change: HIGH — trivial array append, container naming verified
- File deletion safety: HIGH — `aictx.env` confirmed as canonical replacement

**Research date:** 2026-03-14
**Valid until:** 2026-04-14 (stable infrastructure domain)
