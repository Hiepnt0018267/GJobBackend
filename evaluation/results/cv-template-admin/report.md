# CV-TEMPLATE-ADMIN-01

## Final Status

**CV-TEMPLATE-ADMIN-01 — IMPLEMENTED, MANUAL QA PENDING**

Implementation and automated verification are complete. Manual browser QA is pending because both available Windows/browser-control runtimes fail to start with `The system cannot find the path specified (os error 3)`.

## Gap Matrix

| Area | Initial status | Evidence / resolution |
|---|---|---|
| Renderer registry and validation | SATISFIED | Shared backend enum/manifest and frontend registry already cover all seven registered renderers; contract tests remain green. |
| ATS authority and read-only display | SATISFIED | Status and `qualification_version` come from the renderer qualification manifest; Admin has no ATS mutation field. |
| Taxonomy, styles and atomic updates | SATISFIED | Existing taxonomy API, relationship validation, duplicate rejection and transaction rollback were retained. |
| Strict theme configuration and live preview | SATISFIED | Typed allowlist, unknown-field rejection, real renderer pipeline and synthetic fixtures already existed. |
| Snapshot preservation | SATISFIED | Existing `CVPresentation.template_config_snapshot` contract prevents Admin default changes from mutating saved CV presentation. |
| Usage count, layout lock and archive safety | SATISFIED | Usage derives from `CVPresentation`; backend locks layout when used and uses safe archive semantics. |
| Authorization and matching firewall | SATISFIED | Admin role dependencies and regression tests already cover mutations; template metadata does not enter canonical content or matching. |
| Admin list data and filter UX | PARTIAL → RESOLVED | Added code, styles, ATS, usage and updated date display; added renderer and ATS controls with URL persistence and page reset. |
| Admin-create code contract | PARTIAL → RESOLVED | `code` is now required, validated, unique and immutable; Admin create no longer falls back to `LEGACY_*`. |
| Thumbnail preview/save behavior | PARTIAL → RESOLVED | Added broken-image fallback; file selection remains local and upload occurs only during Save. |
| Dirty-state/save UX | PARTIAL → RESOLVED | Added unload and same-origin navigation warning; Cancel/navigation does not mutate; failed saves retain component state. |
| Server-side P0 renderer/ATS filters | MISSING → RESOLVED | Added typed API query parameters and repository filters; ATS filter is derived from the qualification manifest. |
| P1 filters | SATISFIED AS OPTIONAL | Not added because P0 fulfills the mandatory contract; avoiding a second parallel discovery query kept scope bounded. |
| Manual UI QA | BLOCKED | Windows/browser automation runtime cannot start; no unsafe fallback or DEV mutation was used. |

## Frontend Worktree

The frontend worktree was already dirty with prior CV work. Existing changes were preserved; no reset, clean, checkout or auto-commit was used. `git diff --check` reports only existing LF→CRLF conversion warnings and no whitespace errors.

## Backend Worktree

The backend worktree was already dirty with prerequisite CV presentation, renderer, taxonomy and recommendation work. Existing changes were preserved; no reset, clean, checkout or auto-commit was used. `git diff --check` reports only existing LF→CRLF conversion warnings and no whitespace errors.

## Pre-change Baseline

- Database guard: `SELECT current_database()` returned exactly `gjob_db_test`; the configured database name has the required `_test` suffix.
- Frontend: `npm.cmd test` → **219/219 passed**.
- Backend focused suite (admin template, taxonomy, renderer contract, presentation, matching firewall, CVs) → **51 passed**, 2 dependency deprecation warnings.
- Initial direct `pytest` invocation failed because the package import context was absent; rerunning with `venv\Scripts\python.exe -m pytest` fixed it.
- The first pytest temp location was denied by the environment; rerunning with workspace-local `--basetemp` and cache completed successfully.

## Existing Architecture

Admin creates/configures a `CVTemplate` instance backed by a registered code renderer. Candidate canonical CV content is stored separately from `CVPresentation`; presentation snapshots and candidate overrides feed the shared renderer pipeline. ATS qualification is manifest-owned and read-only. Template metadata, theme, taxonomy, featured state and thumbnail remain outside the CV–JD matching input.

## Files Changed

Backend task changes:

- `app/schemas/admin_cv_template.py`
- `app/routers/admin_cv_templates.py`
- `app/services/admin_cv_template_service.py`
- `app/repositories/admin_cv_template_repository.py`
- `tests/test_admin_cv_templates.py`
- `tests/test_database_growth.py`

Frontend task changes:

- `src/components/admin/cv-templates/AdminCVTemplateFilters.tsx`
- `src/components/admin/cv-templates/AdminCVTemplateForm.tsx`
- `src/pages/admin/AdminCVTemplateEditPage.tsx`
- `src/pages/admin/AdminCVTemplatesPage.tsx`
- `src/types/adminCVTemplate.ts`
- `tests/cv-template-catalog.test.mjs`

The repositories contain other pre-existing dirty changes that are not attributed solely to this task.

## Migration Decision

New migration created specifically for CV-TEMPLATE-ADMIN-01: **0**. Existing prerequisite migrations in the dirty worktree were not modified for this task. No ATS status/version columns were added.

## Admin List

Cards now show thumbnail/fallback, name, code, renderer badge, styles, active, featured, ATS status, authoritative usage count and updated date. Relative media URLs are resolved through the existing API asset helper; failed images are hidden so the fallback remains visible.

## Filters

Mandatory P0 filters are present: search, active/inactive, featured, renderer/layout and ATS status. Renderer and ATS filtering run server-side, persist in the query string and reset the page. Search now covers code, name and description.

## Create / Edit

Create retains registered renderer selection, taxonomy, style/experience arrays, typed theme defaults, active/featured and sort order. Edit keeps code immutable and disables renderer selection when `usage_count > 0`. Thumbnail selection is local until Save; validation and API errors leave the draft intact.

## Template Code

Admin create requires `code`, accepts only uppercase letters, digits and underscores with a leading uppercase letter, rejects duplicate codes with HTTP 409 and does not silently generate `LEGACY_*`. Update schema forbids code changes.

## Renderer Contract

Only values from `CVTemplateLayoutKey` are accepted. Frontend uses the existing renderer option registry; cross-repo renderer contract tests remain green. No renderer, raw HTML/CSS editor or drag/drop builder was added.

## Taxonomy

The existing taxonomy endpoint is reused. Backend validates existence, industry-position relationships and duplicates. Multiple association updates remain within the existing database transaction and roll back together on failure.

## Theme Config

The existing `CVTemplate.theme_config` remains the only persistence contract. Typed fields, values and section visibility are validated; unknown JSON fields are rejected. Preview changes remain local until Save.

## Live Preview

Admin preview continues to use the production renderer pipeline and theme resolution with synthetic NORMAL/MINIMAL/LONG data. It is read-only, defaults to Vietnamese and does not create or patch a Candidate CV or load real PII.

## Snapshot Preservation

Regression coverage confirms a saved CV retains its template snapshot after Admin changes template defaults, while a newly created CV receives the new defaults.

## ATS Read-only

ATS status and `ats-v1` qualification version are computed from the renderer qualification manifest. Admin UI displays these values and provides no override. ATS filtering maps status to qualified layout keys in the backend service, not through a UI renderer→ATS map.

## Usage Count

Usage count is computed from `CVPresentation.template_id`, not editable metadata and not the deprecated content-side template field.

## Layout Lock

Backend returns HTTP 409 for a layout change when usage is greater than zero. Frontend disables the selector and explains why. Unused-template layout changes remain allowed.

## Active / Featured

Inactive templates cannot be featured and do not appear in the Candidate new-selection catalog. Existing CVs still resolve them. Active/featured mutations reconcile against server state through the existing mutation/refetch flow.

## Delete / Archive Safety

Delete uses the existing safe archive behavior, preserves the template and its associations for existing presentations, and removes it from new-selection catalog results. Regression tests cover no orphaning and continued existing-CV rendering.

## Thumbnail

Existing storage/upload endpoints and validation are reused. The UI validates JPG/PNG/WEBP and 5 MB before submit, resolves backend-relative URLs, and retains a visible fallback on broken images. Selection alone performs no mutation.

## Authorization

Existing backend tests cover Admin-only create/update/thumbnail/status/archive endpoints and reject Candidate/Recruiter access. Frontend route protection is not treated as the authorization boundary.

## Public Catalog Regression

Catalog and renderer tests confirm inactive/archived templates are excluded from new selection, registered renderer data remains compatible, and existing Candidate flows are unaffected.

## Candidate Existing-CV Regression

Presentation/snapshot tests confirm existing CVs keep resolving renderer/config after template deactivation or archival and do not receive changed template defaults retroactively.

## Matching Firewall

`tests/test_match_regression_contract.py` remains green. Admin metadata, taxonomy, theme, thumbnail, featured and ATS qualification do not alter canonical CV mapping, fingerprint, embedding, cache, score, precompute or ranking. No matching source was modified by this task.

## Backend Tests

Final command:

```text
venv\Scripts\python.exe -m pytest -q --basetemp .tmp\pytest-cv-template-admin-final -o cache_dir=.tmp\pytest-cache-cv-template-admin-final tests/test_admin_cv_templates.py tests/test_cv_template_taxonomy.py tests/test_cv_renderer_contract.py tests/test_cv_presentation.py tests/test_match_regression_contract.py tests/test_cvs.py tests/test_database_growth.py::test_admin_mutations_write_safe_audit_logs
```

Result: **52 passed**, 2 dependency deprecation warnings. `venv\Scripts\python.exe -m compileall -q app` also passed.

## Frontend Tests

- Focused admin catalog contract: **6/6 passed**.
- Full `npm.cmd test`: **221/221 passed**.
- Repeated Vite test warning: HMR port 24678 already in use; tests still completed successfully.

## TypeScript

PASS through `npm.cmd run build` (`tsc -b`).

## ESLint

PASS through `npm.cmd run lint` with zero errors and zero warnings.

## Production Build

PASS through `npm.cmd run build` using Vite 8.2.2. Existing non-fatal warning: HomePage output chunk exceeds 500 kB after minification.

## Manual QA

Pending due to environment blocker. Both the in-app browser controller and the Computer Use Node runtime fail at startup with:

```text
failed to start Node runtime: The system cannot find the path specified. (os error 3)
```

No manual create/upload/toggle/archive actions were attempted and no DEV business data was changed. The required A–Q browser matrix must be rerun after the Windows automation runtime is repaired.

## External Calls

**0** Gemini, Ollama, embedding provider, SMTP, Google, SePay, translation API or arbitrary external HTTP calls during automated verification.

## DEV Database Writes

**0** DEV business-data writes. DB-backed verification ran only against guarded `gjob_db_test`; no DEV seed or migration was executed.

## Limitations

- Manual visual and interaction QA remains pending because of the Node runtime startup failure.
- P1 style/industry/position/experience filters were intentionally not added; they are optional and P0 filters are complete.
- Saving edited metadata and then uploading a selected thumbnail uses the existing two-request API workflow; each backend operation has its own validation/rollback, but there is no cross-request distributed transaction.
- Existing LF→CRLF and dependency/chunk-size warnings remain non-blocking and were not introduced as functional regressions by this task.
