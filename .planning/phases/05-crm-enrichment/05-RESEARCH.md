# Phase 5: CRM Enrichment — Research

**Researched:** 2026-03-13
**Domain:** Twenty CRM GraphQL/REST API, Celery background task queue, idempotent write patterns
**Confidence:** MEDIUM (Twenty API specifics require introspection at runtime; patterns verified; exact mutation signatures inferred from REST schema + official docs)

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| CRM-01 | Extracted customer profile written back to Twenty CRM after each conversation ends — contact record enriched with inferred attributes (tier, issue history, sentiment) | Twenty REST PATCH `/rest/people/{id}`, custom fields via Metadata API; triggered from `conversation_status_changed` resolved webhook |
| CRM-02 | Chatwoot conversation records linked to corresponding Twenty CRM contact record | Store `chatwoot_conversation_url` or `chatwoot_conversation_id` as custom TEXT field on Twenty person; idempotent via deduplication key |
| CRM-03 | CRM enrichment runs as background flow — never blocks real-time agent assist pipeline | Dedicated `crm` Celery queue + separate `fastapi-crm-worker` Docker service; dispatched from `trigger_extraction_task` after profile upsert completes |
</phase_requirements>

---

## Summary

Phase 5 adds CRM write-back to the existing pipeline. After each conversation resolves and the extraction task completes, a new Celery task on the dedicated `crm` queue calls Twenty CRM's REST API to upsert the enriched customer profile onto the corresponding Twenty contact record. The Chatwoot conversation URL is stored as a custom field on the Twenty person, linking both systems. All CRM writes are fully background — the assist pipeline is unaffected.

The primary technical challenge is finding or creating the matching Twenty contact by Chatwoot contact ID (email lookup is the most reliable cross-system join), then patching standard fields (name, sentiment, issue category) plus custom fields (inferred tier, chatwoot conversation URL). Custom fields must be created via the Metadata API before first use — a Wave 0 task will provision them idempotently on startup.

The existing Celery pattern (asyncio.run() bridging sync workers to async I/O) is already proven across three queues. The CRM queue follows the identical pattern. Twenty's REST API is straightforward HTTP with Bearer token auth; no new client libraries are required — `httpx` is already a project dependency.

**Primary recommendation:** Use Twenty REST API (`PATCH /rest/people/{id}`) over GraphQL for simplicity; use email as the cross-system join key to find Twenty contacts; add a dedicated `crm` Celery queue with a new `fastapi-crm-worker` Docker service; provision custom fields via a startup script.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| httpx | >=0.28.0 (already in project) | HTTP client for Twenty CRM REST API calls | Already a project dependency; async-capable |
| celery[redis] | >=5.4.0 (already in project) | Background CRM write tasks on dedicated queue | All other async work already uses this pattern |
| asyncio | stdlib | Bridge sync Celery → async httpx calls | Same pattern used in extraction.py and assist.py |
| pydantic | >=2.9.0 (already in project) | CRM payload schema validation | Already used for ExtractionResult and AssistResponse |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| redis[asyncio] | >=5.0.0 (already in project) | Deduplication key for idempotent CRM writes | Prevent double-writes on Celery retry |
| aiosqlite | >=0.20.0 (dev, already in project) | In-memory DB for CRM task unit tests | Test isolation without PostgreSQL |
| fakeredis | >=2.21.0 (dev, already in project) | Mock Redis for deduplication in tests | Same pattern used in existing test suite |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| REST API | GraphQL mutations | GraphQL has better batch support (60 records/call) but requires building mutation strings; REST is simpler for single-record updates |
| httpx async calls | Dedicated Twenty Python SDK | No official Python SDK exists for Twenty; httpx is already in place |
| Custom metadata fields | Notes/Tasks object | Notes are cleaner for free-text but harder to query; custom fields are structured and queryable |

**Installation:** No new packages required — all dependencies already present in `pyproject.toml`.

---

## Architecture Patterns

### Recommended Project Structure
```
fastapi/
├── services/
│   └── crm_client.py        # Twenty REST API calls (find_person, patch_person, provision_fields)
├── tasks/
│   └── crm.py               # Celery task: enrich_crm_contact (queue="crm")
└── tests/
    └── test_crm_client.py   # Unit tests with httpx mock
    └── test_crm_task.py     # Unit tests with mocked crm_client
```

### Pattern 1: Trigger Point — After Extraction Completes

**What:** The `extract_conversation` Celery task (in `tasks/extraction.py`) dispatches the CRM enrichment task after a successful upsert. This keeps the trigger inside the extraction pipeline without touching the webhook layer.

**When to use:** Always — after `upsert_customer_profile()` completes and `session.commit()` succeeds.

**Example:**
```python
# In tasks/extraction.py, after the successful upsert block:
from tasks.crm import enrich_crm_contact

celery.send_task(
    "tasks.crm.enrich_crm_contact",
    args=[conversation_id, contact_id, channel],
    queue="crm",
)
```

**Why this trigger point:** The extraction task already holds `conversation_id`, `contact_id`, and the freshly upserted profile. Triggering after `session.commit()` guarantees the CRM task reads a consistent profile. The assist pipeline is on its own queue and is unaffected.

### Pattern 2: CRM Task Structure (asyncio.run bridge)

**What:** Celery sync task calling async httpx via `asyncio.run()` — identical to `tasks/assist.py` and `tasks/extraction.py`.

**Example:**
```python
# fastapi/tasks/crm.py
import asyncio
import logging
from celery_app import celery

logger = logging.getLogger(__name__)


@celery.task(
    name="tasks.crm.enrich_crm_contact",
    queue="crm",
    bind=True,
    max_retries=3,
    acks_late=True,
)
def enrich_crm_contact(
    self,
    conversation_id: int,
    contact_id: int,
    channel: str,
) -> None:
    asyncio.run(_run_crm_enrich(self, conversation_id, contact_id, channel))


async def _run_crm_enrich(task, conversation_id: int, contact_id: int, channel: str) -> None:
    from db.engine import async_session
    from services.crm_client import find_twenty_person_by_email, patch_twenty_person

    async with async_session() as session:
        # Load the customer profile we just upserted
        from sqlalchemy import select
        from db.models import CustomerProfile
        result = await session.execute(
            select(CustomerProfile).where(CustomerProfile.chatwoot_contact_id == contact_id)
        )
        profile = result.scalar_one_or_none()

    if profile is None:
        logger.warning("enrich_crm_contact: no profile for contact %d — skipping", contact_id)
        return

    person_id = await find_twenty_person_by_email(profile.email)
    if person_id is None:
        logger.info("enrich_crm_contact: no Twenty person found for email %s — skipping", profile.email)
        return

    await patch_twenty_person(
        person_id=person_id,
        profile=profile,
        conversation_id=conversation_id,
        channel=channel,
    )
```

### Pattern 3: Twenty REST API Client (crm_client.py)

**What:** Thin async httpx client wrapping Twenty's REST API. Two operations: find person by email (GET filter), patch person fields (PATCH with custom fields).

**Example:**
```python
# fastapi/services/crm_client.py
import os
import httpx
from typing import Optional

_TWENTY_API_URL = os.environ.get("TWENTY_API_URL", "http://twenty-server:3000")
_TWENTY_API_KEY = os.environ.get("TWENTY_API_KEY", "")


async def find_twenty_person_by_email(email: str) -> Optional[str]:
    """Find a Twenty CRM person by email and return their UUID, or None."""
    if not email:
        return None
    headers = {"Authorization": f"Bearer {_TWENTY_API_KEY}"}
    params = {"filter": f'{{"emails":{{"primaryEmail":{{"eq":"{email}"}}}}}}'}
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.get(
            f"{_TWENTY_API_URL}/rest/people",
            headers=headers,
            params=params,
        )
        response.raise_for_status()
    data = response.json()
    edges = data.get("data", {}).get("people", {}).get("edges", [])
    if edges:
        return edges[0]["node"]["id"]
    return None


async def patch_twenty_person(
    person_id: str,
    profile,  # CustomerProfile ORM instance
    conversation_id: int,
    channel: str,
) -> None:
    """PATCH a Twenty CRM person with enriched profile data."""
    headers = {
        "Authorization": f"Bearer {_TWENTY_API_KEY}",
        "Content-Type": "application/json",
    }
    chatwoot_base = os.environ.get("CHATWOOT_BASE_URL", "")
    conversation_url = f"{chatwoot_base}/conversations/{conversation_id}" if chatwoot_base else str(conversation_id)

    payload = {
        # Standard fields
        "name": {
            "firstName": (profile.name or "").split()[0] if profile.name else "",
            "lastName": " ".join((profile.name or "").split()[1:]) if profile.name else "",
        },
        # Custom fields — provisioned in Wave 0
        "chatwootConversationUrl": conversation_url,
        "inferredTier": _infer_tier(profile),
        "lastSentiment": profile.sentiment or "neutral",
        "lastIssueCategory": profile.issue_category or "",
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.patch(
            f"{_TWENTY_API_URL}/rest/people/{person_id}",
            headers=headers,
            json=payload,
        )
        response.raise_for_status()


def _infer_tier(profile) -> str:
    """Derive customer tier from conversation count and sentiment history."""
    if profile.conversation_count >= 10:
        return "enterprise"
    elif profile.conversation_count >= 3:
        return "regular"
    return "new"
```

### Pattern 4: Idempotent Write via Deduplication Key

**What:** Before making the CRM write, check a Redis key `crm:enriched:{conversation_id}`. If set, skip. Set with TTL of 24h after successful write. Prevents duplicate CRM writes on Celery retry.

**Example:**
```python
# In _run_crm_enrich(), before the API call:
import redis.asyncio as aioredis

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")
dedup_key = f"crm:enriched:{conversation_id}"

r = aioredis.from_url(REDIS_URL)
already_done = await r.get(dedup_key)
await r.aclose()

if already_done:
    logger.info("enrich_crm_contact: already enriched conversation %d — skipping", conversation_id)
    return

# ... do the CRM write ...

r2 = aioredis.from_url(REDIS_URL)
await r2.set(dedup_key, "1", ex=86400)  # 24h TTL
await r2.aclose()
```

### Pattern 5: Custom Field Provisioning Script (Wave 0)

**What:** A one-time idempotent script that checks whether the custom fields exist on the Twenty `Person` object and creates them via the Metadata API if absent. Run at startup or as a Make target.

**Fields to provision:**
| Field Name | Type | Purpose |
|------------|------|---------|
| `chatwootConversationUrl` | TEXT | Latest Chatwoot conversation URL |
| `inferredTier` | SELECT / TEXT | `new`, `regular`, `enterprise` |
| `lastSentiment` | TEXT | Most recent sentiment label |
| `lastIssueCategory` | TEXT | Most recent issue category |

**API route:** `POST /metadata/fields` (or `POST /rest/metadata/fields` depending on version) — check existing fields via `GET /rest/metadata/objects` first.

**Approach:**
```python
# fastapi/scripts/provision_crm_fields.py
# Run once: uv run python scripts/provision_crm_fields.py
import asyncio
import httpx
import os

FIELDS = [
    {"name": "chatwootConversationUrl", "label": "Chatwoot Conversation URL", "type": "TEXT"},
    {"name": "inferredTier", "label": "Inferred Tier", "type": "TEXT"},
    {"name": "lastSentiment", "label": "Last Sentiment", "type": "TEXT"},
    {"name": "lastIssueCategory", "label": "Last Issue Category", "type": "TEXT"},
]

async def provision():
    base = os.environ.get("TWENTY_API_URL", "http://twenty-server:3000")
    key = os.environ.get("TWENTY_API_KEY", "")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

    # Fetch existing fields on Person object
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{base}/rest/metadata/objects", headers=headers)
        resp.raise_for_status()
        # Parse to find Person object ID, then check existing fields
        # POST each missing field

if __name__ == "__main__":
    asyncio.run(provision())
```

### Pattern 6: Docker Service for CRM Worker

**What:** New `fastapi-crm-worker` service in `docker-compose.yml` consuming only the `crm` queue. Mirrors `fastapi-assist-worker` exactly.

**Example addition to docker-compose.yml:**
```yaml
fastapi-crm-worker:
  build: ./fastapi
  env_file: fastapi.env
  command: celery -A celery_app worker -Q crm -c 2 --loglevel=info
  depends_on:
    postgres:
      condition: service_healthy
    redis:
      condition: service_healthy
  healthcheck:
    test: ["CMD-SHELL", "celery -A celery_app inspect ping || exit 1"]
    interval: 30s
    timeout: 10s
    retries: 5
    start_period: 30s
  networks:
    - internal
  restart: unless-stopped
```

Note: concurrency `-c 2` is lower than extraction/assist workers (`-c 4`) because CRM writes are not latency-sensitive.

### Anti-Patterns to Avoid

- **Blocking the extraction task:** Never `await` the CRM write inside the extraction task. Always dispatch as a separate Celery task.
- **Blocking if Twenty is unreachable:** CRM writes MUST fail silently (log + return) rather than retrying indefinitely and blocking the queue. Use max_retries=3 with exponential backoff.
- **Storing CRM state in PostgreSQL:** The PostgreSQL `CustomerProfile` table is the source of truth. Do not add a `twenty_person_id` column until Phase 5 confirms the lookup-by-email pattern is reliable enough (the lookup IS the idempotency check).
- **Creating custom fields on every task run:** Field provisioning MUST be idempotent and separate from the per-conversation task. Do it once at startup.
- **Assuming Twenty person exists:** Many Chatwoot contacts may not have a Twenty CRM record. The `find_twenty_person_by_email` function must return `None` gracefully and the task must skip silently.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| HTTP client for REST API | Custom requests wrapper | `httpx.AsyncClient` (already installed) | Handles timeouts, retries, connection pooling |
| Celery task structure | New async worker pattern | Copy `tasks/assist.py` pattern verbatim | asyncio.run() bridge already proven |
| Test DB isolation | Custom SQLite setup | `aiosqlite + async_session` fixture already in conftest.py | Reuse existing test infrastructure |
| Twenty API auth | OAuth flow | Bearer token from env var `TWENTY_API_KEY` | Twenty uses static API keys, not OAuth |
| Deduplication | Database table | Redis `SET NX` with TTL | Simpler, lower latency, self-expiring |

---

## Common Pitfalls

### Pitfall 1: Twenty Custom Field Names Are camelCase at API Level

**What goes wrong:** The Metadata API uses camelCase field names (e.g., `chatwootConversationUrl`) but Twenty's UI displays them differently. If the field is registered with one name and called with another, PATCH silently ignores unknown fields.

**Why it happens:** Twenty dynamically generates its schema; unknown custom fields in a PATCH payload are dropped without error.

**How to avoid:** Always call `GET /rest/metadata/objects` and inspect the field `name` attribute before writing. Match exactly. Add an integration test that reads back the patched value.

**Warning signs:** PATCH returns 200 but reading back the person shows unchanged custom field values.

### Pitfall 2: Email-Based Lookup Fails for Contacts Without Email

**What goes wrong:** Many Chatwoot contacts come in with no email (phone-only or chat-only). `find_twenty_person_by_email(None)` returns None and the enrichment is silently skipped — CRM-01 is not satisfied for these contacts.

**Why it happens:** Email is the only reliable cross-system join key without a dedicated external ID field.

**How to avoid:** Accept this limitation for v1. Log a warning at INFO level when email is missing. Add a `chatwootContactId` custom field (TEXT) to Twenty person on first creation — but creating new Twenty contacts from Chatwoot is out of scope for v1 (CRM-01 only enriches existing contacts).

**Warning signs:** Enrichment logs show "no Twenty person found" for a high percentage of conversations.

### Pitfall 3: Twenty GraphQL Concurrent Write Conflicts (flagged in STATE.md)

**What goes wrong:** Multiple Celery CRM workers patching the same Twenty person simultaneously (e.g., if a contact has multiple conversations resolved in quick succession) can cause last-write-wins data loss on multi-value fields.

**Why it happens:** Twenty's REST PATCH is not transactional across concurrent requests for the same record.

**How to avoid:** The Redis deduplication key (`crm:enriched:{conversation_id}`) prevents duplicate writes for the same conversation. For rapid successive conversations from the same contact, this is acceptable for v1 — each conversation's enrichment is independent. Do not attempt field-level merge at the API level.

**Warning signs:** CRM records showing stale data after high-volume test runs.

### Pitfall 4: fastapi.env Missing Twenty Variables

**What goes wrong:** `TWENTY_API_URL` and `TWENTY_API_KEY` env vars are not set. `crm_client.py` defaults to `http://twenty-server:3000` and empty key — all API calls return 401 silently if key is empty, or connection refused if service is not deployed.

**How to avoid:** Guard at task entry: if `TWENTY_API_KEY` is empty string, log a warning and return (skip enrichment). Add to `fastapi.env.example`. Add Twenty to `docker-compose.yml`.

**Warning signs:** CRM tasks complete in <1ms with no logs — silent no-op without error.

### Pitfall 5: Twenty service name inside Docker network

**What goes wrong:** Using `http://localhost:3000` inside Docker containers — localhost resolves to the container itself, not the Twenty service.

**Why it happens:** Docker internal DNS uses service names, not localhost.

**How to avoid:** Use `http://twenty-server:3000` as the default `TWENTY_API_URL`. The Twenty Docker Compose service is named `server` in its own compose file, but when merged into this project's compose it should be named `twenty-server` to avoid collision with other services.

---

## Code Examples

Verified patterns from existing codebase and official sources:

### Celery Task Registration (celery_app.py update)
```python
# Source: fastapi/celery_app.py (existing pattern)
celery.conf.update(
    task_routes={
        "tasks.ingest.*": {"queue": "ingest"},
        "tasks.extraction.*": {"queue": "extraction"},
        "tasks.assist.*": {"queue": "assist"},
        "tasks.crm.*": {"queue": "crm"},       # NEW
    },
)
# Also add "tasks.crm" to the include list:
# include=["tasks.ingest", "tasks.extraction", "tasks.assist", "tasks.crm"]
```

### Twenty REST People Lookup by Email
```python
# Source: REST API reference (docs.twenty.com + playbooks.com/skills/vm0-ai)
# GET /rest/people?filter={"emails":{"primaryEmail":{"eq":"user@example.com"}}}
headers = {"Authorization": f"Bearer {TWENTY_API_KEY}"}
async with httpx.AsyncClient(timeout=10.0) as client:
    response = await client.get(
        f"{TWENTY_API_URL}/rest/people",
        headers=headers,
        params={"filter": json.dumps({"emails": {"primaryEmail": {"eq": email}}})},
    )
```

### Twenty REST PATCH Person
```python
# Source: REST API reference (hyteck.de, playbooks.com/skills/vm0-ai)
# PATCH /rest/people/{person_id}
async with httpx.AsyncClient(timeout=10.0) as client:
    response = await client.patch(
        f"{TWENTY_API_URL}/rest/people/{person_id}",
        headers={"Authorization": f"Bearer {TWENTY_API_KEY}", "Content-Type": "application/json"},
        json=payload,
    )
    response.raise_for_status()
```

### Existing asyncio.run() Pattern in Celery Tasks
```python
# Source: fastapi/tasks/assist.py (verified existing code)
@celery.task(name="tasks.crm.enrich_crm_contact", queue="crm", bind=True, max_retries=3, acks_late=True)
def enrich_crm_contact(self, conversation_id: int, contact_id: int, channel: str) -> None:
    asyncio.run(_run_crm_enrich(self, conversation_id, contact_id, channel))
```

### Redis Idempotency Pattern (adapted from deduplication.py)
```python
# Source: fastapi/services/deduplication.py pattern (existing)
# Using SET NX (set if not exists) with TTL
await redis_client.set(dedup_key, "1", ex=86400, nx=True)
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Custom Python CRM clients | Direct REST via httpx | N/A — Twenty is new | No legacy to migrate |
| Blocking synchronous CRM writes in request handlers | Celery background queue | Project standard from Phase 2 | Zero latency impact on webhook handler |
| Manual field sync | Automated post-conversation enrichment | This phase | CRM stays fresh without manual data entry |
| Single Docker worker handling all queues | Dedicated per-domain worker services | Phase 3 introduced assist worker | Isolation: CRM writes can't starve assist |

**Deprecated/outdated:**
- Twenty separate `twenty-front` and `twenty-server` images: older configs used two images; current `twentycrm/twenty:latest` is a single combined image (as of ~v0.30+)

---

## Open Questions

1. **Twenty REST filter syntax for email lookup**
   - What we know: REST filter uses JSON filter parameter; email field is nested as `emails.primaryEmail`
   - What's unclear: Exact filter key name — could be `emails.primaryEmail` or `email.primaryEmail` depending on Twenty version schema
   - Recommendation: In Wave 0, run `GET /rest/people?filter=...` against a live Twenty instance to validate exact field names. Introspect schema via `GET /rest/metadata/objects`.

2. **Twenty custom field API endpoint path**
   - What we know: Metadata API exists at `/rest/metadata/objects` and `/metadata/` (GraphQL metadata); field creation was via GraphQL metadata only as of early 2024
   - What's unclear: Whether `POST /rest/metadata/fields` exists in current Twenty versions (v0.40+)
   - Recommendation: On first boot, try REST; fall back to GraphQL metadata mutation `createField` if REST endpoint returns 404.

3. **Twenty contact creation vs. enrichment-only**
   - What we know: CRM-01 says "contact record enriched" — implies the contact already exists in Twenty
   - What's unclear: How many Chatwoot contacts will have matching Twenty CRM records? In a fresh deployment, possibly zero.
   - Recommendation: For v1, enrich-only (skip if no match). Log percentage of matched vs. unmatched contacts. Creating Twenty contacts from Chatwoot data is a natural v2 extension.

4. **Twenty service network name in Docker Compose**
   - What we know: Twenty's own compose uses service name `server`; this project uses service name conventions like `fastapi`, `chatwoot`
   - What's unclear: Whether to add Twenty to the existing `docker-compose.yml` or provide a separate compose override
   - Recommendation: Add Twenty as `twenty-server` in main `docker-compose.yml` on the `internal` network, sharing the existing `postgres` instance with a new `twenty_db` database. Twenty requires PostgreSQL 16 — already provided by `pgvector/pgvector:pg16`.

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.3+ with pytest-asyncio |
| Config file | `fastapi/pyproject.toml` — `[tool.pytest.ini_options]` asyncio_mode = "auto" |
| Quick run command | `cd fastapi && uv run pytest tests/test_crm_client.py tests/test_crm_task.py -x` |
| Full suite command | `cd fastapi && uv run pytest tests/ -x` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| CRM-01 | `patch_twenty_person` updates name, sentiment, issue_category, inferredTier on an existing Twenty person | unit | `uv run pytest tests/test_crm_client.py::test_patch_twenty_person -x` | ❌ Wave 0 |
| CRM-01 | `enrich_crm_contact` task reads profile from DB and calls patch | unit | `uv run pytest tests/test_crm_task.py::test_enrich_crm_contact_success -x` | ❌ Wave 0 |
| CRM-01 | Enrichment skipped gracefully when no matching Twenty person found | unit | `uv run pytest tests/test_crm_task.py::test_enrich_crm_contact_no_person -x` | ❌ Wave 0 |
| CRM-02 | `chatwootConversationUrl` field is included in the PATCH payload | unit | `uv run pytest tests/test_crm_client.py::test_patch_includes_conversation_url -x` | ❌ Wave 0 |
| CRM-02 | Conversation URL format includes base URL + conversation ID | unit | `uv run pytest tests/test_crm_client.py::test_conversation_url_format -x` | ❌ Wave 0 |
| CRM-03 | `enrich_crm_contact` is registered on `crm` queue, not `extraction` or `assist` | unit | `uv run pytest tests/test_crm_task.py::test_crm_queue_name -x` | ❌ Wave 0 |
| CRM-03 | Deduplication key prevents double-write on retry | unit | `uv run pytest tests/test_crm_task.py::test_idempotent_on_retry -x` | ❌ Wave 0 |
| CRM-03 | Missing `TWENTY_API_KEY` env var causes silent skip, not exception | unit | `uv run pytest tests/test_crm_task.py::test_no_api_key_skips -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `cd fastapi && uv run pytest tests/test_crm_client.py tests/test_crm_task.py -x`
- **Per wave merge:** `cd fastapi && uv run pytest tests/ -x`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `fastapi/tests/test_crm_client.py` — covers CRM-01, CRM-02 (mock httpx responses)
- [ ] `fastapi/tests/test_crm_task.py` — covers CRM-01, CRM-03 (mock crm_client, fakeredis)
- [ ] `fastapi/services/crm_client.py` — new service file
- [ ] `fastapi/tasks/crm.py` — new Celery task file
- [ ] `fastapi/scripts/provision_crm_fields.py` — one-time field provisioning script

---

## Sources

### Primary (HIGH confidence)
- Project codebase (`fastapi/tasks/extraction.py`, `fastapi/tasks/assist.py`, `fastapi/celery_app.py`) — Celery patterns, asyncio.run() bridge, queue routing
- Project codebase (`fastapi/db/models.py`, `fastapi/services/profile_upsert.py`) — CustomerProfile schema, data available for CRM enrichment
- Project codebase (`fastapi/routers/webhooks.py`) — trigger point for conversation_status_changed resolved
- `docker-compose.yml` — existing service names, networks, worker patterns

### Secondary (MEDIUM confidence)
- [Twenty APIs Documentation](https://docs.twenty.com/developers/extend/capabilities/apis) — REST/GraphQL API overview, rate limits (100 req/min, 60 records/call), Bearer token auth
- [Twenty Docker Compose official file](https://raw.githubusercontent.com/twentyhq/twenty/refs/heads/main/packages/twenty-docker/docker-compose.yml) — image name `twentycrm/twenty:${TAG:-latest}`, port 3000, service names, env vars
- [playbooks.com/skills/vm0-ai REST API reference](https://playbooks.com/skills/vm0-ai/vm0-skills/twenty) — `/rest/people` CRUD endpoints, PATCH method, filter syntax, field names (`name.firstName`, `name.lastName`, `email`, `phone`, `id`)
- [hyteck.de Twenty CRM review](https://hyteck.de/post/trying-twenty/) — PATCH `/rest/companies/{id}` pattern confirmed; Bearer token header format verified
- [Twenty upsert issue #4656](https://github.com/twentyhq/twenty/issues/4656) — upsert feature confirmed closed/completed; upsert when creating is supported

### Tertiary (LOW confidence)
- [deepwiki.com Docker setup](https://deepwiki.com/twentyhq/twenty/11.1-docker-and-container-setup) — GraphQL endpoint `http://server:3000/graphql` inside Docker network (inferred from service name)
- Twenty custom field Metadata API endpoint path (`POST /rest/metadata/fields`) — referenced in search results but exact path not confirmed against current version; needs runtime validation

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries already in project, patterns proven
- Architecture: HIGH — Celery/asyncio/httpx patterns directly copied from existing code
- Twenty REST API fields and endpoints: MEDIUM — REST PATCH `/rest/people/{id}` confirmed; custom field API path needs runtime introspection
- Pitfalls: MEDIUM — email lookup limitation and silent field drop behavior inferred from API design; concurrent write behavior flagged in STATE.md

**Research date:** 2026-03-13
**Valid until:** 2026-06-13 (Twenty CRM releases frequently; re-validate custom field API path against whatever version is deployed)
