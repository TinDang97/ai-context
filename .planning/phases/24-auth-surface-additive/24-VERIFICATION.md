---
phase: 24-auth-surface-additive
verified: 2026-03-18T09:40:00Z
status: gaps_found
score: 4/5 success criteria verified
gaps:
  - truth: "A returning user can log in with email/password, stay logged in after browser refresh, and log out from any page"
    status: partial
    reason: "Login and session persistence infrastructure are fully implemented. Logout (signOut) has NO UI implementation anywhere in the widget — no button, no page, no action handler calls supabase.auth.signOut(). Success criterion explicitly requires 'log out from any page'."
    artifacts:
      - path: "widget/app/dashboard/page.tsx"
        issue: "No logout button or signOut call present"
      - path: "widget/app/"
        issue: "No logout page, no layout-level logout button, no signOut usage anywhere in widget/app/"
    missing:
      - "A logout button or action somewhere accessible from the dashboard that calls supabase.auth.signOut() and redirects to /login"
human_verification:
  - test: "End-to-end sign-up flow"
    expected: "User signs up with email/password, receives confirmation email (or AUTOCONFIRM=true skips it), lands on dashboard"
    why_human: "Requires live GoTrue container with env vars configured — cannot verify SMTP/email flow programmatically"
  - test: "Session persistence across browser refresh"
    expected: "After login, refreshing the browser re-reads the session cookie and keeps the user logged in without re-login"
    why_human: "Requires real browser interaction with live GoTrue issuing actual JWTs"
  - test: "TOTP MFA enrollment complete flow"
    expected: "MFA enrollment page shows QR code, user scans with authenticator app, 6-digit code verifies successfully"
    why_human: "Requires live GoTrue MFA endpoint and real authenticator app"
  - test: "OAuth login (Google/GitHub) end-to-end"
    expected: "OAuth buttons redirect to provider, callback route exchanges code, user lands on dashboard"
    why_human: "Requires configured OAuth app credentials and live GoTrue + callback route"
---

# Phase 24: Auth Surface — Additive Verification Report

**Phase Goal:** Users can sign up, log in, and manage their accounts via dedicated auth UI pages — GoTrue issues valid JWTs and the Next.js middleware reads them, but no existing API endpoint rejects unauthenticated requests yet
**Verified:** 2026-03-18T09:40:00Z
**Status:** gaps_found
**Re-verification:** No — initial verification

---

## Goal Achievement

### Success Criteria (from ROADMAP.md)

| # | Success Criterion | Status | Evidence |
|---|-------------------|--------|---------|
| 1 | A new user can sign up with email and password, receive a confirmation email, and land on the dashboard — all via the sign-up page matching the design system | VERIFIED | `widget/app/signup/page.tsx` implements `signUp` with `emailRedirectTo: .../auth/confirm`; `/auth/confirm` route calls `verifyOtp`; shadcn/ui Card+Button+Input+Label components used |
| 2 | A returning user can log in with email/password, stay logged in after browser refresh, and log out from any page | PARTIAL | Login: implemented via `signInWithPassword` in login page. Session persistence: `GOTRUE_SECURITY_REFRESH_TOKEN_ROTATION_ENABLED=true` in docker-compose, @supabase/ssr cookie-based sessions wired. **Logout: NOT implemented** — no `signOut()` call exists anywhere in `widget/app/` |
| 3 | A user who forgot their password can request a reset link via the password reset page and set a new password | VERIFIED | `widget/app/forgot-password/page.tsx` calls `resetPasswordForEmail` with redirect to `/auth/callback?next=/dashboard`; callback route handles exchange |
| 4 | A user can enroll TOTP MFA via the MFA screen, scan the QR code in an authenticator app, and complete login with the one-time code | VERIFIED | `widget/app/mfa/enroll/page.tsx` calls `mfa.enroll`, displays QR code from `data.totp.qr_code`, calls `mfa.challenge` + `mfa.verify`; `GOTRUE_MFA_TOTP_ENROLL_ENABLED=true` in docker-compose |
| 5 | A user can initiate OAuth login via Google or GitHub buttons and complete the OAuth flow to land on the dashboard | VERIFIED | Login page renders both OAuth buttons (always, per AUTHUI-05); calls `signInWithOAuth`; `/auth/callback` route exchanges PKCE code via `exchangeCodeForSession` |

**Score:** 4/5 success criteria verified (SC-2 partial — logout missing)

---

## Required Artifacts

### Plan 24-01 Artifacts

| Artifact | Status | Evidence |
|----------|--------|---------|
| `docker-compose.yml` — GoTrue service | VERIFIED | `supabase/auth:v2.184.0` image; Traefik `PathPrefix(/auth/v1)` label; `supabase_auth_admin:${AUTH_DB_PASSWORD}@postgres:5432/app_db`; `depends_on: postgres: service_healthy` |
| `postgres/init-gotrue-roles.sql` — Role creation SQL | VERIFIED | 6 roles created idempotently: `postgres`, `supabase_auth_admin`, `authenticator`, `anon`, `authenticated`, `service_role`; role grants present; `20-init-gotrue-roles.sql` mount ordering correct |
| `fastapi/db/migrations/env.py` — Schema restriction | VERIFIED | `_include_name` function defined (line 27); `include_schemas=True` and `include_name=_include_name` in BOTH `run_migrations_offline()` and `run_migrations_online()` |
| `fastapi/dependencies/settings.py` — Auth fields | VERIFIED | `supabase_jwt_secret: str = ""` and `supabase_cookie_name: str = "sb-localhost-auth-token"` at lines 29-30 |
| `aictx.env.example` — Auth env vars | VERIFIED | `SUPABASE_JWT_SECRET`, `SUPABASE_COOKIE_NAME`, SMTP vars, `AUTH_DB_PASSWORD`, `SITE_URL`, `API_EXTERNAL_URL`, OAuth vars all documented |

### Plan 24-02 Artifacts

| Artifact | Status | Evidence |
|----------|--------|---------|
| `widget/lib/supabase/client.ts` — Browser client | VERIFIED | Exports `createClient` using `createBrowserClient` from `@supabase/ssr` |
| `widget/lib/supabase/server.ts` — Server client | VERIFIED | Exports async `createClient` with `await cookies()` (Next.js 15 pattern); `createServerClient` from `@supabase/ssr` |
| `widget/app/login/page.tsx` — Login page | VERIFIED | Contains `signInWithPassword`, `signInWithOAuth`, `signInWithOtp`; Google + GitHub buttons always rendered; magic link option present |
| `widget/app/signup/page.tsx` — Sign-up page | VERIFIED | Contains `signUp`; password match + 8-char minimum validation; `emailRedirectTo: .../auth/confirm` |
| `widget/app/forgot-password/page.tsx` — Password reset | VERIFIED | Contains `resetPasswordForEmail` |
| `widget/app/mfa/enroll/page.tsx` — MFA enrollment | VERIFIED | Contains `mfa.enroll`, `mfa.challenge`, `mfa.verify`; QR code display from `data.totp.qr_code` |
| `widget/app/auth/callback/route.ts` — PKCE exchange | VERIFIED | Contains `exchangeCodeForSession`; redirects to `/login?error=auth_callback_failed` on failure |

### Plan 24-03 Artifacts

| Artifact | Status | Evidence |
|----------|--------|---------|
| `widget/middleware.ts` — Route protection | VERIFIED | 77 lines (>= 30 required); `getUser()` not `getSession()`; protects `/dashboard/*` and `/manager/*`; skips when `NEXT_PUBLIC_SUPABASE_URL` not set; `?next=` redirect parameter |
| `fastapi/dependencies/auth.py` — JWT dependency | VERIFIED | 119 lines (>= 50 required); exports `AuthenticatedUser`, `get_optional_user`, `get_optional_user_from_cookie`; `HTTPBearer(auto_error=False)`; `jwt.decode` with `algorithms=["HS256"]`, `audience="authenticated"` |
| `fastapi/tests/test_auth.py` — Auth unit tests | VERIFIED | 288 lines (>= 40 required); 21 test cases covering: missing/valid/expired/wrong-secret/wrong-audience/malformed JWT, cookie present/absent/base64url/plain-JSON/invalid/expired/custom-name, AuthenticatedUser claim parsing, HTTPException never raised contract |

---

## Key Link Verification

| From | To | Via | Status | Evidence |
|------|----|-----|--------|---------|
| `docker-compose.yml (supabase-auth)` | `postgres` | `DATABASE_URL with supabase_auth_admin role` | WIRED | `postgres://supabase_auth_admin:${AUTH_DB_PASSWORD}@postgres:5432/app_db?search_path=auth` (line 23) |
| `docker-compose.yml (supabase-auth)` | `traefik` | `PathPrefix(/auth/v1)` label | WIRED | `traefik.http.routers.gotrue.rule=Host(\`${DOMAIN}\`) && PathPrefix(\`/auth/v1\`)` (line 57) |
| `fastapi/db/migrations/env.py` | `alembic autogenerate` | `_include_name` filter | WIRED | `include_schemas=True, include_name=_include_name` in both `run_migrations_offline` and `run_migrations_online` |
| `widget/app/login/page.tsx` | `widget/lib/supabase/client.ts` | `import { createClient }` | WIRED | Line 7: `import { createClient } from "@/lib/supabase/client"` |
| `widget/app/auth/callback/route.ts` | `@supabase/ssr` | `createServerClient for code exchange` | WIRED | Line 1: `import { createServerClient } from "@supabase/ssr"`; `exchangeCodeForSession` called line 26 |
| `widget/app/login/page.tsx` | `GoTrue /auth/v1/token` | `supabase.auth.signInWithPassword` | WIRED | `signInWithPassword` called in `handleEmailLogin` (line 39) |
| `widget/middleware.ts` | `@supabase/ssr createServerClient` | `supabase.auth.getUser()` | WIRED | `createServerClient` at line 16; `getUser()` at line 39 |
| `fastapi/dependencies/auth.py` | `fastapi/dependencies/settings.py` | `get_settings().supabase_jwt_secret` | WIRED | `settings = get_settings()` at line 44; `settings.supabase_jwt_secret` at line 45 |
| `fastapi/dependencies/auth.py` | `pyjwt` | `jwt.decode(token, secret, algorithms=["HS256"], audience="authenticated")` | WIRED | `import jwt` (line 14); `jwt.decode(...)` at lines 49-54 |

---

## Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|---------|
| AUTH-01 | 24-01, 24-03 | User can sign up with email and password | SATISFIED | `signup/page.tsx` calls `signUp`; GoTrue handles registration |
| AUTH-02 | 24-01, 24-03 | User can log in with email and password | SATISFIED | `login/page.tsx` calls `signInWithPassword`; GoTrue issues JWT |
| AUTH-03 | 24-01, 24-03 | User can log out (JWT session destroyed) | PARTIAL | GoTrue `/auth/v1/logout` endpoint available; `@supabase/ssr` `signOut()` SDK present; **no UI calls signOut anywhere in widget/app/** |
| AUTH-04 | 24-01, 24-03 | User session persists across browser refresh via refresh tokens | SATISFIED | `GOTRUE_SECURITY_REFRESH_TOKEN_ROTATION_ENABLED=true` in docker-compose; `@supabase/ssr` cookie-based session storage with `setAll`/`getAll` pattern |
| AUTH-05 | 24-01, 24-03 | User can reset password via email link | SATISFIED | `forgot-password/page.tsx` calls `resetPasswordForEmail`; `/auth/callback` handles reset redirect |
| AUTH-06 | 24-01, 24-03 | User can log in via magic link (passwordless) | SATISFIED | `login/page.tsx` calls `signInWithOtp` with `emailRedirectTo`; `/auth/callback` handles OTP exchange |
| AUTH-07 | 24-01, 24-03 | User can enable MFA/TOTP on their account | SATISFIED | `mfa/enroll/page.tsx` implements full TOTP enrollment flow; `GOTRUE_MFA_TOTP_ENROLL_ENABLED=true` |
| AUTH-08 | 24-01, 24-03 | User can log in via OAuth provider (Google, GitHub) | SATISFIED | `login/page.tsx` calls `signInWithOAuth`; Google+GitHub buttons always rendered; PKCE callback route exchanges code |
| AUTHUI-01 | 24-02 | Login page with email/password form matching design system | SATISFIED | `login/page.tsx` uses shadcn/ui Card, Button, Input, Label, Separator; Inter font via app layout |
| AUTHUI-02 | 24-02 | Sign-up page with email/password registration | SATISFIED | `signup/page.tsx` with email, password, confirm-password fields; validation present |
| AUTHUI-03 | 24-02 | Password reset request page | SATISFIED | `forgot-password/page.tsx` with email input and `resetPasswordForEmail` |
| AUTHUI-04 | 24-02 | MFA/TOTP enrollment and verification screen | SATISFIED | `mfa/enroll/page.tsx` with QR code display, secret key, 6-digit code input, challenge+verify |
| AUTHUI-05 | 24-02 | OAuth provider buttons (Google, GitHub) on login page | SATISFIED | Both buttons always rendered (not conditional); Google SVG icon + GitHub Lucide icon |

**Orphaned requirements:** None. All 13 requirement IDs declared in plans are accounted for in REQUIREMENTS.md and map correctly to Phase 24.

**Note on AUTH-03:** The requirement description is "User can log out (JWT session destroyed)." The infrastructure is fully in place (GoTrue endpoint + SDK). However, no button or action in any page calls `signOut()`. The success criterion SC-2 from ROADMAP.md explicitly requires "log out from any page." This gap is the root cause of the partial score.

---

## Anti-Patterns Found

| File | Pattern | Severity | Impact |
|------|---------|----------|--------|
| `postgres/init-gotrue-roles.sql` | `CHANGEME_POSTGRES_ROLE_PASSWORD` placeholder in SQL | Info | Expected — operator instructions explicitly documented; not a code regression |

No code stubs, no empty return implementations, no TODO/FIXME/XXX found in production code. The `CHANGEME_` values in SQL are intentional setup instructions documented in the SUMMARY.

---

## Test Results

### FastAPI tests (pytest)

```
fastapi/tests/test_alembic_restriction.py: 6 passed
fastapi/tests/test_auth.py: 21 passed
Total: 27 passed in 0.25s
```

### Widget tests (vitest)

Auth-specific files (run in isolation):
```
widget/__tests__/login-page.test.tsx: 10 passed
widget/__tests__/signup-page.test.tsx: 8 passed
widget/__tests__/middleware.test.ts: 16 passed (+ 1 boundary)
Total: 35 passed
```

Full widget test suite: 218 passed, 3 failed (pre-existing failures in `DegradedBanner.test.tsx` and `AssistPanel.test.tsx` — text matcher failures from component text changes unrelated to Phase 24, documented in 24-03 SUMMARY as out-of-scope).

---

## Human Verification Required

### 1. End-to-end sign-up flow

**Test:** Navigate to `/signup`, enter email and password, submit the form
**Expected:** Either confirmation email sent (production SMTP) or direct confirmation (AUTOCONFIRM=true dev mode), user lands on `/dashboard`
**Why human:** Requires live GoTrue container and either SMTP configuration or AUTOCONFIRM=true

### 2. Session persistence across browser refresh

**Test:** Log in successfully, then hard-refresh the browser (Cmd+Shift+R or F5)
**Expected:** User remains logged in — dashboard loads without redirect to `/login`
**Why human:** Requires real browser cookie handling with live GoTrue-issued JWTs

### 3. TOTP MFA enrollment end-to-end

**Test:** Navigate to `/mfa/enroll`, wait for QR code to appear, scan with Google Authenticator or Authy, enter the 6-digit code
**Expected:** Successful verification redirects to `/dashboard?mfa=enabled`
**Why human:** Requires live GoTrue MFA endpoint and real authenticator app

### 4. OAuth login (Google or GitHub) end-to-end

**Test:** Click "Sign in with Google" or "Sign in with GitHub" on the login page
**Expected:** Redirect to OAuth provider, authorize, callback at `/auth/callback`, redirect to `/dashboard`
**Why human:** Requires configured OAuth app credentials (`GOOGLE_OAUTH_CLIENT_ID`, `GITHUB_OAUTH_CLIENT_ID`) and live GoTrue

---

## Gaps Summary

One gap blocks full goal achievement:

**Missing: Logout UI (AUTH-03 / SC-2)**

The success criterion from ROADMAP.md states "A returning user can... log out from any page." No implementation of `supabase.auth.signOut()` exists anywhere in `widget/app/`. The GoTrue `/auth/v1/logout` endpoint is running and `@supabase/ssr` is installed — the infrastructure is ready. What is missing is:

- A logout button accessible from the dashboard (typically in a nav header, user menu, or account settings)
- The button must call `await supabase.auth.signOut()` and then redirect to `/login`

The minimum viable fix is a logout button in the dashboard layout or nav that calls `createClient().auth.signOut()` and uses `router.push('/login')`.

All other aspects of Phase 24 are fully implemented and tested: GoTrue infrastructure (24-01), all 5 auth UI pages + PKCE routes (24-02), Next.js middleware route protection + FastAPI optional JWT dependency (24-03).

---

_Verified: 2026-03-18T09:40:00Z_
_Verifier: Claude (gsd-verifier)_
