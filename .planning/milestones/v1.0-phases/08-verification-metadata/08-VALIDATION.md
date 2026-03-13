---
phase: 8
slug: verification-metadata
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-13
---

# Phase 8 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Vitest 4.1.0 + @testing-library/react 16.3.2 |
| **Config file** | `widget/vitest.config.mts` |
| **Quick run command** | `cd widget && pnpm test --run` |
| **Full suite command** | `cd widget && pnpm test --run --reporter=verbose` |
| **Estimated runtime** | ~1 second |

---

## Sampling Rate

- **After every task commit:** Run `cd widget && pnpm test --run`
- **After every plan wave:** Run `cd widget && pnpm test --run --reporter=verbose`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 2 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 08-01-01 | 01 | 1 | WIDGET-01 | unit | `cd widget && pnpm test --run useAssistStream` | ✅ | ⬜ pending |
| 08-01-02 | 01 | 1 | WIDGET-02 | unit | `cd widget && pnpm test --run AssistPanel` | ✅ | ⬜ pending |
| 08-01-03 | 01 | 1 | WIDGET-03 | unit | `cd widget && pnpm test --run DegradedBanner` | ✅ | ⬜ pending |
| 08-01-04 | 01 | 1 | INGEST-04 | doc-only | N/A — metadata fix | ✅ | ⬜ pending |
| 08-01-05 | 01 | 1 | ALL | audit | `cd widget && pnpm test --run` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

Existing infrastructure covers all phase requirements. All 5 test files exist and 33/33 tests pass as of 2026-03-13.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Chatwoot iframe renders widget without "Loading Dashboard App..." spinner | WIDGET-01 | Requires live Chatwoot stack with Dashboard App enabled | 1. Start full docker-compose stack 2. Open Chatwoot agent workspace 3. Navigate to a conversation 4. Verify widget panel loads in sidebar |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 2s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
