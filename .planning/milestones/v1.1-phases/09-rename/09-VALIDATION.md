---
phase: 9
slug: rename
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-13
---

# Phase 9 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (existing, inside `fastapi/` container) |
| **Config file** | `fastapi/pyproject.toml` |
| **Quick run command** | `docker compose exec aictx pytest tests/test_infrastructure.py -x -q` |
| **Full suite command** | `docker compose exec aictx pytest tests/ -x -q` |
| **Estimated runtime** | ~10 seconds |

---

## Sampling Rate

- **After every task commit:** Run `docker compose exec aictx pytest tests/test_infrastructure.py -x -q`
- **After every plan wave:** Run `docker compose exec aictx pytest tests/ -x -q`
- **Before `/gsd:verify-work`:** Full suite must be green + `curl http://localhost/health` 200 + grep zero hits
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 09-01-01 | 01 | 1 | RENAME-01 | unit (config parse) | `docker compose exec aictx pytest tests/test_infrastructure.py -x -q` | Yes (needs assertion update) | ⬜ pending |
| 09-01-02 | 01 | 1 | RENAME-02 | smoke (grep gate) | `grep -r "fastapi\|widget" docker-compose.yml nginx/nginx.conf Makefile scripts/smoke-test-stack.sh` | N/A — grep command | ⬜ pending |
| 09-01-03 | 01 | 1 | RENAME-01 + RENAME-02 | smoke (e2e) | `curl http://localhost/health` returns 200 | N/A — runtime check | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

*Existing infrastructure covers all phase requirements.* No new test files or frameworks needed — only update the assertion string in `fastapi/tests/test_infrastructure.py`.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| `fastapi.env` → `aictx.env` rename on disk | RENAME-02 | Gitignored file, operator action | Verify `ls aictx.env` exists and `ls fastapi.env` does not |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
