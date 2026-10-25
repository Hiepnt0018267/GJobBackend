# AUTH-GOOGLE-01 v2 — Google Identity + Safe Linking

## Final Status

**AUTH-GOOGLE-01 v2 — LOCAL CONTRACT VERIFIED**

Real Google localhost E2E remains user-operated after configuring a Web OAuth Client ID.

## Gates and Baseline

- Backend checkpoint: `1a8cbb8 feat: complete AUTH-EMAIL-01`.
- Frontend checkpoint: `44e4e13 feat: complete AUTH-EMAIL-01`.
- TEST database guard: `gjob_db_test@loopback:5433`; DEV and TEST identities differ.
- Normalized-email collision preflight: zero collisions in DEV and TEST.
- Backend baseline: 32 passed after using a workspace basetemp; initial Windows temp-directory access failure was environmental.
- Frontend baseline: 23 passed; typecheck passed.

## Security and Data Model

- Shared `normalize_email` applies trim + casefold to local registration/login lookups and Google matching.
- Migration normalizes existing email data, fails closed on collisions, adds a DB-enforced unique `lower(email)` index, and makes `password_hash` nullable.
- `user_identities` uses Google `sub` with unique `(provider, provider_subject)` and `(user_id, provider)` constraints.
- `google_flow_tokens` stores hashed one-time `jti` records for onboarding and linking; raw flow tokens are not stored.
- Google-only users have `password_hash = NULL`; password login returns generic `INVALID_CREDENTIALS`.

## Google Verification and Flows

- Google Identity Services official rendered button uses popup callback and `VITE_GOOGLE_CLIENT_ID`.
- Backend `GoogleCredentialVerifier` uses `google-auth`, validates the configured audience and requires `sub`, email and `email_verified=true`; frontend claim data is never trusted.
- Existing identity logs into the same active non-admin User and preserves role/subscription.
- Matching verified local email returns `GOOGLE_ACCOUNT_LINK_REQUIRED`; linking needs the correct local password or the matching authenticated GJob session.
- Matching unverified local email returns `LOCAL_ACCOUNT_VERIFICATION_REQUIRED`; no identity, verification mutation or JWT is created.
- Admin Google login/link is rejected with `GOOGLE_ADMIN_LINK_NOT_ALLOWED`.
- New users receive a one-time onboarding token, confirm full name, and choose only Candidate or Recruiter.
- Normal GJob JWT issuance continues to include current `auth_version`; Google login does not increment it.

## Password and Account UI

- `UserPublic.has_local_password` is the only password-state detail exposed.
- Candidate and Recruiter settings reuse `AccountSecurityForm`: local accounts change password; Google-only accounts set one.
- Set Password enforces the existing policy, increments `auth_version`, and frontend signs out for re-login.
- Forgot-password remains generic and creates no reset token for Google-only users.
- Settings also expose authenticated-session Google linking through the official GIS button.

## Migration and Tests

- TEST DB downgrade → re-upgrade → `alembic check`: PASS, no pending operations.
- Focused backend Google + AUTH-EMAIL/entitlement regression: **43 passed**, including password/session linking, replay rejection, Admin rejection, Google-only forgot-password, email normalization, verifier audience/email verification, and paid-subscription preservation.
- Full backend regression: **1015 passed**, 10 pre-existing deprecation/cache warnings, 455.01s.
- Focused frontend auth/Google: 15 passed.
- Full frontend regression: **128 passed**.
- Frontend typecheck and touched-file lint: PASS. Full-project lint reports one pre-existing out-of-scope error at `src/components/motion/ScrollReveal.tsx:24` (`react-hooks/set-state-in-effect`); AUTH-GOOGLE files have zero lint errors.
- Production build: PASS; existing large-chunk warning remains.
- Automated external calls: 0 Google, 0 SMTP, 0 SePay/bank, 0 AI/model.
- DEV DB writes: 0. Synthetic Google test rows are cleaned from TEST DB.

## Files and Configuration

- Backend adds email normalization, Google verifier/service, identity/flow-token models, auth/account endpoints, migration, and focused tests.
- Frontend adds GIS UI, discriminated response types/services, session adoption, role/link UX, and Set Password behavior.
- Backend env: `GOOGLE_CLIENT_ID=<Web OAuth client ID>`.
- Frontend env: `VITE_GOOGLE_CLIENT_ID=<same Web OAuth client ID>`.
- No Google client secret is used or exposed.

## Manual Google Setup and E2E

1. In Google Cloud Console configure the OAuth consent screen.
2. Create an OAuth 2.0 Client ID of type **Web application**.
3. Add Authorized JavaScript origin `http://localhost:5173`.
4. GIS popup callback needs no redirect URI.
5. Put the client ID in both env variables above and restart backend/frontend.
6. Manually test: new Candidate, new Recruiter, verified local password-link, unverified local rejection, Google-only Set Password, Admin rejection, and casing duplicate prevention.

## Limitations

- No real Google credential was used during automated verification.
- Google linking status is not separately exposed as `linked_providers`; pressing the settings Google button again safely authenticates the already-linked identity.
- Status can become **LOCAL GOOGLE VERIFIED** only after the user confirms every manual localhost case above.
