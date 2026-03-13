---
phase: 6
slug: project-proposal
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-13
---

# Phase 6 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Shell smoke tests + manual human review |
| **Config file** | none — Wave 0 creates directories and installs marp-cli |
| **Quick run command** | `test -f proposal/proposal.pdf && echo OK` |
| **Full suite command** | `bash proposal/tests/smoke-test.sh` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `test -f proposal/proposal.pdf && echo OK`
- **After every plan wave:** Run `bash proposal/tests/smoke-test.sh`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 06-01-01 | 01 | 1 | PROP-01 | smoke | `test -f proposal/proposal.md && echo OK` | ❌ W0 | ⬜ pending |
| 06-01-02 | 01 | 1 | PROP-04 | smoke | `for f in proposal/diagrams/*.mmd; do mmdc -i "$f" -o /tmp/test.svg; done` | ❌ W0 | ⬜ pending |
| 06-02-01 | 02 | 2 | PROP-02 | content | `grep -q "Hetzner" proposal/proposal.md && grep -q "Anthropic" proposal/proposal.md` | ❌ W0 | ⬜ pending |
| 06-02-02 | 02 | 2 | PROP-06 | content | `grep -c "Cost" proposal/proposal.md` | ❌ W0 | ⬜ pending |
| 06-03-01 | 03 | 2 | PROP-04 | smoke | `test -f proposal/img/architecture.svg && echo OK` | ❌ W0 | ⬜ pending |
| 06-03-02 | 03 | 2 | PROP-05 | manual | Visual inspection of gantt.svg | N/A | ⬜ pending |
| 06-04-01 | 04 | 3 | PROP-01 | smoke | `marp proposal/proposal.md --pdf --allow-local-files -o /tmp/test.pdf` | ❌ W0 | ⬜ pending |
| 06-04-02 | 04 | 3 | PROP-01 | smoke | `marp proposal/proposal.md -o /tmp/test.html` | ❌ W0 | ⬜ pending |
| 06-04-03 | 04 | 3 | PROP-08 | manual | Human reads and approves proposal | N/A | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `proposal/diagrams/` — directory for Mermaid .mmd sources
- [ ] `proposal/img/` — directory for rendered SVG outputs
- [ ] `proposal/tests/smoke-test.sh` — shell smoke test script
- [ ] `pnpm add -g @marp-team/marp-cli` — marp not yet in PATH
- [ ] Verify `mmdc` functional: `mmdc --version` (confirmed 11.12.0)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Executive summary quality | PROP-02 | Content quality not automatable | Read slides 3-5, verify clear problem/solution framing |
| Feature overview accuracy | PROP-03 | Semantic accuracy requires human | Verify feature descriptions match implemented system |
| Gantt timeline realism | PROP-05 | Schedule reasonableness is subjective | Review timeline against team capacity |
| Human stakeholder approval | PROP-08 | Requires human decision | Present PDF + HTML to stakeholders for sign-off |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
