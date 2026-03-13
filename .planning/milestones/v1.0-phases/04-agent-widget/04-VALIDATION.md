---
phase: 4
slug: agent-widget
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-12
---

# Phase 4 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Vitest ^3.x + @testing-library/react |
| **Config file** | `widget/vitest.config.mts` — Wave 0 creation required |
| **Quick run command** | `pnpm --filter widget test --run` |
| **Full suite command** | `pnpm --filter widget test --run --reporter=verbose` |
| **Estimated runtime** | ~5 seconds |

---

## Sampling Rate

- **After every task commit:** Run `pnpm --filter widget test --run`
- **After every plan wave:** Run `pnpm --filter widget test --run --reporter=verbose`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 5 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 04-01-01 | 01 | 1 | WIDGET-01 | unit | `pnpm --filter widget test --run useAssistStream` | ❌ W0 | ⬜ pending |
| 04-01-02 | 01 | 1 | WIDGET-01 | unit | `pnpm --filter widget test --run useAssistStream` | ❌ W0 | ⬜ pending |
| 04-01-03 | 01 | 1 | WIDGET-02 | unit | `pnpm --filter widget test --run AssistPanel` | ❌ W0 | ⬜ pending |
| 04-01-04 | 01 | 1 | WIDGET-02 | unit | `pnpm --filter widget test --run AssistPanel` | ❌ W0 | ⬜ pending |
| 04-01-05 | 01 | 1 | WIDGET-02 | unit | `pnpm --filter widget test --run useAssistStream` | ❌ W0 | ⬜ pending |
| 04-01-06 | 01 | 1 | WIDGET-02 | unit | `pnpm --filter widget test --run SuggestedResponses` | ❌ W0 | ⬜ pending |
| 04-02-01 | 02 | 2 | WIDGET-03 | unit | `pnpm --filter widget test --run DegradedBanner` | ❌ W0 | ⬜ pending |
| 04-02-02 | 02 | 2 | WIDGET-03 | unit | `pnpm --filter widget test --run DegradedBanner` | ❌ W0 | ⬜ pending |
| 04-02-03 | 02 | 2 | WIDGET-03 | unit | `pnpm --filter widget test --run DegradedBanner` | ❌ W0 | ⬜ pending |
| 04-02-04 | 02 | 2 | WIDGET-03 | unit | `pnpm --filter widget test --run useAssistStream` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `widget/vitest.config.mts` — Vitest configuration
- [ ] `widget/__tests__/useAssistStream.test.ts` — covers WIDGET-01, WIDGET-02, WIDGET-03
- [ ] `widget/__tests__/AssistPanel.test.tsx` — covers WIDGET-02 render/skeleton behavior
- [ ] `widget/__tests__/DegradedBanner.test.tsx` — covers WIDGET-03
- [ ] `widget/__tests__/SuggestedResponses.test.tsx` — covers WIDGET-02 copy interaction
- [ ] Framework install: `pnpm add -D vitest @vitejs/plugin-react jsdom @testing-library/react @testing-library/dom vite-tsconfig-paths`

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Chatwoot iframe embeds widget without setup | WIDGET-01 | Requires running Chatwoot with Dashboard App configured | 1. Enable Dashboard App in Chatwoot Admin 2. Set URL to `http://localhost/widget/` 3. Open a conversation 4. Verify sidebar shows assist panel |
| Copy-to-clipboard in cross-origin iframe | WIDGET-02 | Clipboard API behavior varies by browser in iframe context | 1. Click suggested response card 2. Paste in Chatwoot composer 3. Verify text matches |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
