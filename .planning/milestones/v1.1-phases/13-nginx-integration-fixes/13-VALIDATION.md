---
phase: 13
slug: nginx-integration-fixes
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-14
---

# Phase 13 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.3+ with pytest-asyncio 0.25+ |
| **Config file** | `fastapi/pyproject.toml` (`[tool.pytest.ini_options]`) |
| **Quick run command** | `cd fastapi && uv run pytest tests/test_assist_router.py tests/test_sse_hub.py tests/test_assist_task.py -x` |
| **Full suite command** | `cd fastapi && uv run pytest` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `cd fastapi && uv run pytest tests/test_assist_router.py tests/test_sse_hub.py tests/test_assist_task.py -x`
- **After every plan wave:** Run `cd fastapi && uv run pytest`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 13-01-01 | 01 | 1 | DASH-03 | smoke/manual | `curl http://localhost/api/v1/analytics` | N/A (manual) | ⬜ pending |
| 13-01-02 | 01 | 1 | DASH-03 | unit | `cd fastapi && uv run pytest tests/test_assist_router.py -x` | ❌ W0 | ⬜ pending |
| 13-01-03 | 01 | 1 | DASH-03 | unit | `cd fastapi && uv run pytest tests/test_assist_task.py -x` | ❌ W0 | ⬜ pending |
| 13-01-04 | 01 | 1 | DASH-03 | unit | `cd fastapi && uv run pytest tests/test_sse_hub.py -x` | ❌ W0 | ⬜ pending |
| 13-01-05 | 01 | 1 | DASH-03 | static check | `grep "dashboard" scripts/smoke-test-stack.sh` | ✅ after fix | ⬜ pending |
| 13-01-06 | 01 | 1 | DASH-03 | static check | `ls fastapi.env` returns error | ✅ after deletion | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `fastapi/tests/test_assist_router.py` — add `test_context_card_accepts_string_conversation_id` and `test_stream_accepts_string_conversation_id`
- [ ] `fastapi/tests/test_sse_hub.py` — add `test_assist_event_generator_accepts_string_id`
- [ ] `fastapi/tests/test_assist_task.py` — add `test_generate_assist_accepts_string_id`

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| nginx proxies `/api/v1/analytics` to aictx_app | DASH-03 | Requires running Docker stack | `curl http://localhost/api/v1/analytics` returns 200 (not Chatwoot HTML) |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
