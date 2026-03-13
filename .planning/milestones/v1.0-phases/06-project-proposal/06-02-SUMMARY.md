---
phase: 06-project-proposal
plan: 02
subsystem: docs
tags: [marp, proposal, cost-analysis, roi, saas-comparison, executive-summary]

# Dependency graph
requires:
  - phase: 06-01
    provides: proposal/proposal.md skeleton with placeholder slides 3-5 and 7-11
provides:
  - Slides 3-5: executive summary — The Opportunity framing, Solution Overview with value prop, Business Value with quantified ROI
  - Slides 7-11: business section — TCO table, monthly cost model with assumptions, SaaS comparison (4 competitors), open-source licensing table, ROI summary with annual savings
affects: [06-03, 06-04]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "GFM tables in Marp slides for cost comparison data"
    - "Blockquote syntax for core value proposition highlight"
    - "Inline bold for key figures in markdown tables"

key-files:
  created: []
  modified:
    - proposal/proposal.md

key-decisions:
  - "Slide 5 Business Value includes a mini comparison table (4-row) as visual anchor — avoids dense bullet list for C-level audience"
  - "Monthly Cost Model includes 5,000 conv/mo scaling example — makes linear cost scaling tangible for finance stakeholders"
  - "ROI Summary uses Annual cost row (not just monthly) to make savings magnitude clear: $2,664–13,000+/year"
  - "SaaS Comparison footnote clarifies pricing basis (per-seat at 10 agents, March 2026 list prices, approximate)"

patterns-established:
  - "Pattern: Cost slides use consistent column order — Category/Solution, Cost, Notes/qualifier"
  - "Pattern: Self-hosted advantage expressed as data sovereignty column in comparison tables"

requirements-completed: [PROP-02, PROP-03, PROP-06]

# Metrics
duration: 2min
completed: 2026-03-13
---

# Phase 6 Plan 02: Business Content Slides Summary

**Executive summary (slides 3-5) and business section (slides 7-11) authored with verified cost data — Hetzner $10-15/mo infra, Gemini/Anthropic API costs, 4-competitor SaaS comparison showing $27-68/mo vs $290-1,150/mo for 10 agents**

## Performance

- **Duration:** 2 min
- **Started:** 2026-03-13T02:31:40Z
- **Completed:** 2026-03-13T02:33:55Z
- **Tasks:** 2
- **Files modified:** 1

## Accomplishments

- Authored slides 3-5 (executive summary): The Opportunity with 5-bullet problem framing, Solution Overview with core value prop quote and 4-capability list, Business Value with quantified metrics and comparison table
- Authored slides 7-11 (business section): TCO breakdown table (Hetzner + Gemini + Anthropic), Monthly Cost Model with token assumptions and scaling behavior, 4-competitor SaaS comparison, open-source licensing table (6 components), ROI Summary with $2,664-13,000+ annual savings
- All plan verification checks pass: The Opportunity, Hetzner, Freshdesk, Intercom, Zendesk, Anthropic present; separator count = 25 (>= 24 required); no placeholders remain on slides 3-5 or 7-11

## Task Commits

Each task was committed atomically:

1. **Task 1: Author executive summary slides 3-5** - `60fa35f` (feat)
2. **Task 2: Author business section slides 7-11** - `4e4e5ac` (feat)

**Plan metadata:** *(docs commit follows)*

## Files Created/Modified

- `proposal/proposal.md` — Slides 3-5 and 7-11 filled with real content; slides 6 (section divider), 12+, and title/agenda slides unchanged; 25 slide separators (structure preserved)

## Decisions Made

- Slide 5 Business Value includes a mini comparison table as a visual anchor — avoids dense bullet list for C-level audience, makes cost differential immediately scannable
- Monthly Cost Model includes a 5,000 conv/mo scaling example to make linear cost growth tangible for finance stakeholders evaluating growth scenarios
- ROI Summary uses annual cost rows (not just monthly) to make the magnitude of savings clear: $2,664–13,000+/year is more impactful than $222–1,083/month saved
- SaaS Comparison footnote clarifies pricing basis (per-seat rates at 10 agents, March 2026 list prices, approximate) — sets appropriate expectation for ballpark figures

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Slides 3-5 and 7-11 complete with verified cost data from RESEARCH.md
- Slides 13-18 (technical section), slides 20-22 (roadmap), slide 24 (next steps) still have placeholders — these are Plan 03/04 scope
- All Marp structure preserved — `proposal/tests/smoke-test.sh` will continue passing (separator count, audience sections, front matter)
- Ready for Plan 03: render Mermaid .mmd sources to SVG and fill technical section content

---
*Phase: 06-project-proposal*
*Completed: 2026-03-13*
