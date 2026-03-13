---
phase: 3
slug: agent-assist-pipeline
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-12
---

# Phase 3 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.3.0 + pytest-asyncio 0.25.0 |
| **Config file** | `fastapi/pyproject.toml` (`asyncio_mode = "auto"`) |
| **Quick run command** | `cd fastapi && uv run pytest tests/test_assist_service.py tests/test_sse_hub.py tests/test_assist_task.py tests/test_assist_router.py -x` |
| **Full suite command** | `cd fastapi && uv run pytest tests/ -x` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `cd fastapi && uv run pytest tests/test_assist_service.py tests/test_sse_hub.py tests/test_assist_task.py tests/test_assist_router.py -x`
- **After every plan wave:** Run `cd fastapi && uv run pytest tests/ -x`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 03-01-01 | 01 | 1 | ASSIST-01 | unit | `pytest tests/test_assist_router.py::test_context_card_fields -x` | ❌ W0 | ⬜ pending |
| 03-01-02 | 01 | 1 | ASSIST-01 | unit | `pytest tests/test_assist_service.py::test_infer_tier -x` | ❌ W0 | ⬜ pending |
| 03-01-03 | 01 | 1 | ASSIST-02 | unit | `pytest tests/test_assist_service.py::test_sentiment_shape -x` | ❌ W0 | ⬜ pending |
| 03-01-04 | 01 | 1 | ASSIST-03 | unit | `pytest tests/test_assist_service.py::test_exactly_three_suggestions -x` | ❌ W0 | ⬜ pending |
| 03-01-05 | 01 | 1 | ASSIST-04 | unit | `pytest tests/test_assist_service.py::test_actions_count_range -x` | ❌ W0 | ⬜ pending |
| 03-01-06 | 01 | 1 | ASSIST-05 | unit | `pytest tests/test_assist_service.py::test_progressive_summary -x` | ❌ W0 | ⬜ pending |
| 03-02-01 | 02 | 1 | All | unit | `pytest tests/test_sse_hub.py::test_sse_yields_on_publish -x` | ❌ W0 | ⬜ pending |
| 03-02-02 | 02 | 1 | All | unit | `pytest tests/test_sse_hub.py::test_sse_cleanup_on_disconnect -x` | ❌ W0 | ⬜ pending |
| 03-02-03 | 02 | 1 | All | unit | `pytest tests/test_assist_task.py::test_generate_assist_dispatched -x` | ❌ W0 | ⬜ pending |
| 03-03-01 | 03 | 2 | All | integration | `pytest tests/test_latency.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `fastapi/tests/test_assist_service.py` — stubs for ASSIST-01 (tier), ASSIST-02 (sentiment), ASSIST-03 (suggestions), ASSIST-04 (actions), ASSIST-05 (summary)
- [ ] `fastapi/tests/test_sse_hub.py` — SSE pub/sub yield + disconnect cleanup (fakeredis)
- [ ] `fastapi/tests/test_assist_task.py` — Celery dispatch from webhook
- [ ] `fastapi/tests/test_assist_router.py` — REST context card endpoint (cache miss + hit)
- [ ] `fastapi/tests/test_latency.py` — p95 < 3s integration test (Plan 03-03)
- [ ] Framework install: `uv add anthropic>=0.84.0 sse-starlette>=3.3.2 langfuse>=3.14.5`

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| SSE events visible in browser DevTools | All | Requires real browser SSE connection | Open DevTools → Network → EventStream tab; verify heartbeat + assist_update events arrive |
| Langflow Flow C produces valid structured output | ASSIST-02,03,04,05 | Requires live Langflow + Claude | Trigger assist via Chatwoot incoming message; verify Langfuse trace shows valid AssistResponse |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
