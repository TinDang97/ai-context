---
phase: 10
slug: generic-webhook-langflow-integration
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-13
---

# Phase 10 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.3+ with pytest-asyncio (existing) |
| **Config file** | `fastapi/pyproject.toml` (`asyncio_mode = "auto"`) |
| **Quick run command** | `docker compose exec aictx pytest tests/test_webhook_ingest.py tests/test_langflow_callback.py -x -q` |
| **Full suite command** | `docker compose exec aictx pytest tests/ -x -q` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `docker compose exec aictx pytest tests/test_webhook_ingest.py tests/test_langflow_callback.py -x -q`
- **After every plan wave:** Run `docker compose exec aictx pytest tests/ -x -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 10-01-01 | 01 | 1 | RENAME-03 | unit | `pytest tests/test_models.py::test_failed_extraction_text_conversation_id -x` | Partial | ⬜ pending |
| 10-01-02 | 01 | 1 | RENAME-03 | unit | `pytest tests/test_extraction.py -x -q` | ✅ | ⬜ pending |
| 10-02-01 | 02 | 2 | HOOK-01 | unit | `pytest tests/test_webhook_schema.py -x` | ❌ W0 | ⬜ pending |
| 10-02-02 | 02 | 2 | HOOK-02 | unit | `pytest tests/test_webhook_ingest.py -x` | ❌ W0 | ⬜ pending |
| 10-02-03 | 02 | 2 | HOOK-02 | unit | `pytest tests/test_webhook_ingest.py::test_duplicate_event_dropped -x` | ❌ W0 | ⬜ pending |
| 10-02-04 | 02 | 2 | HOOK-03 | unit | `pytest tests/test_webhook_adapter.py -x` | ❌ W0 | ⬜ pending |
| 10-02-05 | 02 | 2 | HOOK-03 | unit | `pytest tests/test_webhook_adapter.py::test_resolution_event -x` | ❌ W0 | ⬜ pending |
| 10-03-01 | 03 | 3 | HOOK-04 | unit | `pytest tests/test_langflow_trigger.py -x` | ❌ W0 | ⬜ pending |
| 10-03-02 | 03 | 3 | HOOK-05 | unit | `pytest tests/test_langflow_callback.py::test_valid_callback -x` | ❌ W0 | ⬜ pending |
| 10-03-03 | 03 | 3 | HOOK-06 | unit | `pytest tests/test_langflow_callback.py::test_invalid_token_401 -x` | ❌ W0 | ⬜ pending |
| 10-03-04 | 03 | 3 | HOOK-06 | unit | `pytest tests/test_langflow_callback.py::test_missing_auth_403 -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `fastapi/tests/test_webhook_schema.py` — stubs for HOOK-01 (GenericWebhookEvent validation)
- [ ] `fastapi/tests/test_webhook_ingest.py` — stubs for HOOK-02 (ingest endpoint dispatch + dedup)
- [ ] `fastapi/tests/test_webhook_adapter.py` — stubs for HOOK-03 (Chatwoot adapter)
- [ ] `fastapi/tests/test_langflow_trigger.py` — stubs for HOOK-04 (trigger task HTTP mock)
- [ ] `fastapi/tests/test_langflow_callback.py` — stubs for HOOK-05 + HOOK-06 (callback + auth)
- [ ] Alembic initialization: `cd fastapi && uv run alembic init db/migrations`
- [ ] New env vars in `aictx.env.example`: `LANGFLOW_WEBHOOK_FLOW_ID`, `LANGFLOW_CALLBACK_SECRET`, `AICTX_CALLBACK_URL`

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Langflow round-trip with real flow | HOOK-04/05 | Requires running Langflow instance with configured flow | 1. Start Langflow with a test flow 2. POST to `/api/v1/webhooks/ingest` 3. Verify callback received at `/api/v1/langflow/callback` 4. Check profile upsert or Redis publish |
| Callback body format validation | HOOK-05 | Depends on Langflow flow design (unknown format) | Inspect actual POST body from Langflow API Request component |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
