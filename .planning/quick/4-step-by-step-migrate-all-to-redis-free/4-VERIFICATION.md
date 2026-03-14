---
phase: quick-4
verified: 2026-03-14T05:00:00Z
status: passed
score: 5/5 must-haves verified
re_verification: false
---

# Quick Task 4: Step-by-Step Redis Elimination Migration Plan Verification

**Task Goal:** Create a step-by-step migration plan document to eliminate Redis entirely from the project, replacing all Redis usage with PostgreSQL-only alternatives.
**Verified:** 2026-03-14T05:00:00Z
**Status:** passed
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| #  | Truth                                                                                           | Status     | Evidence                                                                                                               |
|----|-------------------------------------------------------------------------------------------------|------------|------------------------------------------------------------------------------------------------------------------------|
| 1  | Migration plan covers all 8 Redis usage areas with PostgreSQL replacement strategy              | VERIFIED   | Redis Usage Inventory table (lines 83–92) explicitly lists all 8 areas with key patterns, files, and replacements      |
| 2  | Each migration step is independently committable and testable                                   | VERIFIED   | 82 structural sections counted (Objective, Why this order, Files, Impl, Tests, Verification, Rollback, Commit message) |
| 3  | System remains functional at every step boundary (no big-bang cutover)                         | VERIFIED   | Guiding Principles §1–2 and Risk Mitigation confirm steps 1–6 are purely additive, Redis runs alongside PostgreSQL     |
| 4  | Step ordering respects dependency graph (shared infrastructure first, consumers last)           | VERIFIED   | Dependency graph (lines 96–140) confirmed accurate: ingest.py uses both conv:buffer and conv:timer, validating ordering|
| 5  | Celery-to-Procrastinate migration is sequenced after data store migrations                      | VERIFIED   | Step 7 header states "MUST run after ALL of Steps 1–6" (lines 979–980); sub-steps 7a→7b→7c→7d are sequential          |

**Score:** 5/5 truths verified

---

### Required Artifacts

| Artifact                                                                              | Expected                                 | Status     | Details                                                               |
|---------------------------------------------------------------------------------------|------------------------------------------|------------|-----------------------------------------------------------------------|
| `.planning/quick/4-step-by-step-migrate-all-to-redis-free/MIGRATION-PLAN.md`         | Complete step-by-step Redis elimination plan, min 300 lines | VERIFIED | 1351 lines, committed as `76f9c08` |

---

### Key Link Verification

| From                              | To                                     | Via                                          | Status  | Details                                                                                                       |
|-----------------------------------|----------------------------------------|----------------------------------------------|---------|---------------------------------------------------------------------------------------------------------------|
| MIGRATION-PLAN.md step ordering   | actual file dependencies in fastapi/   | dependency analysis of imports/Redis key sharing | VERIFIED | `tasks/ingest.py` confirmed to use both `conv:buffer:*` (Step 1) and `conv:timer:*` (Step 5), validating Step 5 must follow Step 1. `services/sse_hub.py` confirmed to use both assist cache (Step 3) and pub/sub (Step 6), validating Step 3 precedes Step 6. |

---

### File Coverage Verification

All 13 production Redis files and all 16 Redis-using test files confirmed covered in the plan:

**Production files (all COVERED):**
- `routers/langflow_callback.py`, `routers/assist.py`, `routers/webhooks.py`, `routers/conversations.py`
- `tasks/ingest.py`, `tasks/crm.py`, `tasks/assist.py`, `tasks/langflow.py`, `celery_app.py`
- `services/deduplication.py`, `services/conversation_buffer.py`, `services/sse_hub.py`, `services/assist_service.py`

**Test files (all COVERED):**
- `test_crm_task.py`, `test_webhook_ingest.py`, `test_deduplication.py`, `test_assist_router_sse.py`
- `conftest.py`, `test_latency.py`, `test_conversations_router.py`, `test_conversation_buffer.py`
- `test_assist_service.py`, `test_assist_task.py`, `test_assist_router.py`, `test_sse_hub.py`
- `test_langflow_callback.py`, `test_webhook_receiver.py`, `test_models.py`, `test_langflow_trigger.py`

---

### Requirements Coverage

| Requirement | Description                                             | Status     | Evidence                                                         |
|-------------|---------------------------------------------------------|------------|------------------------------------------------------------------|
| QUICK-4     | Step-by-step Redis elimination migration plan document  | SATISFIED  | MIGRATION-PLAN.md exists at 1351 lines, all 8 Redis areas, 10 steps, commit `76f9c08` verified |

---

### Anti-Patterns Found

None. No TODOs, FIXMEs, placeholders, or deferred content found in MIGRATION-PLAN.md.

---

### Human Verification Required

None — this task produced a planning document only. No runtime behavior to verify.

---

## Verification Detail

### Artifact Substantive Check

MIGRATION-PLAN.md passes all three levels:

- **Level 1 (Exists):** File present at expected path.
- **Level 2 (Substantive):** 1351 lines (min 300 required). Contains 10 ordered steps (Step 0–9), explicit Redis Usage Inventory table with all 8 areas, ASCII dependency graph, SQLAlchemy ORM models, full implementation code snippets for pg_cache, pg_notify, PostgresListener, cleanup task, and Procrastinate migration patterns.
- **Level 3 (Wired):** Dependency ordering verified against actual codebase: `tasks/ingest.py` confirms Step 5 must follow Step 1; `services/sse_hub.py` confirms Step 3 must precede Step 6; `tasks/assist.py` confirms pub/sub usage validating Step 6 placement before Step 7.

### Dependency Graph Accuracy

The plan's stated dependency "Step 5 must run AFTER Step 1 because both touch ingest.py" is confirmed by inspecting the actual `fastapi/tasks/ingest.py`: it uses `conv:buffer:*` keys (Step 1 scope) AND `conv:timer:*` keys (Step 5 scope) in the same file, requiring sequential migration.

The plan's stated dependency "Step 6 depends on Step 3 (cache already migrated)" is confirmed by `fastapi/services/sse_hub.py` using both `assist:last:*` cache reads (Step 3) and Redis pubsub subscribe (Step 6) in the same service.

### Commit Verification

Commit `76f9c08` confirmed present in git log: `docs(quick-4): create Redis elimination migration plan (MIGRATION-PLAN.md)`.

---

## Summary

The task goal is fully achieved. MIGRATION-PLAN.md delivers a 1351-line, 10-step Redis elimination plan with:
- All 8 Redis usage areas covered with explicit PostgreSQL replacements
- Each step independently committable with verification commands and rollback instructions
- Dependency graph verified accurate against actual codebase imports
- Celery-to-Procrastinate migration (Step 7) correctly sequenced after all data store migrations (Steps 1–6)
- 7 new PostgreSQL tables specified with SQL DDL and SQLAlchemy ORM models
- All 13 production Redis files and 16 test files explicitly addressed per step
- No placeholders or deferred work

---

_Verified: 2026-03-14T05:00:00Z_
_Verifier: Claude (gsd-verifier)_
