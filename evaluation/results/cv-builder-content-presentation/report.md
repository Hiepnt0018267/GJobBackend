# CV-BUILDER-02 — Content / Presentation Separation

## Scope

Implemented CV-BUILDER-02 only. CV-TEMPLATE-01, translation, ATS scoring, AI writing/review, and matching algorithm changes were not started.

## MATCH-REGRESSION Blocker

The former strict xfail for a template-only legacy PATCH is now a normal passing test. Presentation-only changes no longer enqueue `precompute_entity`.

## Worktree Snapshot

- Backend starting branch head: `c79a079`.
- Frontend starting branch head: `21a10b8`.
- Pre-existing untracked backend paths `.tmp/`, `evaluation/results/match-regression-baseline/`, and `tests/test_match_regression_contract.py` were preserved.
- No reset, clean, stash, commit, or unrelated overwrite was performed.

## TEST DB Gate

- DEV: `gjob_db` on loopback port 5433.
- TEST: `gjob_db_test` on loopback port 5433.
- URLs and database identities were distinct; repository database guards passed (5 tests).
- All migrations and mutation tests targeted TEST only.

## Source Review and `CV.template_id` Dependency Map

Reviewed model/schema/router/service/repository update paths, canonical mapper, fingerprint/cache/precompute lifecycle, candidate/admin/recruiter application previews, admin CV filtering, template usage/delete protection, frontend editor/service/types, migrations, fixtures, and MATCH-REGRESSION tests.

Consumers were migrated as follows:

- Candidate CRUD and serialization: `CV.presentation` plus derived flattened aliases.
- Admin CV template filter: join `cv_presentations.template_id`.
- Template usage/delete protection: count `CVPresentation.cv_id`.
- Candidate, recruiter, and admin application previews: eager-load `CV.presentation.template`.
- Admin CV audit preview: eager-load `CV.presentation.template`.
- Test cleanup/fixtures: use `CVPresentation.template_id` where a SQL expression is required.
- Frontend legacy consumers: continue reading derived `template_id` and `template`; new code also understands `presentation`.

## Pre-change Baseline

- Backend focused baseline: 138 passed, 1 expected xfail, 4 warnings.
- Frontend baseline: 156 passed.
- TypeScript baseline: passed.

## Frozen Decisions

- No canonical fingerprint column was added.
- `fingerprint_cv(build_cv_matching_input(cv))` remains the matching lifecycle source of truth.
- Canonical mapper, scoring weights, embedding provider/model, ranking semantics, and entitlements were unchanged.

## Target Data Model and Invariants

- `cvs.template_id` was removed.
- `cvs.content_version` is a non-null revision counter with initial value 1.
- `cv_presentations.cv_id` is both PK and FK to `cvs.id`, with `ON DELETE CASCADE`.
- `cv_presentations.template_id` references `cv_templates.id` with `ON DELETE RESTRICT`.
- Presentation has bounded locale (`vi`/`en`), color token, supported font enum, strict known-section visibility, `presentation_version`, and timestamps.
- Builder creation always creates exactly one presentation in the same transaction.
- Uploaded creation creates no presentation; presentation mutation is rejected.
- The shared PK enforces at most one presentation. Cross-table conditional existence cannot be expressed by an ordinary PostgreSQL CHECK, so the exactly-one/zero rule is enforced by migration verification and service creation/mutation rules.

## Constraint Migration, Upgrade, Backfill, and Downgrade

- Upgrade creates enums/table/index and `content_version`, backfills only Builder rows from the old template FK, verifies missing Builder and invalid Uploaded counts, rewrites `ck_cvs_source_metadata`, then removes the old FK/index/column.
- Uploaded rows receive no presentation.
- Downgrade restores `cvs.template_id`, copies Builder selections back, verifies Builder/Uploaded legacy invariants, restores the original FK/index/check, and removes the new table/types/version column.
- TEST round-trip with Builder A, Builder B, and Uploaded passed through downgrade → upgrade → downgrade → re-upgrade without losing template choices.
- `alembic check`: no new upgrade operations detected.

## Content, Presentation, and Legacy Lifecycles

- Added `PATCH /api/v1/candidate/cvs/{cv_id}/content`.
- Added `PATCH /api/v1/candidate/cvs/{cv_id}/presentation`.
- Preserved `PATCH /api/v1/candidate/cvs/{cv_id}` as the compatibility adapter.
- Legacy mixed updates validate first and commit content plus presentation once, so presentation validation failure cannot leave content partially saved.
- Owner lookup preserves the existing ownership-neutral 404 behavior. Recruiters/admins have no candidate presentation mutation route.

## Version and Fingerprint Semantics

- Actual document/content or document metadata change increments `content_version` once.
- Actual presentation change increments `presentation_version` once.
- No-op updates increment neither.
- Presentation-only changes do not change `content_version`.
- Content-only changes do not change `presentation_version`.
- Title is document metadata: title-only updates increment `content_version`, but the unchanged fingerprint prevents matching work.
- Matching-relevant content remains exactly what the existing mapper selects: objective, skills, experience, education, projects, certificates, languages, and personal address/location.
- Other personal/contact data, title, and managed photo remain outside the matching mapper. Template, locale, color, font, and section visibility are presentation-only.

## Background Precompute, Embedding, and Cache

- Fingerprints are calculated before and after document/legacy updates without persistence.
- Background precompute is added only after a successful commit and only when fingerprints differ.
- The explicit presentation endpoint does not compute or invoke matching lifecycle work.
- Template, locale, color, font, and section visibility preserve canonical input, fingerprint, cache identity, embedding call count, and match score within `1e-12`.
- Hiding certificates only changes presentation JSON; certificate content remains stored.
- A real skill/content change changes the fingerprint and retains the existing precompute behavior.

## Admin, Template Usage, and Preview Compatibility

- Admin template usage/filter queries now use `cv_presentations`.
- Used-template layout change/delete protection still passes.
- Candidate, recruiter, admin, and application preview repositories resolve Builder templates through presentation.
- API responses expose `presentation` and retain flattened `template_id`/`template` derived from that relationship.
- Uploaded responses expose `presentation = null`, `template_id = null`, and `template = null`.

## Frontend Adaptation

- CV types include presentation metadata and both revision counters.
- `cvService` exposes separate content and presentation PATCH methods while retaining legacy PATCH.
- Editor computes `contentChanged` and `presentationChanged` independently.
- Content-only save uses `/content`; template-only save sends only `template_id` to `/presentation`; mixed save uses one atomic legacy PATCH.
- Successful mutation refetches the CV from backend truth.
- Uploaded CVs continue to be blocked from the Builder editor.
- Locale/color/font/visibility API contracts are ready, but this task intentionally adds no new UI controls for later localization/theme work.

## Test Results

Focused backend final:

- CV presentation, MATCH-REGRESSION, migration round-trip, and admin template tests: 22 passed.
- The former template-only precompute xfail is now PASS.

Full backend final:

- 1090 passed, 0 failed, 9 deprecation warnings.

Frontend final:

- Node tests: 158 passed, 0 failed.
- CV content/presentation focused tests: 2 passed.
- TypeScript typecheck: passed.
- ESLint on all touched frontend files and the new test: passed.
- Production build: passed; existing large-chunk advisory remains non-blocking.

## DB and External-call Safety

- Final read-only verification: DEV `gjob_db` remains at `f0b2d5e8c3a7`; TEST `gjob_db_test` is at `a6c1e9f4b2d8`.
- Synthetic task users remaining in both databases: 0.
- DEV DB writes: 0.
- Automated tests used lifecycle/provider isolation; no real embedding, Ollama, Gemini, Google, SMTP, SePay, or external HTTP calls were made by this task.

## Limitations

- Flattened `template_id`/`template` remain as transitional object/API aliases and should be removed only in a separately versioned compatibility cleanup.
- PostgreSQL ordinary CHECK constraints cannot enforce a child-row existence rule across tables; direct out-of-band SQL can bypass the Builder/Uploaded service invariant.
- Presentation preference controls beyond the existing template selector are contract-ready, not UI-exposed in this task.

## Final Status

**CV-BUILDER-02 — LOCAL CONTRACT VERIFIED**

CV-TEMPLATE-01 is now safe to start as a separate task.
