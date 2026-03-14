---
phase: quick
plan: 2
type: investigation
status: complete
---

# Current Langflow Workflows Built in ai-context

## Summary

The codebase integrates with **Langflow 1.8.0** (docker image: `langflowai/langflow:1.8.0`) and supports **3 distinct Langflow flow integrations**, all controlled by env vars with direct-API fallbacks when the flow IDs are unset.

---

## Flow 1: Extraction Flow (Pull Model)

**Env var:** `LANGFLOW_EXTRACTION_FLOW_ID`
**Endpoint called:** `POST {LANGFLOW_API_URL}/api/v1/run/{flow_id}`
**Source:** `fastapi/services/langflow_client.py` -> `run_extraction_flow()`
**Triggered by:** `fastapi/tasks/extraction.py` -> `extract_conversation()` and `extract_voice_conversation()`

**What it does:**
- Takes a conversation transcript (text string) as input
- Sends it to Langflow's `/api/v1/run/{flow_id}` endpoint
- Expects structured JSON output matching `ExtractionResult` schema (customer profile fields: name, sentiment, key_facts, intent, issue_category, etc.)
- Used for both text and voice channels (voice goes through Gemini transcription first)

**Fallback:** When `LANGFLOW_EXTRACTION_FLOW_ID` is unset, falls back to **direct Gemini extraction** via `services/gemini_extractor.py` (`EXTRACTION_MODE = "gemini"`)

---

## Flow 2: Assist Flow (Pull Model)

**Env var:** `LANGFLOW_ASSIST_FLOW_ID`
**Endpoint called:** `POST {LANGFLOW_API_URL}/api/v1/run/{flow_id}`
**Source:** `fastapi/services/langflow_client.py` -> `run_assist_flow()` / `_run_via_langflow()`
**Triggered by:** `fastapi/services/assist_service.py` -> `run_assist_pipeline()`

**What it does:**
- Takes customer profile, last 20 messages, and previous conversation summary as input
- Sends JSON payload to Langflow's `/api/v1/run/{flow_id}` endpoint
- Expects structured JSON output matching `AssistResponse` schema:
  - Sentiment analysis (label, intensity, trend)
  - 3 suggested responses (text, tone, confidence)
  - 1-3 next-best actions (action, reason, priority)
  - Conversation summary (3-5 bullet points)

**Fallback:** When `LANGFLOW_ASSIST_FLOW_ID` is unset, falls back to **direct Anthropic Claude** via `_run_via_anthropic()` (`ASSIST_MODE = "anthropic"`)

---

## Flow 3: Webhook Trigger Flow (Push Model / Fire-and-Forget)

**Env var:** `LANGFLOW_WEBHOOK_FLOW_ID`
**Endpoint called:** `POST {LANGFLOW_API_URL}/api/v1/webhook/{flow_id}`
**Source:** `fastapi/services/langflow_trigger.py` -> `post_to_langflow()`
**Triggered by:** `fastapi/tasks/langflow.py` -> `trigger_langflow_flow()` (Celery task, queue: `extraction`)

**What it does:**
- Fire-and-forget POST to Langflow webhook endpoint
- Sends correlation_id, conversation_id, contact_id, callback_url, plus arbitrary context
- Stores correlation_id in Redis BEFORE the POST (race condition prevention)
- Langflow processes asynchronously, then POSTs result back to aictx callback

**Callback receiver:** `fastapi/routers/langflow_callback.py` -> `POST /api/v1/langflow/callback`
- Validates Bearer token against `LANGFLOW_CALLBACK_SECRET`
- Matches correlation_id from Redis
- Stores raw result at `langflow:result:{correlation_id}` in Redis (TTL 1 hour)
- NOTE: Downstream dispatch logic is deferred — raw results are stored but not yet processed

**Fallback:** When `LANGFLOW_WEBHOOK_FLOW_ID` is unset, the Celery task logs info and returns without making any HTTP call (graceful skip)

---

## Environment Variables Summary

| Variable | Purpose | Required |
|----------|---------|----------|
| `LANGFLOW_API_URL` | Base URL (default: `http://langflow:7860`) | No (has default) |
| `LANGFLOW_API_KEY` | API key for Authorization header | No (empty = no auth) |
| `LANGFLOW_EXTRACTION_FLOW_ID` | Extraction flow UUID | No (falls back to Gemini) |
| `LANGFLOW_ASSIST_FLOW_ID` | Assist flow UUID | No (falls back to Anthropic) |
| `LANGFLOW_WEBHOOK_FLOW_ID` | Webhook trigger flow UUID | No (skips if unset) |
| `LANGFLOW_CALLBACK_SECRET` | Bearer token for callback auth | Required if webhook flow active |
| `AICTX_CALLBACK_URL` | URL Langflow posts results back to (default: `http://aictx:8000/api/v1/langflow/callback`) | No (has default) |

## Architecture Pattern

```
Pull Model (Flows 1 & 2):
  aictx --POST /api/v1/run/{flow_id}--> Langflow --response--> aictx (synchronous)

Push Model (Flow 3):
  aictx --POST /api/v1/webhook/{flow_id}--> Langflow (fire-and-forget)
  Langflow --POST /api/v1/langflow/callback--> aictx (async callback)
```

## Key Design Decisions

1. **All flows are optional** — every integration gracefully degrades when flow IDs are unset
2. **Dual-path safety** — research notes warn against having both pull (Flow 1) and push (Flow 3) active simultaneously for extraction to avoid double-processing
3. **Langflow instance** runs on PostgreSQL (`langflow_db`), data persisted at `./data/langflow`
4. **No actual Langflow flow definitions** are stored in the repo — flows must be created manually in the Langflow UI and their UUIDs configured via env vars
