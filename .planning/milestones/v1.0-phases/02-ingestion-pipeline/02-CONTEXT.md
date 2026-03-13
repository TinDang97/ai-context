# Phase 2: Ingestion Pipeline - Context

**Gathered:** 2026-03-12
**Status:** Ready for planning

<domain>
## Phase Boundary

Chatwoot webhook events are received via FastAPI, HMAC-verified, deduplicated via Redis, and processed through a Langflow/Gemini extraction pipeline that produces persistent customer profiles in PostgreSQL. Covers chat, email, and voice channels. Voice is implemented after chat/email is validated.

</domain>

<decisions>
## Implementation Decisions

### Customer Profile Content
- Extract: name, intent, issue_category, sentiment, key_facts, channel, conversation_id
- Sentiment: string label from enum (positive, neutral, negative, frustrated) — not a numeric score. Simpler for downstream display and filtering
- Issue category: free-text string extracted by Gemini (not a fixed enum) — allows the model to capture domain-specific categories naturally (e.g., "billing dispute", "shipping delay", "product defect"). Categories emerge from real conversations
- Key facts: JSON array of strings — each fact is a standalone sentence (e.g., "Customer has been waiting 3 days for a refund", "Premium tier subscriber since 2024"). Gemini extracts 3-5 most relevant facts per conversation
- Profile also stores: email, phone (if available from Chatwoot contact data), first_seen, last_seen, conversation_count

### Webhook Event Filtering
- Listen for `message_created` events only — this is the primary trigger for extraction
- Filter: only process events where `message_type` is "incoming" (customer messages) — agent messages don't need extraction
- Batch strategy: accumulate messages per conversation, extract on conversation resolution (`conversation_status_changed` to "resolved") OR after a configurable idle timeout (e.g., 5 minutes of no new messages)
- This means extraction runs once per conversation, not per message — reduces Gemini API calls and produces better context from full conversation text
- `conversation_created` events are ignored (no content to extract yet)

### Profile Merge Behavior
- One profile row per customer, identified by Chatwoot contact_id (Chatwoot already handles cross-channel contact merging)
- Upsert on every extraction: update name, sentiment, issue_category with latest values
- Key facts: append new facts, deduplicate by content similarity (exact match), keep last 20 facts max (FIFO)
- Conversation count: increment on each new conversation
- Channel history: store as JSON array of {channel, conversation_id, timestamp} — append, never replace
- Conflicting fields (e.g., different name from email vs chat): latest wins — Chatwoot contact_id is the merge key

### Error & Retry Philosophy
- Webhook receiver: always return 200 immediately after enqueue — never block Chatwoot
- Celery worker retries: exponential backoff, max 3 retries (10s, 30s, 90s)
- Gemini extraction failure: log error, store raw conversation text in a `failed_extractions` table for manual review/re-processing
- Langflow down: Celery retry handles this — after 3 failures, move to dead letter queue
- No alerting in Phase 2 — observability comes later. Failures are visible via failed_extractions table and Celery flower (if added)
- Redis deduplication key TTL: 24 hours — covers typical webhook retry windows

### Claude's Discretion
- Exact Celery task structure and queue naming
- SQLAlchemy model field types and index strategy
- Langflow flow design and Gemini prompt engineering
- Redis key format for idempotency
- FastAPI router organization and middleware ordering
- Database migration tooling (Alembic setup)

</decisions>

<specifics>
## Specific Ideas

- Extraction should run on full conversation text (all messages concatenated), not individual messages — gives Gemini better context for intent and sentiment
- Voice channel follows the exact same extraction schema — transcription is just a preprocessing step before the same Gemini pipeline
- The `failed_extractions` table acts as a safety net — no conversation data is ever silently lost

</specifics>

<code_context>
## Existing Code Insights

### Reusable Assets
- FastAPI skeleton (`fastapi/main.py`): `/health` endpoint, static file serving pattern
- Docker Compose stack: PostgreSQL (pgvector/pgvector:pg16), Redis 7-alpine, Langflow 1.8.0 already configured
- pytest-asyncio with ASGITransport pattern established in Phase 1 tests

### Established Patterns
- env files per service: `fastapi.env`, `postgres.env` — new env vars (HMAC secret, Celery broker URL) follow this pattern
- Nginx as single gateway — webhook endpoint exposed via Nginx → FastAPI route
- Langflow internal-only — FastAPI is the only client

### Integration Points
- FastAPI → Redis: new dependency needed (redis-py or via Celery broker)
- FastAPI → PostgreSQL: new dependency needed (SQLAlchemy + asyncpg)
- FastAPI → Langflow: HTTP calls via httpx (already a dependency)
- Chatwoot → Nginx → FastAPI: webhook POST to `/api/v1/webhooks/chatwoot`
- FastAPI → Celery: new dependency needed (celery with Redis broker)

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 02-ingestion-pipeline*
*Context gathered: 2026-03-12*
