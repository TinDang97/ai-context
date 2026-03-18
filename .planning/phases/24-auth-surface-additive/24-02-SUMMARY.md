---
phase: 24-auth-surface-additive
plan: 02
subsystem: auth
tags: [supabase, ssr, nextjs, auth, totp, mfa, oauth, shadcn, vitest]

# Dependency graph
requires:
  - phase: 24-01
    provides: GoTrue docker service, pyjwt in FastAPI, Alembic schema restriction, supabase_jwt_secret Settings field

provides:
  - Browser Supabase client factory (createBrowserClient)
  - Server Supabase client factory (createServerClient with async cookies)
  - OAuth/magic link PKCE code exchange route (/auth/callback)
  - Email OTP confirmation route (/auth/confirm)
  - Login page with email/password, magic link, Google + GitHub OAuth
  - Sign-up page with password confirmation validation
  - Forgot-password page with recovery email flow
  - MFA TOTP enrollment page with QR code and 6-digit verification
  - Unit tests for login and signup pages (20 tests)

affects: [24-03, middleware, protected routes]

# Tech tracking
tech-stack:
  added:
    - "@supabase/ssr 0.9.0 — Next.js 15 App Router auth client with cookie-based sessions"
    - "@supabase/supabase-js 2.99.2 — base Supabase client (required peer dep)"
  patterns:
    - "createBrowserClient from @supabase/ssr for client components"
    - "async createClient + await cookies() for server components (Next.js 15 pattern)"
    - "PKCE code exchange via /auth/callback route"
    - "Email OTP verification via /auth/confirm route"
    - "shadcn/ui Card + Button + Input + Label for auth form layout"

key-files:
  created:
    - widget/lib/supabase/client.ts
    - widget/lib/supabase/server.ts
    - widget/app/auth/callback/route.ts
    - widget/app/auth/confirm/route.ts
    - widget/app/login/page.tsx
    - widget/app/signup/page.tsx
    - widget/app/forgot-password/page.tsx
    - widget/app/mfa/enroll/page.tsx
    - widget/components/ui/label.tsx
    - widget/__tests__/login-page.test.tsx
    - widget/__tests__/signup-page.test.tsx
  modified:
    - widget/package.json
    - widget/pnpm-lock.yaml

key-decisions:
  - "Force-added widget/lib/ with git add -f — root .gitignore has lib/ (Python artifact pattern); widget/lib is TypeScript source code"
  - "Login page Sign in button uses exact name match in tests to avoid ambiguity with 'Sign in with Google/GitHub' buttons"
  - "MFA enrollment triggers on page mount via useEffect — auto-enrolls TOTP on load as per plan spec"

patterns-established:
  - "Auth pages use flex min-h-screen items-center justify-center for full-screen centering"
  - "Loading state is typed union ('email' | 'magic' | 'google' | 'github' | null) for granular button spinners"
  - "All auth error messages use role='alert' for accessibility"
  - "OAuth buttons always rendered (never conditional) per AUTHUI-05 requirement"

requirements-completed: [AUTHUI-01, AUTHUI-02, AUTHUI-03, AUTHUI-04, AUTHUI-05]

# Metrics
duration: 5min
completed: 2026-03-18
---

# Phase 24 Plan 02: Auth UI Pages Summary

**@supabase/ssr browser + server client helpers, 4 auth pages (login/signup/forgot-password/MFA), PKCE callback + OTP confirm routes, and 20 vitest tests — all using shadcn/ui design system**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-18T02:25:50Z
- **Completed:** 2026-03-18T02:30:55Z
- **Tasks:** 2
- **Files modified:** 13

## Accomplishments

- Installed @supabase/ssr 0.9.0 + @supabase/supabase-js 2.99.2; created browser and server client factories
- Built 4 auth pages (login with email/password + magic link + Google/GitHub OAuth, signup with validation, forgot-password, MFA TOTP enrollment) using shadcn/ui components
- Created /auth/callback and /auth/confirm route handlers for PKCE code exchange and email OTP verification
- Wrote 20 unit tests (10 login + 8 signup + 2 boundary cases) — all green

## Task Commits

Each task was committed atomically:

1. **Task 1: Install @supabase/ssr + create Supabase client helpers + auth callback route** - `3af31fd` (feat)
2. **Task 2: Auth UI pages — login, sign-up, password reset, MFA enrollment** - `b0d3de4` (feat)

## Files Created/Modified

- `widget/lib/supabase/client.ts` — Browser client factory using createBrowserClient
- `widget/lib/supabase/server.ts` — Async server client factory with await cookies() (Next.js 15)
- `widget/app/auth/callback/route.ts` — OAuth/magic link PKCE code exchange via exchangeCodeForSession
- `widget/app/auth/confirm/route.ts` — Email OTP verification via verifyOtp
- `widget/app/login/page.tsx` — Login form: email/password + magic link + Google + GitHub OAuth buttons
- `widget/app/signup/page.tsx` — Registration form with password confirmation + 8-char minimum validation
- `widget/app/forgot-password/page.tsx` — Password reset request via resetPasswordForEmail
- `widget/app/mfa/enroll/page.tsx` — TOTP enrollment: QR code display, secret, 6-digit challenge/verify
- `widget/components/ui/label.tsx` — Added via shadcn CLI
- `widget/__tests__/login-page.test.tsx` — 10 tests: rendering, OAuth buttons, forgot-password link, signInWithPassword call
- `widget/__tests__/signup-page.test.tsx` — 8 tests: rendering, password mismatch, password too short, signUp call
- `widget/package.json` — Added @supabase/ssr + @supabase/supabase-js dependencies
- `widget/pnpm-lock.yaml` — Updated lockfile

## Decisions Made

- Force-added `widget/lib/` with `git add -f` because root `.gitignore` contains `lib/` (Python build artifact pattern) which incorrectly matches the Next.js lib directory
- Login test uses `{ name: "Sign in" }` exact match to avoid collision with "Sign in with Google/GitHub" buttons
- MFA enrollment auto-starts on page mount (useEffect) — pattern from research doc; user sees QR code immediately

## Deviations from Plan

None — plan executed exactly as written. All files match plan specification. Pre-existing type errors in AssistPanel.test.tsx and DashboardPage.test.tsx are out-of-scope and documented in deferred-items.

## Issues Encountered

- **Root .gitignore `lib/` glob** — Python build artifact pattern in root .gitignore blocked staging of `widget/lib/supabase/`. Resolved with `git add -f`. This is an existing infrastructure debt (the .gitignore was written for Python, not for the `widget/` Next.js subdirectory).

## Next Phase Readiness

- Supabase client helpers ready for 24-03 middleware.ts implementation
- All auth pages functional; GoTrue backend needed for end-to-end testing
- 24-03 will add middleware.ts route protection and FastAPI get_optional_user dependency

## Self-Check: PASSED

All files verified present. All commits verified in git log.

- widget/lib/supabase/client.ts: FOUND
- widget/lib/supabase/server.ts: FOUND
- widget/app/auth/callback/route.ts: FOUND
- widget/app/auth/confirm/route.ts: FOUND
- widget/app/login/page.tsx: FOUND
- widget/app/signup/page.tsx: FOUND
- widget/app/forgot-password/page.tsx: FOUND
- widget/app/mfa/enroll/page.tsx: FOUND
- widget/__tests__/login-page.test.tsx: FOUND
- widget/__tests__/signup-page.test.tsx: FOUND
- Task 1 commit 3af31fd: FOUND
- Task 2 commit b0d3de4: FOUND

---
*Phase: 24-auth-surface-additive*
*Completed: 2026-03-18*
