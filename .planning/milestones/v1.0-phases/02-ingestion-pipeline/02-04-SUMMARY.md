---
phase: 02-ingestion-pipeline
plan: 04
subsystem: api
tags: [fastapi, gemini, voice, audio, celery, transcription, extraction, webhooks]

# Dependency graph
requires:
  - phase: 02-03-ingestion-pipeline
    provides: run_extraction_flow(), upsert_customer_profile(), store_failed_extraction(), extract_conversation Celery task
  - phase: 02-02-ingestion-pipeline
    provides: webhook receiver, buffer_message_task, trigger_extraction_task
provides:
  - services/voice_adapter.py — TranscriptionError exception + async transcribe_audio(bytes, filename) -> str
  - tasks/extraction.py (extended) — extract_voice_conversation Celery task
  - routers/webhooks.py (extended) — voice message detection + routing
affects: [03-langflow-extraction, 05-crm-sync]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Gemini Files API: client.files.upload(file=tmp_path) + generate_content([prompt, audio_file])"
    - "tempfile.NamedTemporaryFile with delete=False + explicit os.unlink in finally block"
    - "TranscriptionError wraps both upload and generation failures with descriptive messages"
    - "Voice extraction: download audio bytes via httpx → transcribe → extract_customer_profile → upsert (same pipeline as text)"
    - "Chatwoot voice detection: content_type==audio OR attachments[].file_type in audio MIME set"
    - "Download/transcription failures go directly to failed_extractions (no retry — audio artifact is immutable)"

key-files:
  created:
    - fastapi/services/voice_adapter.py
    - fastapi/tests/test_voice_adapter.py
  modified:
    - fastapi/tasks/extraction.py
    - fastapi/routers/webhooks.py

key-decisions:
  - "Transcription failures skip retry — audio content is immutable, so retrying transcription yields the same result; only extraction failures use exponential backoff"
  - "tempfile.NamedTemporaryFile with delete=False + explicit os.unlink in finally — ensures cleanup on both success and error paths, compatible with Gemini Files API requiring a real filesystem path"
  - "_find_audio_attachment() helper detects Chatwoot audio attachments by file_type field — handles both 'audio' string shorthand and audio/* MIME types"
  - "Voice messages bypass conversation buffer — audio recordings are single-shot artifacts, not incrementally buffered; they go directly to extract_voice_conversation task"

requirements-completed: [INGEST-04]

# Metrics
duration: 3min
completed: 2026-03-12
---

# Phase 2 Plan 04: Voice Channel Adapter Summary

**Gemini Files API audio transcription adapter with Celery task integration — voice call recordings produce CustomerProfile records with identical schema to text-channel extractions**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-12T07:46:00Z
- **Completed:** 2026-03-12T07:49:11Z
- **Tasks:** 2
- **Files modified:** 4 (2 created, 2 extended)

## Accomplishments

- Voice transcription adapter uses Gemini Files API: writes audio bytes to temp file, uploads via client.files.upload(), calls generate_content() with gemini-2.5-flash for verbatim transcript
- TranscriptionError exception wraps upload and generation failures with descriptive context
- Temp file always cleaned up in finally block — no leaked files on success or error
- extract_voice_conversation Celery task: download (httpx) → transcribe → extract → upsert — identical schema output to text channels
- Webhook router detects voice messages by content_type=="audio" or attachments[].file_type in audio MIME set, routes to extract_voice_conversation.delay()
- Text messages continue through unmodified buffer_message_task path — zero regressions
- 8 new tests; 90 total tests pass (was 82 before this plan)

## Task Commits

Each task was committed atomically:

1. **Task 1: Voice transcription adapter with Gemini Audio (TDD)** - `d4205b7` (feat)
2. **Task 2: Wire voice adapter into extraction pipeline and webhook router** - `9d04906` (feat)

## Files Created/Modified

- `fastapi/services/voice_adapter.py` - TranscriptionError; async transcribe_audio(bytes, filename) using Gemini Files API with temp file lifecycle
- `fastapi/tests/test_voice_adapter.py` - 8 unit tests: happy path, files.upload() call, generate_content() params, whitespace strip, upload failure, generation failure, temp cleanup on success, temp cleanup on error
- `fastapi/tasks/extraction.py` - Added extract_voice_conversation Celery task + _run_voice_extraction() async inner function (download → transcribe → extract → upsert with failure handling)
- `fastapi/routers/webhooks.py` - Added _find_audio_attachment() helper; voice routing in message_created handler; imported extract_voice_conversation task

## Decisions Made

- Transcription failures skip retry — audio content is immutable, so retrying transcription yields the same result; only extraction failures use exponential backoff (10s/30s/90s)
- tempfile.NamedTemporaryFile with delete=False + explicit os.unlink in finally — ensures cleanup on both success and error paths, compatible with Gemini Files API requiring a real filesystem path
- Voice messages bypass conversation buffer — audio recordings are single-shot artifacts, not incrementally buffered, so they go directly to extract_voice_conversation task
- _find_audio_attachment() detects Chatwoot audio attachments by file_type field — handles both "audio" string shorthand and audio/* MIME types

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required. GOOGLE_API_KEY environment variable must be set in production for Gemini Files API calls (same as existing extraction pipeline requirement).

## Self-Check: PASSED

Files verified:
- fastapi/services/voice_adapter.py — exists
- fastapi/tests/test_voice_adapter.py — exists
- fastapi/tasks/extraction.py — modified (extract_voice_conversation added)
- fastapi/routers/webhooks.py — modified (voice routing added)

Commits verified: d4205b7, 9d04906 — both present in git log.

## Next Phase Readiness

- Full multi-channel ingestion pipeline complete: chat, email, and voice all produce CustomerProfile records with identical schema
- Phase 3 (Langflow extraction flows) can now receive transcripts from voice calls — transcript format is plain text, same as text channels
- profile_upsert.py accepts channel="voice" naturally via channel_history append logic
