# Deferred Items — Phase 22

## Pre-existing Test Failures (out of scope for 22-02)

Found during 22-02 execution. These failures pre-date this plan.

### 1. DegradedBanner text mismatch (2 failures)

- **File:** `widget/__tests__/DegradedBanner.test.tsx`
- **Tests:** "shows 'AI assist temporarily unavailable' when status is 'stale'" and "shows 'AI assist temporarily unavailable' when status is 'degraded'"
- **Issue:** DegradedBanner renders "Generating AI assist analysis..." not "AI assist temporarily unavailable"
- **Root cause:** DegradedBanner component text has changed but tests were not updated

### 2. AssistPanel degraded text (1 failure)

- **File:** `widget/__tests__/AssistPanel.test.tsx`
- **Test:** "renders DegradedBanner AND ConnectionStatus 'Degraded' chip when status is 'degraded'"
- **Issue:** Same as above — "AI assist temporarily unavailable" text no longer rendered by DegradedBanner
- **Root cause:** Same as #1
