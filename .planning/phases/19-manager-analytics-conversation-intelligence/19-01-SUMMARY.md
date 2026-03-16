---
phase: 19-manager-analytics-conversation-intelligence
plan: "01"
subsystem: backend-api
tags: [analytics, conversations, fastapi, tdd, postgresql]
dependency_graph:
  requires: []
  provides:
    - GET /api/v1/analytics/summary (KPI strip + top issues)
    - GET /api/v1/analytics/escalations (frustrated/escalating feed)
    - GET /api/v1/conversations/{id}/detail (full conversation drill-down)
  affects:
    - fastapi/routers/analytics.py
    - fastapi/routers/conversations.py
tech_stack:
  added: []
  patterns:
    - TDD RED/GREEN with mock async_session for analytics (avoids PostgreSQL-only SQL in SQLite tests)
    - TDD RED/GREEN with db_session fixture override for conversations (SQLite in-memory)
    - date_trunc range filter for index-safe today's-data query (not DATE(col))
    - Exactly 4 queries for conversation detail (no N+1): meta, buffer bulk, profile, kv_cache
    - JSONB assist:card parsing for sentiment/summary extraction
key_files:
  created: []
  modified:
    - fastapi/routers/analytics.py
    - fastapi/routers/conversations.py
    - fastapi/tests/test_analytics_router.py
    - fastapi/tests/test_conversations_router.py
decisions:
  - Analytics summary endpoint uses async_session() directly (consistent with existing get_analytics pattern — no Depends)
  - Escalations endpoint uses raw SQL JOIN (conversation_meta + kv_cache) since SQLAlchemy ORM JOIN on string key pattern is awkward
  - Conversation detail endpoint uses Depends(get_db_session) (consistent with existing list_conversations pattern)
  - kv_cache value stored as Text (not JSONB in ORM) so json.loads() required before field access
  - KPI query returns raw counts — client computes percentages to avoid server-side zero-division
  - test_conversation_detail_no_n_plus_1 validates query count via session.execute monkey-patch (count must equal exactly 4)
metrics:
  duration: "4 minutes"
  completed_date: "2026-03-16"
  tasks_completed: 2
  files_modified: 4
  tests_added: 11
---

# Phase 19 Plan 01: Manager Analytics Backend API Summary

**One-liner:** Three FastAPI endpoints powering the manager analytics dashboard — KPI summary with date_trunc index-safe query, escalations feed via JSONB JOIN, and N+1-free conversation detail using 4 fixed queries.

## What Was Built

### Task 1: Analytics Summary + Escalations Endpoints (commit 3c19202)

Added to `fastapi/routers/analytics.py`:
- `GET /api/v1/analytics/summary` — returns `kpi` (total_today, frustrated_count, negative_or_frustrated_count) and `top_issues` (list of issue_category + frequency). Uses `date_trunc('day', now())` range filter for index-safe today's query. Top issues uses 30-day lookback.
- `GET /api/v1/analytics/escalations` — JOINs `conversation_meta` with `kv_cache` on `key = 'assist:card:' || conversation_id`. Filters `sentiment.label = 'frustrated' OR sentiment.trend = 'escalating'`. Orders by `intensity::float DESC LIMIT 20`.
- 5 new Pydantic response models: `KpiSummaryItem`, `TopIssueItem`, `SummaryResponse`, `EscalationItem`, `EscalationsResponse`

Added 6 tests to `fastapi/tests/test_analytics_router.py`:
- `test_summary_returns_kpi_fields` — 3 profiles (frustrated/negative/positive), verifies counts
- `test_summary_returns_top_issues` — billing×2, shipping×2, login×1; verifies desc order
- `test_summary_zero_division` — no profiles today → all zeros (no server division)
- `test_escalations_returns_sorted_by_intensity` — 2 frustrated entries sorted by 0.9 > 0.5
- `test_escalations_includes_escalating_trend` — negative label + escalating trend included
- `test_escalations_empty` — empty list when no matching entries

### Task 2: Conversation Detail Endpoint (commit 5965487)

Added to `fastapi/routers/conversations.py`:
- `GET /api/v1/conversations/{conversation_id}/detail` — returns full drill-down in exactly 4 queries. 404 for missing conversations. Graceful None handling for missing profile or kv_cache.
- 4 new Pydantic response models: `ContactInfo`, `MessageItem`, `ConversationAnalysis`, `ConversationDetailResponse`

Added 5 tests to `fastapi/tests/test_conversations_router.py`:
- `test_conversation_detail_returns_all_fields` — full payload with all 3 messages, analysis fields
- `test_conversation_detail_missing_profile` — null issue_category/intent when no profile
- `test_conversation_detail_missing_kv_cache` — null sentiment fields + empty summary when no card
- `test_conversation_detail_not_found` — 404 for nonexistent conversation_id
- `test_conversation_detail_no_n_plus_1` — wraps session.execute, validates exactly 4 calls for 10-message conversation

## Verification

- Full backend suite: **332 passed, 2 skipped** (no regressions)
- Analytics tests: **20/20 passed**
- Conversations tests: **12/12 passed**
- All 3 new endpoints registered: `/api/v1/analytics/summary`, `/api/v1/analytics/escalations`, `/api/v1/conversations/{conversation_id}/detail`

## Deviations from Plan

None — plan executed exactly as written.

## Decisions Made

1. Analytics endpoints use `async_session()` context manager directly (no `Depends`) — matches existing `get_analytics` pattern in the same file.
2. Escalations endpoint uses raw `text()` SQL for the JSONB JOIN — avoids awkward ORM join syntax on a string key pattern.
3. `kv_cache.value` is `Text` in ORM (not JSONB), requiring `json.loads()` before field access in Python.
4. KPI endpoint returns raw counts, not percentages — avoids zero-division on server, lets client compute.
5. N+1 test uses `session.execute` monkey-patching (not mock call count) since the session is an in-memory SQLite fixture.

## Self-Check: PASSED
