---
phase: 18-navigation-design-foundation
plan: "02"
subsystem: ui
tags: [css, design-tokens, tailwind, oklch, typography, spacing]

# Dependency graph
requires:
  - phase: 18-navigation-design-foundation
    provides: globals.css OKLCH color palette, radius scale, chart tokens, sidebar tokens (18-01 extended this)
provides:
  - Spacing scale (--space-1 through --space-10, 8 tokens)
  - Typography scale (--text-xs through --text-2xl, 6 tokens)
  - Font weight tokens (--font-normal through --font-bold, 4 tokens)
  - Line height tokens (--leading-tight, --leading-normal, --leading-relaxed, 3 tokens)
  - Semantic surface tokens (--surface-page/card/sidebar/muted, 4 tokens)
  - Sentiment color tokens (7 tokens with dark mode overrides)
  - Priority color tokens (3 tokens with dark mode overrides)
  - Tailwind utility classes for sentiment and priority colors via @theme inline
affects: [phase-20-agent-workspace-polish]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Design tokens via CSS custom properties in :root, overridden in .dark"
    - "Tailwind utility exposure via @theme inline with --color- prefix mapping"
    - "Spacing tokens use var(--space-N) in style attributes, NOT added to @theme inline to avoid overriding Tailwind defaults (Pitfall 4)"
    - "Token existence verified by reading CSS file as string in vitest (jsdom cannot evaluate real CSS)"

key-files:
  created:
    - widget/__tests__/tokens.test.ts
  modified:
    - widget/app/globals.css

key-decisions:
  - "Spacing tokens NOT added to @theme inline — would override Tailwind's default numeric spacing scale (Pitfall 4 from research)"
  - "Sentiment/priority tokens use OKLCH for perceptual uniformity, brighter lightness values in dark mode"
  - "Surface tokens are semantic aliases (--surface-page = var(--background)) so dark mode inherits automatically from existing .dark overrides"
  - "Token tests use fs.readFileSync since jsdom does not apply real CSS files"

patterns-established:
  - "Token test pattern: read CSS file as string, assert toContain(token-name)"
  - "Dark mode color tokens: 0.06-0.12 higher lightness than light mode for readability"

requirements-completed: [NAV-02]

# Metrics
duration: 8min
completed: 2026-03-16
---

# Phase 18 Plan 02: Design Token Extension Summary

**35 new CSS custom properties (spacing, typography, surface, sentiment, priority) added to globals.css with full dark mode coverage and Tailwind utility exposure via @theme inline**

## Performance

- **Duration:** ~8 min
- **Started:** 2026-03-16T18:54:00Z
- **Completed:** 2026-03-16T18:57:00Z
- **Tasks:** 1 (TDD: RED + GREEN)
- **Files modified:** 2

## Accomplishments

- Spacing scale: 8 tokens (--space-1 through --space-10) using rem-based values
- Typography: 6 size tokens, 4 font-weight tokens, 3 line-height tokens
- Semantic surface aliases referencing existing OKLCH color tokens (auto dark mode)
- Sentiment color system: 7 OKLCH tokens for positive/neutral/negative/frustrated/improving/escalating/stable
- Priority color system: 3 OKLCH tokens for high/medium/low
- Dark mode overrides for sentiment and priority in .dark block (brighter lightness)
- @theme inline extended with --color-sentiment-* and --color-priority-* for Tailwind utility classes
- 47 token existence tests passing, zero existing token values changed

## Task Commits

1. **RED: Token existence tests** - `d4ad53c` (test)
2. **GREEN: globals.css extension** - `1f15df4` (feat)

## Files Created/Modified

- `widget/__tests__/tokens.test.ts` - 47 token existence assertions using fs.readFileSync approach
- `widget/app/globals.css` - 66 new lines: 35+ tokens in :root, dark mode overrides in .dark, @theme inline extensions

## Decisions Made

- Spacing tokens NOT exposed via @theme inline — this would override Tailwind's default p-4/m-4 etc. utilities. Use `var(--space-4)` in style attributes instead.
- Surface tokens are pure aliases to existing variables so .dark overrides propagate automatically.
- Test strategy: jsdom does not load real CSS files, so tokens.test.ts uses `fs.readFileSync` to read the CSS as a string.

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

None. Pre-existing NavBar.test.tsx failures (unrelated Next.js router mock issue) noted as out-of-scope; tokens.test.ts and all other tests unaffected.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

- All design tokens required by Phase 20 (agent workspace polish) are now available
- Tailwind utility classes `bg-sentiment-positive`, `text-priority-high`, etc. are generatable from @theme inline mappings
- Phase 19 (manager analytics) and Phase 20 (agent workspace) can proceed in parallel

---
*Phase: 18-navigation-design-foundation*
*Completed: 2026-03-16*
