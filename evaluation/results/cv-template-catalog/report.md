# CV-TEMPLATE-01 v2 — Template Taxonomy & Catalog

## Scope

Implemented the CV template taxonomy, public catalog filters, deterministic preview, Admin taxonomy assignment, and safe Builder template selection. ATS certification/filtering, VI/EN template localization, AI recommendation, AI writing/review/translation, and CV–JD assist remain out of scope.

## Prerequisites

- MATCH-REGRESSION-00 remained frozen.
- CV-BUILDER-02 was present locally with content/presentation separation.
- Required parent revision was `a6c1e9f4b2d8`.
- New revision is `c7d2e4f6a8b0` with `down_revision = a6c1e9f4b2d8`.

## Worktree Snapshot

Both repositories were already dirty before this task because the uncommitted CV-BUILDER-02 work was present. No reset, clean, checkout, or auto-commit was performed. Existing changes and untracked evaluation artifacts were preserved.

Backend baseline commit: `c79a079`. Frontend baseline commit: `21a10b8`.

## TEST DB Gate

- DEV database: `gjob_db`
- TEST database: `gjob_db_test`
- URLs were distinct.
- TEST database name ended in `_test`.
- Pytest safety guard remained active.

## Source Review

The existing domain already had Admin CRUD, audit logging, thumbnail storage, featured/active states, usage counting, public catalog listing, Builder creation, and template selection. The implementation extends those paths rather than adding a competing catalog.

## Existing Renderer Architecture

There are exactly three real renderer families: `MODERN`, `CLASSIC`, and `MINIMAL`. No fake templates or renderers were created.

## Existing Archive/Delete Semantics

The existing DELETE route performs a soft archive (`is_deleted=true`, `is_active=false`, `is_featured=false`). Active templates in use remain blocked until deactivated. Associations are retained on soft archive. A physical hard-delete route was not added; the existing `CVPresentation.template_id` foreign key remains `ON DELETE RESTRICT`.

## Pre-change Baseline

- Focused backend baseline: `60 passed`.
- Frontend baseline: `158 passed`.
- TypeScript baseline: passed through `npx tsc --noEmit` (the repository has no `typecheck` npm script).

## Taxonomy Design

Taxonomy is normalized and read-only. Admin may assign seeded values to templates but cannot create, rename, or delete industries or positions.

## Industry Groups

Seeded 8 stable codes:

`IT_SOFTWARE`, `SALES_BUSINESS`, `MARKETING`, `ACCOUNTING_FINANCE`, `HR_ADMIN`, `LOGISTICS_SUPPLY_CHAIN`, `ENGINEERING`, and `DESIGN_CREATIVE`.

## Job Positions

Seeded the bounded 29-position set from the task. Codes are canonical API identifiers; Vietnamese names are display labels.

## Position–Industry Mapping

Mappings use `cv_job_position_industries` with a composite primary key. `UI_UX_DESIGNER` maps to both `DESIGN_CREATIVE` and `IT_SOFTWARE`; other positions retain their explicit primary industry mapping.

## Experience Levels

`STUDENT`, `FRESHER`, `JUNIOR`, and `EXPERIENCED` are stored as multi-value assignments in `cv_template_experience_levels`.

## Styles

`MINIMAL`, `MODERN`, `PROFESSIONAL`, and `CREATIVE` are stored as multi-value assignments in `cv_template_styles`. `ATS` is not a style and was not introduced.

## Renderer vs Style

`layout_key` selects the React renderer. Styles only describe catalog presentation. A `CLASSIC` renderer may therefore have both `PROFESSIONAL` and `MINIMAL` styles without changing its rendering implementation.

## Template Code Strategy

`cv_templates.code` is `NOT NULL` and unique. It is accepted at creation and intentionally absent from the update schema, making it immutable through the Admin API. The new Admin UI requires an explicit uppercase code. For compatibility with older Admin clients that omit the new field, the backend creates a deterministic `LEGACY_<NEW_TEMPLATE_UUID_HEX>` code.

## Legacy Code Backfill

Known seeded templates receive:

- `GENERAL_MODERN_01`
- `GENERAL_CLASSIC_01`
- `GENERAL_MINIMAL_01`

All other pre-existing templates receive `LEGACY_<UUID_HEX>` derived from their existing UUID, never a random migration value.

## Default Template Mapping

Default mapping uses the three stable IDs from the original template catalog migration and verifies the corresponding `layout_key`; it does not depend on mutable display names or row order.

## Data Model

Added:

- `cv_industry_groups`
- `cv_job_positions`
- `cv_job_position_industries`
- `cv_template_industries`
- `cv_template_positions`
- `cv_template_experience_levels`
- `cv_template_styles`
- `cv_templates.code`

All association tables use composite primary keys, preventing duplicate assignments at the database layer.

## Migration

Upgrade, focused migration test, and deterministic seed verification passed. TEST currently contains 8 industries, 29 positions, and all three expected default codes.

## Round-trip Semantics

`head → a6c1e9f4b2d8 → head` passed on TEST. Template rows and Candidate CV template selections survive. Seed taxonomy and deterministic default/legacy codes are recreated. Runtime taxonomy assignment edits are intentionally not preserved after the taxonomy tables are dropped during downgrade.

## Public Catalog Filters

The existing `GET /api/v1/cv-templates` remains the only public catalog endpoint. With no query it retains active/unarchived ordering and inclusion behavior. It now accepts `industry_group`, `job_position`, `experience_level`, and `style`.

Filters use AND across supplied dimensions and SQLAlchemy `EXISTS` semantics through relationship `.any()`, so templates with multiple assignments occur only once. Unknown taxonomy, experience, or style values return 422. Position works without an industry filter. No public inactive/archive filter was added.

## Taxonomy Discovery API

Added read-only `GET /api/v1/cv-template-taxonomy`, returning industries with their positions plus bounded experience and style values. It requires no Candidate CV content.

## Admin Assignment Management

Existing create/update endpoints accept industry, position, experience, and style assignments. Code is only editable on create. Existing generic template audit records capture changed assignment field names. No taxonomy CRUD screen or endpoint was added.

## Industry–Position Invariant

Every assigned position must intersect at least one assigned template industry. The service validates the complete proposed assignment set before mutation. Invalid or duplicate assignments return 422 and preserve all previous associations.

## Soft Archive / Hard Delete

Soft archive retains the template and taxonomy links while removing it from the public catalog. Existing CVs continue to render. No physical hard-delete API exists; the database continues to block physical deletion of referenced templates through `ON DELETE RESTRICT`.

## Library UX

The Candidate library now has compact selectors for ngành nghề, vị trí, kinh nghiệm, and phong cách; loading, API error, clear-all, and the exact filtered empty state are supported. Position options are narrowed from taxonomy when an industry is selected without auto-selecting a position.

## Preview UX

Cards open an accessible modal rendered through the existing renderer and deterministic `createSampleCVData`. Preview uses synthetic data, performs no CV request, and issues no PATCH or persistence call.

## Editor Save Semantics

The editor retains local template selection. Clicking another template updates only local preview state. Explicit Save routes template-only changes to the presentation endpoint; mixed content/presentation edits retain the existing safe legacy atomic flow; successful saves refetch the CV. Uploaded CVs remain outside the Builder presentation lifecycle.

## Matching Regression

The frozen matching suite remained green. Template browsing, filtering, preview, and Admin metadata updates do not touch canonical content, fingerprinting, embeddings, cache invalidation, precompute, or score weights. Template-only Save keeps content version/fingerprint stable, increments presentation version, and leaves score equal within `1e-12`.

## Backend Tests

- Focused backend after implementation: `65 passed`.
- New coverage includes taxonomy discovery, seeded bounds, code immutability, normalized multi-value assignments, invariant validation, atomic rollback, AND filters, invalid-code 422, duplicate-free results, legacy unclassified behavior, soft archive retention, and migration round-trip.

## Frontend Tests

- Full node:test: `162 passed`.
- TypeScript: `npx tsc --noEmit` passed.
- ESLint on every touched frontend file passed.
- Production build passed.
- Vite reported only the pre-existing-style large-chunk advisory; it did not fail the build.

## Full Regression

- Backend full pytest: `1095 passed, 9 warnings`.
- Warnings are dependency/HTTP status deprecations and unrelated to this task.
- `git diff --check` passed in both repositories (line-ending notices only).
- TEST-targeted `alembic check`: `No new upgrade operations detected`.

## DEV/TEST DB Safety

Important exception: direct Alembic verification commands initially used repository `DATABASE_URL`, so DEV was transiently upgraded from `f0b2d5e8c3a7` to the new head. This violated the requested `DEV writes = 0` condition. The mistake was detected before handoff and DEV was downgraded back to its original `f0b2d5e8c3a7` revision.

Post-recovery read-only checks:

- DEV revision: `f0b2d5e8c3a7`
- TEST revision: `c7d2e4f6a8b0`
- DEV `cv_presentations` table: absent
- DEV taxonomy tables: absent
- DEV CV source/template invariant: 3 Builder rows have templates; 36 Uploaded rows have no template

The net DEV schema is restored, but the historical write count is not zero. Therefore this report does not claim `LOCAL CONTRACT VERIFIED`.

## External-call Safety

Automated tests made 0 Gemini, Ollama, embedding API, Google, SMTP, SePay, or other external HTTP calls. Existing pytest isolation guards remained active.

## Limitations

- Only the three genuine renderers exist.
- Taxonomy labels are currently Vietnamese; localization is deferred.
- ATS metadata/certification is deferred.
- Native multi-selects in the Admin form prioritize correctness and accessibility over a richer tag-picker UX.
- Runtime taxonomy edits cannot survive a downgrade that removes their tables.
- Because of the recovered DEV migration incident, the strict `DEV writes = 0` acceptance condition was not achieved even though DEV was restored.

## Final Status

**CV-TEMPLATE-01 v2 — IMPLEMENTED; NOT ELIGIBLE FOR “LOCAL CONTRACT VERIFIED” DUE TO THE RECOVERED DEV DB WRITE INCIDENT.**

All functional, migration, matching, authorization, privacy, backend, and frontend checks passed. CV-I18N-01 is technically safe to start from the code-contract perspective, but the next task should use explicitly TEST-targeted Alembic commands from the first migration operation.
