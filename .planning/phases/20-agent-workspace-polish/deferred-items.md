# Deferred Items — Phase 20

## Pre-existing Lint Errors (Out of Scope)

These existed before plan 20-03 changes and are NOT caused by files modified in this plan.

1. `/widget/__tests__/ConversationItem.test.tsx:19:37` — `@typescript-eslint/no-explicit-any` (error)
2. `/widget/__tests__/useAnalytics.test.ts:1:36` — `@typescript-eslint/no-unused-vars` (warning for `beforeEach`)

Both require fixes in test files not related to the V2 component switch.
