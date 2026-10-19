# AUTH-EMAIL-01 v2 — Email Verification + Password Security

## Final Status

**AUTH-EMAIL-01 — LOCAL CONTRACT VERIFIED**

The local database, API, frontend, migration, and mocked email contracts are verified. Real SMTP/Gmail delivery has not been claimed and remains a user-operated check.

## Scope and Decisions

Implemented registration-time email verification, privacy-safe resend, forgot/reset password, authenticated change password, JWT invalidation using `users.auth_version`, an SMTP abstraction, localhost links, and shared Candidate/Recruiter security UI.

- Existing users, including ADMIN, migrate as verified.
- New public Candidate/Recruiter registrations are explicitly unverified.
- ADMIN registration remains forbidden and existing ADMIN login is preserved.
- Non-email tests verify synthetic accounts without a production bypass.
- Reset/change password increments `auth_version`, invalidating every older JWT.
- Google OAuth and product notification emails remain out of scope.

## Worktree Snapshot

Backend initially contained only the pre-existing untracked `.tmp/` tree. Frontend initially contained unrelated user changes in notification components, `AdminPaymentsPage.tsx`, and `NotificationCenterPage.tsx`; they were preserved.

Initial and final `git diff --check` reported no whitespace errors. Git only emitted the repository's normal LF→CRLF checkout warnings.

## TEST_DATABASE_URL Gate

The application loads `.env`; `.env.test.example` is documentation only. The user supplied `TEST_DATABASE_URL` in the actual local `.env`.

```text
STATIC_GATE=PASS
TARGET=gjob_db_test@loopback:5433
CONNECTION_GATE=PASS
```

The guarded database is PostgreSQL, differs from `DATABASE_URL`, and its name ends in `_test`.

## Source Review and Baseline

The implementation reuses the existing SQLAlchemy user model, bcrypt/passlib helpers, JWT issuer, canonical `get_current_user`, FastAPI router layout, Axios client, AuthContext, and Candidate/Recruiter layouts. The fake forgot-password timer and recruiter password placeholder were identified before implementation.

- Backend focused baseline: **41 passed**, 3 warnings, 30.42 s.
- Frontend focused baseline: **14 passed**.
- Frontend production build/typecheck: **PASS**, with the existing large-chunk warning.
- Full frontend lint already had one unrelated `react-hooks/set-state-in-effect` error in `src/components/motion/ScrollReveal.tsx:24`.

## Migration and Existing-Test Compatibility

Migration `c3f5a7d9e1b4_add_email_security.py` adds `email_verified`, `email_verified_at`, and `auth_version` to users, plus dedicated verification/reset token tables. Existing rows are backfilled with verified state, a non-null migration timestamp, and `auth_version=0`; new-user default is unverified. Downgrade removes both token tables and all three user columns.

Existing register→login tests use `tests/auth_helpers.py` to mark only synthetic accounts verified in the guarded test DB. Direct unrelated factories explicitly create verified users. Manually issued test JWTs include `auth_version`. No test-only production switch was added.

## Verification, Tokens, and JWTs

`UserPublic` and the frontend `User` expose `email_verified` and `email_verified_at`; `auth_version` stays internal. New JWTs contain `auth_version`, and the canonical auth dependency rejects a missing/mismatched claim with `AUTH_SESSION_INVALIDATED`.

Verification and reset tokens use `secrets.token_urlsafe(32)`. Only SHA-256 hashes are persisted. Tokens expire, are one-time, and sibling unused tokens are invalidated during replacement/successful consumption.

Registration persists the user and token before attempting delivery, returns no JWT, and routes to verification-required UX. Candidate/Recruiter login returns HTTP 403 `EMAIL_NOT_VERIFIED` until verified. Migrated users continue to log in.

## Password Policy and Error Contract

The authoritative backend policy requires at least 8 characters, rejects whitespace-only values, caps passwords at 72 UTF-8 bytes, and rejects reuse of the current password for reset/change. Frontend validation mirrors it.

Security errors use `{ "detail": { "code": "...", "message": "..." } }`. Frontend code mapping covers `EMAIL_NOT_VERIFIED`, all verification/reset invalid-expired-used codes, `CURRENT_PASSWORD_INCORRECT`, `PASSWORD_SAME_AS_CURRENT`, `PASSWORD_POLICY_VIOLATION`, and `AUTH_SESSION_INVALIDATED`.

## Resend, Forgot, Reset, and Change Password

- `POST /api/v1/auth/resend-verification` always returns the same HTTP 202 contract for missing, verified, cooldown, or eligible accounts. Default cooldown is 60 seconds; eligible resend replaces older unused tokens.
- `POST /api/v1/auth/forgot-password` always returns the same HTTP 202 contract and leaks no account existence.
- Valid reset changes the hash, increments `auth_version`, consumes sibling reset tokens, and invalidates older JWTs.
- `POST /api/v1/account/change-password` requires the correct current password and also increments `auth_version`.
- Frontend success clears local auth and redirects to login for re-authentication.

## Email Service

`EmailService` owns SMTP and localhost verification/reset link construction. Routers contain no SMTP code. Missing/failing SMTP does not roll back an already committed account/token. Automated tests mock delivery or `send_email`; real SMTP calls = **0**.

## Frontend UX

Added `/verification-required`, `/verify-email?token=...`, `/forgot-password`, `/reset-password?token=...`, and protected `/candidate/settings`. `/recruiter/settings` now uses the real password form. Candidate and Recruiter both import `AccountSecurityForm`. Raw query tokens are not rendered into visible HTML.

## Files Changed

Backend production changes:

- `app/core/{auth_errors,config,dependencies,security}.py`
- `app/models/{user,auth_token}.py`, model exports
- `app/repositories/auth_token_repository.py`
- `app/services/{auth_service,email_service,user_service}.py`
- `app/routers/{auth,account}.py`, `app/main.py`
- `app/schemas/{auth,user}.py`
- `migrations/env.py`, `migrations/versions/c3f5a7d9e1b4_add_email_security.py`
- secret-free SMTP placeholders in `.env.test.example`

Frontend auth changes:

- `src/App.tsx`, `src/types/auth.ts`, `src/services/authService.ts`, `src/contexts/AuthContext.tsx`
- `src/utils/authSecurity.ts`
- auth flow pages and `src/components/auth/AuthFlowShell.tsx`
- `src/components/account/AccountSecurityForm.tsx`
- Candidate/Recruiter settings and Candidate navigation
- `tests/auth-email-security.test.mjs`

Backend auth tests and unrelated test factories were updated for the new verified-user/JWT contract. Unrelated pre-existing frontend modifications remain user-owned.

## Test Results

Backend:

- Auth-email focused: **13 passed**, 5 warnings, 44.85 s.
- Compatibility integration selection: **236 passed**, 7 warnings, 204.69 s.
- Follow-up failed-file verification: **27 passed**, 4 warnings, 3.37 s.
- Full regression: **1004 passed**, 10 warnings, 347.30 s.

Frontend:

- Full `node:test`: **120 passed**, 0 failed, 8.46 s.
- TypeScript + production build: **PASS** (2092 modules; existing bundle-size warning).
- Changed auth files lint: **PASS**.
- Full lint: one pre-existing failure only at `src/components/motion/ScrollReveal.tsx:24`; AUTH-EMAIL-01 introduced no lint errors.

Backend warnings are dependency deprecations, existing HTTP 422 constant deprecations, and the existing pytest cache-path warning.

## Migration Verification

Guarded TEST DB only:

```text
TEST_DB_UPGRADE=PASS
TEST_DB_DOWNGRADE=PASS
TEST_DB_REUPGRADE=PASS
ALEMBIC_CHECK=PASS
MIGRATION_BACKFILL_EXISTING_AND_ADMIN=PASS
```

The backfill probe created Candidate and ADMIN legacy-style rows, downgraded/re-upgraded, asserted verified state, non-null timestamps and `auth_version=0`, then deleted the probe rows.

## DB and External-call Safety

- Automated mutations: dedicated `gjob_db_test` only.
- Development DB writes: **0**.
- Real SMTP/Gmail/SendGrid/Resend calls: **0**.
- Google OAuth, SePay, AI/model calls added by this task: **0**.
- Task-owned temp directories and synthetic rows were cleaned; unrelated `.tmp` data was preserved.
- No credentials were added to source or this report.

## Manual SMTP Setup Required

Populate these yourself in the untracked backend `.env`:

```env
FRONTEND_BASE_URL=http://localhost:5173
EMAIL_VERIFICATION_TOKEN_TTL_MINUTES=30
PASSWORD_RESET_TOKEN_TTL_MINUTES=30
EMAIL_VERIFICATION_RESEND_COOLDOWN_SECONDS=60
MAIL_HOST=smtp.gmail.com
MAIL_PORT=587
MAIL_USERNAME=<your SMTP user>
MAIL_PASSWORD=<your provider app password/secret>
MAIL_FROM=<verified sender address>
MAIL_FROM_NAME=GJob
MAIL_STARTTLS=true
MAIL_TIMEOUT_SECONDS=10
```

For Gmail, create a supported App Password manually; do not use or commit an ordinary account password.

## Manual Local Email Test

Verification:

1. Start backend and frontend.
2. Register Candidate/Recruiter with a real email.
3. Confirm delivery and open the localhost verification link on the same computer.
4. Confirm verification and login succeed.

Reset:

1. Submit the same email from “Quên mật khẩu”.
2. Confirm delivery and open the localhost reset link.
3. Set a new password; confirm the old password fails and the new password works.
4. Confirm a JWT/session issued before reset/change is rejected.

Ngrok is optional only for links opened on another device.

## Limitations and Upgrade Evidence

Real provider delivery, spam placement, sender-domain policy, and Gmail setup require user-owned credentials. SMTP delivery is synchronous behind an abstraction; a production queue can later implement the same interface.

Upgrade to **AUTH-EMAIL-01 — LOCAL EMAIL VERIFIED** only after the user confirms receipt and successful localhost use of both a real verification email and reset email, plus old-password and stale-session rejection.
