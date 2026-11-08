# AI-CV-RECOMMEND-01 v3

## Final Status

**AI-CV-RECOMMEND-01 v3 — LOCAL CONTRACT VERIFIED**

The explicit preference form, count-only CV context, deterministic shortlist/ranking, optional validated AI reranking, deterministic fallback, Top 3 UI, preview/apply flow, privacy boundary, ATS authority and matching firewall are implemented and verified locally.

## Worktree Snapshot

- Backend: `C:\DATN\GJobBackend`, HEAD `c79a079`, dirty worktree preserved.
- Frontend: `C:\DATN\GJobFrontend`, HEAD `21a10b8`, dirty worktree preserved.
- Existing unrelated and earlier CV-task changes were not reset, cleaned or committed.
- Final `git diff --check`: PASS in both worktrees; only existing LF-to-CRLF notices were emitted.

## Pre-change Baseline

- Backend focused baseline: `81 passed, 2 warnings`.
- Frontend full baseline: `205 passed`.
- TypeScript, ESLint and production build: PASS.
- Baseline build transformed `2126` modules.

## Product Intent Model

Recommendation separates explicit Candidate preference, count-only CV context and authoritative template capability. Raw CV prose is never treated as user intent.

## Preference Form

The `Đổi mẫu` panel includes `Gợi ý mẫu bằng AI` and a temporary, optional form for target position, industry, style and ATS/design priority. Closing the form does not mutate the editor.

## Target Position Source

Target position is optional and selected from the existing position taxonomy. It is never inferred from skills, objective, projects or experience prose.

## Industry Source

Industry is optional and selected from the existing industry taxonomy. It is never inferred from CV descriptions.

## Style Preference

The UI and API support `null`, `SIMPLE`, `PROFESSIONAL` and `IMPRESSIVE`. Explicit style has stronger weight under `DESIGN_FIRST`.

## Recommendation Priority

Three levels are implemented: `ATS_FIRST`, `BALANCED` and `DESIGN_FIRST`; default is `BALANCED`.

## Request Contract

`POST /api/v1/candidate/cvs/template-recommendations` accepts optional `cv_id`, an explicit `preference` object and a count-only `cv_context`. Request models forbid extra fields.

## Raw CV Content Sent To AI

`0`. Objective, experience/project/education/certificate prose and free-form skill descriptions are excluded from the provider payload.

## PII Sent To AI

`0`. Name, email, phone and address are excluded from the provider payload and recommendation logs.

## CV Context

The frontend derives only locale, current template ID, experience/project/skill counts, count-based experience level and content density from the current local draft. It does not persist this context.

## Content Density

Deterministic thresholds use the sum of experience, project and skill counts: `0–5 SHORT`, `6–15 NORMAL`, `16+ LONG`. The backend rejects inconsistent client density.

## Deterministic Ranking

One centralized ranker scores target-position match, industry match, experience-level match, explicit style, ATS state, featured tie-break and current-template suitability. Stable tie-break order is score, featured, sort order, code and ID. Shortlist size is 7; response size is 3.

## User Preference Weighting

`DESIGN_FIRST` gives explicit style enough weight for an `IMPRESSIVE` `ATS_CAUTION` renderer to beat an unrelated `ATS_FRIENDLY` renderer. The same synthetic candidates reverse under `ATS_FIRST`.

## ATS Integration

ATS truth comes only from the renderer qualification contract. `NOT_ATS_FRIENDLY` is excluded, `UNREVIEWED` is penalized and never labeled friendly, and `ATS_CAUTION` is always retained in the visible reason/strengths disclosure.

## AI Reranking

The existing Gemini/Ollama provider abstraction receives at most seven shortlisted IDs plus allowlisted metadata. Its compact structured result contains only `template_id` and `rank`; server metadata and final safe reason/strength text remain authoritative.

## Provider Validation

Every provider result passes `CVTemplateRecommendationAIResult.model_validate`. Unknown-only, empty and invalid results fall back; duplicates are removed and remaining places are filled deterministically.

## Timeout

Provider execution has a feature-specific `25` second timeout and an Ollama-only recommendation output budget of `512` tokens. The global extraction budget remains `4608`. A real local Ollama smoke call completed 3 recommendations in `11.649s`, inside the feature budget. The frontend uses a 35-second network deadline and supports abort on close/unmount/retry.

## Fallback

Timeout, disabled/misconfigured provider, invalid result, unknown-only IDs, empty output and provider exceptions return deterministic Top 3 results. The Candidate UI remains usable without AI.

## Candidate UI

The form is local-only and responsive. Results show thumbnail, official name/style/ATS state, reason, separate strengths, `Xem trước`, `Chọn mẫu` and `Thử lại với tiêu chí khác`. Text is rendered safely without raw HTML.

## Top 3

Exactly three results are returned when the authoritative catalog has at least three eligible templates. Current template may appear and is labeled `Đang dùng`.

## Apply Flow

Preview uses a derived presentation and does not apply the template. Selection is explicit and reuses the existing `changeTemplate` local-first path. Recommendation never auto-applies or auto-saves.

## Dirty State

Selecting a different recommendation makes presentation state dirty while canonical content remains unchanged. Selecting/keeping the current template does not create a false dirty state.

## Authorization

Candidate authentication is required. Optional `cv_id` is ownership-checked with ownership-neutral `404`; absence of `cv_id` supports a new unsaved CV without creating one.

## Matching Firewall

No embedding, precompute, fingerprint, match-cache or canonical CV write was added. Existing matching regression tests remain green.

## Backend Tests

- Test DB hard gate: `SELECT current_database()` returned `gjob_db_test`.
- Final focused regression: `95 passed, 2 warnings` in `136.13s`.
- Recommendation-specific suite: `13 passed, 2 warnings`.
- Ollama-provider plus recommendation suite: `31 passed, 2 warnings`.
- Python compile check: PASS.
- Warnings are upstream deprecation notices from Google GenAI and Starlette TestClient.

## Frontend Tests

- Final full suite: `211 passed`, `0 failed`.
- Recommendation-specific suite: `6 passed`, `0 failed`.
- Repeated Vite HMR-port notices were non-failing test-runner notices; all assertions passed.

## TypeScript

`npx tsc -b --pretty false`: PASS.

## ESLint

`npm run lint`: PASS.

## Production Build

`npm run build`: PASS; Vite transformed `2128` modules. Existing large-chunk advisory remains non-blocking.

## Manual QA

- A — no preference/default `BALANCED`: deterministic Top 3 displayed with preview/select actions.
- B — Backend Developer + IT/Software + Professional + `ATS_FIRST`: selections were retained and Top 3 displayed; the FRESHER count mapping is additionally verified by the local-draft context test and API fixture.
- C — UI/UX + Design/Creative + `IMPRESSIVE` + `DESIGN_FIRST`: `Modern` ranked first and its style/taxonomy reason referenced the explicit choices.
- D — same UI/UX criteria changed to `ATS_FIRST`: the DEV Top 3 remained `Modern`, `Minimal`, `Classic` because all three are already `ATS_FRIENDLY`; the required caution-to-friendly rank shift is verified by the dedicated deterministic synthetic test.
- Preview opened without applying. Explicit `Chọn mẫu` changed the local template to `Minimal`; Save was not clicked.
- Provider timeout/fallback produced useful Top 3 during the original scenarios. After output-budget optimization, a synthetic local Ollama verification returned all 3 ranked IDs in `11.649s` without cancellation.

## External Calls

Automated tests made `0` real Gemini, Ollama, embedding, SMTP, Google, SePay, translation or arbitrary external HTTP calls; providers were faked. One manual localhost-only Ollama smoke call used synthetic template metadata and no Candidate data.

## Migration Count

`0` migrations for AI-CV-RECOMMEND-01 v3. Existing untracked migration files belong to earlier dirty-worktree CV tasks and were preserved.

## DEV Database Writes

`0` business writes. Manual QA never clicked Save. Test-created records were confined to the guarded `gjob_db_test` database.

## Limitations

- Active DEV data did not place an `ATS_CAUTION` template in Top 3, so its final visual badge was verified through conditional UI/source tests and backend response tests rather than the live catalog scenario.
- Experience level is intentionally count-derived metadata, not semantic inference from CV prose.
- AI-generated prose is not trusted; the model affects shortlist order only, while final reasons and strengths are server-generated from authoritative metadata.
- The existing frontend build still reports a non-blocking large-chunk advisory outside this feature's scope.

## AI-CV-ASSIST-01 Readiness

Ready to start as a separate task. This implementation establishes provider validation, privacy allowlisting, timeout/fallback and explicit Candidate-apply patterns without implementing or coupling AI writing assistance.
