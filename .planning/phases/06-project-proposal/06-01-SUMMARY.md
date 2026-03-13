---
phase: 06-project-proposal
plan: 01
subsystem: docs
tags: [marp, mermaid, proposal, presentation, mmdc, marp-cli]

# Dependency graph
requires: []
provides:
  - 24-slide Marp proposal.md skeleton with audience-segmented sections
  - Mermaid architecture.mmd: system component diagram (Docker Compose stack, external APIs)
  - Mermaid data-flow.mmd: webhook-to-CRM data flow diagram
  - Mermaid gantt.mmd: 6-phase implementation roadmap (dateFormat X)
  - proposal/tests/smoke-test.sh: scaffold validation script
  - marp-cli v4.2.3 installed globally via pnpm
affects: [06-02, 06-03, 06-04]

# Tech tracking
tech-stack:
  added: ["@marp-team/marp-cli v4.2.3 (global pnpm)"]
  patterns:
    - "Marp front matter with gaia theme, paginate, 16:9, header/footer"
    - "Per-slide local directives with underscore prefix (_class, _paginate, _header, _footer)"
    - "Mermaid .mmd sources pre-rendered to SVG via mmdc before embedding"
    - "Markdown image syntax for SVG embed (PDF-safe, no --html flag needed)"
    - "Gantt with dateFormat X + axisFormat Week %W (calendar-independent)"
    - "Smoke test script for artifact validation at exit 0 / exit 1"

key-files:
  created:
    - proposal/proposal.md
    - proposal/diagrams/architecture.mmd
    - proposal/diagrams/data-flow.mmd
    - proposal/diagrams/gantt.mmd
    - proposal/tests/smoke-test.sh
  modified: []

key-decisions:
  - "marp-cli installed globally: pnpm add -g @marp-team/marp-cli (v4.2.3)"
  - "Smoke test uses set -euo pipefail with REPO_ROOT resolution from script location"
  - "Slide separator count check uses >= 24 threshold to accommodate front matter delimiters"

patterns-established:
  - "Pattern 1: Marp skeleton — front matter declares global theme; per-slide directives use underscore prefix for local scope"
  - "Pattern 2: SVG embed — pre-render with mmdc then embed via Markdown ![]() syntax for PDF reliability"
  - "Pattern 3: Gantt roadmap — dateFormat X with week offsets (no calendar anchor); axisFormat Week %W for display"

requirements-completed: [PROP-01, PROP-04, PROP-05, PROP-07]

# Metrics
duration: 3min
completed: 2026-03-13
---

# Phase 6 Plan 01: Project Proposal Scaffold Summary

**24-slide Marp skeleton with gaia theme, three audience-segmented sections, and three Mermaid diagram sources (architecture, data-flow, gantt) all validated via mmdc**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-13T02:26:40Z
- **Completed:** 2026-03-13T02:29:28Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Created `proposal/proposal.md` with Marp front matter (gaia theme, 16:9, paginate) and 24 slides across 4 audience sections (executive, business, technical, roadmap) with SVG image placeholders for architecture and data-flow diagrams
- Created 3 Mermaid .mmd diagram sources: `architecture.mmd` (Docker Compose stack with subgraph layout), `data-flow.mmd` (webhook-to-CRM flowchart), `gantt.mmd` (6-phase roadmap using locked dateFormat X pattern)
- Created `proposal/tests/smoke-test.sh` that validates file existence, .mmd count, marp/mmdc availability, front matter, separator count, and all three audience sections — all 9 checks pass

## Task Commits

Each task was committed atomically:

1. **Task 1: Install marp-cli, create proposal.md skeleton and smoke test** - `c12eb19` (feat)
2. **Task 2: Write Mermaid .mmd diagram sources** - `6640c87` (feat)

**Plan metadata:** *(docs commit follows)*

## Files Created/Modified

- `proposal/proposal.md` — 24-slide Marp document with front matter, audience-segmented sections, SVG image placeholders
- `proposal/diagrams/architecture.mmd` — System component diagram: Nginx gateway, FastAPI, Celery, Langflow, Redis, PostgreSQL, external APIs, with subgraph groupings
- `proposal/diagrams/data-flow.mmd` — Ingestion-to-assist data flow: webhook HMAC verify, Redis dedup, conversation buffer, Gemini extraction, Claude assist, SSE streaming, CRM write-back
- `proposal/diagrams/gantt.mmd` — 6-phase implementation roadmap using dateFormat X with week offsets (calendar-independent)
- `proposal/tests/smoke-test.sh` — Smoke test validating all scaffold artifacts; exits 0 on pass, exits 1 with details on first failure

## Decisions Made

- `marp-cli` installed as `@marp-team/marp-cli v4.2.3` — follows project pnpm convention
- Smoke test `set -euo pipefail` with `REPO_ROOT` resolved from script location — portable across invocation paths
- Slide separator count check uses `>= 24` to accommodate the 2 front matter `---` delimiters (25 total in file = 23 slide separators + 2 front matter = 24 slides)

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed Mermaid parse error in data-flow.mmd**
- **Found during:** Task 2 (Mermaid diagram validation via mmdc)
- **Issue:** Node label `assist:{id}` contained curly braces, which mmdc interprets as Mermaid decision diamond syntax — caused parse error on line 16
- **Fix:** Replaced `assist:{id}` with `assist:conv_id` in the Redis pub/sub node label
- **Files modified:** `proposal/diagrams/data-flow.mmd`
- **Verification:** `mmdc -i proposal/diagrams/data-flow.mmd -o /tmp/test-data-flow.svg` exits 0
- **Committed in:** `6640c87` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - bug)
**Impact on plan:** Fix essential for correctness — curly braces are reserved Mermaid syntax. No scope creep.

## Issues Encountered

None beyond the auto-fixed Mermaid syntax issue above.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `proposal/proposal.md` scaffold ready for Plan 02 to fill in real content (executive summary, business metrics, cost tables, technical descriptions)
- All three `.mmd` diagram sources validated and ready for Plan 03 to render to SVG via mmdc
- `proposal/tests/smoke-test.sh` passes all 9 checks — can be run after any content update as regression check
- marp-cli v4.2.3 installed globally — ready for Plan 03 PDF/HTML export

---
*Phase: 06-project-proposal*
*Completed: 2026-03-13*
