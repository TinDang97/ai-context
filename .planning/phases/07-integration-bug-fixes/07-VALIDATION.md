---
phase: 7
slug: integration-bug-fixes
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-13
---

# Phase 7 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.3+ with pytest-asyncio 0.25+ |
| **Config file** | `fastapi/pyproject.toml` — `asyncio_mode = "auto"` |
| **Quick run command** | `cd fastapi && uv run pytest tests/test_assist_router.py -x -q` |
| **Full suite command** | `cd fastapi && uv run pytest -x -q` |
| **Estimated runtime** | ~10 seconds |

---

## Sampling Rate

- **After every task commit:** Run `cd fastapi && uv run pytest tests/test_assist_router.py -x -q`
- **After every plan wave:** Run `cd fastapi && uv run pytest -x -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 10 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 07-01-01 | 01 | 0 | ASSIST-01 | unit | `cd fastapi && uv run pytest tests/test_assist_router.py::test_context_card_resolves_contact_id -x` | ❌ W0 | ⬜ pending |
| 07-01-02 | 01 | 0 | ASSIST-01 | unit | `cd fastapi && uv run pytest tests/test_assist_router.py::test_context_card_fallback_no_meta -x` | ❌ W0 | ⬜ pending |
| 07-01-03 | 01 | 0 | ASSIST-01 (infra) | unit (config parse) | `cd fastapi && uv run pytest tests/test_infrastructure.py::test_nginx_webhook_location -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `fastapi/tests/test_assist_router.py` — add `test_context_card_resolves_contact_id` and `test_context_card_fallback_no_meta` stubs; update existing tests with `fake_redis.hget = AsyncMock(return_value=None)`
- [ ] `fastapi/tests/test_infrastructure.py` — add `test_nginx_webhook_location` that parses `nginx/nginx.conf` and asserts `/api/v1/webhooks/` block proxies to `http://fastapi_app`

*Existing infrastructure covers framework and fixtures — no new packages needed.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Webhook POST via Nginx port 80 reaches FastAPI | ASSIST-01 | Requires running Docker Compose stack | 1. `docker compose up -d` 2. `curl -X POST http://localhost/api/v1/webhooks/chatwoot -H 'Content-Type: application/json' -d '{}'` 3. Verify 200/422 from FastAPI (not 404/Rails error) |
| Real conversation shows customer name in widget | ASSIST-01 | Requires Chatwoot + widget E2E | 1. Open widget, start conversation 2. Check context card in agent panel 3. Verify customer name is not "Unknown" |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
