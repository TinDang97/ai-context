# Phase 7: Integration Bug Fixes - Research

**Researched:** 2026-03-13
**Domain:** Nginx reverse proxy routing, FastAPI Redis lookup, integration testing
**Confidence:** HIGH

## Summary

Phase 7 closes two concrete integration defects identified in the v1.0 milestone audit. Both bugs are confirmed by reading production source files — no speculation required.

**Bug 1 (HIGH severity):** `nginx/nginx.conf` has location blocks for `/api/v1/assist/` and `/api/v1/health` routing to `fastapi_app`, but no block for `/api/v1/webhooks/`. Webhook POSTs from Chatwoot to `http://localhost/api/v1/webhooks/chatwoot` fall through to the catch-all `location /` which proxies to `chatwoot_app` (Chatwoot Rails on port 3000). The entire ingest pipeline — every Celery task, every extraction, every profile upsert — is unreachable via published port 80.

**Bug 2 (MEDIUM severity):** `fastapi/routers/assist.py` line 74 passes `conversation_id` as the `contact_id` argument to `build_context_card`. The `CustomerProfile` table is indexed by `chatwoot_contact_id`. A conversation ID is never equal to a contact ID in practice, so the DB query always returns `None` and the fallback "Unknown" card is returned. The fix is to read `contact_id` from `conv:meta:{conversation_id}` Redis hash (field `contact_id`), which `conversation_buffer.py` already writes on every first message via `HSETNX`.

**Primary recommendation:** Add one Nginx `location` block for webhook routing. In `assist.py`, do an `HGET conv:meta:{conversation_id} contact_id` before the DB call, fall back to `conversation_id` only when the key is absent (cold-start / test), and update cache key to include `contact_id` to avoid stale entries.

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| ASSIST-01 | Agent sees a customer context card when opening a conversation — includes name, channel history, inferred tier, and summary of past issues | Bug 2 fix directly enables this: Redis HGET resolves correct contact_id so build_context_card returns real customer data instead of "Unknown" fallback. Bug 1 fix enables the ingest pipeline that populates the customer profile in the first place. |
</phase_requirements>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Nginx | 1.x (existing) | Reverse proxy routing | Already deployed; add one location block |
| redis.asyncio | 5.0+ (existing) | Redis HGET for contact_id lookup | Already used in assist.py for cache ops |
| pytest + pytest-asyncio | 8.3+ / 0.25+ (existing) | Unit tests for fix | Project standard; asyncio_mode=auto configured |
| fakeredis | 2.21+ (existing) | Fake Redis in tests | Already used in conftest.py fixtures |
| httpx + ASGITransport | 0.28+ (existing) | FastAPI test client | Already used in all router tests |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| aiosqlite | 0.20+ (existing) | Test DB engine | Already configured as test DB default |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Redis HGET for contact_id lookup | DB join conversation→contact | Redis is already populated by conversation_buffer.py; DB join requires schema change and migration |
| Single location block `/api/v1/webhooks/` | Wildcard `/api/v1/` routing all to FastAPI | Wildcard would break `/api/v1/assist/` behavior and potentially route unintended paths — targeted block is safer |

**No new packages required.** Both fixes use existing infrastructure.

## Architecture Patterns

### Recommended Project Structure

No new files or directories required. Changes are:
```
nginx/
└── nginx.conf              # Add location block (1 line + block)

fastapi/
├── routers/
│   └── assist.py           # Fix contact_id lookup logic
└── tests/
    └── test_assist_router.py   # Update/add tests for contact_id fix
```

### Pattern 1: Nginx Location Block Ordering

**What:** Nginx matches `location` blocks by longest prefix first (for non-regex blocks). The new `/api/v1/webhooks/` block must appear before `location /` to take priority.

**When to use:** Any time a path prefix must route to a different upstream than the catch-all.

**Example:**
```nginx
# Source: nginx/nginx.conf (existing pattern for /api/v1/assist/)
location /api/v1/webhooks/ {
    proxy_pass http://fastapi_app;
}

location / {
    proxy_pass http://chatwoot_app;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_read_timeout 86400;
}
```

The new block does NOT need `proxy_http_version 1.1` or WebSocket headers — webhook endpoint is plain HTTP POST. Inherit the server-level `proxy_set_header` directives already defined.

### Pattern 2: Redis HGET for conversation→contact mapping

**What:** `conversation_buffer.py` stores `contact_id` in `conv:meta:{conversation_id}` using `HSETNX`. The `assist.py` router must read this before calling `build_context_card`.

**When to use:** Any time the assist router needs to translate a conversation ID to a contact ID.

**Example:**
```python
# In get_context_card(), replace the direct conversation_id pass-through:

async with get_redis_client() as redis_client:
    # Cache hit path
    cached = await redis_client.get(cache_key)
    if cached is not None:
        cached_str = cached.decode() if isinstance(cached, bytes) else cached
        return ContextCardResponse.model_validate_json(cached_str)

    # Resolve contact_id from conv:meta hash
    raw_contact_id = await redis_client.hget(f"conv:meta:{conversation_id}", "contact_id")
    contact_id = int(raw_contact_id) if raw_contact_id else conversation_id  # fallback for cold-start

    # Cache miss — query DB using resolved contact_id
    async with get_async_session() as session:
        card = await build_context_card(session, contact_id=contact_id)

    # Store in Redis with 60s TTL
    await redis_client.set(cache_key, card.model_dump_json(), ex=60)
```

Key detail: `HGET` returns `bytes` from a real Redis client. Decode before `int()`. `fakeredis` may return `str` — handle both with `raw_contact_id.decode() if isinstance(raw_contact_id, bytes) else raw_contact_id`.

### Pattern 3: Existing test structure to follow

All assist router tests use `patch("routers.assist.get_redis_client")` with a `fake_redis = AsyncMock()`. The new test for the contact_id fix must additionally configure `fake_redis.hget.return_value = b"42"` (bytes) to simulate the Redis HGET call.

### Anti-Patterns to Avoid

- **Do not change cache key:** `assist:card:{conversation_id}` is correct — the cache is per conversation (conversation_id identifies the session). The contact_id lookup feeds `build_context_card` but the cache key stays conversation-scoped.
- **Do not remove the fallback:** When `conv:meta:{conversation_id}` has no `contact_id` (cold-start, test without buffer, new conversation), fall back to `conversation_id`. This preserves existing test behavior and prevents a crash on empty Redis.
- **Do not add WebSocket headers to the webhook location block:** Nginx inherits server-level headers. Adding WebSocket upgrade headers to a plain POST endpoint is unnecessary and misleading.
- **Do not add proxy_read_timeout to the webhook block:** The default is fine for a webhook POST. Only the Chatwoot catch-all needs the extended 86400s timeout for WebSocket connections.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| conversation→contact ID mapping | Custom DB join or new endpoint | Redis HGET `conv:meta:{conversation_id}` field `contact_id` | conversation_buffer.py already writes this on every first message; no migration needed |
| Nginx config test | Custom HTTP probe | Existing infrastructure test pattern (parse nginx.conf directly) | Phase 1 established this pattern; add assertion that `/api/v1/webhooks/` block exists |

**Key insight:** Both fixes use data and infrastructure that already exist. No new services, tables, or endpoints are needed.

## Common Pitfalls

### Pitfall 1: HGET returns bytes, not str or int

**What goes wrong:** `redis_client.hget(...)` returns `b"42"` (bytes). Passing directly to `int()` raises `TypeError`.

**Why it happens:** `redis.asyncio` returns raw bytes for hash field values.

**How to avoid:** Decode then convert: `int(raw.decode() if isinstance(raw, bytes) else raw)`.

**Warning signs:** `TypeError: int() argument must be a string, a bytes-like object or a real number, not 'NoneType'` or similar in test output.

### Pitfall 2: fakeredis HGET behavior vs real Redis

**What goes wrong:** `fakeredis.aioredis.FakeRedis().hget()` may return `str` instead of `bytes` in some versions. Tests pass but production fails (or vice versa).

**Why it happens:** fakeredis partially emulates Redis type behavior.

**How to avoid:** Always write the decode guard: `raw.decode() if isinstance(raw, bytes) else raw`. Test with both `b"42"` and `"42"` as mock return values.

### Pitfall 3: Nginx location block order

**What goes wrong:** Placing `/api/v1/webhooks/` block AFTER `location /` — Nginx's `location /` is a prefix match that matches everything, but longer prefixes take priority regardless of order for prefix matches.

**Why it happens:** Misunderstanding Nginx location priority rules.

**How to avoid:** For prefix locations (no `=` or `~`), Nginx always uses the longest matching prefix — order within the config file does not matter for prefix blocks. However, best practice is to place more specific blocks before the catch-all for readability and to avoid confusion with `location =` exact-match rules.

**Verification:** Add an nginx config parsing test that asserts the `/api/v1/webhooks/` block is present and proxies to `fastapi_app`.

### Pitfall 4: Stale cache after fix

**What goes wrong:** An old "Unknown" card cached at `assist:card:{conversation_id}` persists for 60 seconds after deployment, masking the fix during manual testing.

**Why it happens:** 60s TTL cache — cache hit path returns the stale value.

**How to avoid:** During verification, test with a fresh conversation ID that has no cached card, or flush Redis (`FLUSHDB`) in a dev environment before E2E testing.

### Pitfall 5: Existing tests mock `build_context_card` directly

**What goes wrong:** Existing router tests patch `routers.assist.build_context_card` and do not set up `fake_redis.hget`. After the fix, `hget` is called before `build_context_card` — if `hget` is not configured, it returns `MagicMock()` which causes `int()` to fail.

**Why it happens:** Tests were written against the old (broken) code path.

**How to avoid:** Add `fake_redis.hget = AsyncMock(return_value=None)` (simulating cold-start / no meta key) to existing tests where `fake_redis` is set up as an `AsyncMock`. Return value `None` triggers the fallback path, preserving existing test semantics.

## Code Examples

Verified patterns from production code:

### Existing nginx.conf pattern (reference for new block)
```nginx
# Source: nginx/nginx.conf lines 33-35 (existing assist block)
location /api/v1/assist/ {
    proxy_pass http://fastapi_app;
}
```

### New webhook location block (fix)
```nginx
# Place before location / in nginx/nginx.conf
location /api/v1/webhooks/ {
    proxy_pass http://fastapi_app;
}
```

### Redis HGET in assist.py (fix)
```python
# Source: fastapi/routers/assist.py get_context_card — replacement for line 74
raw_contact_id = await redis_client.hget(f"conv:meta:{conversation_id}", "contact_id")
contact_id = int(raw_contact_id.decode() if isinstance(raw_contact_id, bytes) else raw_contact_id) if raw_contact_id else conversation_id
card = await build_context_card(session, contact_id=contact_id)
```

### conv:meta hash storage (reference — existing code)
```python
# Source: fastapi/services/conversation_buffer.py lines 48-53
pipe.hsetnx(meta_key, "contact_id", str(contact_id))
pipe.hsetnx(meta_key, "channel", channel)
pipe.hsetnx(meta_key, "email", email)
pipe.hsetnx(meta_key, "name", name)
await pipe.execute()
```

### Test pattern for hget mock (new/updated tests)
```python
# Simulate conv:meta hit — contact_id 42 known
fake_redis.hget = AsyncMock(return_value=b"42")

# Simulate conv:meta miss — fallback to conversation_id
fake_redis.hget = AsyncMock(return_value=None)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Pass conversation_id as contact_id (placeholder comment in code) | HGET conv:meta:{conversation_id} contact_id | Phase 7 | Context card returns real customer data |
| No webhook route in Nginx | `/api/v1/webhooks/` location block | Phase 7 | Ingest pipeline reachable via port 80 |

**Deprecated/outdated:**
- The comment on line 70-73 of `assist.py` ("Plan 02 will refine this with a proper conversation→contact mapping") is the deferred work this phase completes. The comment must be removed as part of the fix.

## Open Questions

1. **Does the `conv:meta` key expire?**
   - What we know: `conversation_buffer.py` uses `HSETNX` but sets no TTL on the meta key. The buffer key (`conv:buffer:`) has no TTL either.
   - What's unclear: Whether meta keys accumulate indefinitely in Redis.
   - Recommendation: Out of scope for Phase 7 (not a bug fix requirement). Leave TTL management to a future cleanup phase. The HGET fix works correctly whether or not a TTL exists.

2. **Should the cache key include contact_id?**
   - What we know: Current cache key is `assist:card:{conversation_id}`. After the fix, the card is built from `contact_id` data. If two conversations share the same contact, both get the same card — which is correct behavior (same customer).
   - What's unclear: Whether the 60s TTL ever causes issues when conversation_id is reused (unlikely in Chatwoot).
   - Recommendation: Keep the cache key as `assist:card:{conversation_id}`. The conversation scoping is correct and consistent with SSE stream keys.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.3+ with pytest-asyncio 0.25+ |
| Config file | `fastapi/pyproject.toml` — `asyncio_mode = "auto"` |
| Quick run command | `cd fastapi && uv run pytest tests/test_assist_router.py -x -q` |
| Full suite command | `cd fastapi && uv run pytest -x -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| ASSIST-01 | Context card returns real customer name when conv:meta has contact_id | unit | `cd fastapi && uv run pytest tests/test_assist_router.py::test_context_card_resolves_contact_id -x` | ❌ Wave 0 |
| ASSIST-01 | Context card falls back to conversation_id when conv:meta missing | unit | `cd fastapi && uv run pytest tests/test_assist_router.py::test_context_card_fallback_no_meta -x` | ❌ Wave 0 |
| ASSIST-01 (infra) | nginx.conf has /api/v1/webhooks/ location block pointing to fastapi_app | unit (config parse) | `cd fastapi && uv run pytest tests/test_infrastructure.py::test_nginx_webhook_location -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `cd fastapi && uv run pytest tests/test_assist_router.py -x -q`
- **Per wave merge:** `cd fastapi && uv run pytest -x -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `fastapi/tests/test_assist_router.py` — add `test_context_card_resolves_contact_id` and `test_context_card_fallback_no_meta` tests; also update existing tests to configure `fake_redis.hget = AsyncMock(return_value=None)` so they don't break on the new HGET call
- [ ] `fastapi/tests/test_infrastructure.py` — add `test_nginx_webhook_location` that reads `nginx/nginx.conf`, parses it, and asserts a `location /api/v1/webhooks/` block proxying to `http://fastapi_app` exists (follow Phase 1 infrastructure-as-code test pattern)

## Sources

### Primary (HIGH confidence)
- Direct code read: `nginx/nginx.conf` — confirmed missing `/api/v1/webhooks/` location block
- Direct code read: `fastapi/routers/assist.py` lines 68-74 — confirmed `conversation_id` passed as `contact_id`
- Direct code read: `fastapi/services/conversation_buffer.py` lines 48-53 — confirmed `contact_id` stored in `conv:meta:{conversation_id}` via HSETNX
- Direct code read: `fastapi/services/assist_service.py` line 98 — confirmed `CustomerProfile.chatwoot_contact_id == contact_id` is the DB lookup predicate
- `.planning/v1.0-MILESTONE-AUDIT.md` — confirmed both bugs with exact line references and severity ratings

### Secondary (MEDIUM confidence)
- `.planning/STATE.md` accumulated decisions — confirmed Redis key naming conventions, test patterns
- `fastapi/tests/conftest.py`, `test_assist_router.py` — confirmed existing test infrastructure and mock patterns

### Tertiary (LOW confidence)
- None — all findings are from direct code inspection with HIGH confidence

## Metadata

**Confidence breakdown:**
- Bug identification: HIGH — confirmed by reading exact source lines, corroborated by audit document
- Fix approach: HIGH — Redis key `conv:meta:{conversation_id}` already exists and is populated; Nginx pattern matches existing location blocks
- Test strategy: HIGH — follows established patterns from existing router tests and Phase 1 infrastructure-as-code tests
- Edge cases (bytes decode, fallback): HIGH — derived directly from existing code patterns in same codebase

**Research date:** 2026-03-13
**Valid until:** Stable — code does not change until Phase 7 executes
