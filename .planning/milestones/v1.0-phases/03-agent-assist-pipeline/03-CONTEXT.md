# Phase 3: Agent Assist Pipeline - Context

**Gathered:** 2026-03-12
**Status:** Ready for planning

<domain>
## Phase Boundary

Claude generates a customer context card, live sentiment, suggested responses, and action prompts for every active conversation — streamed to agents with p95 latency under 3 seconds. This phase builds the backend pipeline only (Langflow flow, FastAPI SSE hub, Redis pub/sub). The frontend widget rendering is Phase 4.

</domain>

<decisions>
## Implementation Decisions

### Claude Prompt Architecture
- **Single Langflow flow ("Flow C")** with Claude Sonnet 4.6 as the LLM node — one flow call produces ALL assist outputs (context card, sentiment, suggestions, actions, summary) in a single structured response
- Why single call: reduces latency (one round-trip vs five), simplifies Langflow flow design, and prompt caching amortizes the context window cost across all outputs
- **Structured JSON output** — Claude returns a single JSON object with sections: `context_card`, `sentiment`, `suggested_responses`, `next_best_actions`, `conversation_summary`
- **Sliding context window** — include last 20 messages (or ~4K tokens) of conversation history in the prompt, plus the full CustomerProfile from PostgreSQL. Older messages are summarized by the progressive summary (ASSIST-05)
- **Prompt caching** — use Anthropic's prompt caching for the system prompt and customer profile prefix (these are stable across turns). Only the latest messages change per call
- **Trigger: per customer message** — each incoming customer message triggers a new Claude assist call. Agent messages do NOT trigger a new call (agent sees their own context already). This matches the webhook flow: `message_created` with `message_type=0` (incoming)

### Context Card Content (ASSIST-01)
- Card is composed from the **existing CustomerProfile** in PostgreSQL — no Claude call needed for the initial card
- Fields: name, channel_history (rendered as channel badges), inferred_tier, past_issue_summary
- **Inferred tier logic** — simple heuristic based on CustomerProfile data:
  - `conversation_count >= 10` AND no `frustrated` sentiment in last 3 conversations → "VIP"
  - `conversation_count >= 5` → "Returning"
  - else → "New"
- **Past issue summary** — concatenate the last 5 key_facts from CustomerProfile (already extracted by Gemini in Phase 2)
- Card is served via a **REST endpoint** (`GET /api/v1/assist/{conversation_id}/context`) — not streamed, because it's a DB lookup, not an LLM call
- Card is cached in Redis with 60s TTL keyed by `assist:card:{conversation_id}` — avoids repeated DB hits when agent refreshes

### Live Sentiment (ASSIST-02)
- Sentiment comes from the **Claude assist response** (part of the single structured JSON), not from the Phase 2 Gemini extraction
- Why: Claude sees the full conversation context and produces a more nuanced, turn-by-turn sentiment reading than the Phase 2 extraction (which runs once per conversation)
- Sentiment format: `{ "label": "frustrated", "intensity": 0.8, "trend": "worsening" }` — label matches Phase 2 enum (positive/neutral/negative/frustrated), intensity is 0.0-1.0, trend is escalating/stable/improving
- Published to SSE stream immediately when Claude responds — agent sees update within the p95 3s window

### Suggested Responses (ASSIST-03)
- Claude generates **exactly 3 suggested responses** per assist call — always 3, not "2-3" (consistent UI, simpler rendering in Phase 4)
- Each suggestion includes: `{ "text": "...", "tone": "empathetic|professional|casual", "confidence": 0.0-1.0 }`
- Suggestions are contextual to the current conversation state — Claude sees the full sliding window plus customer profile
- Agent does NOT need to click a suggestion to trigger the next round — suggestions refresh automatically on next customer message

### Next-Best-Action Prompts (ASSIST-04)
- Claude generates **1-3 action prompts** per assist call — variable count because not every turn warrants an action
- Each action: `{ "action": "Offer refund", "reason": "Customer has been waiting 3 days", "priority": "high|medium|low" }`
- Actions are specific to the conversation's current intent and the customer's profile (e.g., VIP tier gets escalation-to-L2 prioritized)
- Actions are included in the same Claude structured JSON response — no separate call

### Conversation Summary (ASSIST-05)
- Summary is **progressive** — Claude updates it every assist call, building on the previous summary
- Previous summary is included in the Claude prompt as context, so Claude extends rather than regenerates
- Format: 3-5 bullet points capturing the conversation arc so far
- Summary is stored in Redis (`assist:summary:{conversation_id}`) and included in subsequent prompts — enables progressive updates without re-reading full conversation history

### SSE Streaming Architecture
- **FastAPI SSE endpoint**: `GET /api/v1/assist/{conversation_id}/stream` — long-lived connection per agent per conversation
- **Redis pub/sub** as the fan-out mechanism — when Claude responds, the assist service publishes to channel `assist:{conversation_id}`
- SSE event types:
  - `context_card` — initial card data (sent once on connection)
  - `assist_update` — full assist response (sentiment + suggestions + actions + summary)
  - `heartbeat` — keep-alive every 15s
  - `error` — pipeline failure notification
- **Reconnect handling** — SSE client sends `Last-Event-ID` header; server replays from Redis cache if available (last assist response cached per conversation)
- **Connection lifecycle** — SSE connection stays open for the conversation duration. Server closes when conversation is resolved (Chatwoot webhook: `conversation_status_changed` to resolved)

### Assist Pipeline Flow
- Trigger: Chatwoot webhook `message_created` (incoming) → existing FastAPI webhook endpoint
- Step 1: Webhook handler checks if assist is enabled for this conversation (always yes in v1)
- Step 2: Celery task `tasks.assist.generate_assist` dispatched to `assist` queue (new queue, separate from extraction)
- Step 3: Task loads CustomerProfile from PostgreSQL + conversation messages from Redis buffer + previous summary from Redis
- Step 4: Task calls Langflow Flow C (Claude Sonnet 4.6) with assembled context
- Step 5: Task publishes structured assist response to Redis pub/sub `assist:{conversation_id}`
- Step 6: SSE hub picks up the pub/sub message and streams to connected agents
- **Separate Celery queue** (`assist`) from extraction queue — assist tasks should not be blocked by slow Gemini extractions

### Latency Strategy (p95 < 3s target)
- Single Claude call per message (not multiple parallel calls) — reduces overhead
- Prompt caching for system prompt + customer profile (~2K tokens saved per call)
- Sliding context window caps input at ~4K tokens — keeps Claude response time predictable
- Redis pub/sub for SSE delivery — sub-millisecond fan-out
- Profile cached in Redis (60s TTL) — no DB roundtrip during assist calls
- **Langfuse instrumentation** on every assist call — trace latency breakdown (webhook→task→Claude→pub/sub→SSE) to identify bottlenecks
- Target: webhook receipt → SSE delivery in < 3s at p95 for 10 concurrent conversations

### Error Handling
- Claude call failure: retry once with 2s backoff, then publish `error` SSE event with message "Assist temporarily unavailable"
- Langflow down: fall back to direct Anthropic API call (same pattern as Phase 2's Gemini fallback)
- Redis pub/sub failure: SSE endpoint returns HTTP 503 with retry-after header
- No dead-letter for assist failures — assist is ephemeral (unlike extraction, which must persist). Failed assists just show "temporarily unavailable" to agent

### Claude's Discretion
- Exact Langflow Flow C node arrangement and prompt engineering details
- Redis key TTL tuning beyond the specified 60s for context cards
- Celery task priority and prefetch settings for the assist queue
- Exact Langfuse trace span naming and attribute conventions
- SSE heartbeat interval tuning (15s is initial; may adjust based on proxy behavior)
- Internal assist response Pydantic model field naming

</decisions>

<specifics>
## Specific Ideas

- The assist pipeline reuses the same webhook entry point as Phase 2 ingestion — incoming messages trigger both extraction (buffered) and assist (immediate). The webhook handler dispatches to both queues
- Langflow Flow C should be a NEW flow, separate from the extraction flow — different LLM (Claude vs Gemini), different purpose, different latency requirements
- The context card REST endpoint serves as the initial state when the SSE connection opens — widget (Phase 4) calls REST first, then subscribes to SSE for updates
- Progressive summary in ASSIST-05 is critical for keeping the sliding context window bounded — without it, long conversations would exceed the 4K token window

</specifics>

<code_context>
## Existing Code Insights

### Reusable Assets
- `CustomerProfile` model (`fastapi/db/models.py`): Has all fields needed for context card — name, sentiment, key_facts, channel_history, conversation_count
- `conversation_buffer.py`: Redis buffer pattern (RPUSH/LRANGE/DEL) can be reused for assist message history
- `langflow_client.py`: HTTP client pattern for Langflow API calls — extend with Flow C support
- `celery_app.py`: Celery config with Redis broker — add `assist` queue routing
- `extraction.py`: Celery task pattern (asyncio.run wrapper, retry logic, dead-letter) — template for assist task

### Established Patterns
- Celery sync tasks wrapping async code via `asyncio.run()` — same pattern for assist tasks
- `EXTRACTION_MODE` fallback (Langflow → direct API) — same pattern for assist (Langflow → direct Anthropic)
- Redis key namespacing: `conv:buffer:{id}`, `conv:meta:{id}` — extend with `assist:card:{id}`, `assist:summary:{id}`, `assist:{id}` (pub/sub)
- HMAC verification on webhook — already handled, assist pipeline just adds a second dispatch path

### Integration Points
- Webhook router (`fastapi/routers/webhooks.py`): Add assist task dispatch alongside existing ingestion dispatch
- Celery app (`fastapi/celery_app.py`): Add `tasks.assist` to include list, add `assist` queue routing
- New files needed:
  - `fastapi/services/assist_service.py` — assembles context, calls Langflow/Claude, publishes to Redis
  - `fastapi/tasks/assist.py` — Celery task for generate_assist
  - `fastapi/routers/assist.py` — SSE endpoint + context card REST endpoint
  - `fastapi/services/sse_hub.py` — Redis pub/sub → SSE streaming bridge

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 03-agent-assist-pipeline*
*Context gathered: 2026-03-12*
