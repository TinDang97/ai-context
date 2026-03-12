# Phase 2: Ingestion Pipeline - Research

**Researched:** 2026-03-12
**Domain:** FastAPI webhook receiver, Celery/Redis task queue, SQLAlchemy async PostgreSQL, Gemini 2.5 Flash extraction, Langflow flow execution, Gemini Audio transcription
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Customer Profile Content**
- Extract: name, intent, issue_category, sentiment, key_facts, channel, conversation_id
- Sentiment: string label from enum (positive, neutral, negative, frustrated) — not a numeric score
- Issue category: free-text string extracted by Gemini (not a fixed enum)
- Key facts: JSON array of strings — 3-5 standalone sentences per conversation
- Profile also stores: email, phone (if available from Chatwoot contact data), first_seen, last_seen, conversation_count

**Webhook Event Filtering**
- Listen for `message_created` events only — primary trigger for buffering
- Filter: only process events where `message_type` is "incoming" (customer messages only)
- Batch strategy: accumulate per conversation, extract on `conversation_status_changed` to "resolved" OR after 5-minute idle timeout
- Extraction runs once per conversation — reduces Gemini API calls
- `conversation_created` events are ignored

**Profile Merge Behavior**
- One profile row per customer keyed by Chatwoot contact_id
- Upsert on every extraction: name, sentiment, issue_category get latest values
- Key facts: append + deduplicate by exact content match, keep last 20 (FIFO)
- Conversation count: increment on each new conversation
- Channel history: JSON array of {channel, conversation_id, timestamp} — append only
- Conflicting fields: latest wins

**Error & Retry Philosophy**
- Webhook receiver: always return 200 immediately after enqueue — never block Chatwoot
- Celery worker retries: exponential backoff, max 3 retries (10s, 30s, 90s)
- Gemini extraction failure: log error, store raw conversation text in `failed_extractions` table
- Langflow down: Celery retry handles it; after 3 failures, move to dead letter queue
- No alerting in Phase 2 — failures visible via failed_extractions table
- Redis deduplication key TTL: 24 hours

### Claude's Discretion
- Exact Celery task structure and queue naming
- SQLAlchemy model field types and index strategy
- Langflow flow design and Gemini prompt engineering
- Redis key format for idempotency
- FastAPI router organization and middleware ordering
- Database migration tooling (Alembic setup)

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| INGEST-01 | System receives Chatwoot webhook events via FastAPI and validates HMAC signature before processing | Chatwoot HMAC pattern documented; `X-Chatwoot-Signature` header with `sha256=HMAC-SHA256(secret, "{timestamp}.{raw_body}")`; `hmac.compare_digest()` for timing-safe comparison |
| INGEST-02 | Duplicate webhook events are deduplicated using Redis idempotency keys — the same event never triggers two profile updates | Redis `SET NX EX` atomic pattern; key = `webhook:dedup:{event_id}`; 24h TTL; redis-py with `set(key, "1", nx=True, ex=86400)` |
| INGEST-03 | Gemini extracts structured customer context (name, intent, issue category, sentiment, key facts) from chat and email conversation text | Gemini 2.5 Flash supports structured output via Pydantic schema + `response_mime_type: application/json`; google-genai SDK |
| INGEST-04 | Voice call audio is transcribed via Gemini Audio and the transcript fed into the same extraction pipeline as text channels | Gemini Files API for audio upload; `generate_content()` with audio file reference; supports MP3/WAV/AAC/OGG/FLAC; max 9.5h |
| INGEST-05 | Customer profile is persisted in PostgreSQL and upserted on every new conversation event — one profile per customer across all channels | SQLAlchemy 2.0 async + asyncpg; PostgreSQL `INSERT ... ON CONFLICT (chatwoot_contact_id) DO UPDATE`; Alembic migrations |
</phase_requirements>

---

## Summary

Phase 2 builds the complete data ingestion pipeline: a FastAPI webhook receiver that accepts Chatwoot events, a Celery/Redis task queue that buffers and deduplicates them, a Langflow-hosted Gemini extraction flow that converts accumulated conversation text into structured customer profiles, and a PostgreSQL persistence layer with upsert semantics.

The conversation batching strategy (accumulate messages, extract once per resolved conversation or on idle timeout) is the central design choice. It means the system needs two Celery task types: a message accumulator that buffers incoming content per conversation_id in Redis, and a delayed extraction trigger that fires either on resolution or after 5-minute inactivity. The delayed trigger pattern uses Celery's `apply_async(countdown=300)` with Redis as both broker and result backend — but countdown tasks live in worker RAM, so keep the idle window short (5 minutes is fine).

The voice channel (INGEST-04) follows the same extraction pipeline; Gemini Audio transcription is a preprocessing adapter that converts audio bytes into text, which then passes into the identical Langflow flow. This architectural uniformity simplifies both implementation and testing.

**Primary recommendation:** Build the FastAPI webhook receiver and Celery/Redis pipeline first (plan 02-01), validate end-to-end with a mock extractor, then wire the real Langflow/Gemini extraction (plan 02-02), and finally add the audio transcription adapter (plan 02-03).

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| celery | >=5.4.0 | Distributed task queue | De-facto Python async worker; Redis broker support built-in; retry/backoff/dead-letter native |
| redis (redis-py) | >=5.0.0 | Redis client for deduplication + Celery broker | Official Python Redis client; async support; `set(NX=True)` for atomic idempotency |
| sqlalchemy[asyncio] | >=2.0.36 | Async ORM + query builder | First-class asyncio support in 2.0; `insert().on_conflict_do_update()` for upserts |
| asyncpg | >=0.30.0 | Async PostgreSQL driver | Required by SQLAlchemy async engine; fastest Python PostgreSQL driver |
| alembic | >=1.14.0 | Database migration tooling | Pairs with SQLAlchemy; async-template support; autogenerate from models |
| google-genai | >=0.8.0 | Gemini API client (extraction + audio) | Official Google SDK; structured output via Pydantic schema; Files API for audio |
| pydantic | >=2.9.0 | Schema validation + Gemini response schema | Already in FastAPI stack; `.model_json_schema()` directly consumed by Gemini API |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| celery[redis] | >=5.4.0 | Celery with Redis extras | Always — broker and backend are both Redis |
| flower | >=2.0.0 | Celery monitoring UI | Dev/staging visibility into task queue; surfacing retry state |
| httpx | >=0.28.0 | HTTP client for Langflow calls | Already in pyproject.toml; used by FastAPI → Langflow communication |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Celery + Redis | FastAPI BackgroundTasks | BackgroundTasks has no retry, no dead-letter, no persistence — unacceptable for extraction pipeline |
| Celery + Redis | ARQ (async Redis Queue) | ARQ is simpler but less battle-tested; no Flower monitoring; Celery already decided in project |
| google-genai SDK | Direct Gemini REST API | SDK handles auth, retries, schema enforcement — no reason to use raw HTTP here |
| SQLAlchemy async | Tortoise ORM / databases | SQLAlchemy chosen for familiarity and Alembic migration support |

**Installation:**
```bash
uv add celery[redis] redis sqlalchemy[asyncio] asyncpg alembic google-genai pydantic
uv add --dev flower
```

---

## Architecture Patterns

### Recommended Project Structure
```
fastapi/
├── main.py                    # FastAPI app factory — include routers
├── celery_app.py              # Celery instance configuration
├── db/
│   ├── engine.py              # create_async_engine, async_sessionmaker
│   ├── models.py              # SQLAlchemy ORM models (CustomerProfile, FailedExtraction)
│   └── migrations/            # Alembic migration scripts (alembic init here)
├── routers/
│   └── webhooks.py            # POST /api/v1/webhooks/chatwoot
├── services/
│   ├── hmac_verifier.py       # HMAC-SHA256 signature verification
│   ├── deduplication.py       # Redis idempotency key check/set
│   ├── conversation_buffer.py # Redis conversation message accumulator
│   └── langflow_client.py     # httpx client for Langflow flow execution
├── tasks/
│   ├── ingest.py              # Celery tasks: buffer_message, trigger_extraction
│   └── extraction.py          # Celery tasks: run_extraction, handle_audio
└── tests/
    ├── conftest.py            # ASGITransport + async test client (existing pattern)
    ├── test_webhook_receiver.py
    ├── test_hmac_verifier.py
    ├── test_deduplication.py
    ├── test_extraction.py
    └── test_voice_adapter.py
```

### Pattern 1: HMAC Webhook Verification (FastAPI Dependency)

**What:** Extract raw bytes before JSON parsing, compute HMAC-SHA256 over `{timestamp}.{raw_body}`, compare with constant-time digest.
**When to use:** Every incoming POST to `/api/v1/webhooks/chatwoot` before any business logic.

```python
# Source: https://www.chatwoot.com/docs/product/others/webhook-events
import hmac
import hashlib
from fastapi import Header, HTTPException, Request

async def verify_chatwoot_signature(
    request: Request,
    x_chatwoot_signature: str = Header(...),
    x_chatwoot_timestamp: str = Header(...),
) -> bytes:
    raw_body = await request.body()
    expected = "sha256=" + hmac.new(
        WEBHOOK_SECRET.encode(),
        f"{x_chatwoot_timestamp}.{raw_body.decode()}".encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, x_chatwoot_signature):
        raise HTTPException(status_code=401, detail="Invalid signature")
    return raw_body
```

### Pattern 2: Redis Deduplication (Atomic NX Set)

**What:** Atomic `SET NX EX` ensures only the first occurrence of an event_id sets the key.
**When to use:** Immediately after signature verification, before enqueueing.

```python
# Source: https://redis.io/blog/what-is-idempotency-in-redis/
import redis.asyncio as aioredis

async def is_duplicate(redis_client: aioredis.Redis, event_id: str) -> bool:
    key = f"webhook:dedup:{event_id}"
    # Returns True if key already existed (duplicate), False if new
    result = await redis_client.set(key, "1", nx=True, ex=86400)  # 24h TTL
    return result is None  # None = key existed already = duplicate
```

### Pattern 3: Conversation Message Buffer

**What:** Accumulate per-conversation messages in Redis as a list. On resolution event or idle timeout, a Celery task drains the buffer and triggers extraction.
**When to use:** After deduplication passes, for `message_created` (incoming) and `conversation_status_changed` (resolved) events.

```python
# Redis key pattern for conversation buffer
BUFFER_KEY = "conv:buffer:{conversation_id}"
TIMER_KEY  = "conv:timer:{conversation_id}"  # tracks last message timestamp

# On message_created (incoming):
#   RPUSH conv:buffer:{id} "{message_content}"
#   Store/update timer task ID in conv:timer:{id}
#   Cancel previous idle timer, schedule new one: extract_conversation.apply_async(countdown=300)

# On conversation_status_changed to "resolved":
#   Cancel idle timer if exists
#   Immediately enqueue extract_conversation task
```

### Pattern 4: Celery Task with Exponential Retry

**What:** Celery task with `autoretry_for`, `max_retries=3`, and exponential `countdown` per retry attempt.
**When to use:** Extraction tasks that call Langflow — handles transient failures.

```python
# Source: https://docs.celeryq.dev/en/stable/userguide/tasks.html
from celery import Task
from celery_app import celery

@celery.task(
    bind=True,
    max_retries=3,
    queue="extraction",
    acks_late=True,
)
def extract_conversation(self, conversation_id: str, contact_id: str) -> None:
    try:
        # drain buffer, call Langflow, upsert profile
        ...
    except Exception as exc:
        countdown = 10 * (3 ** self.request.retries)  # 10s, 30s, 90s
        raise self.retry(exc=exc, countdown=countdown)
```

### Pattern 5: SQLAlchemy Async Upsert

**What:** PostgreSQL `INSERT ... ON CONFLICT DO UPDATE` via SQLAlchemy 2.0 `insert().on_conflict_do_update()`.
**When to use:** Profile persistence after extraction — enforces one row per contact_id.

```python
# Source: https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html
from sqlalchemy.dialects.postgresql import insert as pg_insert

async def upsert_profile(session: AsyncSession, data: dict) -> None:
    stmt = pg_insert(CustomerProfile).values(**data)
    stmt = stmt.on_conflict_do_update(
        index_elements=["chatwoot_contact_id"],
        set_={
            "name": stmt.excluded.name,
            "sentiment": stmt.excluded.sentiment,
            "issue_category": stmt.excluded.issue_category,
            "last_seen": stmt.excluded.last_seen,
            "conversation_count": CustomerProfile.conversation_count + 1,
        }
    )
    await session.execute(stmt)
    await session.commit()
```

### Pattern 6: Gemini Structured Extraction

**What:** Call Gemini 2.5 Flash with a Pydantic schema for response enforcement.
**When to use:** Inside the Langflow extraction flow (or direct call if Langflow is unavailable for testing).

```python
# Source: https://ai.google.dev/gemini-api/docs/structured-output
from google import genai
from pydantic import BaseModel
from typing import Literal, List

class CustomerProfile(BaseModel):
    name: str
    intent: str
    issue_category: str
    sentiment: Literal["positive", "neutral", "negative", "frustrated"]
    key_facts: List[str]

client = genai.Client()
response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=f"Extract customer profile from this conversation:\n\n{conversation_text}",
    config={
        "response_mime_type": "application/json",
        "response_json_schema": CustomerProfile.model_json_schema(),
    },
)
profile = CustomerProfile.model_validate_json(response.text)
```

### Pattern 7: Gemini Audio Transcription

**What:** Upload audio via Files API, then call `generate_content()` with transcription prompt.
**When to use:** Plan 02-03 voice adapter — preprocesses audio before feeding to same extraction flow.

```python
# Source: https://ai.google.dev/gemini-api/docs/audio
from google import genai

client = genai.Client()
audio_file = client.files.upload(file="call_recording.mp3")
response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=["Generate a verbatim transcript of this call.", audio_file],
)
transcript = response.text
# Then feed transcript into the same Langflow extraction flow
```

### Anti-Patterns to Avoid
- **Parsing JSON body before HMAC verification:** Signature is computed over raw bytes — any JSON round-trip (even pretty-printing) changes the body and breaks verification. Always use `await request.body()` before `request.json()`.
- **Returning non-200 to Chatwoot on processing failures:** Chatwoot retries on non-2xx responses, creating duplicate events. Always return 200 immediately after enqueue regardless of downstream state.
- **Synchronous Redis/DB calls in async FastAPI handlers:** Blocks the event loop. Use `redis.asyncio` and `asyncpg`-backed SQLAlchemy sessions exclusively.
- **Per-message Gemini extraction:** Expensive and poor quality. Extract once per full conversation as decided.
- **Celery beat for idle timeout instead of countdown:** Beat is for recurring schedules. Per-conversation idle timeouts need `apply_async(countdown=300)` with task revocation on new messages.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Task retry with backoff | Custom retry loop in FastAPI | Celery `self.retry(countdown=...)` | Race conditions, no persistence across restarts, no dead-letter |
| Webhook deduplication | In-memory dict or DB query | Redis `SET NX EX` | Redis is atomic; in-memory loses state on restart; DB adds latency in hot path |
| Database migrations | Manual `ALTER TABLE` scripts | Alembic autogenerate | Schema drift is silent death; Alembic tracks state, generates reversible migrations |
| Structured LLM output parsing | Regex/string parsing on raw LLM output | Gemini `response_json_schema` + Pydantic | LLM output is non-deterministic; schema enforcement at API level prevents class of bugs |
| Audio format detection | MIME sniffing or file headers | Gemini Files API (accepts all formats natively) | Handles WAV/MP3/AAC/OGG/FLAC transparently |

**Key insight:** The retry/idempotency/dead-letter stack in Celery + Redis handles every failure mode the product requirements specify. Do not replicate any part of it in application code.

---

## Common Pitfalls

### Pitfall 1: Chatwoot Signature Verification Formula
**What goes wrong:** Many implementations compute `HMAC(secret, raw_body)` directly. Chatwoot uses `HMAC(secret, "{timestamp}.{raw_body}")` — the timestamp is prepended with a dot separator.
**Why it happens:** Chatwoot documentation is inconsistent in some older versions; developers copy generic webhook HMAC patterns.
**How to avoid:** Always use `f"{x_chatwoot_timestamp}.{raw_body.decode()}"` as the message string. Verify against `X-Chatwoot-Signature` header (prefixed `sha256=`).
**Warning signs:** Verification always fails in testing despite correct secret.

### Pitfall 2: Celery Worker / FastAPI Event Loop Conflict
**What goes wrong:** Calling `asyncio.run()` or `await` inside Celery tasks fails because Celery workers run in their own synchronous thread pool by default.
**Why it happens:** Mixing async FastAPI with synchronous Celery workers.
**How to avoid:** Use Celery `gevent` or `eventlet` pool for async tasks, OR write all Celery task bodies as synchronous code using `asyncio.run()` only at the top boundary, OR use `celery[asyncio]` with the `asyncio` pool. Recommended: keep task bodies sync, use sync SQLAlchemy session inside tasks (separate from async FastAPI sessions), or use `asyncio.run()` inside task as one-shot event loop.
**Warning signs:** `RuntimeError: This event loop is already running` or deadlocks in worker logs.

### Pitfall 3: Redis Key Collision Between Deduplication and Conversation Buffer
**What goes wrong:** Both deduplication keys and conversation buffer keys live in the same Redis instance. Key naming collisions cause dedup to clear buffer data or vice versa.
**How to avoid:** Use distinct prefixes: `webhook:dedup:{event_id}` for idempotency, `conv:buffer:{conversation_id}` for message accumulation, `conv:timer:{conversation_id}` for idle timer task IDs.

### Pitfall 4: Gemini JSON Schema Constraints
**What goes wrong:** Gemini structured output rejects deeply nested schemas or schemas with many constraints. `List[str]` with `min_items`/`max_items` validators may be silently dropped.
**Why it happens:** Gemini API supports a subset of JSON Schema — not all Pydantic validators translate.
**How to avoid:** Keep the extraction schema flat. Validate `key_facts` length (max 20) in application code after receiving the response, not in the schema. Use `Literal["positive", "neutral", "negative", "frustrated"]` for sentiment enum — this does translate correctly.
**Warning signs:** API returns 400 on schema registration, or returned JSON silently omits constrained fields.

### Pitfall 5: Alembic Async Migration Configuration
**What goes wrong:** Default `alembic init` generates sync env.py. Using it with an async SQLAlchemy engine causes `RuntimeError: greenlet_spawn has not been called`.
**How to avoid:** Use `alembic init --template async` to generate the async-aware `env.py` template. Configure `sqlalchemy.url` from environment variable, not hardcoded. Use `run_async_migrations()` pattern in `env.py`.
**Warning signs:** Migrations hang or throw greenlet errors when run against the async-configured database URL.

### Pitfall 6: Langflow Flow Input Format
**What goes wrong:** Langflow `/api/v1/run/{flow_id}` expects `input_value` as a single string. Passing a dict or structured object causes the flow to fail silently or return empty outputs.
**How to avoid:** Serialize conversation text as a single concatenated string before passing to Langflow. Parse the Langflow response `outputs[0].outputs[0].results.message.text` — this is the nested path to the actual output string.
**Warning signs:** Langflow returns 200 but `outputs` array is empty or `results` is null.

---

## Code Examples

### Webhook Router (Complete Pattern)
```python
# Source: FastAPI docs + Chatwoot webhook event structure
from fastapi import APIRouter, Depends, Header, Request, Response
from services.hmac_verifier import verify_chatwoot_signature
from services.deduplication import is_duplicate
from tasks.ingest import buffer_message, trigger_extraction
import json

router = APIRouter(prefix="/api/v1/webhooks")

@router.post("/chatwoot", status_code=200)
async def chatwoot_webhook(
    request: Request,
    raw_body: bytes = Depends(verify_chatwoot_signature),
):
    payload = json.loads(raw_body)
    event = payload.get("event")
    event_id = request.headers.get("X-Chatwoot-Delivery", "")

    # Deduplication check
    if await is_duplicate(redis_client, event_id):
        return Response(status_code=200)  # silently drop

    if event == "message_created":
        msg_type = payload.get("message_type")
        if msg_type == "incoming":
            buffer_message.delay(
                conversation_id=payload["conversation"]["id"],
                contact_id=payload["conversation"]["meta"]["sender"]["id"],
                content=payload.get("content", ""),
                channel=payload["inbox"]["channel_type"],
            )

    elif event == "conversation_status_changed":
        if payload.get("status") == "resolved":
            trigger_extraction.delay(
                conversation_id=payload["id"],
                contact_id=payload["meta"]["sender"]["id"],
            )

    return {"status": "accepted"}
```

### Chatwoot Webhook Payload Key Fields
```python
# message_created event — relevant fields
{
    "event": "message_created",
    "id": 123,                          # message ID — use as dedup event_id
    "content": "Hello, I need help",
    "message_type": "incoming",         # 0=incoming, 1=outgoing — filter on "incoming"
    "sender": {"type": "contact", "id": 456, "name": "Jane Doe"},
    "conversation": {
        "id": 789,
        "status": "open",
        "inbox_id": 1,
        "meta": {
            "sender": {"id": 456, "name": "Jane Doe", "email": "jane@example.com"},
        }
    },
    "inbox": {"channel_type": "Channel::Email"},  # or Channel::WebWidget, Channel::Whatsapp
}

# conversation_status_changed event — relevant fields
{
    "event": "conversation_status_changed",
    "id": 789,                          # conversation ID
    "status": "resolved",               # trigger extraction when this is "resolved"
    "meta": {
        "sender": {"id": 456, "name": "Jane Doe"},
    }
}
```

### Celery App Configuration
```python
# celery_app.py
from celery import Celery
import os

celery = Celery(
    "ai_context",
    broker=os.environ["REDIS_URL"],
    backend=os.environ["REDIS_URL"],
    include=["tasks.ingest", "tasks.extraction"],
)

celery.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,                  # ack after completion, not on receipt
    task_reject_on_worker_lost=True,      # requeue if worker crashes mid-task
    task_routes={
        "tasks.ingest.*": {"queue": "ingest"},
        "tasks.extraction.*": {"queue": "extraction"},
    },
)
```

### SQLAlchemy Models
```python
# db/models.py
from sqlalchemy import Column, Integer, String, JSON, DateTime, Text
from sqlalchemy.orm import DeclarativeBase
from datetime import datetime, UTC

class Base(DeclarativeBase):
    pass

class CustomerProfile(Base):
    __tablename__ = "customer_profiles"

    id = Column(Integer, primary_key=True)
    chatwoot_contact_id = Column(Integer, unique=True, nullable=False, index=True)
    name = Column(String(255))
    email = Column(String(255))
    phone = Column(String(50))
    sentiment = Column(String(20))          # positive/neutral/negative/frustrated
    intent = Column(Text)
    issue_category = Column(String(255))
    key_facts = Column(JSON, default=list)  # List[str], max 20
    channel_history = Column(JSON, default=list)  # List[{channel, conversation_id, timestamp}]
    conversation_count = Column(Integer, default=0)
    first_seen = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    last_seen = Column(DateTime(timezone=True), onupdate=lambda: datetime.now(UTC))

class FailedExtraction(Base):
    __tablename__ = "failed_extractions"

    id = Column(Integer, primary_key=True)
    conversation_id = Column(Integer, nullable=False, index=True)
    contact_id = Column(Integer, nullable=False)
    raw_text = Column(Text, nullable=False)
    error_message = Column(Text)
    channel = Column(String(50))
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `sqlalchemy` sync engine | `sqlalchemy[asyncio]` + `asyncpg` | SQLAlchemy 2.0 (2023) | Required for non-blocking FastAPI handlers |
| `google-generativeai` SDK | `google-genai` SDK | 2024 | New SDK; different import path; structured output via `response_json_schema` |
| Celery 4.x config via `CELERY_*` env vars | Celery 5.x config via `celery.conf.update()` or `Config` class | Celery 5.0 (2020) | Old env var names are ignored silently in Celery 5 |
| Pydantic v1 `.schema()` | Pydantic v2 `.model_json_schema()` | Pydantic v2 (2023) | `.schema()` removed; Gemini SDK uses `.model_json_schema()` |
| `alembic init` (sync) | `alembic init --template async` | Alembic 1.7+ | Sync env.py deadlocks with async SQLAlchemy engine |

**Deprecated/outdated:**
- `google-generativeai` PyPI package: superseded by `google-genai`; do not install both
- Celery `CELERY_BROKER_URL` env var: ignored in Celery 5; use `broker=` in constructor or `broker_url` in config
- SQLAlchemy `Session` (sync) inside async FastAPI endpoints: blocks event loop; use `AsyncSession` only

---

## Open Questions

1. **Langflow flow_id for extraction**
   - What we know: FastAPI calls Langflow at `POST /api/v1/run/{flow_id}`; flow must be pre-created in Langflow
   - What's unclear: Flow must be created manually in Langflow UI and its UUID stored in env var. No programmatic flow creation API is reliable across versions.
   - Recommendation: Store as `LANGFLOW_EXTRACTION_FLOW_ID` in `fastapi.env`. Plan 02-02 task includes creating the flow and documenting the ID.

2. **Celery worker container in Docker Compose**
   - What we know: Celery worker needs same codebase as FastAPI service; Redis broker is already in docker-compose.yml
   - What's unclear: Whether to run worker as separate Docker service or as a second process in FastAPI container
   - Recommendation: Separate `fastapi-worker` service in docker-compose.yml using same `build: ./fastapi` with `command: celery -A celery_app worker -Q ingest,extraction -c 4`. Keeps concerns separated and allows independent scaling.

3. **Chatwoot `message_type` field type**
   - What we know: Official Chatwoot docs describe `message_type` as integer (0=incoming, 1=outgoing) in the API reference but the webhook payload samples show string "incoming"
   - What's unclear: Whether webhook events serialize `message_type` as integer or string
   - Recommendation: Handle both: `str(payload.get("message_type", "")) in ("0", "incoming")`. Validate with an integration test against a real Chatwoot instance in plan 02-01.

4. **Idle conversation timeout task revocation**
   - What we know: Celery `apply_async(countdown=300)` schedules a 5-minute delayed extraction trigger; new messages should reset the timer
   - What's unclear: Celery task revocation by conversation_id requires storing the task ID; `celery.control.revoke(task_id)` is async and best-effort
   - Recommendation: Store the scheduled task ID in Redis under `conv:timer:{conversation_id}`. On new message, revoke previous task via `celery.control.revoke(old_task_id, terminate=False)` then schedule a new one. Accept that revocation is best-effort — duplicate extraction is handled by the profile upsert semantics.

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.3.0 + pytest-asyncio 0.25.0 |
| Config file | `fastapi/pyproject.toml` (`asyncio_mode = "auto"`) |
| Quick run command | `cd fastapi && uv run pytest tests/test_webhook_receiver.py tests/test_hmac_verifier.py tests/test_deduplication.py -x` |
| Full suite command | `cd fastapi && uv run pytest tests/ -x` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| INGEST-01 | HMAC signature verified before processing; 401 on invalid sig | unit | `uv run pytest tests/test_hmac_verifier.py -x` | Wave 0 |
| INGEST-01 | 200 response within 200ms after enqueue (webhook receiver) | integration | `uv run pytest tests/test_webhook_receiver.py -x` | Wave 0 |
| INGEST-02 | Second identical event_id returns 200 but no task enqueued | unit | `uv run pytest tests/test_deduplication.py -x` | Wave 0 |
| INGEST-03 | Gemini returns structured profile matching Pydantic schema | unit (mock Gemini) | `uv run pytest tests/test_extraction.py -x` | Wave 0 |
| INGEST-04 | Audio file upload + transcription returns text; fed to extraction | unit (mock Gemini Files) | `uv run pytest tests/test_voice_adapter.py -x` | Wave 0 |
| INGEST-05 | Second extraction for same contact_id updates row, not inserts new | integration (test DB) | `uv run pytest tests/test_profile_upsert.py -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `cd fastapi && uv run pytest tests/test_hmac_verifier.py tests/test_deduplication.py -x`
- **Per wave merge:** `cd fastapi && uv run pytest tests/ -x`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `fastapi/tests/test_webhook_receiver.py` — covers INGEST-01 (receiver integration)
- [ ] `fastapi/tests/test_hmac_verifier.py` — covers INGEST-01 (signature unit tests)
- [ ] `fastapi/tests/test_deduplication.py` — covers INGEST-02 (Redis NX idempotency)
- [ ] `fastapi/tests/test_extraction.py` — covers INGEST-03 (Gemini mock extraction)
- [ ] `fastapi/tests/test_voice_adapter.py` — covers INGEST-04 (audio transcription mock)
- [ ] `fastapi/tests/test_profile_upsert.py` — covers INGEST-05 (PostgreSQL upsert)
- [ ] `fastapi/db/models.py` — CustomerProfile + FailedExtraction ORM models
- [ ] `fastapi/db/migrations/` — Alembic async setup (`alembic init --template async`)
- [ ] `fastapi/celery_app.py` — Celery instance with Redis broker configuration

---

## Sources

### Primary (HIGH confidence)
- [Chatwoot Webhook Events docs](https://www.chatwoot.com/docs/product/others/webhook-events) — event types, payload structure, HMAC header format
- [Gemini Structured Output docs](https://ai.google.dev/gemini-api/docs/structured-output) — Pydantic schema, `response_json_schema`, supported models
- [Gemini Audio Understanding docs](https://ai.google.dev/gemini-api/docs/audio) — Files API, supported formats, transcription pattern
- [Langflow Flow Run API docs](https://docs.langflow.org/api-flows-run) — POST endpoint, request body, response structure
- [SQLAlchemy Async I/O docs](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html) — async engine, AsyncSession, migration patterns
- [Redis Idempotency docs](https://redis.io/blog/what-is-idempotency-in-redis/) — SET NX EX pattern, TTL guidance
- [Celery Task docs](https://docs.celeryq.dev/en/stable/userguide/tasks.html) — retry, backoff, acks_late, task routing

### Secondary (MEDIUM confidence)
- [Setup FastAPI with Async SQLAlchemy 2 + Alembic](https://berkkaraal.com/blog/2024/09/19/setup-fastapi-project-with-async-sqlalchemy-2-alembic-postgresql-and-docker/) — async Alembic template pattern (2024 article, consistent with official docs)
- [Svix: Receive Webhooks with FastAPI](https://www.svix.com/guides/receiving/receive-webhooks-with-python-fastapi/) — HMAC raw body pattern for FastAPI

### Tertiary (LOW confidence)
- Multiple Medium/blog articles on Celery + FastAPI + Redis integration — consistent with official docs but not primary sources

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries have official docs; versions verified against current releases
- Architecture: HIGH — Chatwoot webhook payload structure and Gemini API patterns verified from official sources
- Pitfalls: MEDIUM — HMAC formula and Celery/async interaction verified; Chatwoot `message_type` int vs string needs validation against live instance
- Validation: HIGH — existing test infrastructure (pytest-asyncio, ASGITransport) is established from Phase 1

**Research date:** 2026-03-12
**Valid until:** 2026-04-12 (Gemini API stable; Langflow 1.8.0 pinned in docker-compose)
