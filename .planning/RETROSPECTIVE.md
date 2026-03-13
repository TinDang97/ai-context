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

## Cross-Milestone Trends

### Process Evolution

| Milestone | Commits | Phases | Key Change |
|-----------|---------|--------|------------|
| v1.0 | 109 | 8 | Initial process — GSD workflow with phase/plan/summary/verification cycle |

### Cumulative Quality

| Milestone | Requirements | Satisfied | Tech Debt Items |
|-----------|-------------|-----------|-----------------|
| v1.0 | 19 | 19 (100%) | 6 |

### Top Lessons (Verified Across Milestones)

1. Spike integration assumptions before building dependent phases
2. Integration tests across service boundaries should run continuously, not only at audit time
