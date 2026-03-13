---
phase: 2
slug: ingestion-pipeline
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-12
---

# Phase 2 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.3.0 + pytest-asyncio 0.25.0 |
| **Config file** | `fastapi/pyproject.toml` (`asyncio_mode = "auto"`) |
| **Quick run command** | `cd fastapi && uv run pytest tests/test_webhook_receiver.py tests/test_hmac_verifier.py tests/test_deduplication.py -x` |
| **Full suite command** | `cd fastapi && uv run pytest tests/ -x` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `cd fastapi && uv run pytest tests/test_hmac_verifier.py tests/test_deduplication.py -x`
- **After every plan wave:** Run `cd fastapi && uv run pytest tests/ -x`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 02-01-01 | 01 | 1 | INGEST-01 | unit | `uv run pytest tests/test_hmac_verifier.py -x` | ❌ W0 | ⬜ pending |
| 02-01-02 | 01 | 1 | INGEST-01 | integration | `uv run pytest tests/test_webhook_receiver.py -x` | ❌ W0 | ⬜ pending |
| 02-01-03 | 01 | 1 | INGEST-02 | unit | `uv run pytest tests/test_deduplication.py -x` | ❌ W0 | ⬜ pending |
| 02-02-01 | 02 | 2 | INGEST-03 | unit (mock Gemini) | `uv run pytest tests/test_extraction.py -x` | ❌ W0 | ⬜ pending |
| 02-02-02 | 02 | 2 | INGEST-05 | integration (test DB) | `uv run pytest tests/test_profile_upsert.py -x` | ❌ W0 | ⬜ pending |
| 02-03-01 | 03 | 3 | INGEST-04 | unit (mock Gemini Files) | `uv run pytest tests/test_voice_adapter.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `fastapi/tests/test_webhook_receiver.py` — stubs for INGEST-01 (receiver integration)
- [ ] `fastapi/tests/test_hmac_verifier.py` — stubs for INGEST-01 (signature verification)
- [ ] `fastapi/tests/test_deduplication.py` — stubs for INGEST-02 (Redis NX idempotency)
- [ ] `fastapi/tests/test_extraction.py` — stubs for INGEST-03 (Gemini mock extraction)
- [ ] `fastapi/tests/test_voice_adapter.py` — stubs for INGEST-04 (audio transcription mock)
- [ ] `fastapi/tests/test_profile_upsert.py` — stubs for INGEST-05 (PostgreSQL upsert)
- [ ] `fastapi/tests/conftest.py` — shared fixtures (async test client, Redis mock, DB session)
- [ ] `fastapi/db/models.py` — CustomerProfile + FailedExtraction ORM models
- [ ] `fastapi/db/migrations/` — Alembic async setup (`alembic init --template async`)
- [ ] `fastapi/celery_app.py` — Celery instance with Redis broker configuration

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Langflow flow execution with real Gemini | INGEST-03 | Requires running Langflow + Gemini API key | 1. Start docker-compose stack 2. Create flow in Langflow UI 3. POST test payload to webhook endpoint 4. Verify profile row in PostgreSQL |
| Real Chatwoot webhook delivery | INGEST-01 | Requires running Chatwoot instance | 1. Configure Chatwoot webhook URL 2. Send test message 3. Verify HMAC passes and task enqueued |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
