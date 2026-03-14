---
phase: 15
slug: pub-sub-migration
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-14
---

# Phase 15 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x + pytest-asyncio 0.25.x |
| **Config file** | `fastapi/pyproject.toml` (`[tool.pytest.ini_options]`, `asyncio_mode = "auto"`) |
| **Quick run command** | `cd fastapi && uv run pytest tests/test_sse_hub.py tests/test_assist_task.py tests/test_assist_router_sse.py tests/test_webhook_receiver.py -x -v` |
| **Full suite command** | `cd fastapi && uv run pytest tests/ -x -v` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `cd fastapi && uv run pytest tests/test_sse_hub.py tests/test_assist_task.py tests/test_assist_router_sse.py tests/test_webhook_receiver.py -x -v`
- **After every plan wave:** Run `cd fastapi && uv run pytest tests/ -x -v`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 15-01-01 | 01 | 1 | PUBSUB-02 | unit | `cd fastapi && uv run pytest tests/test_pg_listener.py -x -v` | ❌ W0 | ⬜ pending |
| 15-01-02 | 01 | 1 | PUBSUB-01 | unit | `cd fastapi && uv run pytest tests/test_assist_task.py -x -v` | ✅ rewrite | ⬜ pending |
| 15-02-01 | 02 | 2 | PUBSUB-02 | unit | `cd fastapi && uv run pytest tests/test_sse_hub.py -x -v` | ✅ rewrite | ⬜ pending |
| 15-02-02 | 02 | 2 | PUBSUB-01 | unit | `cd fastapi && uv run pytest tests/test_webhook_receiver.py -x -v` | ✅ rewrite | ⬜ pending |
| 15-02-03 | 02 | 2 | PUBSUB-01+02 | static | `grep -n "redis" fastapi/services/sse_hub.py` exits 1 | manual | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `fastapi/tests/test_pg_listener.py` — stubs for PUBSUB-02 fan-out, subscribe/unsubscribe, dispatch callback
- [ ] `fastapi/tests/test_assist_task.py` — add `test_generate_assist_inserts_notification` for PUBSUB-01

*Existing test files `test_sse_hub.py`, `test_assist_task.py`, `test_assist_router_sse.py`, `test_webhook_receiver.py` require full rewrites to remove Redis mock patterns.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Zero Redis imports in `services/sse_hub.py` | PUBSUB-01+02 | Static analysis check | `grep -n "redis" fastapi/services/sse_hub.py` should exit with code 1 (no matches) |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
