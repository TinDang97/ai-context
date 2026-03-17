---
phase: 22
slug: real-time-langflow-assist-dashboard-with-live-webhook-sync
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-17
---

# Phase 22 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x (backend), vitest / tsc (frontend) |
| **Config file** | fastapi/pyproject.toml, widget/tsconfig.json |
| **Quick run command** | `cd fastapi && uv run pytest tests/test_langflow_client.py tests/test_sse_hub.py tests/test_webhook_adapter.py -x -v` |
| **Full suite command** | `cd fastapi && uv run pytest --tb=short -q && cd ../widget && pnpm tsc --noEmit` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `cd fastapi && uv run pytest tests/test_langflow_client.py tests/test_sse_hub.py tests/test_webhook_adapter.py -x -v`
- **After every plan wave:** Run `cd fastapi && uv run pytest --tb=short -q && cd ../widget && pnpm tsc --noEmit`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 22-01-01 | 01 | 1 | PIPE-01 | unit | `pytest tests/test_webhook_adapter.py -k iso` | ❌ W0 | ⬜ pending |
| 22-01-02 | 01 | 1 | PIPE-02 | unit | `pytest tests/test_hmac_verifier.py -k optional` | ❌ W0 | ⬜ pending |
| 22-01-03 | 01 | 1 | PIPE-03 | unit | `pytest tests/test_langflow_client.py -k normalize` | ❌ W0 | ⬜ pending |
| 22-01-04 | 01 | 1 | PIPE-04 | unit | `pytest tests/test_langflow_client.py -k coerce` | ❌ W0 | ⬜ pending |
| 22-01-05 | 01 | 1 | SSE-01 | unit | `pytest tests/test_sse_hub.py -k initial_connect` | ✅ | ⬜ pending |
| 22-01-06 | 01 | 1 | SSE-02 | unit | `pytest tests/test_sse_hub.py -k fallback` | ❌ W0 | ⬜ pending |
| 22-01-07 | 01 | 1 | SSE-03 | unit | `pytest tests/test_sse_hub.py -k error_skip` | ❌ W0 | ⬜ pending |
| 22-01-08 | 01 | 1 | DASH-01 | unit | `pytest tests/test_assist_router.py -k refresh` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_langflow_client.py` — new file for _normalize_keys, _coerce_enum, x-api-key, summary alias
- [ ] `tests/test_webhook_adapter.py` — add ISO 8601 timestamp tests
- [ ] `tests/test_hmac_verifier.py` — add optional header tests
- [ ] `tests/test_sse_hub.py` — add notification fallback + error skip tests
- [ ] `tests/test_assist_router.py` — add refresh endpoint tests

*Existing infrastructure covers framework setup.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Langflow flow execution | PIPE-05 | Requires running Langflow container | Send webhook, verify worker logs show Langflow call |
| Dashboard refresh button | DASH-02 | Requires browser interaction | Open dashboard, click refresh, verify spinner + update |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
