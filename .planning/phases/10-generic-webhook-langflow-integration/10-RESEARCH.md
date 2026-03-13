# Phase 10: Generic Webhook + Langflow Integration - Research

**Researched:** 2026-03-13
**Domain:** FastAPI webhook ingestion, Pydantic schema design, Langflow webhook trigger API, PostgreSQL type migration (Alembic), Bearer token auth
**Confidence:** HIGH

## Summary

Phase 10 delivers three interlocking changes: (1) a schema migration changing `conversation_id` from INTEGER to TEXT in PostgreSQL models, Celery task signatures, and Redis keys; (2) a new generic webhook ingest endpoint with a normalized Pydantic envelope, a Chatwoot adapter, and a Celery dispatch path that mirrors the existing pipeline; (3) the Langflow round-trip: aictx POSTs to Langflow's `/api/v1/webhook/{flow_id}` (fire-and-forget), and Langflow calls back to aictx via a secured `POST /api/v1/langflow/callback` endpoint.

The existing codebase is mature and consistent. Tasks use `asyncio.run()` to bridge sync Celery into async I/O. All integers (`conversation_id`, `contact_id`) are currently typed as `int` at the task signature layer, the ORM model layer, and in Redis key templates. The TEXT migration must be applied coherently across all four surfaces: ORM models, Alembic migration, Celery task signatures, and Redis key format (Redis keys are already strings so this is a no-op there; the risk is in Python code that calls `int(conversation_id)` downstream).

The Langflow webhook endpoint (`POST /api/v1/webhook/{flow_id}`) is a true fire-and-forget: it returns `{"message":"Task started in the background","status":"in progress"}` with no task ID (GitHub issue #6675, confirmed by Langflow team as a known limitation). This means the round-trip correlation must be carried inside the payload itself — aictx injects a `correlation_id` (UUID) when it POSTs to Langflow, and the Langflow flow relays that same `correlation_id` back in its API Request component POST to the aictx callback endpoint.

The callback security model uses a Bearer token (shared secret `LANGFLOW_CALLBACK_SECRET`). FastAPI's `HTTPBearer` security scheme handles extraction; a dependency validates the token value.

**Primary recommendation:** Implement the three areas as three sequential plans: (1) RENAME-03 type migration + code sweep; (2) generic ingest endpoint + Chatwoot adapter; (3) Langflow trigger task + callback endpoint. All three are required for Phase 10 success criteria.

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| RENAME-03 | Migrate `conversation_id` from INTEGER to TEXT in PostgreSQL schema, Redis keys, Celery task signatures, and all dependent code | ORM models (`db/models.py`) have `conversation_id: Mapped[int]` in `FailedExtraction` and `channel_history` JSON uses int; Alembic needed for schema migration; Celery task signatures in `tasks/ingest.py` and `tasks/extraction.py` use `int` type annotations; `profile_upsert.py` uses `int(contact_meta.get("contact_id", 0))` — needs audit |
| HOOK-01 | Generic webhook envelope schema (Pydantic model: event_id, platform, event_type, conversation_id, contact, channel, content, attachments, occurred_at, raw) | Pydantic v2 `BaseModel` is the standard. `conversation_id: str` satisfies RENAME-03. `contact` should be a nested model. `raw: dict` for pass-through. `occurred_at: datetime` with timezone. |
| HOOK-02 | Generic webhook endpoint (`POST /api/v1/webhooks/ingest`) accepting normalized envelope and dispatching to existing Celery pipeline | Existing router prefix is `/api/v1/webhooks`. New endpoint added to `routers/webhooks.py`. Dispatches `buffer_message_task.delay()` or `trigger_extraction_task.delay()` based on `event_type`. Returns 200 always. No HMAC required (platform-agnostic). |
| HOOK-03 | Chatwoot webhook adapter translating existing Chatwoot payloads to generic envelope before dispatching | Adapter function parses existing Chatwoot JSON shape and returns `GenericWebhookEvent`. The existing `/api/v1/webhooks/chatwoot` endpoint calls the adapter, then routes to the same Celery tasks. Eliminates duplicated routing logic. |
| HOOK-04 | Langflow webhook trigger (aictx POSTs to Langflow `/api/v1/webhook/{flow_id}` with correlation ID in payload) | Langflow 1.8 webhook endpoint is `POST /api/v1/webhook/{flow_id}`. Request body: any JSON. Include `correlation_id` (UUID4 string) in the JSON body. Response is fire-and-forget: `{"message":"Task started...","status":"in progress"}`. Add `LANGFLOW_WEBHOOK_FLOW_ID` env var. Trigger dispatched as a Celery task in `tasks/langflow.py`. |
| HOOK-05 | Langflow result callback endpoint (`POST /api/v1/langflow/callback`) receiving flow results and matching via correlation ID | New router `routers/langflow_callback.py`. Accepts POST with `correlation_id` + result payload. Correlates to waiting state in Redis (`langflow:cb:{correlation_id}`). Triggers profile upsert or Redis publish based on result type. |
| HOOK-06 | Callback security via shared secret (Bearer token) verification on Langflow→aictx callback endpoint | FastAPI `HTTPBearer` dependency extracts token. Compare against `LANGFLOW_CALLBACK_SECRET` env var with `hmac.compare_digest()`. Return 401 on mismatch. |
</phase_requirements>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| FastAPI | >=0.115.0 (in use) | HTTP routing, dependency injection | Already in use |
| Pydantic v2 | >=2.9.0 (in use) | Request/response schema validation | Already in use; `BaseModel`, `model_validator`, `Field` |
| SQLAlchemy 2.0 | >=2.0.36 (in use) | Async ORM | Already in use with asyncpg |
| Alembic | >=1.14.0 (in use) | Schema migrations | Already installed (`uv.lock` confirmed alembic 1.18.4) |
| Celery | >=5.4.0 (in use) | Async task dispatch | Already in use; tasks follow `asyncio.run()` pattern |
| httpx | >=0.28.0 (in use) | HTTP client for Langflow trigger POST | Already in use in `langflow_client.py` |
| redis | >=5.0.0 (in use) | Correlation ID state, deduplication | Already in use |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `python-ulid` or `uuid` stdlib | stdlib `uuid` | Generate `correlation_id` (UUID4) | Celery task that triggers Langflow flow — no new dep needed |
| `fakeredis` | >=2.21.0 (dev) | Unit test Redis | Already in use in conftest.py |
| `pytest-asyncio` | >=0.25.0 (dev) | Async test support | Already in use |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| FastAPI `HTTPBearer` | Custom header check | `HTTPBearer` is idiomatic FastAPI, returns 403 on missing header automatically; custom check requires manual header extraction |
| Alembic `alter_column` with `postgresql_using` | Two-step add column / copy / drop | Single `alter_column` is cleaner; PostgreSQL can cast `integer` to `text` without data loss |

**Installation:** No new runtime dependencies required. All needed libraries are already in `fastapi/pyproject.toml`.

## Architecture Patterns

### Recommended Project Structure Changes
```
fastapi/
├── routers/
│   ├── webhooks.py          # Add POST /api/v1/webhooks/ingest endpoint here
│   └── langflow_callback.py # New: POST /api/v1/langflow/callback endpoint
├── services/
│   ├── webhook_adapter.py   # New: Chatwoot → GenericWebhookEvent adapter
│   ├── langflow_trigger.py  # New: POST to Langflow /api/v1/webhook/{flow_id}
│   └── callback_auth.py     # New: Bearer token verification dependency
├── tasks/
│   └── langflow.py          # New: trigger_langflow_task Celery task
├── schemas/
│   └── webhook.py           # New: GenericWebhookEvent, ContactInfo Pydantic models
└── db/
    ├── models.py            # Update: conversation_id Integer → String in FailedExtraction
    └── migrations/
        └── versions/
            └── xxxx_conversation_id_text.py  # New: Alembic migration
```

### Pattern 1: Generic Envelope Pydantic Model
**What:** Normalized `GenericWebhookEvent` model that all platform adapters produce.
**When to use:** Any webhook source must be translated to this model before dispatch.

```python
# schemas/webhook.py
from datetime import datetime
from typing import Any
import uuid
from pydantic import BaseModel, Field

class ContactInfo(BaseModel):
    id: str
    name: str | None = None
    email: str | None = None
    phone: str | None = None

class GenericWebhookEvent(BaseModel):
    event_id: str
    platform: str                         # "chatwoot", "zendesk", etc.
    event_type: str                       # "message_created", "conversation_resolved"
    conversation_id: str                  # TEXT — satisfies RENAME-03
    contact: ContactInfo
    channel: str
    content: str | None = None
    attachments: list[dict] = Field(default_factory=list)
    occurred_at: datetime
    raw: dict[str, Any] = Field(default_factory=dict)
```

### Pattern 2: Generic Ingest Endpoint (HOOK-02)
**What:** `POST /api/v1/webhooks/ingest` accepts `GenericWebhookEvent` and routes to Celery.
**When to use:** Any platform that can produce the normalized envelope uses this.

```python
# routers/webhooks.py (addition)
@router.post("/ingest")
async def receive_generic_webhook(event: GenericWebhookEvent) -> Response:
    """Accept pre-normalized webhook events from any platform.

    Always returns 200. Dispatch errors are logged, not surfaced.
    """
    async with get_redis_client() as redis_client:
        if await is_duplicate(redis_client, event.event_id):
            return Response(content='{"status":"ok"}', media_type="application/json")

    if event.event_type == "message_created":
        buffer_message_task.delay(
            event.conversation_id,
            event.content or "",
            event.contact.id,
            event.channel,
            event.contact.email or "",
            event.contact.name or "",
        )
    elif event.event_type == "conversation_resolved":
        trigger_extraction_task.delay(event.conversation_id, event.contact.id)

    return Response(content='{"status":"ok"}', media_type="application/json")
```

### Pattern 3: Chatwoot Adapter (HOOK-03)
**What:** Pure function translating Chatwoot payload dict to `GenericWebhookEvent`.
**When to use:** The existing `/api/v1/webhooks/chatwoot` endpoint calls this before routing.

```python
# services/webhook_adapter.py
from schemas.webhook import ContactInfo, GenericWebhookEvent

def chatwoot_to_generic(payload: dict) -> GenericWebhookEvent | None:
    """Translate Chatwoot webhook payload to GenericWebhookEvent.

    Returns None for event types that should be ignored (no dispatch needed).
    """
    event_type = payload.get("event", "")

    if event_type == "message_created":
        conversation = payload.get("conversation", {})
        sender = conversation.get("meta", {}).get("sender", {})
        return GenericWebhookEvent(
            event_id=str(payload.get("id", "")),
            platform="chatwoot",
            event_type="message_created",
            conversation_id=str(conversation.get("id", "")),
            contact=ContactInfo(
                id=str(sender.get("id", "")),
                name=sender.get("name"),
                email=sender.get("email"),
            ),
            channel=payload.get("inbox", {}).get("channel_type", ""),
            content=payload.get("content"),
            attachments=payload.get("attachments", []),
            occurred_at=datetime.now(timezone.utc),
            raw=payload,
        )
    elif event_type == "conversation_status_changed" and payload.get("status") == "resolved":
        sender = payload.get("meta", {}).get("sender", {})
        conv_id = payload.get("conversation", {}).get("id") or payload.get("id", "")
        return GenericWebhookEvent(
            event_id=str(payload.get("id", "")),
            platform="chatwoot",
            event_type="conversation_resolved",
            conversation_id=str(conv_id),
            contact=ContactInfo(id=str(sender.get("id", ""))),
            channel="",
            occurred_at=datetime.now(timezone.utc),
            raw=payload,
        )
    return None
```

### Pattern 4: Langflow Trigger (HOOK-04)
**What:** Celery task that POSTs to Langflow's `/api/v1/webhook/{flow_id}` with a correlation ID.
**When to use:** After Celery ingests an event that needs Langflow processing.

```python
# tasks/langflow.py
import uuid, os, logging
import httpx
from celery_app import celery

logger = logging.getLogger(__name__)

@celery.task(name="tasks.langflow.trigger_flow", queue="langflow", bind=True, max_retries=2)
def trigger_langflow_flow(self, conversation_id: str, contact_id: str, context: dict) -> None:
    """POST to Langflow webhook endpoint with correlation ID embedded in payload."""
    import asyncio
    asyncio.run(_do_trigger(self, conversation_id, contact_id, context))

async def _do_trigger(task, conversation_id: str, contact_id: str, context: dict) -> None:
    flow_id = os.environ.get("LANGFLOW_WEBHOOK_FLOW_ID")
    if not flow_id:
        logger.info("LANGFLOW_WEBHOOK_FLOW_ID not set — skipping Langflow trigger")
        return

    correlation_id = str(uuid.uuid4())
    api_url = os.environ.get("LANGFLOW_API_URL", "http://langflow:7860")
    callback_url = os.environ.get("AICTX_CALLBACK_URL", "http://aictx:8000/api/v1/langflow/callback")

    payload = {
        "correlation_id": correlation_id,
        "conversation_id": conversation_id,
        "contact_id": contact_id,
        "callback_url": callback_url,
        **context,
    }

    # Store correlation in Redis before firing (race condition prevention)
    import redis.asyncio as aioredis
    redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379")
    r = aioredis.from_url(redis_url)
    await r.set(f"langflow:cb:{correlation_id}", "pending", ex=3600)
    await r.aclose()

    headers = {"x-api-key": os.environ.get("LANGFLOW_API_KEY", "")}
    url = f"{api_url}/api/v1/webhook/{flow_id}"

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()
    # Fire-and-forget: response is {"message":"Task started...","status":"in progress"}
    logger.info("trigger_langflow_flow: fired flow %s correlation_id=%s", flow_id, correlation_id)
```

### Pattern 5: Callback Endpoint (HOOK-05 + HOOK-06)
**What:** `POST /api/v1/langflow/callback` with Bearer token auth.
**When to use:** Langflow's API Request component calls this after flow completion.

```python
# services/callback_auth.py
import hmac, os
from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer = HTTPBearer()

def verify_callback_token(
    credentials: HTTPAuthorizationCredentials = Security(_bearer),
) -> str:
    secret = os.environ.get("LANGFLOW_CALLBACK_SECRET", "")
    if not secret:
        raise HTTPException(status_code=500, detail="Callback secret not configured")
    if not hmac.compare_digest(credentials.credentials, secret):
        raise HTTPException(status_code=401, detail="Invalid callback token")
    return credentials.credentials

# routers/langflow_callback.py
from fastapi import APIRouter, Depends
from services.callback_auth import verify_callback_token

router = APIRouter(prefix="/api/v1/langflow")

class LangflowCallbackPayload(BaseModel):
    correlation_id: str
    result: dict[str, Any]  # Langflow output — format confirmed at integration time

@router.post("/callback")
async def receive_langflow_callback(
    payload: LangflowCallbackPayload,
    _token: str = Depends(verify_callback_token),
) -> Response:
    # Look up correlation state in Redis
    # Dispatch profile upsert or Redis publish based on result
    ...
    return Response(content='{"status":"ok"}', media_type="application/json")
```

### Pattern 6: Alembic Migration for RENAME-03
**What:** ALTER COLUMN `conversation_id` from INTEGER to TEXT with USING cast.
**When to use:** First plan in Phase 10 before any code changes.

```python
# db/migrations/versions/xxxx_conversation_id_text.py
from alembic import op
import sqlalchemy as sa

def upgrade() -> None:
    # FailedExtraction.conversation_id: Integer → Text
    op.alter_column(
        "failed_extractions",
        "conversation_id",
        existing_type=sa.Integer(),
        type_=sa.Text(),
        postgresql_using="conversation_id::text",
    )
    # CustomerProfile.channel_history is JSONB/JSON — no column-level change needed;
    # the conversation_id inside the JSON dict is stored as a Python value.

def downgrade() -> None:
    op.alter_column(
        "failed_extractions",
        "conversation_id",
        existing_type=sa.Text(),
        type_=sa.Integer(),
        postgresql_using="conversation_id::integer",
    )
```

### Anti-Patterns to Avoid

- **`int(conversation_id)` in downstream code:** `profile_upsert.py` and `tasks/extraction.py` call `int(contact_meta.get("contact_id", 0))`. After RENAME-03, `contact_id` from a generic envelope will be a non-numeric string for non-Chatwoot platforms. The `int()` cast will raise `ValueError`. Audit every `int()` cast on IDs; replace with `str()` or leave as-is if the field is already a string.
- **Sharing Langflow task ID for correlation:** Langflow does not return a task ID from the webhook endpoint (GitHub #6675, confirmed). Use a `correlation_id` generated by aictx and embedded in the POST body. Never wait for Langflow to return the ID.
- **Blocking on Langflow callback in the request cycle:** The ingest endpoint must return 200 before Langflow runs. The callback endpoint receives an independent POST. Do not try to poll or await Langflow.
- **Missing Alembic setup:** The project has no `alembic.ini` or `migrations/` directory in `fastapi/` (confirmed by file search). Wave 0 must initialize Alembic before writing the migration.
- **Type annotation drift:** If task signatures keep `conversation_id: int` after the schema migration, Celery's JSON serializer will still accept strings (it doesn't enforce Python types), but `mypy`/`ruff` checks will produce false positives. Update all annotations to `str`.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Bearer token extraction | Custom `request.headers.get("Authorization")` parsing | FastAPI `HTTPBearer` security scheme | Handles `Authorization: Bearer <token>` parsing, returns 403 on missing header automatically |
| Constant-time secret comparison | `==` operator | `hmac.compare_digest()` | Prevents timing attacks; already used in `hmac_verifier.py` — follow the same pattern |
| Schema migration | Manual SQL in `docker-entrypoint-initdb.d` | Alembic `alter_column` | Alembic is already installed and handles upgrade/downgrade, history, and multi-env deployment |
| Correlation ID generation | Custom timestamp-based ID | `uuid.uuid4()` from stdlib | UUID4 is collision-free, stdlib, zero deps |
| JSON envelope validation | Manual `payload.get()` chains | Pydantic `BaseModel` | Already the project pattern; gives free 422 validation errors |

**Key insight:** The Langflow fire-and-forget constraint (no task ID returned) is not a bug to work around — it is the design. The correct architecture embeds `correlation_id` in the payload and has Langflow relay it back. Attempting to poll Langflow for status is not viable.

## Common Pitfalls

### Pitfall 1: `int()` cast on TEXT conversation_id
**What goes wrong:** `tasks/extraction.py` line 67: `contact_id: int = int(contact_meta.get("contact_id", 0))`. After RENAME-03, a generic envelope with `contact.id = "uuid-abc-123"` will crash with `ValueError: invalid literal for int() with base 10`.
**Why it happens:** The original code assumed all IDs are Chatwoot integer IDs.
**How to avoid:** Replace `int(contact_meta.get("contact_id", 0))` with `str(contact_meta.get("contact_id", ""))`. Also check `profile_upsert.py`, `tasks/crm.py`, and any place that passes `contact_id` to a SQL query expecting INTEGER.
**Warning signs:** Extraction task fails with `ValueError` when processing events from non-Chatwoot platforms.

### Pitfall 2: Alembic not initialized
**What goes wrong:** Running `alembic upgrade head` fails because there is no `alembic.ini` or `migrations/env.py`.
**Why it happens:** The project uses SQLAlchemy but manually created tables (or uses `Base.metadata.create_all`), skipping Alembic setup.
**How to avoid:** Wave 0 of the RENAME-03 plan must run `alembic init migrations` inside `fastapi/` and configure `migrations/env.py` to use the async engine from `db/engine.py` before writing the migration.
**Warning signs:** `alembic current` returns an error about missing configuration.

### Pitfall 3: Alembic async engine configuration
**What goes wrong:** Alembic's default `env.py` uses synchronous SQLAlchemy. The project uses `create_async_engine` from `sqlalchemy.ext.asyncio`.
**Why it happens:** Alembic requires a synchronous connection for migrations by default.
**How to avoid:** Use the `run_sync` pattern in `env.py`:
```python
# In migrations/env.py
from sqlalchemy import engine_from_config, pool
from alembic import context

def run_migrations_online() -> None:
    connectable = engine_from_config(
        context.config.get_section(context.config.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        url=os.environ.get("DATABASE_URL"),
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
```
Use `psycopg2` or standard `postgresql://` URL (not `postgresql+asyncpg://`) for Alembic's sync connection.
**Warning signs:** `alembic upgrade head` raises `RuntimeError: asyncio event loop`.

### Pitfall 4: Langflow callback body format unknown
**What goes wrong:** The `LangflowCallbackPayload` Pydantic model is written based on assumptions about the Langflow API Request component output. If the actual POST body differs, the callback endpoint returns 422.
**Why it happens:** Langflow's API Request component wraps responses in a `Data` object; the exact JSON structure that reaches the callback depends on the flow design (which component's output is forwarded).
**How to avoid:** Document this as a known gap (confirmed in STATE.md). In the callback endpoint, accept `raw: dict[str, Any]` as a fallback field. Test the round-trip with a real Langflow flow before writing tight schema validation. Use `model_config = ConfigDict(extra="allow")` initially.
**Warning signs:** Callback endpoint returns 422 during integration testing.

### Pitfall 5: Redis key collision after TEXT migration
**What goes wrong:** Existing Redis keys for Chatwoot conversations use integer IDs (e.g., `conv:buffer:789`). After the migration, new code writes `conv:buffer:789` (string "789"). There is no collision for Chatwoot data. But non-Chatwoot conversations with UUID IDs write `conv:buffer:uuid-abc-123`. Both formats coexist — no conflict.
**Why it happens:** Redis keys are always strings; `str(789)` == `"789"`, so the format is unchanged for Chatwoot.
**How to avoid:** Ensure `buffer_message_task` and all Redis key templates use `str(conversation_id)` consistently. The key template `f"conv:buffer:{conversation_id}"` already works correctly since Python f-strings call `str()` implicitly.
**Warning signs:** None expected — verify in integration test that `conv:buffer:uuid-xyz` key is created correctly.

### Pitfall 6: Celery queue routing for new langflow task
**What goes wrong:** The `trigger_langflow_flow` task is not registered in `celery_app.py`'s `include` list or `task_routes`.
**Why it happens:** New task module not added to the Celery app configuration.
**How to avoid:** Add `"tasks.langflow"` to the `include` list in `celery_app.py` and add a routing rule `"tasks.langflow.*": {"queue": "langflow"}`. Add a `aictx-langflow-worker` service to `docker-compose.yml` or route to an existing worker queue.
**Warning signs:** Task published but never consumed; Celery logs show "unregistered task" warning.

### Pitfall 7: `chatwoot_contact_id` column type
**What goes wrong:** `CustomerProfile.chatwoot_contact_id` is typed as `Integer`. For non-Chatwoot platforms, `contact_id` will be a string (UUID). The upsert query `WHERE chatwoot_contact_id = {contact_id}` will fail with a PostgreSQL type error.
**Why it happens:** The `CustomerProfile` model has a `chatwoot_contact_id` column that implies Chatwoot-only identity. The RENAME-03 requirement scopes the change to `conversation_id`, but the `contact_id` column has the same problem.
**How to avoid:** Phase 10 scope is `conversation_id` per RENAME-03. For `contact_id` in `CustomerProfile`, evaluate whether to also migrate it to TEXT in this phase (needed for non-Chatwoot contacts) or gate generic-platform contacts on a separate adapter pattern. Document this decision explicitly. Recommendation: migrate `chatwoot_contact_id` to TEXT in the same Alembic migration as `conversation_id` — both are in the same semantic category (platform-agnostic IDs).
**Warning signs:** PostgreSQL error `invalid input syntax for type integer` when processing a non-Chatwoot event.

## Code Examples

Verified patterns from official sources:

### Alembic alter_column with postgresql_using
```python
# Source: https://alembic.sqlalchemy.org/en/latest/ops.html (Alembic 1.18.4 docs)
op.alter_column(
    "failed_extractions",
    "conversation_id",
    existing_type=sa.Integer(),
    type_=sa.Text(),
    postgresql_using="conversation_id::text",
)
```

### FastAPI HTTPBearer dependency for callback auth
```python
# Source: FastAPI security docs (standard pattern)
from fastapi import Security, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer = HTTPBearer()

def verify_callback_token(
    credentials: HTTPAuthorizationCredentials = Security(_bearer),
) -> str:
    secret = os.environ.get("LANGFLOW_CALLBACK_SECRET", "")
    if not hmac.compare_digest(credentials.credentials, secret):
        raise HTTPException(status_code=401, detail="Invalid callback token")
    return credentials.credentials
```

### Langflow webhook trigger POST
```python
# Source: https://docs.langflow.org/webhook (Langflow docs, confirmed)
# POST /api/v1/webhook/{flow_id} — fire-and-forget, returns:
# {"message": "Task started in the background", "status": "in progress"}
async with httpx.AsyncClient() as client:
    response = await client.post(
        f"{api_url}/api/v1/webhook/{flow_id}",
        json={"correlation_id": correlation_id, "conversation_id": conversation_id, ...},
        headers={"x-api-key": langflow_api_key},
    )
    # response.json() == {"message": "Task started in the background", "status": "in progress"}
    # No task_id returned — this is confirmed behavior (GitHub #6675)
```

### Existing asyncio.run() pattern for Celery tasks (project convention)
```python
# Source: fastapi/tasks/extraction.py (existing codebase pattern)
@celery.task(name="tasks.langflow.trigger_flow", queue="langflow", bind=True)
def trigger_langflow_flow(self, conversation_id: str, ...) -> None:
    asyncio.run(_do_trigger(self, conversation_id, ...))
```

### Pydantic v2 model with extra fields allowed (callback resilience)
```python
# Source: Pydantic v2 docs (standard pattern)
from pydantic import BaseModel, ConfigDict

class LangflowCallbackPayload(BaseModel):
    model_config = ConfigDict(extra="allow")  # resilient to unknown Langflow fields
    correlation_id: str
    result: dict[str, Any] = {}
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Chatwoot-specific integer IDs | Platform-agnostic string IDs | Phase 10 (RENAME-03) | All task signatures change from `int` to `str` for ID parameters |
| Chatwoot-only webhook endpoint | Generic ingest + adapter pattern | Phase 10 (HOOK-01/02/03) | Any platform producing the normalized envelope can integrate without code changes |
| Langflow synchronous run (`/api/v1/run/`) | Langflow webhook trigger (`/api/v1/webhook/`) | Phase 10 (HOOK-04) | Fire-and-forget, no polling; result delivered via callback |

**Deprecated/outdated in this phase:**
- `conversation_id: int` type in Celery task signatures → `str`
- `contact_id: int` cast in extraction/upsert pipeline → `str` (or keep int for Chatwoot paths, use str generically)
- Chatwoot endpoint routing logic duplicated → extracted to adapter + shared dispatch function

## Open Questions

1. **Langflow callback POST body envelope**
   - What we know: Langflow's API Request component sends a POST to a URL. The body is whatever the component is configured to send. The exact JSON structure depends on the Langflow flow design.
   - What's unclear: The field names and nesting of the actual POST body when the API Request component in the flow executes. `correlation_id` will be present only if the flow is designed to relay it.
   - Recommendation: Accept `dict[str, Any]` with `model_config = ConfigDict(extra="allow")` initially. Document that the Langflow flow must be configured to include `correlation_id` in the API Request body. Inspect a real callback POST before tightening the Pydantic model (noted in STATE.md as a known blocker).

2. **`chatwoot_contact_id` column type migration scope**
   - What we know: RENAME-03 explicitly scopes to `conversation_id`. The `chatwoot_contact_id` column is `Integer` and will fail for non-Chatwoot string contact IDs.
   - What's unclear: Whether Phase 10 success criteria require a non-Chatwoot platform to successfully upsert a `CustomerProfile`.
   - Recommendation: Migrate `chatwoot_contact_id` to `TEXT` in the same Alembic migration as `conversation_id`. Cost is zero (same migration file, same `alter_column` pattern). Deferring it creates a guaranteed failure path in HOOK-02.

3. **Alembic initialization in Docker vs. local**
   - What we know: No `alembic.ini` exists in `fastapi/` (confirmed by file search). Alembic is installed in the venv.
   - What's unclear: Whether `alembic upgrade head` should run at container startup (in the Dockerfile `CMD` or an entrypoint script) or manually.
   - Recommendation: Add `alembic upgrade head` to the `aictx` service's entrypoint/startup command in `docker-compose.yml` using an entrypoint script, consistent with how production deployments handle migrations. Alternatively, add it to the Makefile. Do NOT add it to `CMD` in the Dockerfile (it would run in the worker containers too, which is wasteful).

4. **New Celery queue for Langflow tasks**
   - What we know: Existing queues are `ingest`, `extraction`, `assist`, `crm`. `trigger_langflow_flow` needs a queue.
   - What's unclear: Whether the Langflow trigger should use an existing queue (e.g., `extraction`) or get its own `langflow` queue.
   - Recommendation: Use the `extraction` queue. The Langflow trigger is part of the extraction pipeline. Adding a new queue requires a new worker service in docker-compose. Keep it simple — one new queue only if latency isolation is needed.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.3+ with pytest-asyncio (existing) |
| Config file | `fastapi/pyproject.toml` (`asyncio_mode = "auto"`) |
| Quick run command | `docker compose exec aictx pytest tests/test_webhook_ingest.py tests/test_langflow_callback.py -x -q` |
| Full suite command | `docker compose exec aictx pytest tests/ -x -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| RENAME-03 | `FailedExtraction.conversation_id` accepts string in DB | unit | `pytest tests/test_models.py::test_failed_extraction_text_conversation_id -x` | Partial (test_models.py exists — needs new case) |
| RENAME-03 | No `int()` cast on conversation_id or contact_id in tasks | unit | `pytest tests/test_extraction.py -x -q` | Yes (existing, update expected values to str) |
| HOOK-01 | `GenericWebhookEvent` validates required fields, rejects missing platform | unit | `pytest tests/test_webhook_schema.py -x` | No — Wave 0 gap |
| HOOK-02 | `POST /api/v1/webhooks/ingest` returns 200 and dispatches Celery task | unit | `pytest tests/test_webhook_ingest.py -x` | No — Wave 0 gap |
| HOOK-02 | Duplicate `event_id` is silently dropped (dedup via Redis) | unit | `pytest tests/test_webhook_ingest.py::test_duplicate_event_dropped -x` | No — Wave 0 gap |
| HOOK-03 | Chatwoot `message_created` payload → `GenericWebhookEvent` with correct fields | unit | `pytest tests/test_webhook_adapter.py -x` | No — Wave 0 gap |
| HOOK-03 | Chatwoot `conversation_status_changed resolved` → `conversation_resolved` event type | unit | `pytest tests/test_webhook_adapter.py::test_resolution_event -x` | No — Wave 0 gap |
| HOOK-04 | `trigger_langflow_flow` task POSTs to Langflow with `correlation_id` in body | unit (httpx mock) | `pytest tests/test_langflow_trigger.py -x` | No — Wave 0 gap |
| HOOK-05 | Valid callback POST with known `correlation_id` triggers upsert/publish | unit | `pytest tests/test_langflow_callback.py::test_valid_callback -x` | No — Wave 0 gap |
| HOOK-06 | Callback POST with wrong Bearer token returns 401 | unit | `pytest tests/test_langflow_callback.py::test_invalid_token_401 -x` | No — Wave 0 gap |
| HOOK-06 | Callback POST with no Authorization header returns 403 | unit | `pytest tests/test_langflow_callback.py::test_missing_auth_403 -x` | No — Wave 0 gap |

### Sampling Rate
- **Per task commit:** Run relevant test file (e.g., `pytest tests/test_webhook_ingest.py -x -q`)
- **Per wave merge:** `docker compose exec aictx pytest tests/ -x -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `fastapi/tests/test_webhook_schema.py` — covers HOOK-01 (GenericWebhookEvent validation)
- [ ] `fastapi/tests/test_webhook_ingest.py` — covers HOOK-02 (ingest endpoint dispatch + dedup)
- [ ] `fastapi/tests/test_webhook_adapter.py` — covers HOOK-03 (Chatwoot adapter)
- [ ] `fastapi/tests/test_langflow_trigger.py` — covers HOOK-04 (trigger task HTTP mock)
- [ ] `fastapi/tests/test_langflow_callback.py` — covers HOOK-05 + HOOK-06 (callback + auth)
- [ ] Alembic initialization: `cd fastapi && uv run alembic init db/migrations` (no Alembic config exists)
- [ ] New env vars in `aictx.env.example`: `LANGFLOW_WEBHOOK_FLOW_ID`, `LANGFLOW_CALLBACK_SECRET`, `AICTX_CALLBACK_URL`

## Sources

### Primary (HIGH confidence)
- Direct file inspection: `fastapi/db/models.py` — confirmed `conversation_id: Mapped[int]` in `FailedExtraction`, no Alembic setup exists
- Direct file inspection: `fastapi/tasks/ingest.py` — confirmed `conversation_id: int` and `contact_id: int` in task signatures
- Direct file inspection: `fastapi/tasks/extraction.py` — confirmed `int(contact_meta.get("contact_id", 0))` cast
- Direct file inspection: `fastapi/services/langflow_client.py` — confirmed existing Langflow `/api/v1/run/{flow_id}` pattern
- Direct file inspection: `fastapi/routers/webhooks.py` — confirmed router prefix, deduplication pattern, always-200 design
- Direct file inspection: `fastapi/pyproject.toml` — confirmed Alembic 1.14.0 in deps, no alembic.ini in project
- [Langflow docs: Webhook trigger](https://docs.langflow.org/webhook) — confirmed `POST /api/v1/webhook/{flow_id}` endpoint, fire-and-forget response format
- [Alembic ops reference](https://alembic.sqlalchemy.org/en/latest/ops.html) — confirmed `alter_column` with `postgresql_using` for type migration

### Secondary (MEDIUM confidence)
- [GitHub issue #6675: Webhook Call does not return task_id](https://github.com/langflow-ai/langflow/issues/6675) — confirmed no task_id in webhook response, acknowledged by Langflow team
- [Langflow API Request component docs](https://docs.langflow.org/api-request) — confirmed output is a `Data` object; specific callback body format depends on flow design

### Tertiary (LOW confidence)
- Langflow callback POST body format — not documented in official sources; must be confirmed against a real flow (noted in Open Questions)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries already in use, versions confirmed from pyproject.toml
- Architecture (webhook schema/adapter/ingest): HIGH — derived from direct codebase inspection
- Langflow trigger pattern: HIGH — confirmed from official docs (`POST /api/v1/webhook/{flow_id}`, fire-and-forget)
- Callback endpoint security: HIGH — `hmac.compare_digest` + `HTTPBearer` is standard FastAPI pattern already used in the project
- Alembic migration: HIGH — `alter_column` with `postgresql_using` is documented Alembic 1.18.4 behavior
- Langflow callback body format: LOW — not pinned; depends on flow design (confirmed known gap in STATE.md)

**Research date:** 2026-03-13
**Valid until:** 2026-04-13 (Langflow 1.8 in use; webhook API stable; check if Langflow releases 1.9 with task_id fix before planning)
