---
gsd_state_version: 1.0
milestone: v1.3
milestone_name: UI/UX Redesign
status: planning
stopped_at: Completed 22-01-PLAN.md — backend unit tests for all six pipeline fixes + contact_id type fix
last_updated: "2026-03-17T08:11:00.000Z"
last_activity: 2026-03-17 — Completed 22-01: 25 new tests + contact_id int fix in refresh_assist
progress:
  total_phases: 5
  completed_phases: 4
  total_plans: 12
  completed_plans: 12
  percent: 0
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-03-16)

**Core value:** An agent handling any conversation instantly knows who the customer is, what they feel, and what to do next — regardless of which omnichannel platform they use.
**Current focus:** v1.3 UI/UX Redesign — Phase 18: Navigation + Design Foundation

## Current Position

Milestone: v1.3 UI/UX Redesign
Phase: 18 of 20 (Navigation + Design Foundation)
Plan: — (not yet planned)
Status: Ready to plan
Last activity: 2026-03-16 — Roadmap created, 16 requirements mapped to 3 phases

Progress: [░░░░░░░░░░] 0%

## Shipped Milestones

| Version | Name | Phases | Plans | Shipped |
|---------|------|--------|-------|---------|
| v1.0 | MVP | 1-8 | 20 | 2026-03-13 |
| v1.1 | Platform-Agnostic Dashboard | 9-13 | 10 | 2026-03-14 |
| v1.2 | Redis Elimination | 14-17 | 10 | 2026-03-14 |

## Accumulated Context

### Decisions

- v1.3 roadmap: 3 phases (coarse granularity) — Phase 18 foundation unblocks Phase 19 and Phase 20 in parallel
- Phase 19 and Phase 20 are independent after Phase 18 completes (parallelization enabled)
- Backend API endpoints (analytics/summary, conversations/{id}/detail, analytics/escalations) are delivered within Phase 19 alongside frontend screens — no separate backend phase at coarse granularity
- [Phase 18-navigation-design-foundation]: Spacing tokens NOT added to @theme inline to avoid overriding Tailwind's default numeric spacing scale (Pitfall 4)
- [Phase 18-navigation-design-foundation]: Token tests use fs.readFileSync since jsdom does not apply real CSS files
- [Phase 18]: NavBar zero-props: route detection via usePathname, navigation via router.push
- [Phase 18]: SidebarMenuButton uses render prop (base-ui) not asChild (Radix) — installed shadcn version uses @base-ui/react
- [Phase 18]: SidebarProvider scoped to manager/layout.tsx not root — avoids global sidebar state leaking to agent workspace
- [Phase 20-agent-workspace-polish]: statusConfig record pattern used for ConnectionStatus instead of switch/if-else — extensible, type-safe, no fallthrough
- [Phase 20-agent-workspace-polish]: EmptyState icon prop typed as React.ComponentType for lucide-react icon compatibility without extra wrapping
- [Phase 19]: Analytics endpoints use async_session() directly (no Depends) — consistent with existing get_analytics pattern
- [Phase 19]: Conversation detail uses exactly 4 queries (meta/buffer/profile/kv_cache) — no N+1
- [Phase 19]: KPI endpoint returns raw counts (not percentages) — avoids zero-division, client computes
- [Phase 20-agent-workspace-polish]: V2 parallel variant pattern: all 4 originals untouched — SentimentBadge, ConversationItem, NextBestActions, SuggestedResponses
- [Phase 20-agent-workspace-polish]: sentiment_trend flows FastAPI kv_cache → ConversationItem Pydantic → TypeScript ConversationSummaryItem → ConversationItemV2 TrendChip
- [Phase 20-agent-workspace-polish]: DegradedBanner shown in both no-data and has-data branches for degraded status — ensures alert visibility regardless of data availability
- [Phase 20-agent-workspace-polish]: AssistPanel V2 switch: persistent header (shrink-0) outside overflow-y-auto — prevents header clipping on scroll
- [Phase 19]: dataRef.current reset to null on range change in useAnalytics prevents stale equality comparisons after switching 7d/30d
- [Phase 19]: trends/page.tsx does not import ManagerAnalytics.tsx — extracts chart pattern inline with isAnimationActive fix
- [Phase 19]: useConversationDetail uses AbortController (not cancelledRef) — single-fetch hook where abort semantics match usage better than boolean flag
- [Phase 19]: EscalationFeed rows use Next.js Link for full row — keyboard navigation, screen reader accessibility, and browser-native behavior
- [Phase 21]: ValidationError/JSONDecodeError trigger immediate Gemini fallback; httpx.ConnectError propagates for Procrastinate retry
- [Phase 21]: ollama==0.6.1 added as dependency; AsyncClient with format=ExtractionResult.model_json_schema() for grammar-constrained structured output
- [Phase 21]: LANGFLOW_EXTRACTION_FLOW_ID takes priority over OLLAMA_EXTRACTION_URL in three-way dispatch — langflow > local > gemini
- [Phase 21]: Ollama Docker service on internal network only; aictx-worker depends_on ollama service_healthy; API server does not depend on ollama
- [Phase 21]: Ollama healthcheck verifies model pulled (ollama list | grep phi4-mini), not just server alive; start_period 120s for first-run pull
- [Phase 22-real-time-langflow-assist-dashboard-with-live-webhook-sync]: Use fetch call slicing (callsAfterSetup index) to isolate /refresh calls from context card fetch in auto-trigger tests
- [Phase 22-01]: contact_id in refresh_assist changed from string "0"/meta.contact_id to int 0/int(meta.contact_id) — matches generate_assist task signature (contact_id: int); prevents Procrastinate type mismatch

### Roadmap Evolution

- Phase 21 added: Local HuggingFace LLM (Phi-3) for conversation extraction with optimized system prompts
- Phase 22 added: Real-time Langflow assist dashboard with live webhook sync

### Pending Todos

- Add Gemini as alternative local extraction backend (api)

### Blockers/Concerns

- Phase 19: Every new analytics query requires EXPLAIN ANALYZE validation at <200ms before shipping — JSONB unnesting degrades at 500+ customer profiles
- Phase 19: MCONV-01 (conversation drill-down) must be implemented before MCONV-02 (escalation feed) is actionable within the same phase
- Phase 20: SSE-rendering components must use parallel -v2 variants during visual redesign — never modify in-place (pitfall documented in research/PITFALLS.md)
- Phase 20: All 5 useAssistStream states (idle, connecting, live, stale, degraded) must render visually distinctly after redesign

## Session Continuity

Last session: 2026-03-17T08:11:00.000Z
Stopped at: Completed 22-01-PLAN.md — backend unit tests for all six pipeline fixes + contact_id type fix
Resume: Run /gsd:plan-phase 22

### Quick Tasks Completed

| # | Description | Date | Commit | Status | Directory |
|---|-------------|------|--------|--------|-----------|
| 2 | what are current langflow workflow builtin? | 2026-03-14 | db2156b | | [2-what-are-current-langflow-workflow-built](./quick/2-what-are-current-langflow-workflow-built/) |
| 3 | define langflow workflow specifications | 2026-03-14 | abf1eb5 | | [3-define-langflow-workflow-for-context-ai-](./quick/3-define-langflow-workflow-for-context-ai-/) |
| 4 | step-by-step migrate all to redis-free | 2026-03-14 | 76f9c08 | Verified | [4-step-by-step-migrate-all-to-redis-free](./quick/4-step-by-step-migrate-all-to-redis-free/) |
| 5 | fix AI assist temporarily unavailable | 2026-03-17 | 8bfa2e3 | Verified | [5-investigate-to-fix-ai-assist-temporarily](./quick/5-investigate-to-fix-ai-assist-temporarily/) |
