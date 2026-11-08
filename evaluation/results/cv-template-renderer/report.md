# CV-TEMPLATE-RENDERER-01 v2

## Final Status

**CV-TEMPLATE-RENDERER-01 v2 — LOCAL CONTRACT VERIFIED**

Các tiêu chí cốt lõi đã đạt: TEST DB được khóa đúng đích, DEV không bị ghi, PostgreSQL enum/migration hợp lệ, registry đồng bộ bảy renderer, Candidate chỉ thấy ba nhóm style, editor render local draft qua registry, save routing giữ nguyên vòng đời content/presentation, matching regression xanh, backend/frontend/build xanh.

## Worktree Snapshot

- Backend HEAD trước task: `c79a079`.
- Frontend HEAD trước task: `21a10b8`.
- Cả hai worktree đã có thay đổi chưa commit từ các task nền `MATCH-REGRESSION-00`, `CV-BUILDER-02` và `CV-TEMPLATE-01`; các thay đổi đó được bảo toàn.
- Không chạy `reset`, `clean`, checkout hủy thay đổi hay auto-commit.
- `git diff --check`: PASS ở cả backend và frontend; chỉ có cảnh báo LF/CRLF của Git trên Windows.

## TEST DB Hard Gate

- Kết nối thực tế trả về `current_database() = gjob_db_test`.
- Kiểm tra đồng thời: tên chính xác `gjob_db_test`, kết thúc bằng `_test`, và khác `gjob_db`: PASS.
- Các tiến trình pytest/Alembic nhạy cảm DB được truyền đích TEST rõ ràng; không dựa vào suy đoán tên từ URL.
- TEST revision cuối: `d8e3f5a7b9c1`.

## DEV DB Verification

Đối chiếu chỉ đọc trước và sau task cho cùng kết quả:

- Database: `gjob_db`.
- Revision: `c7d2e4f6a8b0`.
- `cv_templates`: 97.
- `cv_presentations`: 3.
- `cv_template_industries`: 15.
- `cv_template_positions`: 53.
- `cv_template_experience_levels`: 11.
- DEV migrations: 0; DEV writes: **0**.

## Pre-change Baseline

- Backend focused foundation suite: 25/25 PASS.
- Frontend Node suite: 162/162 PASS.
- Backend renderer enum trước migration: `MODERN`, `CLASSIC`, `MINIMAL`.
- Migration head trước task: `c7d2e4f6a8b0`.

## Existing Frontend Architecture

Source đã có một registry duy nhất tại `src/components/cv/cvTemplateRegistry.tsx`, `CVTemplateRenderer`, ba legacy renderer, `CVDocumentView`, theme resolver, sample data, catalog preview và editor. Task mở rộng kiến trúc này; không tạo switch/registry song song.

## Candidate Editor Problem Found

Renderer cũ có khả năng bọc `CVDocumentView` nhưng editor trực quan vẫn do `CVInlineEditor` sở hữu, nên catalog có thể đổi layout trong khi editor vẫn hiển thị layout chung. Đã tách controls khỏi presentation: controls cập nhật local canonical draft và vùng bên phải render chính draft đó qua `CVTemplateRenderer`.

## Renderer Contract

- Mode: `preview | editor-preview | print`.
- Renderer nhận `cv`, DTO presentation an toàn, resolved theme, mode và `photoUrl` tùy chọn.
- DTO presentation chỉ gồm `sectionVisibility`, `colorScheme`, `fontFamily`; không truyền ID/version/audit/persistence entity.
- Renderer thuần hiển thị: không API, save, AI, embeddings, matching, precompute hay sửa canonical CV.
- Unknown renderer trả safe alert/failure thay vì crash.

## Renderer Registry

Registry hiện hỗ trợ đúng bảy key, không trùng:

1. `MODERN`
2. `CLASSIC`
3. `MINIMAL`
4. `SIMPLE_SINGLE_COLUMN`
5. `PROFESSIONAL_SIDEBAR`
6. `PROFESSIONAL_CLEAN_RIGHT_SIDEBAR`
7. `CREATIVE_DARK_COLUMNS`

## Backend Renderer Enum

Post-migration enum `cvtemplatelayoutkey` chứa đúng bảy giá trị trên. Pydantic/API từ chối key tùy ý như `MY_CUSTOM_CV`.

## Alembic Migration

- Revision mới: `d8e3f5a7b9c1`.
- `down_revision = c7d2e4f6a8b0`; không tạo branch.
- Upgrade thay PostgreSQL enum tường minh, transactionally, và bổ sung bốn key mới.
- `alembic check` trên TEST: `No new upgrade operations detected.`

## Downgrade Policy

Downgrade truy vấn trước các template đang dùng bốn key mới. Nếu có, migration dừng bằng lỗi rõ ràng; không đổi ngầm sang `MODERN`, không xóa và không archive dữ liệu. Khi không có row dùng key mới, enum được hạ an toàn về ba giá trị legacy. Round-trip này đã được kiểm thử và TEST được phục hồi về head mới.

## Backend/Frontend Contract Test

Manifest backend `app/contracts/cv_renderer_keys.json` là artifact hợp đồng đã check-in. Frontend export cùng danh sách và test xác nhận hai tập bằng nhau theo cả hai chiều, đủ bảy key, không duplicate và tất cả resolve được component.

## Style Category Model

Renderer key và product style là hai khái niệm riêng. Candidate/Admin style API chỉ công bố đúng `SIMPLE`, `PROFESSIONAL`, `IMPRESSIVE`. Để tránh migration 4→3 làm mất assignment hiện hữu, DB tạm giữ legacy persisted codes và service/repository cung cấp canonical grouping layer; Admin input mới được ghi về đại diện legacy ổn định.

## SIMPLE / Đơn giản

Nhãn Candidate/Admin: **Đơn giản**. Filter canonical `SIMPLE` bao phủ assignment legacy `MINIMAL`.

## PROFESSIONAL / Chuyên nghiệp

Nhãn Candidate/Admin: **Chuyên nghiệp**. Filter canonical `PROFESSIONAL` bao phủ assignment legacy `PROFESSIONAL`.

## IMPRESSIVE / Ấn tượng

Nhãn Candidate/Admin: **Ấn tượng**. Filter canonical `IMPRESSIVE` bao phủ assignment legacy `MODERN` và `CREATIVE`; assignment mới dùng đại diện `CREATIVE`.

## Existing Renderer Mapping

- `MINIMAL` → `SIMPLE`.
- `CLASSIC` → `PROFESSIONAL`.
- `MODERN` → `IMPRESSIVE`.
- Mapping style nằm trên taxonomy/template grouping, không hardcode style thành renderer identity.

## Shared Fixtures

Có ba fixture tổng hợp dùng chung: normal, minimal và long. Test SSR chạy ma trận 7 renderer × 3 fixture, xác nhận không throw, có document root, canonical identity xuất hiện và không có dữ liệu mẫu từ design reference.

## Shared A4 Surface

`CVDocumentSurface` dùng chung kích thước 210 mm, min-height 297 mm, theme/font, print classes và không cắt overflow. `@page`/`@media print` thiết lập nền A4 và break helpers; đây là print-safe foundation, chưa phải hệ PDF hoàn chỉnh.

## Section Visibility

Tất cả renderer đọc presentation-only `sectionVisibility`. Automated matrix ẩn EXPERIENCE và EDUCATION trên cả bảy renderer, đồng thời so sánh serialized input để chứng minh canonical CV không bị mutate. Heading optional chỉ render khi section có dữ liệu và được bật.

## Avatar / Optional Data

- Avatar hợp lệ render ảnh.
- Thiếu avatar render initials placeholder, không tạo `<img>` hỏng.
- `onError` chuyển ảnh lỗi sang placeholder.
- Contact/section rỗng tự co lại; không giữ heading rỗng.
- QA trực quan phát hiện và đã sửa tương phản chữ/pill ở sidebar trái.

## SIMPLE_SINGLE_COLUMN

Layout sáng, một cột, header rõ, divider nhất quán và ưu tiên khả năng đọc A4. PASS với normal/minimal/long fixture.

## PROFESSIONAL_SIDEBAR

Layout xấp xỉ 35/65 với sidebar trái và vùng nội dung chính. Avatar/contact/skills/education/languages ở sidebar; summary/experience/projects/certificates ở main. PASS fixture matrix; tương phản sidebar đã được sửa sau browser QA.

## PROFESSIONAL_CLEAN_RIGHT_SIDEBAR

Main content bên trái, sidebar thông tin hẹp bên phải, header chuyên nghiệp và avatar góc trên phải khi có. PASS fixture matrix.

## CREATIVE_DARK_COLUMNS

Dark palette, header đậm, cấu trúc cột bất đối xứng và hierarchy nổi bật cho nhóm Ấn tượng. PASS fixture matrix.

## Admin Template Registration

Giữ nguyên Create/Edit Template. Admin chọn một trong bảy renderer có sẵn và đúng ba style product; vẫn cấu hình metadata, taxonomy, thumbnail, active/featured. Valid renderer create/update PASS; arbitrary renderer bị schema/API từ chối.

## Admin Renderer Immutability

Khi `usage_count > 0`, đổi `layout_key` bị từ chối để CV đã dùng không tự biến đổi. Khi chưa được dùng, thay layout vẫn theo product rule hiện có và validation atomic. Test regression Admin PASS.

## Catalog Preview

Candidate catalog chỉ hiển thị Đơn giản, Chuyên nghiệp, Ấn tượng; không có Harvard/Minimal/Modern/Creative dưới dạng top-level style. Preview đi qua `CVTemplateRenderer` → registry → renderer thật với fixture tổng hợp; không Candidate PATCH và không mutate CV.

## Candidate Editor Live Preview

`CVInlineEditor` giữ controls/local draft ở một bên và registry-backed renderer preview ở bên kia. Thay tên, objective, experience, education, skills, projects… cập nhật local draft và preview ngay qua mode `editor-preview`, không cần Save để nhìn thấy.

## Unsaved Template Switching

Chọn template khác chỉ đổi selected presentation/template local; cùng object canonical content tiếp tục được truyền vào renderer. Không gọi API/PATCH trước explicit Save.

## Save Routing

- Chỉ content đổi → content lifecycle.
- Chỉ template/presentation đổi → presentation lifecycle; không gọi content endpoint.
- Cả hai đổi → giữ atomic/compatible behavior đã có từ CV-BUILDER-02.
- Sau Save, response được refetch/reconcile theo flow hiện có.

## Matching Regression

Presentation/template/layout/style/visibility/color/font không đi vào canonical mapper, fingerprint, embedding input hay matching identity. Focused regression xác nhận cùng canonical CV + cùng JD giữ nguyên input/fingerprint/content version, không embedding/precompute/cache invalidation và score sai khác không quá `1e-12`. Renderer không tự thêm kỹ năng.

## Migration Verification

- Upgrade `c7d2e4f6a8b0` → `d8e3f5a7b9c1`: PASS.
- Enum sau upgrade đủ bảy key: PASS.
- Downgrade có row dùng renderer mới bị chặn: PASS.
- Xóa row kiểm thử rồi downgrade khi an toàn: PASS.
- Upgrade phục hồi TEST về head: PASS.
- `alembic check` trên TEST: PASS.

## Backend Tests

- Focused renderer/foundation suite: 26/26 PASS.
- Migration test riêng: 1/1 PASS.
- Full backend regression: **1097 passed**, 10 warnings không liên quan (deprecation/cache), 0 failed.
- Python compile validation: PASS.

## Frontend Tests

- Pre-change: 162/162 PASS.
- Final: **168/168 PASS**.
- Bao phủ registry sync, unknown key, 7×3 fixtures, section visibility/immutability, avatar states, canonical style labels và editor local registry preview.

## Typecheck / ESLint / Build

- TypeScript `tsc -b --pretty false`: PASS.
- ESLint toàn bộ file frontend chạm bởi task: PASS; lint lại renderer/test cuối: PASS.
- Production `npm run build`: PASS. Vite chỉ cảnh báo chunk lớn hiện hữu, không có build error.

## External-call Safety

Automated tests thực hiện 0 Gemini, 0 Ollama, 0 external embedding, 0 SMTP, 0 Google, 0 SePay và 0 arbitrary external HTTP call. Fixtures dùng danh tính/email/domain tổng hợp.

## Limitations

- Chưa triển khai full PDF, full i18n, ATS certification, AI writing/review/recommendation hay `CV-TEMPLATE-CONFIG-01`, đúng phạm vi loại trừ.
- Browser QA trực tiếp xác nhận catalog/style labels, legacy preview và hai layout mới `SIMPLE_SINGLE_COLUMN`/`PROFESSIONAL_SIDEBAR`; lần tải lại tiếp theo bị công cụ Computer Use dừng vì không xác định URL Windows đủ chắc chắn. Hai renderer mới còn lại và toàn bộ normal/minimal/long vẫn được xác minh bằng SSR matrix tự động, typecheck và production build; exhaustive pixel QA trên mọi tổ hợp viewport/print được để lại cho CV-PDF-01.
- DB vẫn giữ legacy style codes nội bộ; canonical 3-group layer là chủ đích an toàn dữ liệu và được công bố rõ ở API/UI.

## Next Task Readiness

`CV-TEMPLATE-CONFIG-01` an toàn để bắt đầu trên nền contract hiện tại: bảy renderer đã đồng bộ, presentation firewall/matching regression còn nguyên, editor preview dùng registry và TEST DB đang ở head. Task kế tiếp không nên đổi canonical matching mapper hoặc gộp renderer key với style category.
