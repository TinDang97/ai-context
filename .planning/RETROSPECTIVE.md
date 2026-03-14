# Project Retrospective

*A living document updated after each milestone. Lessons feed forward into future planning.*

## Milestone: v1.0 — MVP

**Shipped:** 2026-03-13
**Phases:** 8 | **Plans:** 20 | **Commits:** 109

### What Was Built
- Full Docker Compose stack (8 services) with single-command deployment
- Omnichannel ingestion pipeline (chat, email, voice) with Gemini extraction
- Real-time agent assist (Claude context cards, sentiment, suggestions, actions) via SSE
- Embedded Next.js widget in Chatwoot sidebar with progressive rendering and degradation
- Background CRM enrichment to Twenty CRM via isolated Celery queue
- 24-slide project proposal deck (PDF + HTML)

### What Worked
- Infrastructure-as-code tests (parse config files, no running stack) caught configuration drift early
- EXTRACTION_MODE/ASSIST_MODE dual-mode pattern enabled development and testing without Langflow running
- Celery queue isolation (ingest/extraction/assist/crm) cleanly separated concerns and prevented blocking
- TDD approach on integration bug fixes (Phase 7) — failing test first, then fix
- Phase 1 iframe spike de-risked the entire widget approach before any UI work began
- Redis pub/sub for SSE streaming achieved p95 < 3s without complex WebSocket infrastructure

### What Was Inefficient
- Phase 6 (Project Proposal) took 4 plans for documentation — could have been 2 plans with combined diagram rendering + content authoring
- STATE.md fell out of sync with actual progress (showed Phase 2 position when all 8 phases were complete) — automated updates didn't track all phases
- Milestone audit required 2 rounds (initial gaps_found → Phase 7/8 fixes → re-audit passed) — earlier integration testing would have caught webhook routing and contact_id issues sooner
- Nyquist validation never reached compliant status on any phase — all 8 phases stayed in draft

### Patterns Established
- `EXTRACTION_MODE` / `ASSIST_MODE` env-flag pattern for Langflow vs direct-API fallback
- Redis HSETNX for idempotent metadata storage (first message wins)
- fakeredis.FakeServer shared server pattern for pub/sub test isolation
- Infrastructure-as-code test pattern: parse docker-compose.yml and nginx.conf as text assertions
- Dead-letter via database table (failed_extractions) instead of Celery dead-letter queue
- `_redis_override` keyword parameter for dependency injection in async generators

### Key Lessons
1. Spike critical integration assumptions early (Phase 1 iframe spike saved Phase 4 from potential dead-end)
2. Integration testing across service boundaries should happen before the final phases — webhook routing and contact_id lookup bugs were only caught by the milestone audit
3. Background enrichment (CRM) should always run on isolated queues to protect real-time latency
4. Direct API fallback modes are essential for local development — not every developer will have Langflow or external services running
5. Voice transcription can share the same extraction pipeline as text channels with minimal adapter code

### Cost Observations
- Model mix: Primarily opus for planning/execution, sonnet for sub-agents
- Sessions: ~20+ across 8 phases
- Notable: 2-day execution time for 8 phases / 20 plans / 109 commits — high throughput enabled by clear phase dependencies and parallel-friendly architecture

---

## Milestone: v1.1 — Platform-Agnostic Dashboard

**Shipped:** 2026-03-14
**Phases:** 5 | **Plans:** 10 | **Commits:** 43

### What Was Built
- Service rename (fastapi→aictx, widget→dashboard) across all config files
- Alembic migration infrastructure + INTEGER→TEXT migration for platform-agnostic IDs
- Generic webhook envelope schema with Chatwoot adapter and platform-agnostic ingest endpoint
- Langflow webhook trigger + secured callback endpoint (infrastructure ready, dispatch deferred)
- Standalone Next.js dashboard with conversation list, SSE assist panel, and role navigation
- Manager analytics with volume/sentiment charts (Recharts), 30s polling, nginx proxy

### What Worked
- Phase 13 (gap closure) pattern — running milestone audit before completion caught nginx proxy gap, stale type annotations, and orphan files that would have shipped as latent bugs
- Controlled/uncontrolled hook pattern (useAssistStream) — clean separation of postMessage widget mode vs. controlled dashboard mode with a single hook
- str() at boundary pattern — converting IDs to strings at the webhook/router boundary kept all downstream code uniform
- Parallel phase execution — Phase 11 ran independently of Phase 10 since dashboard didn't need Langflow integration
- TDD for every plan — failing tests first consistently caught mismatches before implementation

### What Was Inefficient
- Phase 10 plans had unchecked `[ ]` boxes in ROADMAP.md plan lists despite being complete — visual inconsistency between ROADMAP and actual disk state
- STATE.md progress percentage showed 31% when all 10/10 plans were complete — automated tracking didn't update correctly
- Langflow trigger task was fully built (Phase 10-03) but has no production caller — effort that ships as infrastructure-only with no immediate user value
- Nyquist validation remained partial across all 5 phases (all `nyquist_compliant: false`) — same pattern as v1.0
- REQUIREMENTS.md coverage counter was stale (showed "Pending: 1" when traceability table showed all Complete)

### Patterns Established
- GenericWebhookEvent as canonical event envelope — all platform adapters produce this model
- Alembic sync engine pattern for migrations (strips async prefixes from connection URLs)
- Correlation ID stored in Redis BEFORE HTTP POST — prevents race condition on fast callbacks
- useConversationList error retention — keeps last known state on transient network errors
- cancelledRef pattern (not boolean closure) for polling hooks — consistent with useAssistStream
- ResizeObserver mock in vitest.setup.ts for Recharts testing in jsdom

### Key Lessons
1. Run milestone audit early — Phase 13 only existed because the audit found gaps; without it, analytics would have been unreachable through nginx
2. Deferred work should be explicitly tracked in tech debt, not silently assumed — Langflow dispatch deferral was intentional but could be mistaken for incomplete work
3. STATE.md and ROADMAP.md checkbox state need better automation — manual tracking drifted from reality in both v1.0 and v1.1
4. The gap-closure phase pattern works well — a short final phase to fix audit findings keeps main phases focused and clean
5. Type boundary conversions (str() at webhook boundary, String() at postMessage boundary) are cleaner than propagating type changes through every layer

### Cost Observations
- Model mix: Primarily opus for planning/execution, sonnet for sub-agents
- Sessions: ~10 across 5 phases
- Notable: 2-day execution for 5 phases / 10 plans / 43 commits — consistent throughput with v1.0

---

## Cross-Milestone Trends

### Process Evolution

| Milestone | Commits | Phases | Key Change |
|-----------|---------|--------|------------|
| v1.0 | 109 | 8 | Initial process — GSD workflow with phase/plan/summary/verification cycle |
| v1.1 | 43 | 5 | Gap-closure phase pattern; milestone audit before completion catches integration gaps |

### Cumulative Quality

| Milestone | Requirements | Satisfied | Tech Debt Items |
|-----------|-------------|-----------|-----------------|
| v1.0 | 19 | 19 (100%) | 6 |
| v1.1 | 14 | 14 (100%) | 7 |

### Top Lessons (Verified Across Milestones)

1. Spike integration assumptions before building dependent phases
2. Integration tests across service boundaries should run continuously, not only at audit time
3. Run milestone audit before completion — both v1.0 and v1.1 found gaps that required additional phases
4. STATE.md/ROADMAP.md automated tracking needs improvement — progress drift occurred in both milestones
5. Type boundary conversions at system edges are cleaner than deep propagation
