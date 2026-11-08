# CV-TEMPLATE-CONFIG-01 v2

## Final Status

**CV-TEMPLATE-CONFIG-01 v2 — LOCAL CONTRACT VERIFIED**

The implementation now has one explicit presentation hierarchy:

`renderer defaults < backend-owned template snapshot < Candidate overrides`

Presentation updates remain outside canonical CV content and the CV–JD matching identity.

## Worktree Snapshot

- Backend workspace: `C:\DATN\GJobBackend`; starting/current Git HEAD `c79a079`.
- Frontend workspace: `C:\DATN\GJobFrontend`; starting/current Git HEAD `21a10b8`.
- Both worktrees already contained uncommitted work from prerequisite CV tasks. It was preserved; no reset, clean, checkout, or commit was performed.
- Final `git diff --check`: pass in both repositories. Git only reported the existing LF/CRLF conversion notices and inaccessible pre-existing temporary directories during status enumeration.

## TEST DB Hard Gate

- `TEST_DATABASE_URL` was used explicitly before every migration/check/DB-mutating pytest run.
- `SELECT current_database()` returned exactly `gjob_db_test`.
- `_test` suffix assertion: pass.
- Development DB inequality assertion (`gjob_db_test != gjob_db`): pass.
- Starting revision: `d8e3f5a7b9c1`.
- Final revision: `e9f4a6b8c0d2`.

## DEV Verification

- DEV database: `gjob_db`.
- Revision before/after: `c7d2e4f6a8b0`.
- CV templates before/after: `97`.
- CV presentations before/after: `3`.
- Pre-task safe checksums were recorded for template themes and presentations.
- Final DEV verification used an explicit read-only transaction and rolled it back.
- No migration, seed, test, backfill, or application mutation targeted DEV.

## Pre-change Baseline

- Focused backend baseline: `26 passed`.
- Frontend baseline: `168 passed`.
- DEV baseline: revision `c7d2e4f6a8b0`, 97 templates, 3 presentations.
- Renderer head before this task: `d8e3f5a7b9c1`.

## Existing Config Audit

| Field | Current owner before task | Current semantics before task | Used where | Decision | Final owner | Final semantics |
|---|---|---|---|---|---|---|
| `primary_color` | `CVTemplate.theme_config` | Template accent color | Admin config and renderer theme | Keep and extend | Template default, snapshot, optional Candidate override | Canonical primary/accent color |
| `color_scheme` | `CVPresentation` | Small legacy named palette | Candidate presentation | Migrate and remove | None | Mapped deliberately to `primary_color`; no competing color model |
| `font_family` | Template config and presentation column | Default font plus Candidate font | Admin and Candidate rendering | Normalize ownership | Template default, snapshot, optional Candidate override | Allowlisted browser/PDF-safe font |
| `font_scale` | Template config | Bounded template font size | Renderer theme | Keep and extend | Template default, snapshot, optional Candidate override | `SMALL/NORMAL/LARGE` |
| `section_spacing` | Template config | Global vertical spacing between sections | Renderer layout | Keep | Template default, snapshot, optional Candidate override | `COMPACT/NORMAL/RELAXED` presentation density |
| `density` | Absent | No established semantics | None | Do not add | None | Avoids duplication with `section_spacing` |
| `line_spacing` | Absent | N/A | N/A | Add | Template default, snapshot, optional Candidate override | Text line height: `COMPACT/NORMAL/RELAXED` |
| `heading_style` | Template config | Bounded heading decoration | Renderer headings | Keep and extend | Template default, snapshot, optional Candidate override | `SOLID/UNDERLINE/MINIMAL` |
| `section_visibility` | `CVPresentation` | Candidate per-section visibility | Renderer only | Migrate | Candidate overrides | Hides presentation only; never deletes content |
| `default_section_visibility` | Absent | N/A | N/A | Add | Template default and snapshot | Template-level section visibility inherited by Candidate |

## Canonical Field Decisions

The canonical config is:

- `primary_color`
- `secondary_color`
- `font_family`
- `font_scale`
- `section_spacing`
- `line_spacing`
- `heading_style`
- `default_section_visibility`

All values are bounded. Colors accept only `#RGB` or `#RRGGBB` and normalize to uppercase six-digit form. Unknown JSON keys are forbidden.

## Removed / Migrated Ambiguities

- `color_scheme` was removed from the live model and API. Legacy `BLUE`, `SLATE`, and `TEAL` values migrate to canonical hex `primary_color`; `DEFAULT` becomes inheritance.
- `density` was not introduced. Existing `section_spacing` already owns global vertical compactness.
- `line_spacing` is separate and changes text line height, not section gaps.
- Candidate inheritance is represented by an absent override, not a magic `DEFAULT` palette.

## Template Theme Config

`CVTemplate.theme_config` remains the canonical Admin-defined default. It is validated with a strict Pydantic schema (`extra="forbid"`) and bounded color, font, scale, spacing, line spacing, heading, and visibility fields.

Admin may update cosmetic defaults even when `usage_count > 0`. `layout_key` remains immutable once used.

## Template Config Snapshot

`CVPresentation.template_config_snapshot` is non-null JSONB validated as the complete strict template config. The backend creates it from the active template during Builder CV creation and when a genuinely different template is saved.

## Candidate Overrides

`CVPresentation.candidate_overrides` is non-null JSONB validated by a strict partial schema. It may contain only the canonical presentation override fields and Candidate section visibility. Raw CSS, HTML, unknown keys, arbitrary fonts, arbitrary sizes, gradients, CSS variables, and URL payloads are rejected.

## Snapshot Ownership

Candidate request schemas do not contain `template_config_snapshot`. Attempts to submit it are rejected as extra input. The backend loads the trusted template, validates its config, copies it, and persists the snapshot.

## Resolution Precedence

One deterministic frontend resolver is used by Candidate edit/preview, template preview, Admin preview, document surface, and print-safe renderers:

1. Renderer defaults.
2. Stored template snapshot (or current template config only for unsaved catalog/Admin preview).
3. Candidate overrides.

All seven renderers use the resolved font, font scale, line spacing, section spacing, heading style, colors, and section visibility.

## Missing / Null / Value Semantics

- Omitted override field: leave the current override unchanged.
- `null`: remove that Candidate override and inherit the stored snapshot.
- Valid value: normalize/validate and set the Candidate override.
- `template_id` and `locale` reject explicit null because they are identity fields, not nullable overrides.

Focused integration tests prove all three override states with `font_family`.

## Reset Semantics

`reset_overrides=true` clears `candidate_overrides` to `{}`. The resolved result returns to the stored snapshot. It does not fetch or adopt the Admin's current template defaults.

The Candidate button performs this reset in local draft state first and makes no request until Save.

## Template Switch Semantics

Before Save, a template change is local only:

- canonical content is retained;
- renderer and local preview switch immediately;
- old visual overrides are cleared;
- compatible `section_visibility` is retained;
- no PATCH is made.

Returning to the original template before Save restores its original stored snapshot rather than previewing newer Admin defaults.

## Backend Transaction

On explicit template-switch Save, one service transaction:

1. locks the owned CV;
2. validates the target active template/layout;
3. validates and copies its current `theme_config`;
4. persists `template_id` and snapshot;
5. resets old visual overrides while retaining section visibility;
6. applies allowed values from the same request;
7. leaves canonical content unchanged unless the combined endpoint also has content changes;
8. increments `presentation_version` only when persisted presentation state changes;
9. commits once.

Validation failure occurs before mutation and the transaction leaves the original state intact.

## Legacy Backfill

Migration `e9f4a6b8c0d2` follows `d8e3f5a7b9c1` and uses JSONB for snapshot/overrides with strict application schemas.

- Existing template configs are normalized from the renderer contract.
- Every existing Builder presentation snapshots its current template config.
- Legacy named color, font, and section visibility are mapped into Candidate overrides.
- Canonical `CandidateCV` content is untouched.
- Uploaded CVs continue to have no `CVPresentation`.
- Final TEST DB check: 0 empty snapshots and 0 null snapshot/override rows.
- Downgrade round-trip is tested for legacy-compatible data.
- Downgrade blocks clearly when new-only config/override data would be lost.

## Renderer Defaults Synchronization

Backend and frontend have checked-in renderer-default contract manifests for all seven keys. Backend defaults load from the backend contract; frontend resolution imports the frontend contract. Cross-repository tests compare the complete manifests exactly and fail on drift, including color, font, scale, both spacing concepts, headings, and default visibility.

The previous MODERN default drift is resolved to `#2563EB`.

## Candidate Dirty State

The editor stores an initial full presentation draft and compares it with the current draft. Dirty detection covers template, snapshot selection, both colors, font, scale, line spacing, section spacing, heading style, and section visibility.

`template_id` is intentionally excluded from the canonical-content fingerprint, so a presentation-only change reports `presentationDirty=true` and `contentDirty=false`. Reverting the draft clears presentation dirty state.

## Frontend Resolution

Candidate overrides now reach the actual renderer instead of being ignored behind `template.theme_config`. Tests prove `default A < snapshot B < override C`, removal returning to B, and missing snapshot value returning to A. `#RGB` preview normalization matches backend normalization.

## Admin Default Editing

The Admin form edits the strict canonical fields, including secondary color, line spacing, section spacing, heading style, and default section visibility. Preview updates locally using synthetic CV data and persistence occurs only on Save. The UI explains that existing saved CV snapshots remain stable.

## Existing Candidate Stability

An existing Candidate keeps the old snapshot after Admin changes the template default. Reset also returns to that old snapshot.

## New Candidate Defaults

A newly created Builder CV after the Admin change receives a snapshot of the new template config.

## Renderer Capabilities

All seven renderers support the baseline controls through the shared resolved document surface. No independent capability switch table was added because there is no verified renderer difference requiring one in this scope.

## Matching Regression

Presentation-only changes remain outside the canonical matching mapper, fingerprint, cache identity, and precompute lifecycle. Parameterized tests cover primary color, font, font scale, line spacing, section spacing, heading style, section visibility, snapshot, and template changes.

Results:

- same canonical CV/JD;
- same CV/JD fingerprints and cache identities;
- score difference `<= 1e-12` (observed exact equality);
- same `content_version`;
- no background precompute for presentation updates;
- no additional embedding call when only presentation changes.

## Migration Verification

- Upgrade: `d8e3f5a7b9c1 -> e9f4a6b8c0d2` on `gjob_db_test`.
- Legacy backfill and override preservation: pass.
- Guarded downgrade and compatible round-trip: pass.
- TEST DB restored to `e9f4a6b8c0d2`.
- `alembic check`: `No new upgrade operations detected.`
- Alembic heads: exactly `e9f4a6b8c0d2 (head)`.

## Backend Tests

- Focused config/API/migration suite: `22 passed`.
- Corrected legacy no-op/fixture regressions: `2 passed`.
- Full backend regression after all changes: `1110 passed`, 9 deprecation warnings, 0 failures.

## Frontend Tests

- Focused CV config/renderer suite: `12 passed`, then `10 passed` after final surface coverage.
- Full frontend suite after final changes: `173 passed`, 0 failed.
- Renderer matrix covers all seven renderers with normal, minimal, and long fixtures.

## Build / Typecheck / ESLint

- TypeScript: `npx tsc --noEmit` passed.
- ESLint: full project passed; final touched-file run also passed.
- Production build: passed (`2116 modules transformed`).
- Non-blocking existing warning: the HomePage production chunk is larger than Vite's 500 kB advisory threshold.

## External-call Safety

Automated verification made 0 Gemini, 0 Ollama, 0 embedding-provider, 0 SMTP, 0 Google, 0 SePay, and 0 external HTTP calls. Provider behavior is mocked/frozen in tests.

## DEV Writes

**0.** All DB-mutating work targeted the hard-gated TEST DB. DEV verification transactions were explicitly read-only and rolled back.

## Limitations

- This task intentionally provides a bounded configuration panel, not a TopCV-style canvas/editor.
- No drag/drop section ordering, arbitrary CSS, rich text, resize, undo/redo, AI, ATS, full i18n, or full PDF pipeline was added.
- The production bundle retains the pre-existing large HomePage chunk advisory.

## Next Task Readiness

`CV-EDITOR-UX-01` is safe to start. It can build on the stable snapshot/override contract without changing matching identity. `CV-I18N-01`, `ATS-CV-01`, `AI-CV-*`, and `CV-PDF-01` remain separate tasks.
