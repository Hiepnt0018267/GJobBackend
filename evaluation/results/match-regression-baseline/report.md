# MATCH-REGRESSION-00 — CV–JD Matching Contract Baseline

## Scope

Task này chỉ quan sát và bảo vệ behavior matching hiện tại. Không thay đổi thuật toán, trọng số, score, embedding, schema, endpoint hay production implementation. Thay đổi duy nhất ngoài báo cáo là bộ regression test tổng hợp tại `tests/test_match_regression_contract.py`.

## Worktree Snapshot

Snapshot trước thay đổi:

- Branch: `main`, đồng bộ với `origin/main`.
- Modified tracked files: không có.
- Untracked: `.tmp/` (đã tồn tại, chứa output test cũ; không xóa hoặc ghi đè có chủ đích).
- `git diff --check`: đạt, không có lỗi whitespace.
- 5 commit gần nhất:
  - `c79a079 Gần hoàn thiện`
  - `1a8cbb8 feat: complete AUTH-EMAIL-01`
  - `9afdd0f Gói đăng ký và thanh toán Sepay`
  - `d2f8e94 cập nhật UI UX`
  - `9ff2ecc Task 16 Thông báo`

Frontend không cần đọc hoặc thay đổi cho task backend này.

## TEST DB Gate

- `TEST_DATABASE_URL`: có.
- DEV target: `gjob_db@loopback:5433`.
- TEST target: `gjob_db_test@loopback:5433`.
- Tên database test kết thúc bằng `_test`: đạt.
- TEST khác DEV: đạt.
- Kết nối thực tế trả về `current_database() = gjob_db_test`: đạt.
- Guard test: `5 passed` với `tests/test_test_database_safety.py`.
- Pytest dùng engine riêng trỏ tới TEST DB và override FastAPI dependency trước khi load ứng dụng.

Lần gọi pytest đầu tiên không đặt `--basetemp` bị Windows từ chối quyền đọc thư mục temp mặc định. Đây không phải lỗi DB. Mọi lần chạy chính thức sau đó dùng một `--basetemp` mới bên trong `.tmp/` của workspace.

## Source Review

Các phần đã đọc gồm Candidate CV model/schema/service/router, extraction selection, canonical mapper, privacy sanitizer, fingerprint, baseline engine, semantic engine, persisted pair matching, ranking cache, background precompute, applicant ranking, candidate recommendation, recruiter application flow, entitlement service và các test liên quan.

CV state hiện được lưu trong model `CV`:

- Presentation/identity hiện có: `title`, `template_id`, `is_default`, photo/upload metadata.
- Structured content: `personal_info`, `career_objective`, `educations`, `experiences`, `skills`, `projects`, `certificates`, `languages`.
- Builder CV đọc trực tiếp structured fields.
- Uploaded CV dùng confirmed candidate data nếu đã xác nhận; nếu chưa xác nhận thì dùng extraction thành công mới nhất. Failed retry không che extraction thành công trước đó.

## Matching Architecture

Pipeline pair matching hiện tại:

1. Kiểm tra ownership/context.
2. `MatchingInputService` chọn nguồn CV và xây canonical CV/JD qua mapper thuần deterministic.
3. Tạo SHA-256 fingerprint cho CV và JD.
4. Nếu `cv_job_matches` có record fresh theo fingerprints, engine versions và embedding profile thì trả cache.
5. Nếu stale/missing: chạy baseline skill coverage và semantic matching với một batch `[cv.semantic_text, job.semantic_text]`.
6. Lock source, re-authorize và rebuild fingerprints để chống source thay đổi giữa lúc embed.
7. Upsert đúng một record cho cặp CV/JD.

Không có final blended score. API trả hai component độc lập:

- Baseline skill coverage: `0..100`, làm tròn 2 chữ số.
- Raw semantic cosine similarity: `-1..1`.

## Canonical CV Input

`CanonicalCVMatchingInput` gồm:

- `cv_id`
- `career_objective`
- skills đã normalize/deduplicate/sort
- experiences
- educations
- projects và project technologies
- certificates
- languages
- normalized location
- deterministic `semantic_text`

Allowlist tạo semantic text gồm objective; skill names; experience position/description; education degree/field/description; project name/role/description; certificate name; language/proficiency.

Tên, email, phone, personal URL, photo, CV title và `template_id` không đi vào semantic text. Company name của experience có trong canonical object nhưng không đi vào semantic text/fingerprint. Address được giữ dưới dạng canonical location nhưng không đi vào fingerprint.

## Canonical JD Input

`CanonicalJobMatchingInput` gồm:

- `job_id`, title, description, requirements
- taxonomy skills nếu có, nếu không dùng legacy skill array
- location, industry, employment type, experience level, level, experience requirement, work mode
- status, salary metadata, vacancies
- deterministic `semantic_text`

JD semantic text gồm title, description, requirements, skill names, industry, level và experience requirement. Salary, vacancies, company identity và location không đi vào JD fingerprint.

## Fingerprint Contract

Thuật toán: SHA-256 của JSON UTF-8 stable với `sort_keys=True` và compact separators.

CV fingerprint inputs:

- canonical version `matching-canonical-v3-explicit-identity-contract`
- `semantic_text`
- sorted normalized CV skills
- sorted normalized project technologies

JD fingerprint inputs:

- canonical version
- `semantic_text`
- sorted normalized JD skills

`cv_id`, `job_id`, title của CV, `template_id`, personal identity, location và các metadata ngoài allowlist không tham gia fingerprint.

## Embedding Lifecycle

Persisted detailed matching dùng `SemanticMatchingService`, gửi đúng một ordered batch `[CV semantic text, JD semantic text]`. Freshness của record phụ thuộc CV/JD fingerprint, `baseline-v1`, `semantic-v1`, provider, embedding profile fingerprint và dimensions dương.

Ranking/recommendation dùng cache vector theo từng entity. `RankingCache.precompute` trả về ngay nếu vector cho exact identity đã ranked. Test mới chứng minh đổi `template_id` không tạo provider call mới; content skill thay đổi tạo identity mới và cho phép embed lại.

Provider trong test là synthetic 1024 dimensions. Không gọi model thật.

## Cache Lifecycle

Vector cache identity gồm:

- embedding profile fingerprint
- pinned model digest
- canonical version
- engine `semantic-v1`
- entity kind
- canonical fingerprint
- SHA-256 của semantic text

Candidate recommendation và applicant ranking thêm authorization/business context, normalized filters, runtime identity, entity identities và source timestamps vào snapshot binding. Snapshot tồn tại 10 phút và continuation không recompute score.

Persisted CV–JD cache dùng unique pair `(cv_id, job_id)` cộng freshness checks nêu trên.

## Background Precompute

Current hooks:

- Tạo Builder CV: schedule CV precompute.
- Tạo extraction mới: schedule CV precompute.
- Confirm extraction: schedule CV precompute.
- PATCH CV: luôn schedule CV precompute sau update.
- Upload/delete photo và set default: không schedule.
- Tạo/cập nhật job: schedule job precompute.

`precompute_entity` mở session riêng để build canonical input, đóng session trước provider call, sau đó dùng ranking cache.

Blocker: PATCH CV không phân loại content và presentation. `template_id`-only update vẫn tạo BackgroundTask dù canonical input/fingerprint/cache identity không đổi. Cache ngăn provider call mới, nhưng invariant “không trigger background precompute” vẫn bị vi phạm.

## Score Components

Baseline `baseline-v1` chỉ đo explicit structured skill coverage:

- Strong/exact coverage: 100.
- Medium/partial coverage: tỷ lệ phần trăm exact normalized skill, ví dụ 2/4 = 50.
- Weak/no overlap: 0.
- Project technology là evidence hợp lệ.
- Không có structured JD skills: controlled `INSUFFICIENT_SIGNALS`, không bịa score.
- Missing optional CV data vẫn deterministic.
- Student/fresher CV có thể được đánh giá từ explicit skills/project technologies; không có penalty riêng theo seniority.

Semantic `semantic-v1` trả raw cosine, không đổi thành xác suất tuyển dụng và không aggregate với baseline.

## Float Tolerance

Regression helper dùng epsilon `1e-12`, bằng boundary epsilon mà semantic engine hiện dùng để xử lý machine-scale drift quanh `-1/1`. Baseline đã round 2 decimals nên so sánh exact; semantic score dùng `abs(after - before) <= 1e-12`.

## Candidate Recommendation Protection

Candidate recommendation:

- Chỉ dành cho candidate và kiểm tra ownership CV.
- Chỉ đọc cache, không gọi provider lúc list.
- Dùng threshold policy `candidate-job-recommendation-v2-primary-threshold`, threshold `0.50`.
- Không tham chiếu Recruiter entitlement.

Test mới monkeypatch entitlement check thành forbidden và xác nhận candidate recommendation route vẫn chạy qua service riêng.

## Recruiter Premium Protection

Không đổi gating hiện tại:

- `AI_CANDIDATE_RANKING` yêu cầu entitlement trước khi ranking service chạy.
- `DETAILED_CV_JD_MATCH` yêu cầu entitlement trước khi detailed match chạy.
- FREE/unknown/expired plans fail closed.
- Candidate direct match không bị plan-gated.

Authorization candidate ownership, recruiter-owned application và re-authorization sau embedding đều giữ nguyên.

## Pre-change Baseline

Command:

```text
.\venv\Scripts\python.exe -m pytest -q --basetemp=.tmp/match-regression-baseline-pre tests/test_cv_extractions.py tests/test_cv_extraction_confirmation.py tests/test_matching_inputs.py tests/test_baseline_matching.py tests/test_semantic_matching.py tests/test_cv_job_matching.py tests/test_applicant_ranking.py tests/test_job_recommendations.py tests/test_matching_text_privacy.py tests/test_ranking_policy_freeze.py tests/test_recruiter_entitlements.py
```

Result: `183 passed, 4 warnings in 20.93s`.

Warnings là deprecation từ Google GenAI/Starlette và pytest cache path; không có functional failure.

## Added Regression Tests

`tests/test_match_regression_contract.py` thêm:

- Reusable `MatchingState` và `assert_matching_unchanged(..., epsilon=1e-12)`.
- Existing presentation fields `template_id`/CV title không đổi canonical input, fingerprints, cache keys hoặc scores.
- Ranking embedding cache reuse cho presentation change và invalidate cho content skill change.
- AI suggestion `NOT_APPLIED` không đổi lifecycle.
- Candidate recommendation không consult Recruiter entitlement.
- Strict xfail mô tả chính xác template-only PATCH đang schedule precompute.

Synthetic fixtures không chứa dữ liệu người dùng thật.

## Focused Test Results

New contract file:

```text
4 passed, 1 xfailed, 2 warnings in 0.31s
```

Full relevant group sau thay đổi:

```text
187 passed, 1 xfailed, 4 warnings in 19.58s
```

`xfail` duy nhất là invariant E, có `strict=True`; nó không che bất kỳ failure nào khác.

## Full Regression

Full backend pytest:

```text
1082 passed, 1 xfailed, 10 warnings in 185.06s
```

Không có unexpected failure. Vì vẫn còn một expected contract violation nên không được kết luận contract đã frozen đầy đủ.

## DEV/TEST DB Safety

- Tất cả pytest mutation được guard ép sang `gjob_db_test`.
- Dev engine ban đầu bị dispose và FastAPI DB dependency được override bằng TEST session.
- Read-only post-run verification:
  - `DEV_DB=gjob_db`, synthetic contract rows: `0`.
  - `TEST_DB=gjob_db_test`, synthetic contract rows: `0`.
- Bộ test mới không persist CV/job; dùng transient ORM objects và filesystem cache trong pytest temp.
- DEV DB writes từ automated tests: `0` theo guarded target path; không có test session nào trỏ vào DEV.

## External-call Safety

- Real Ollama/Gemini/OpenAI/model calls: `0`.
- Embedding API calls: `0`.
- SMTP/Google/SePay/external HTTP: `0` trong contract tests.
- Embedding provider dùng synthetic in-memory result; model verification được thay bằng async no-op.
- Không log raw CV, email/phone, vector hoặc prompt.

## Findings

1. Matching input, fingerprint, embedding reuse, vector cache, pair cache và score hiện đã tách khỏi `template_id`/title.
2. Presentation-only PATCH vẫn schedule background precompute. Task cấm sửa implementation behavior và yêu cầu endpoint split để dành cho CV-BUILDER-02, nên không sửa router tại đây.
3. Background task hiện thường trở thành cache no-op, nhưng vẫn tiêu tốn task/session/cache lookup và vi phạm invariant E theo câu chữ bắt buộc.
4. Không phát hiện presentation data đi vào semantic text/fingerprint.

## Frozen Contract

- **MATCHING INVARIANT A:** Same canonical CV + same JD → same canonical matching input. **Protected and passing.**
- **MATCHING INVARIANT B:** Same canonical CV → same canonical fingerprint. **Protected and passing.**
- **MATCHING INVARIANT C:** Presentation-only changes → must not create new embedding. **Protected and passing.**
- **MATCHING INVARIANT D:** Presentation-only changes → must not invalidate match/ranking cache. **Protected and passing.**
- **MATCHING INVARIANT E:** Presentation-only changes → must not trigger background precompute. **Not satisfied by current PATCH lifecycle; strict xfail records blocker.**
- **MATCHING INVARIANT F:** Presentation-only changes → match result unchanged within epsilon `1e-12`. **Protected and passing.**
- **MATCHING INVARIANT G:** AI suggestion not applied → canonical CV unchanged → fingerprint unchanged → matching lifecycle unchanged. **Protected and passing.**

Guardrails bắt buộc cho CV-BUILDER-02:

1. Presentation model/endpoint không được ghi vào canonical content fields.
2. `template_id`, locale/language label, style, ATS flag, color, font và section visibility phải bị loại khỏi mapper, semantic text, fingerprints và cache identities.
3. Trước/sau update phải phân loại bằng canonical fingerprint hoặc tách endpoint; chỉ content change mới được enqueue precompute.
4. Presentation-only update không được chạm `cv_job_matches`, ranking/recommendation snapshots hoặc provider.
5. AI suggestion phải ở trạng thái draft cho tới khi user Apply; chỉ Apply mới được ghi canonical content.
6. Sau khi sửa lifecycle, bỏ `xfail` và làm test `test_template_only_update_does_not_schedule_background_precompute` pass bình thường.
7. Chạy lại toàn bộ contract/relevant/full backend suite trên guarded TEST DB.

## Final Status

**MATCH-REGRESSION-00 — BLOCKED**

Exact reason: current `PATCH /candidate/cvs/{cv_id}` schedules `precompute_entity("cv", cv_id)` cho mọi update, kể cả `template_id`-only update. Do đó invariant E chưa đúng và acceptance criteria không cho phép dùng trạng thái `CONTRACT FROZEN`.
