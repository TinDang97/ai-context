# Phase 3: Agent Assist Pipeline - Research

**Researched:** 2026-03-12
**Domain:** FastAPI SSE streaming, Redis pub/sub, Anthropic Claude structured output, prompt caching, Langfuse tracing
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Claude Prompt Architecture:**
- Single Langflow flow ("Flow C") with Claude Sonnet 4.6 — one call produces ALL outputs (context_card, sentiment, suggested_responses, next_best_actions, conversation_summary)
- Structured JSON output — single JSON object with those five sections
- Sliding context window — last 20 messages (~4K tokens) + full CustomerProfile
- Prompt caching — system prompt + customer profile prefix cached (stable across turns)
- Trigger: per incoming customer message (`message_type == 0`), not agent messages

**Context Card (ASSIST-01):**
- Composed from existing CustomerProfile in PostgreSQL — no Claude call for initial card
- Fields: name, channel_history, inferred_tier, past_issue_summary
- Inferred tier heuristic: VIP (count >= 10 + no frustrated last 3), Returning (count >= 5), New (else)
- Served via REST `GET /api/v1/assist/{conversation_id}/context`
- Cached in Redis with 60s TTL at `assist:card:{conversation_id}`

**Live Sentiment (ASSIST-02):**
- Comes from Claude assist response (not Phase 2 Gemini)
- Format: `{ "label": "frustrated", "intensity": 0.8, "trend": "worsening" }`

**Suggested Responses (ASSIST-03):**
- Exactly 3 per call: `{ "text": "...", "tone": "empathetic|professional|casual", "confidence": 0.0-1.0 }`

**Next-Best-Action Prompts (ASSIST-04):**
- 1-3 per call: `{ "action": "Offer refund", "reason": "...", "priority": "high|medium|low" }`

**Conversation Summary (ASSIST-05):**
- Progressive — previous summary included in prompt, Claude extends
- 3-5 bullet points; stored in Redis at `assist:summary:{conversation_id}`

**SSE Architecture:**
- `GET /api/v1/assist/{conversation_id}/stream` — long-lived per agent per conversation
- Redis pub/sub fan-out on channel `assist:{conversation_id}`
- Event types: `context_card`, `assist_update`, `heartbeat` (15s), `error`
- Reconnect: Last-Event-ID header; replay from Redis cached last response
- SSE closed on `conversation_status_changed` → resolved

**Pipeline Flow:**
- Webhook `message_created` (incoming) → `tasks.assist.generate_assist` on `assist` queue
- Task: load CustomerProfile (PostgreSQL) + messages (Redis buffer) + summary (Redis) → Flow C → publish to `assist:{conversation_id}`
- Separate `assist` queue from `extraction` queue

**Latency Strategy:**
- Single Claude call, prompt caching, sliding window ~4K, Redis pub/sub sub-ms, profile cached 60s TTL
- Langfuse instrumentation: trace webhook→task→Claude→pub/sub→SSE

**Error Handling:**
- Claude failure: 1 retry (2s backoff), then `error` SSE event
- Langflow down: fall back to direct Anthropic API
- No dead-letter for assist (ephemeral unlike extraction)

### Claude's Discretion
- Exact Langflow Flow C node arrangement and prompt engineering details
- Redis key TTL tuning beyond 60s for context cards
- Celery task priority and prefetch settings for assist queue
- Exact Langfuse trace span naming and attribute conventions
- SSE heartbeat interval tuning (15s initial)
- Internal assist response Pydantic model field naming

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| ASSIST-01 | Agent sees a customer context card when opening a conversation — name, channel history, inferred tier, past issues summary | REST endpoint pattern; CustomerProfile model already has all fields; Redis 60s cache verified |
| ASSIST-02 | Live sentiment indicator updates after each customer message | Claude structured output with sentiment field; SSE assist_update event delivers per-message |
| ASSIST-03 | Claude generates 2-3 (locked: exactly 3) suggested responses per agent turn | Anthropic structured outputs via Pydantic; sse-starlette EventSourceResponse; assist_update SSE event |
| ASSIST-04 | Claude surfaces next-best-action prompts appropriate to conversation state | Same structured output call as ASSIST-03; JSON array 1-3 actions |
| ASSIST-05 | Auto-generated conversation summary updated progressively | Redis-cached previous summary fed back into prompt; sliding window keeps tokens bounded |
</phase_requirements>

---

## Summary

Phase 3 builds the backend-only assist pipeline: a Celery task calls Langflow/Claude for every incoming customer message, produces a structured JSON blob (context card metadata, sentiment, 3 suggestions, 1-3 actions, progressive summary), and delivers it to connected agents via FastAPI SSE backed by Redis pub/sub. The p95 latency target of < 3s is achievable with prompt caching (2,048-token minimum for Sonnet 4.6, verified), a capped 4K-token sliding window, and sub-millisecond Redis fan-out.

The phase slots into the existing codebase cleanly: the webhook router adds one `.delay()` call to dispatch `tasks.assist.generate_assist`, the Celery app adds the `assist` queue, and four new files handle the assist service, task, router, and SSE hub. All patterns (asyncio.run wrapper, EXTRACTION_MODE fallback, Redis key namespacing, fakeredis testing) are already established in Phase 2.

The main technical risk is Langflow 1.8.x concurrent throughput under 10 simultaneous conversations — this is explicitly unverified in official docs and MUST be validated in plan 03-03. The direct Anthropic API fallback mitigates Langflow being the bottleneck.

**Primary recommendation:** Build `assist_service.py` against the direct Anthropic SDK first (fallback path), then wire Langflow on top. This ensures the p95 test can run without Langflow and catches latency regressions early.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| anthropic | 0.84.0 | Direct Anthropic API client (fallback + prompt caching) | Official SDK; structured outputs GA as of late 2025; `client.messages.parse()` with Pydantic |
| sse-starlette | 3.3.2 | FastAPI/Starlette SSE response | Production/Stable; W3C compliant; handles disconnect, ping, graceful shutdown; Python >= 3.10 |
| redis (asyncio) | 5.x (already in pyproject.toml) | Pub/sub + cache | `redis.asyncio.client.PubSub` — native async; already installed |
| langfuse | 3.14.5 | LLM observability + latency tracing | OpenTelemetry-based v3 (GA June 2025); `@observe` decorator + context manager spans |
| pydantic | 2.x (already installed) | Assist response schema validation | Integrates with `anthropic.messages.parse()` for guaranteed JSON structure |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| fakeredis | 2.21.0 (already in dev) | Test pub/sub without real Redis | All unit tests for SSE hub and assist task |
| httpx | 0.28.0 (already installed) | Langflow HTTP calls | Reuse existing `langflow_client.py` pattern |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| sse-starlette EventSourceResponse | StreamingResponse raw | sse-starlette handles reconnect, ping, W3C compliance; raw StreamingResponse requires manual implementation |
| Anthropic structured outputs (`messages.parse`) | Prompt-only JSON parsing | Structured outputs guarantee valid JSON; prompt-only can produce malformed output under load |
| Redis pub/sub | Redis Streams | Pub/sub is fire-and-forget (acceptable for ephemeral assist); Streams add consumer groups overhead not needed here |

**Installation (new dependencies):**
```bash
uv add anthropic>=0.84.0 sse-starlette>=3.3.2 langfuse>=3.14.5
```

---

## Architecture Patterns

### Recommended Project Structure

```
fastapi/
├── services/
│   ├── assist_service.py      # assembles prompt, calls Langflow/Claude, publishes
│   ├── sse_hub.py             # Redis pub/sub → SSE async generator
│   ├── langflow_client.py     # extend with run_assist_flow()
│   └── ...existing...
├── tasks/
│   ├── assist.py              # Celery task: generate_assist
│   └── ...existing...
├── routers/
│   ├── assist.py              # GET /api/v1/assist/{id}/context + /stream
│   └── ...existing...
└── tests/
    ├── test_assist_service.py
    ├── test_assist_task.py
    ├── test_assist_router.py
    └── test_sse_hub.py
```

### Pattern 1: Assist Service — Direct Anthropic with Prompt Caching

**What:** Calls Claude Sonnet 4.6 with cache_control on the system prompt + customer profile block. Returns a validated Pydantic model.

**When to use:** Always. Langflow wraps this same call; the direct path is the fallback.

```python
# Source: https://platform.claude.com/docs/en/build-with-claude/prompt-caching
import anthropic
from pydantic import BaseModel
from typing import Literal

client = anthropic.Anthropic()

class SuggestedResponse(BaseModel):
    text: str
    tone: Literal["empathetic", "professional", "casual"]
    confidence: float

class NextBestAction(BaseModel):
    action: str
    reason: str
    priority: Literal["high", "medium", "low"]

class SentimentResult(BaseModel):
    label: Literal["positive", "neutral", "negative", "frustrated"]
    intensity: float
    trend: Literal["escalating", "stable", "improving"]

class AssistResponse(BaseModel):
    sentiment: SentimentResult
    suggested_responses: list[SuggestedResponse]  # always 3
    next_best_actions: list[NextBestAction]        # 1-3
    conversation_summary: list[str]                # 3-5 bullet strings

# Prompt caching: system prompt + profile block marked with cache_control
# Minimum 2,048 tokens before breakpoint for claude-sonnet-4-6
response = client.messages.parse(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    system=[
        {
            "type": "text",
            "text": ASSIST_SYSTEM_PROMPT,          # static, ~500 tokens
            "cache_control": {"type": "ephemeral"},
        },
        {
            "type": "text",
            "text": format_customer_profile(profile),  # semi-static ~200 tokens
            "cache_control": {"type": "ephemeral"},    # second breakpoint
        },
    ],
    messages=[
        {
            "role": "user",
            "content": format_sliding_window(messages, previous_summary),
        }
    ],
    output_format=AssistResponse,
)
result: AssistResponse = response.parsed_output
```

**Key constraint:** Prompt caching for Sonnet 4.6 requires a minimum 2,048 tokens before the cache breakpoint. The system prompt + profile should be at least 2,048 tokens combined, OR caching will silently not apply. Pad the system prompt with sufficient instructions to reach this threshold.

### Pattern 2: Redis Pub/Sub → SSE Generator

**What:** SSE hub subscribes to `assist:{conversation_id}` and yields events to the connected agent. Handles client disconnect cleanly.

**When to use:** `GET /api/v1/assist/{conversation_id}/stream` endpoint.

```python
# Source: https://gist.github.com/lbatteau/1bc7ae630d5b7844d58f038085590f97
# Source: https://redis.readthedocs.io/en/stable/examples/asyncio_examples.html
import asyncio
import json
import redis.asyncio as aioredis
from sse_starlette.sse import EventSourceResponse, ServerSentEvent
from fastapi import APIRouter, Header
from typing import AsyncGenerator

router = APIRouter(prefix="/api/v1/assist")

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")

async def _assist_event_generator(
    conversation_id: int,
    last_event_id: str | None,
) -> AsyncGenerator[ServerSentEvent, None]:
    """Subscribe to Redis pub/sub and yield SSE events."""
    r = aioredis.from_url(REDIS_URL)
    pubsub = r.pubsub()
    channel = f"assist:{conversation_id}"

    try:
        # Replay last cached response if client reconnects with Last-Event-ID
        if last_event_id:
            cached = await r.get(f"assist:last:{conversation_id}")
            if cached:
                yield ServerSentEvent(
                    data=cached,
                    event="assist_update",
                    id=last_event_id,
                )

        await pubsub.subscribe(channel)

        # Heartbeat task to keep connection alive through proxies
        async def send_heartbeats():
            while True:
                await asyncio.sleep(15)
                yield ServerSentEvent(data="", event="heartbeat")

        async for message in pubsub.listen():
            if message["type"] == "message":
                data = message["data"]
                if isinstance(data, bytes):
                    data = data.decode()
                yield ServerSentEvent(
                    data=data,
                    event="assist_update",
                    id=str(int(asyncio.get_event_loop().time() * 1000)),
                )

    except asyncio.CancelledError:
        # Client disconnected — clean up Redis subscription
        pass
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
        await r.aclose()

@router.get("/{conversation_id}/stream")
async def stream_assist(
    conversation_id: int,
    last_event_id: str | None = Header(None, alias="Last-Event-ID"),
):
    return EventSourceResponse(
        _assist_event_generator(conversation_id, last_event_id),
        ping=15,  # heartbeat interval seconds
        headers={"X-Accel-Buffering": "no"},  # disable Nginx buffering
    )
```

**Critical:** Always set `X-Accel-Buffering: no` header to prevent Nginx from buffering SSE events. Without it, events batch up and break the real-time feel.

### Pattern 3: Celery Assist Task (asyncio.run wrapper)

**What:** Sync Celery task wraps async assist logic — same pattern as `tasks/extraction.py`.

**When to use:** `tasks/assist.py`.

```python
# Source: pattern from fastapi/tasks/extraction.py
import asyncio
from celery_app import celery

@celery.task(
    name="tasks.assist.generate_assist",
    queue="assist",
    bind=True,
    max_retries=1,       # assist is ephemeral: 1 retry then SSE error event
    acks_late=True,
)
def generate_assist(self, conversation_id: int, contact_id: int) -> None:
    asyncio.run(_run_assist(self, conversation_id, contact_id))

async def _run_assist(task, conversation_id: int, contact_id: int) -> None:
    from services.assist_service import run_assist_pipeline
    import redis.asyncio as aioredis

    r = aioredis.from_url(REDIS_URL)
    try:
        await run_assist_pipeline(r, conversation_id, contact_id)
    finally:
        await r.aclose()
```

### Pattern 4: Langfuse Tracing with Context Manager

**What:** Trace the full pipeline from task start to SSE publish with nested spans.

**When to use:** Inside `_run_assist()` to instrument each stage.

```python
# Source: https://langfuse.com/docs/observability/sdk/python/instrumentation
from langfuse import Langfuse
from langfuse.decorators import observe

langfuse = Langfuse()

async def run_assist_pipeline(redis_client, conversation_id: int, contact_id: int):
    with langfuse.start_as_current_observation(
        name="assist_pipeline",
        as_type="span",
        metadata={"conversation_id": conversation_id},
    ):
        with langfuse.start_as_current_observation(name="load_context", as_type="span"):
            profile = await load_profile(contact_id)
            messages = await load_messages(redis_client, conversation_id)
            summary = await load_summary(redis_client, conversation_id)

        with langfuse.start_as_current_observation(name="claude_call", as_type="generation"):
            result = await call_claude(profile, messages, summary)

        with langfuse.start_as_current_observation(name="redis_publish", as_type="span"):
            await redis_client.publish(
                f"assist:{conversation_id}",
                result.model_dump_json(),
            )
```

**Celery + Langfuse:** Pass `trace_id` from the webhook handler to the Celery task to link the full end-to-end trace. Use `langfuse_context.get_current_trace_id()` at dispatch time and pass as a task argument.

### Pattern 5: ASSIST_MODE Fallback (mirrors EXTRACTION_MODE)

**What:** Use Langflow if `LANGFLOW_ASSIST_FLOW_ID` is set; fall back to direct Anthropic SDK.

**When to use:** `services/langflow_client.py` — add `run_assist_flow()` following the existing `run_extraction_flow()` pattern.

```python
ASSIST_MODE: str = (
    "langflow" if os.environ.get("LANGFLOW_ASSIST_FLOW_ID") else "anthropic"
)

async def run_assist_flow(
    profile: CustomerProfile,
    messages: list[dict],
    previous_summary: str,
) -> AssistResponse:
    if ASSIST_MODE == "langflow":
        return await _run_via_langflow(profile, messages, previous_summary)
    return await _run_via_anthropic(profile, messages, previous_summary)
```

### Anti-Patterns to Avoid

- **Blocking Redis pub/sub in Celery sync context:** The `assist` Celery task uses `asyncio.run()` for the full async pipeline including the `redis.asyncio` publish call. Never use sync `redis.Redis.publish()` inside an async function — use `aioredis.from_url()` inside `asyncio.run()` as established in Phase 2.
- **Not capping the sliding window:** Without the 20-message / 4K-token cap, long conversations blow past the prompt caching breakpoint and inflate latency. Implement the cap before assembling the prompt.
- **Re-using the same event loop for SSE and Celery:** SSE runs on the Uvicorn event loop; Celery runs in separate worker processes with their own loops. The `asyncio.run()` in Celery tasks creates a fresh loop — never share loop state.
- **Caching the progressive summary in Redis without TTL:** Set a TTL on `assist:summary:{conversation_id}` (e.g., 24h) to avoid stale summaries accumulating for abandoned conversations.
- **Forgetting `X-Accel-Buffering: no`:** Nginx will silently buffer SSE events if this header is absent, breaking real-time delivery.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| SSE streaming with reconnect | Custom StreamingResponse + event ID tracking | sse-starlette 3.3.2 `EventSourceResponse` | Handles W3C ping, disconnect detection, graceful shutdown, thread safety |
| Guaranteed JSON from Claude | Prompt-only JSON parsing with try/except | `anthropic.messages.parse(output_format=AssistResponse)` | Grammar-constrained inference — Claude cannot produce invalid schema output |
| LLM call tracing/latency | Custom timing + logging | Langfuse `start_as_current_observation` spans | Automatic input/output capture, p95 latency aggregation, Langfuse UI |
| Multi-agent SSE fan-out | In-process asyncio queues | Redis pub/sub | Survives multiple Uvicorn workers; sub-millisecond fan-out |

**Key insight:** Prompt-only JSON parsing is the single highest-risk custom solution. Under load, Claude occasionally produces truncated or partially valid JSON. `messages.parse()` with structured outputs uses grammar-constrained decoding — the model cannot produce an invalid token sequence. Use it.

---

## Common Pitfalls

### Pitfall 1: Prompt Cache Miss Due to Token Minimum Not Met

**What goes wrong:** Prompt caching silently does not apply if the content before the cache breakpoint is fewer than 2,048 tokens for Sonnet 4.6. The call succeeds but runs at full latency — no error, no warning.

**Why it happens:** The system prompt (~500 tokens) + customer profile (~200 tokens) is often well under 2,048 tokens for new customers with sparse profiles.

**How to avoid:** Pad the system prompt with comprehensive instructions, few-shot examples of good suggestions, and detailed persona guidance to reach 2,048+ tokens. Verify cache hits by checking `response.usage.cache_read_input_tokens > 0`.

**Warning signs:** `cache_read_input_tokens` is 0 on every call after the first — caching is not applying.

### Pitfall 2: Redis PubSub Connection Leak on Client Disconnect

**What goes wrong:** When an SSE client disconnects abruptly (browser tab closed), `asyncio.CancelledError` propagates into the async generator. If the `finally` block is missing or doesn't `await pubsub.aclose()`, the Redis pubsub connection leaks. Under 10 concurrent conversations this compounds quickly.

**Why it happens:** The Redis asyncio pubsub object holds a dedicated connection that is NOT automatically closed by garbage collection.

**How to avoid:** Always wrap the pubsub lifecycle in a `try/finally`:
```python
try:
    await pubsub.subscribe(channel)
    # ... yield events ...
except asyncio.CancelledError:
    pass
finally:
    await pubsub.unsubscribe(channel)
    await pubsub.aclose()
    await r.aclose()
```

**Warning signs:** Redis connection count climbing monotonically under load; `CLIENT LIST` shows zombie pubsub connections.

### Pitfall 3: Nginx Buffering Breaks SSE

**What goes wrong:** Nginx buffers the response body by default. SSE events accumulate in the Nginx buffer and are delivered in batches (or not at all until the buffer flushes).

**Why it happens:** Nginx `proxy_buffering on` is the default. SSE requires streaming unbuffered responses.

**How to avoid:** Set `X-Accel-Buffering: no` response header on the SSE endpoint. This header instructs Nginx to disable buffering for that specific response.

**Warning signs:** SSE events arrive in bursts or with 30+ second delays; heartbeats not received by client.

### Pitfall 4: Celery `assist` Queue Starved by Worker Pool Exhaustion

**What goes wrong:** If Celery workers processing `extraction` tasks are slow (Gemini latency), they can occupy all worker slots. When a Claude assist task arrives on the `assist` queue, no worker is available — p95 latency blows past 3s before Claude is even called.

**Why it happens:** A single Celery worker process services multiple queues by default unless explicitly separated.

**How to avoid:** Run dedicated workers for the `assist` queue:
```bash
celery -A celery_app worker -Q assist -c 4  # 4 concurrent assist workers
celery -A celery_app worker -Q extraction,ingest -c 4  # separate extraction workers
```

**Warning signs:** Assist tasks show `PENDING` state for > 1s in Langfuse traces while extraction tasks are executing.

### Pitfall 5: Progressive Summary Poisoning the Sliding Window

**What goes wrong:** If the previous summary is long (several paragraphs) and is included in the prompt unchanged, it can consume tokens that should be reserved for the actual messages, squeezing out recent conversation context.

**Why it happens:** Claude is instructed to "extend" the summary but may produce summaries that grow unboundedly across many turns.

**How to avoid:** Store the summary as a fixed-length string (cap at ~500 tokens / ~300 words). When assembling the prompt, explicitly instruct Claude: "The following summary is the current state — update it to reflect the latest messages in 3-5 bullet points, no longer."

**Warning signs:** Summary Redis values growing > 1K tokens after 10+ turns; sliding window messages being truncated.

---

## Code Examples

### Assist Response Pydantic Schema

```python
# Source: Anthropic structured outputs docs + CONTEXT.md spec
from pydantic import BaseModel, Field
from typing import Literal

class SentimentResult(BaseModel):
    label: Literal["positive", "neutral", "negative", "frustrated"]
    intensity: float = Field(ge=0.0, le=1.0)
    trend: Literal["escalating", "stable", "improving"]

class SuggestedResponse(BaseModel):
    text: str
    tone: Literal["empathetic", "professional", "casual"]
    confidence: float = Field(ge=0.0, le=1.0)

class NextBestAction(BaseModel):
    action: str
    reason: str
    priority: Literal["high", "medium", "low"]

class AssistResponse(BaseModel):
    sentiment: SentimentResult
    suggested_responses: list[SuggestedResponse]  # exactly 3
    next_best_actions: list[NextBestAction]        # 1-3
    conversation_summary: list[str]                # 3-5 bullet strings
```

### Inferred Tier Calculation

```python
# Source: CONTEXT.md locked decision
def infer_tier(profile: CustomerProfile) -> str:
    """Heuristic tier: VIP, Returning, or New."""
    if profile.conversation_count >= 10:
        recent_sentiments = (profile.channel_history or [])[-3:]
        frustrated_recent = any(
            h.get("sentiment") == "frustrated" for h in recent_sentiments
        )
        if not frustrated_recent:
            return "VIP"
    if profile.conversation_count >= 5:
        return "Returning"
    return "New"
```

### Context Card REST Endpoint

```python
# GET /api/v1/assist/{conversation_id}/context
# Source: CONTEXT.md + existing profile_upsert.py pattern
@router.get("/{conversation_id}/context")
async def get_context_card(conversation_id: int) -> ContextCardResponse:
    # 1. Check Redis cache first (60s TTL)
    cached = await redis_client.get(f"assist:card:{conversation_id}")
    if cached:
        return ContextCardResponse.model_validate_json(cached)

    # 2. Load CustomerProfile from PostgreSQL via contact_id lookup
    async with async_session() as session:
        profile = await get_profile_by_conversation(session, conversation_id)

    # 3. Assemble card (no LLM call)
    card = ContextCardResponse(
        name=profile.name or "Unknown",
        channel_history=profile.channel_history or [],
        inferred_tier=infer_tier(profile),
        past_issue_summary=" | ".join((profile.key_facts or [])[-5:]),
    )

    # 4. Cache in Redis (60s TTL)
    await redis_client.set(
        f"assist:card:{conversation_id}",
        card.model_dump_json(),
        ex=60,
    )
    return card
```

### Celery App Extension

```python
# fastapi/celery_app.py — add assist queue
celery = Celery(
    "ai_context",
    broker=_redis_url,
    backend=_redis_url,
    include=["tasks.ingest", "tasks.extraction", "tasks.assist"],  # add assist
)

celery.conf.update(
    # ... existing config ...
    task_routes={
        "tasks.ingest.*": {"queue": "ingest"},
        "tasks.extraction.*": {"queue": "extraction"},
        "tasks.assist.*": {"queue": "assist"},   # new
    },
)
```

### Webhook Router Assist Dispatch

```python
# fastapi/routers/webhooks.py — add assist dispatch alongside buffer
# Inside the is_incoming branch, after buffer_message_task.delay():
from tasks.assist import generate_assist

buffer_message_task.delay(conversation_id, content, contact_id, channel, email, name)
generate_assist.delay(conversation_id, contact_id)   # NEW: immediate assist
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Manual JSON parsing from LLM | `anthropic.messages.parse()` with Pydantic (`output_config.format`) | Late 2025 (GA) | Grammar-constrained output — schema violations are impossible |
| aioredis (separate package) | `redis.asyncio` (built into redis-py 4.2+) | 2022 | Project already on `redis>=5.0.0` — no separate install needed |
| Langfuse SDK v2 with `@observe` decorator | Langfuse SDK v3 (OpenTelemetry-based, GA June 2025) | June 2025 | OTel native; `start_as_current_observation` context manager; Celery trace linking via `trace_id` parameter |
| `output_format` param (legacy) | `output_config.format` (current SDK shape) | Late 2025 | Old param still works in transition period; use `messages.parse()` with Pydantic |

**Deprecated/outdated:**
- `aioredis` standalone package: replaced by `redis.asyncio` — do not add `aioredis` to dependencies
- Langfuse v2 `@observe` decorator: works but v3 `start_as_current_observation` is preferred for Celery tracing where you need to pass `trace_id` explicitly

---

## Open Questions

1. **Langflow 1.8.x concurrent flow throughput**
   - What we know: Langflow has no official benchmarks for concurrent `/api/v1/run/{flow_id}` calls
   - What's unclear: Does Langflow queue requests, and what is the queue depth at 10 concurrent conversations?
   - Recommendation: Plan 03-03 MUST test with direct Anthropic API first (establishing baseline p95), then retest with Langflow to measure overhead. If Langflow adds > 500ms p95 overhead, the flow design needs rethinking (e.g., bypass Langflow entirely for assist, using only direct Anthropic SDK).

2. **Prompt caching with conversation history across turns**
   - What we know: The customer profile and system prompt prefix can be cached (2,048+ tokens required). The sliding window of messages changes every turn.
   - What's unclear: Does including the previous summary as a system prompt block (rather than user message) improve cache hit rate?
   - Recommendation: Include previous summary in the user message (not system prompt) to avoid invalidating the system prompt cache on every turn.

3. **SSE connection management under concurrent load**
   - What we know: sse-starlette 3.3.2 is production/stable; Redis pub/sub scales to thousands of channels
   - What's unclear: Memory per SSE connection under Uvicorn with 10+ concurrent conversations
   - Recommendation: Validate in 03-03 latency test; limit to 1 SSE connection per agent per conversation (enforce via a connection registry if needed).

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 8.3.0 + pytest-asyncio 0.25.0 |
| Config file | `fastapi/pyproject.toml` (`asyncio_mode = "auto"`) |
| Quick run command | `cd fastapi && uv run pytest tests/test_assist_service.py tests/test_sse_hub.py -x` |
| Full suite command | `cd fastapi && uv run pytest tests/ -x` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| ASSIST-01 | Context card REST endpoint returns correct fields + Redis cache miss/hit | unit | `pytest tests/test_assist_router.py::test_context_card_fields -x` | ❌ Wave 0 |
| ASSIST-01 | Inferred tier logic: VIP/Returning/New heuristic | unit | `pytest tests/test_assist_service.py::test_infer_tier -x` | ❌ Wave 0 |
| ASSIST-02 | Assist response sentiment field populated and correct shape | unit | `pytest tests/test_assist_service.py::test_sentiment_shape -x` | ❌ Wave 0 |
| ASSIST-03 | Assist response always returns exactly 3 suggested_responses | unit | `pytest tests/test_assist_service.py::test_exactly_three_suggestions -x` | ❌ Wave 0 |
| ASSIST-04 | Assist response returns 1-3 next_best_actions | unit | `pytest tests/test_assist_service.py::test_actions_count_range -x` | ❌ Wave 0 |
| ASSIST-05 | Progressive summary: previous summary fed back, result stored in Redis | unit | `pytest tests/test_assist_service.py::test_progressive_summary -x` | ❌ Wave 0 |
| All | SSE generator yields assist_update event on Redis publish | unit | `pytest tests/test_sse_hub.py::test_sse_yields_on_publish -x` | ❌ Wave 0 |
| All | SSE generator cleans up pubsub on CancelledError | unit | `pytest tests/test_sse_hub.py::test_sse_cleanup_on_disconnect -x` | ❌ Wave 0 |
| All | Celery assist task dispatched from webhook on incoming message | unit | `pytest tests/test_assist_task.py::test_generate_assist_dispatched -x` | ❌ Wave 0 |
| All | p95 < 3s at 10 concurrent conversations | integration | `pytest tests/test_latency.py -x` (Plan 03-03) | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** `cd fastapi && uv run pytest tests/test_assist_service.py tests/test_sse_hub.py tests/test_assist_task.py tests/test_assist_router.py -x`
- **Per wave merge:** `cd fastapi && uv run pytest tests/ -x`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `fastapi/tests/test_assist_service.py` — covers ASSIST-01 (tier logic), ASSIST-02 (sentiment), ASSIST-03 (3 suggestions), ASSIST-04 (1-3 actions), ASSIST-05 (progressive summary)
- [ ] `fastapi/tests/test_sse_hub.py` — covers SSE pub/sub yield + disconnect cleanup (uses `fakeredis`)
- [ ] `fastapi/tests/test_assist_task.py` — covers Celery dispatch from webhook
- [ ] `fastapi/tests/test_assist_router.py` — covers REST context card endpoint (cache miss + hit)
- [ ] `fastapi/tests/test_latency.py` — covers p95 < 3s integration test (Plan 03-03)
- [ ] Framework install: `uv add anthropic>=0.84.0 sse-starlette>=3.3.2 langfuse>=3.14.5`

---

## Sources

### Primary (HIGH confidence)
- Anthropic API docs (platform.claude.com/docs/en/build-with-claude/prompt-caching) — prompt caching Python patterns, minimum 2,048 tokens for Sonnet 4.6, TTL options, cache_read_input_tokens tracking
- Anthropic API docs (platform.claude.com/docs/en/build-with-claude/structured-outputs) — `messages.parse()` with Pydantic, `output_config.format`, nested schemas
- sse-starlette 3.3.2 (pypi.org/project/sse-starlette/) — current version, production/stable status, Python ≥ 3.10
- redis-py asyncio docs (redis.readthedocs.io/en/stable/examples/asyncio_examples.html) — pub/sub subscribe/unsubscribe, explicit `aclose()` required
- fastapi/pyproject.toml — existing dependency versions, test configuration
- fastapi/tasks/extraction.py — asyncio.run wrapper pattern, retry logic
- fastapi/services/langflow_client.py — EXTRACTION_MODE fallback pattern
- fastapi/celery_app.py — queue routing pattern to extend

### Secondary (MEDIUM confidence)
- Langfuse SDK v3 changelog (langfuse.com/changelog/2025-06-05-python-sdk-v3-generally-available) — OTel-based v3 GA June 2025, version 3.14.5 as of March 2026
- Langfuse Python SDK instrumentation docs (langfuse.com/docs/observability/sdk/python/instrumentation) — `start_as_current_observation` context manager, `trace_id` for Celery cross-task linking
- Anthropic Python SDK PyPI (pypi.org/project/anthropic/) — version 0.84.0, released February 2026
- GitHub gist SSE + Redis pub/sub pattern (gist.github.com/lbatteau/1bc7ae630d5b7844d58f038085590f97) — reference implementation

### Tertiary (LOW confidence)
- Langflow 1.8.x concurrent throughput — unverified, no official benchmarks found; flagged as Open Question #1
- Langfuse Celery task `trace_id` cross-linking — documented in discussions but pattern not shown in official v3 SDK docs

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries verified via PyPI and official docs; versions confirmed current as of March 2026
- Architecture patterns: HIGH — based on official Anthropic SDK docs, sse-starlette library, and existing project patterns
- Pitfalls: HIGH for Redis/SSE/Nginx pitfalls (verified in multiple sources); MEDIUM for Celery queue starvation (established pattern); LOW for summary poisoning (deduced from token math)
- Langflow throughput: LOW — no official data

**Research date:** 2026-03-12
**Valid until:** 2026-04-12 (stable ecosystem; Anthropic structured output GA is recent — verify if API shape changes)
