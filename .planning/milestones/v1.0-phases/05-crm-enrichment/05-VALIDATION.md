---
phase: 5
slug: crm-enrichment
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-13
---

# Phase 5 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.3+ with pytest-asyncio |
| **Config file** | `fastapi/pyproject.toml` — `[tool.pytest.ini_options]` asyncio_mode = "auto" |
| **Quick run command** | `cd fastapi && uv run pytest tests/test_crm_client.py tests/test_crm_task.py -x` |
| **Full suite command** | `cd fastapi && uv run pytest tests/ -x` |
| **Estimated runtime** | ~10 seconds |

---

## Sampling Rate

- **After every task commit:** Run `cd fastapi && uv run pytest tests/test_crm_client.py tests/test_crm_task.py -x`
- **After every plan wave:** Run `cd fastapi && uv run pytest tests/ -x`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 05-01-01 | 01 | 0 | CRM-01 | unit | `uv run pytest tests/test_crm_client.py -x` | ❌ W0 | ⬜ pending |
| 05-01-02 | 01 | 1 | CRM-01 | unit | `uv run pytest tests/test_crm_client.py::test_patch_twenty_person -x` | ❌ W0 | ⬜ pending |
| 05-01-03 | 01 | 1 | CRM-01 | unit | `uv run pytest tests/test_crm_task.py::test_enrich_crm_contact_success -x` | ❌ W0 | ⬜ pending |
| 05-01-04 | 01 | 1 | CRM-01 | unit | `uv run pytest tests/test_crm_task.py::test_enrich_crm_contact_no_person -x` | ❌ W0 | ⬜ pending |
| 05-02-01 | 02 | 1 | CRM-02 | unit | `uv run pytest tests/test_crm_client.py::test_patch_includes_conversation_url -x` | ❌ W0 | ⬜ pending |
| 05-02-02 | 02 | 1 | CRM-02 | unit | `uv run pytest tests/test_crm_client.py::test_conversation_url_format -x` | ❌ W0 | ⬜ pending |
| 05-03-01 | 01 | 1 | CRM-03 | unit | `uv run pytest tests/test_crm_task.py::test_crm_queue_name -x` | ❌ W0 | ⬜ pending |
| 05-03-02 | 01 | 1 | CRM-03 | unit | `uv run pytest tests/test_crm_task.py::test_idempotent_on_retry -x` | ❌ W0 | ⬜ pending |
| 05-03-03 | 01 | 1 | CRM-03 | unit | `uv run pytest tests/test_crm_task.py::test_no_api_key_skips -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `fastapi/tests/test_crm_client.py` — stubs for CRM-01, CRM-02 (mock httpx responses)
- [ ] `fastapi/tests/test_crm_task.py` — stubs for CRM-01, CRM-03 (mock crm_client, fakeredis)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Custom fields visible in Twenty CRM UI | CRM-01 | Requires running Twenty instance with UI | 1. Run provision script 2. Open Twenty UI 3. Navigate to a Person record 4. Verify custom fields appear |
| CRM worker doesn't block assist pipeline under load | CRM-03 | Requires concurrent load testing | 1. Start all workers 2. Send 10+ concurrent webhook events 3. Verify assist responses arrive within SLA |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
