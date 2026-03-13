---
phase: 02-ingestion-pipeline
verified: 2026-03-12T08:15:00Z
status: passed
score: 18/18 must-haves verified
re_verification: false
---

# Phase 2: Ingestion Pipeline Verification Report

**Phase Goal:** Build the ingestion pipeline — Chatwoot webhooks, conversation buffering, Gemini extraction, profile upsert, voice channel adapter
**Verified:** 2026-03-12T08:15:00Z
**Status:** passed
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | HMAC-SHA256 signature verification accepts valid signatures and rejects invalid ones with 401 | VERIFIED | `hmac_verifier.py:44` — `hmac.compare_digest` used; raises `HTTPException(401)` on mismatch |
| 2 | Redis SET NX EX correctly identifies first-seen events and flags duplicates | VERIFIED | `deduplication.py:22` — `redis_client.set(key, "1", nx=True, ex=86400)` present |
| 3 | CustomerProfile and FailedExtraction ORM models exist with all fields from CONTEXT.md | VERIFIED | `db/models.py` — CustomerProfile has 13 fields, FailedExtraction has 7 fields, all matching spec |
| 4 | Celery app is configured with Redis broker and two task queues (ingest, extraction) | VERIFIED | `celery_app.py:21-24` — `task_routes` maps `tasks.ingest.*` and `tasks.extraction.*` to respective queues |
| 5 | A Chatwoot webhook POST with valid HMAC is accepted, deduplicated, and the message is buffered in Redis | VERIFIED | `webhooks.py:55-161` — full pipeline: `Depends(verify_chatwoot_signature)` → `is_duplicate` → `buffer_message_task.delay()` |
| 6 | Duplicate webhook events are silently dropped with 200 response | VERIFIED | `webhooks.py:83-85` — returns `{"status":"ok"}` without dispatching tasks when duplicate |
| 7 | Only incoming message_created events are processed — outgoing and other events are ignored | VERIFIED | `webhooks.py:91` — `is_incoming = message_type == "incoming" or message_type == 0`; outgoing returns `{"status":"ignored"}` |
| 8 | Conversation resolution triggers extraction task via Celery | VERIFIED | `webhooks.py:149-154` — `conversation_status_changed` + `status == "resolved"` → `trigger_extraction_task.delay()` |
| 9 | Webhook always returns 200 immediately — never blocks Chatwoot | VERIFIED | All code paths in `webhooks.py` return `Response(...)` without blocking; JSON decode error also returns 200 |
| 10 | Gemini 2.5 Flash extracts name, intent, issue_category, sentiment, and key_facts from conversation text | VERIFIED | `gemini_extractor.py:13-67` — `ExtractionResult` Pydantic model with all 5 fields; uses `gemini-2.5-flash` with structured JSON output |
| 11 | Extraction result is upserted into PostgreSQL — one profile per chatwoot_contact_id | VERIFIED | `profile_upsert.py:42-45` — SELECT by `chatwoot_contact_id`, then INSERT or UPDATE within transaction |
| 12 | Second extraction for same contact updates the existing row, does not create a duplicate | VERIFIED | `profile_upsert.py:53-99` — fetch-then-update path; INSERT only when `profile is None` |
| 13 | Key facts are appended and deduped (exact match), capped at 20 (FIFO) | VERIFIED | `profile_upsert.py:68-76` — append new facts, `if fact not in existing_facts`, then `existing_facts[len-20:]` |
| 14 | Channel history is appended as JSON array of {channel, conversation_id, timestamp} | VERIFIED | `profile_upsert.py:46-51, 80-81` — `channel_entry` dict with all 3 keys, appended to `channel_history` |
| 15 | Failed extractions are stored in failed_extractions table with raw conversation text | VERIFIED | `profile_upsert.py:102-127` — `store_failed_extraction()` inserts `FailedExtraction` record with `raw_text` |
| 16 | Voice call audio is transcribed via Gemini Audio into text | VERIFIED | `voice_adapter.py:54-70` — `client.files.upload(file=tmp_path)` + `generate_content([prompt, audio_file])` + `response.text.strip()` |
| 17 | Transcript is fed into the same extraction pipeline as text channels | VERIFIED | `tasks/extraction.py:199-220` — `transcribe_audio()` → `run_extraction_flow(transcript)` → same `upsert_customer_profile()` |
| 18 | Audio upload failures are stored in failed_extractions table | VERIFIED | `tasks/extraction.py:179-195, 200-216` — both download failure and TranscriptionError paths call `store_failed_extraction()` |

**Score:** 18/18 truths verified

---

### Required Artifacts

| Artifact | Provides | Status | Details |
|----------|----------|--------|---------|
| `fastapi/db/models.py` | CustomerProfile + FailedExtraction SQLAlchemy models | VERIFIED | 73 lines; both classes present with all required fields |
| `fastapi/db/engine.py` | Async SQLAlchemy engine and session factory | VERIFIED | 27 lines; exports `async_engine` and `async_session` |
| `fastapi/celery_app.py` | Celery instance with Redis broker config | VERIFIED | 26 lines; `celery = Celery(...)` with two queue routes |
| `fastapi/services/hmac_verifier.py` | Chatwoot HMAC-SHA256 signature verification | VERIFIED | 48 lines; exports `verify_chatwoot_signature` |
| `fastapi/services/deduplication.py` | Redis atomic idempotency check | VERIFIED | 25 lines; exports `is_duplicate` |
| `fastapi/tests/test_hmac_verifier.py` | HMAC verification unit tests | VERIFIED | 154 lines (min 30 required) |
| `fastapi/tests/test_deduplication.py` | Redis deduplication unit tests | VERIFIED | 71 lines (min 20 required) |
| `fastapi/routers/webhooks.py` | POST /api/v1/webhooks/chatwoot endpoint | VERIFIED | 161 lines; exports `router`; all event paths implemented |
| `fastapi/services/conversation_buffer.py` | Redis conversation message accumulator | VERIFIED | 97 lines; exports `buffer_message` and `drain_buffer` |
| `fastapi/tasks/ingest.py` | Celery tasks for message buffering and extraction triggering | VERIFIED | 131 lines; `buffer_message_task` and `trigger_extraction_task` present |
| `fastapi/tests/test_webhook_receiver.py` | Integration tests for webhook endpoint | VERIFIED | 267 lines (min 50 required) |
| `fastapi/services/gemini_extractor.py` | Gemini 2.5 Flash structured extraction with Pydantic schema | VERIFIED | 68 lines; exports `extract_customer_profile` and `ExtractionResult` |
| `fastapi/services/langflow_client.py` | HTTP client for Langflow flow execution | VERIFIED | 54 lines; exports `run_extraction_flow` with dual-mode fallback |
| `fastapi/services/profile_upsert.py` | PostgreSQL upsert with merge logic | VERIFIED | 128 lines; exports `upsert_customer_profile` and `store_failed_extraction` |
| `fastapi/tasks/extraction.py` | Celery extraction task with retry and dead-letter | VERIFIED | 267 lines; `extract_conversation` and `extract_voice_conversation` tasks present |
| `fastapi/tests/test_extraction.py` | Gemini extraction unit tests (mocked) | VERIFIED | 232 lines (min 40 required) |
| `fastapi/tests/test_profile_upsert.py` | PostgreSQL upsert integration tests | VERIFIED | 304 lines (min 50 required) |
| `fastapi/services/voice_adapter.py` | Gemini Audio transcription adapter | VERIFIED | 75 lines; exports `transcribe_audio` and `TranscriptionError` |
| `fastapi/tests/test_voice_adapter.py` | Voice transcription unit tests (mocked Gemini Files API) | VERIFIED | 182 lines (min 30 required) |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `services/hmac_verifier.py` | Chatwoot X-Chatwoot-Signature header | `hmac.compare_digest` with sha256 | WIRED | `hmac_verifier.py:44` — `hmac.compare_digest(expected_digest, x_chatwoot_signature)` |
| `services/deduplication.py` | Redis | SET NX EX atomic operation | WIRED | `deduplication.py:22` — `set(key, "1", nx=True, ex=86400)` |
| `routers/webhooks.py` | `services/hmac_verifier.py` | `FastAPI Depends(verify_chatwoot_signature)` | WIRED | `webhooks.py:58` — `raw_body: bytes = Depends(verify_chatwoot_signature)` |
| `routers/webhooks.py` | `services/deduplication.py` | `await is_duplicate()` | WIRED | `webhooks.py:16, 83` — imported and called |
| `routers/webhooks.py` | `tasks/ingest.py` | Celery `.delay()` call | WIRED | `webhooks.py:122, 136, 154` — three `.delay()` calls present |
| `main.py` | `routers/webhooks.py` | `app.include_router(router)` | WIRED | `main.py:10` — `app.include_router(webhooks.router)` |
| `tasks/extraction.py` | `services/langflow_client.py` | `run_extraction_flow()` call | WIRED | `extraction.py:59, 71, 165, 220` — imported and called in both text and voice tasks |
| `tasks/extraction.py` | `services/profile_upsert.py` | `upsert_customer_profile()` call | WIRED | `extraction.py:60, 105, 166, 252` — imported and called in both tasks |
| `services/profile_upsert.py` | `db/models.py` | INSERT ON CONFLICT DO UPDATE (fetch-then-update) | WIRED | `profile_upsert.py:42-99` — SELECT + UPDATE within transaction; `on_conflict_do_update` pattern superseded by fetch-then-update (documented design deviation in 02-03-SUMMARY.md) |
| `tasks/extraction.py` | `db/models.py FailedExtraction` | Insert on Gemini failure | WIRED | `extraction.py:92-100, 185-195, 207-216, 239-247` — `store_failed_extraction()` called on all failure paths |
| `services/voice_adapter.py` | `google.genai Files API` | `client.files.upload()` + `generate_content()` | WIRED | `voice_adapter.py:54, 61` — both calls present |
| `tasks/extraction.py` | `services/voice_adapter.py` | `transcribe_audio()` call before extraction | WIRED | `extraction.py:167, 199` — imported and called |

---

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| INGEST-01 | 02-01, 02-02 | System receives Chatwoot webhook events via FastAPI and validates HMAC signature before processing | SATISFIED | `webhooks.py` POST endpoint with `Depends(verify_chatwoot_signature)`; 6 HMAC tests pass |
| INGEST-02 | 02-01, 02-02 | Duplicate webhook events are deduplicated using Redis idempotency keys | SATISFIED | `deduplication.py` with `SET NX EX 86400`; webhook drops duplicates silently; 6 dedup tests + 8 webhook tests pass |
| INGEST-03 | 02-03 | Gemini extracts structured customer context (name, intent, issue category, sentiment, key facts) from chat and email conversation text | SATISFIED | `gemini_extractor.py` with `ExtractionResult` Pydantic model; `gemini-2.5-flash` structured JSON output; 7 extraction tests pass |
| INGEST-04 | 02-04 | Voice call audio is transcribed via Gemini Audio and the transcript fed into the same extraction pipeline as text channels | SATISFIED | `voice_adapter.py` uses Gemini Files API; `extract_voice_conversation` task feeds transcript to `run_extraction_flow`; 8 voice tests pass |
| INGEST-05 | 02-01, 02-03 | Customer profile is persisted in PostgreSQL and upserted on every new conversation event — one profile per customer across all channels | SATISFIED | `profile_upsert.py` SELECT-then-INSERT/UPDATE; `chatwoot_contact_id` unique constraint; 7 upsert tests pass |

No orphaned requirements: all 5 INGEST requirements mapped to plans are present, implemented, and tested.

---

### Anti-Patterns Found

No anti-patterns detected in production source files. Scan covered:
- `fastapi/services/*.py`
- `fastapi/tasks/*.py`
- `fastapi/routers/*.py`
- `fastapi/db/*.py`
- `fastapi/celery_app.py`

No TODO/FIXME/XXX/HACK/PLACEHOLDER comments found. No stub return patterns (`return null`, `return {}`, `return []`). No files exceed 700 lines (largest: `tasks/extraction.py` at 267 lines).

---

### Human Verification Required

None. All phase goals are verifiable programmatically and the test suite confirms correct behavior.

Items that would require human verification in a live environment (not blockers for this phase):
1. **Chatwoot webhook integration** — end-to-end with a live Chatwoot instance to confirm HMAC header names match production format
2. **Gemini API connectivity** — live GOOGLE_API_KEY needed to confirm `gemini-2.5-flash` model is accessible
3. **Voice transcription quality** — actual audio recordings needed to assess transcript accuracy

---

### Design Deviation Note

Plan 02-03 specified `on_conflict_do_update` as the key link pattern for profile upsert. The implementation uses fetch-then-update within a transaction instead. This is a **valid, intentional deviation** documented in `02-03-SUMMARY.md`: JSON list merge (key_facts dedup+cap) requires reading existing values before writing, which `ON CONFLICT DO UPDATE` cannot perform. The resulting behavior fully satisfies INGEST-05 (one profile per customer, upserted on every event).

---

### Test Suite Results

```
90 passed, 1 warning in 0.75s
```

All 90 tests pass. Breakdown by plan:
- Plan 01: 37 tests (test_models.py: 25, test_hmac_verifier.py: 6, test_deduplication.py: 6)
- Plan 02: 17 tests (test_conversation_buffer.py: 9, test_webhook_receiver.py: 8)
- Plan 03: 14 tests (test_extraction.py: 7, test_profile_upsert.py: 7)
- Plan 04: 8 tests (test_voice_adapter.py: 8)
- Pre-existing: 14 tests (test_health.py, test_models.py, test_spike.py, test_langflow_hardening.py)

---

_Verified: 2026-03-12T08:15:00Z_
_Verifier: Claude (gsd-verifier)_
