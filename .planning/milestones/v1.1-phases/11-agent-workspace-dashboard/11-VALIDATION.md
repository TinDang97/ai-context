---
phase: 11
slug: agent-workspace-dashboard
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-13
---

# Phase 11 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework — FastAPI** | pytest + pytest-asyncio + httpx + fakeredis |
| **Framework — Next.js** | vitest 4 + @testing-library/react + jsdom |
| **Config file — FastAPI** | `fastapi/pytest.ini` or `pyproject.toml` (existing) |
| **Config file — Next.js** | `widget/vitest.config.mts` (existing) |
| **Quick run — FastAPI** | `cd fastapi && uv run pytest tests/test_conversations_router.py -x` |
| **Quick run — Next.js** | `cd widget && pnpm test` |
| **Full suite — FastAPI** | `cd fastapi && uv run pytest` |
| **Full suite — Next.js** | `cd widget && pnpm test` |
| **Estimated runtime** | ~15 seconds (both suites) |

---

## Sampling Rate

- **After every task commit:** Run `cd widget && pnpm test` and `cd fastapi && uv run pytest tests/ -x -q`
- **After every plan wave:** Run full suite in both widget and fastapi
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 11-01-01 | 01 | 1 | DASH-01 | unit | `cd fastapi && uv run pytest tests/test_conversations_router.py -x` | ❌ W0 | ⬜ pending |
| 11-01-02 | 01 | 1 | DASH-01 | unit | `cd widget && pnpm test` | ❌ W0 | ⬜ pending |
| 11-02-01 | 02 | 1 | DASH-02 | unit | `cd widget && pnpm test` | ❌ W0 | ⬜ pending |
| 11-02-02 | 02 | 1 | DASH-02 | unit | `cd widget && pnpm test` | ❌ W0 | ⬜ pending |
| 11-03-01 | 03 | 1 | DASH-04 | unit | `cd widget && pnpm test` | ❌ W0 | ⬜ pending |
| 11-04-01 | 04 | 2 | DASH-05 | unit | `cd widget && pnpm test` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `fastapi/tests/test_conversations_router.py` — stubs for DASH-01 (GET /api/v1/conversations)
- [ ] `widget/__tests__/ConversationList.test.tsx` — stubs for DASH-01 (UI)
- [ ] `widget/__tests__/DashboardPage.test.tsx` — stubs for DASH-02 (two-pane layout)
- [ ] `widget/__tests__/NavBar.test.tsx` — stubs for DASH-04 (view toggle)
- [ ] `widget/__tests__/useAssistStream.controlled.test.ts` — stubs for DASH-02 (controlled prop mode)

*Existing `DegradedBanner.test.tsx` and `useAssistStream.test.ts` already cover DASH-05 stale/degraded paths — no new test file needed.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Dashboard loads at `/dashboard` in browser | DASH-01 | E2E route requires running app + nginx | Start docker-compose, navigate to `/dashboard`, verify page renders |
| `/widget` iframe route still works after basePath removal | DASH-02 | Requires Chatwoot iframe integration | Load `/widget` in Chatwoot iframe, verify postMessage flow still works |
| SSE reconnect after conversation switch | DASH-05 | Race condition timing hard to unit test | Select conv A, quickly switch to conv B, verify panel shows B's data |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
