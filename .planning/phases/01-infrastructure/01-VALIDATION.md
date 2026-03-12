---
phase: 1
slug: infrastructure
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-12
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x + httpx (async test client) |
| **Config file** | None — Wave 0 creates `pyproject.toml [tool.pytest]` in fastapi/ |
| **Quick run command** | `docker compose exec fastapi pytest tests/ -x -q` |
| **Full suite command** | `docker compose exec fastapi pytest tests/ -v` |
| **Estimated runtime** | ~10 seconds |

---

## Sampling Rate

- **After every task commit:** Run `docker compose exec fastapi pytest tests/ -x -q`
- **After every plan wave:** Run `docker compose exec fastapi pytest tests/ -v`
- **Before `/gsd:verify-work`:** Full suite must be green + manual spike acceptance criteria all pass
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 01-01-01 | 01 | 1 | INFRA-01 | smoke | `docker compose ps --format json` health check parse | ❌ W0 | ⬜ pending |
| 01-01-02 | 01 | 1 | INFRA-01 | unit | `docker compose exec fastapi pytest tests/test_health.py -x` | ❌ W0 | ⬜ pending |
| 01-02-01 | 02 | 1 | INFRA-03 | smoke | `curl -s -o /dev/null -w "%{http_code}" http://langflow:7860/api/v1/flows` (from inside network) | ❌ W0 | ⬜ pending |
| 01-02-02 | 02 | 1 | INFRA-03 | manual | `curl http://localhost:7860` must fail with connection refused | manual-only | ⬜ pending |
| 01-03-01 | 03 | 2 | INFRA-02 | unit | `docker compose exec fastapi pytest tests/test_spike.py -x` | ❌ W0 | ⬜ pending |
| 01-03-02 | 03 | 2 | INFRA-02 | unit | `docker compose exec fastapi pytest tests/test_spike.py::test_spike_html_contains_listener -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `fastapi/tests/__init__.py` — package init
- [ ] `fastapi/tests/test_health.py` — covers INFRA-01 FastAPI health endpoint
- [ ] `fastapi/tests/test_spike.py` — covers INFRA-02 spike page content and postMessage listener
- [ ] `fastapi/tests/conftest.py` — shared FastAPI test client fixture (httpx AsyncClient)
- [ ] `pyproject.toml [tool.pytest]` in fastapi/ — test runner config
- [ ] Framework install: `uv add pytest httpx` in fastapi/ Dockerfile/requirements

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Langflow port not reachable from host | INFRA-03 | Requires host-level network access test | Run `curl http://localhost:7860` — must get connection refused |
| postMessage received from Chatwoot | INFRA-02 | Requires browser with Chatwoot loaded | Open Chatwoot agent panel, load Dashboard App, check browser console for appContext log |
| Iframe resizes correctly | INFRA-02 | Requires visual browser inspection | Verify sidebar iframe has no scrollbars/overflow in Chatwoot agent panel |
| Context injection proven | INFRA-02 | Requires live Chatwoot conversation | Open conversation, verify spike page displays conversation/contact data from postMessage |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
