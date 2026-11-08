# BÁO CÁO TRIỂN KHAI TÍNH NĂNG GÓP Ý SẢN PHẨM (FEEDBACK-01)

- **Dự án**: GJob Platform
- **Mã công việc**: `FEEDBACK-01 — XÂY DỰNG CHỨC NĂNG GÓP Ý SẢN PHẨM CHO GJOB`
- **Thời gian hoàn thành**: 2026-11-07
- **Môi trường Database xác thực**: `gjob_db_test@loopback:5433` (DEV DB writes = 0)

---

## 1. TỔNG QUAN

Tính năng Góp ý sản phẩm cho phép người dùng (cả Khách vãng lai / Guest lẫn Người dùng đã đăng nhập: Candidate, Recruiter) gửi phản hồi, đánh giá chất lượng sản phẩm trực tiếp từ giao diện web thông qua modal trực quan. Toàn bộ phản hồi được lưu trữ trong cơ sở dữ liệu, quản trị viên (Admin) có giao diện quản lý tập trung với đầy đủ chức năng tìm kiếm, phân loại theo chủ đề, lọc theo trạng thái, điểm đánh giá và cập nhật tiến độ xử lý.

Hệ thống tuân thủ nghiêm ngặt các nguyên tắc:
- Không sử dụng chatbot hay phân tích AI đối với nội dung phản hồi.
- Không gửi email tự động.
- Không chỉnh sửa luồng CV–JD matching hoặc ranking.
- Bảo vệ dữ liệu với rate limiting và chống double-submit chống spam.

---

## 2. DATABASE VÀ MIGRATION

### 2.1. Alembic Migration
- **Tập tin migration**: `migrations/versions/b1e3d5f7a9c2_create_user_feedbacks_table.py`
- **Revision ID**: `b1e3d5f7a9c2`
- **Revises**: `f7d9e1a3c5b2`
- **Bảng tạo mới**: `user_feedbacks`

### 2.2. Cấu trúc bảng `user_feedbacks`
| Cột | Kiểu dữ liệu | Ràng buộc | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PRIMARY KEY`, default `gen_random_uuid()` | Khóa chính |
| `user_id` | `UUID` | `NULLABLE`, `FOREIGN KEY (users.id) ON DELETE SET NULL` | ID người dùng gửi góp ý (NULL với Guest, giữ lại khi User bị xóa) |
| `topic` | `VARCHAR(50)` | `NOT NULL` | Chủ đề góp ý (`CV_TOOL`, `AI_MATCHING`, `JOB_SEARCH`, `JOB_NOTIFICATION`, `WEBSITE_UI_UX`, `OTHER`) |
| `content` | `TEXT` | `NOT NULL` | Nội dung góp ý |
| `rating` | `INTEGER` | `NOT NULL` | Điểm đánh giá (1: Rất tệ -> 5: Tuyệt vời) |
| `status` | `VARCHAR(30)` | `NOT NULL`, default `'NEW'` | Trạng thái xử lý (`NEW`, `IN_REVIEW`, `RESOLVED`) |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | `NOT NULL`, default `CURRENT_TIMESTAMP` | Thời điểm tạo |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | `NOT NULL`, default `CURRENT_TIMESTAMP` | Thời điểm cập nhật cuối |

### 2.3. Check Constraints & Indexes
- **Check constraint điểm đánh giá**:
  ```sql
  CONSTRAINT ck_user_feedbacks_rating_range CHECK (rating >= 1 AND rating <= 5)
  ```
- **Check constraint nội dung hợp lệ**:
  ```sql
  CONSTRAINT ck_user_feedbacks_content_length CHECK (char_length(btrim(content)) > 0 AND char_length(content) <= 1000)
  ```
- **Indexes**:
  - `ix_user_feedbacks_user_id` trên `user_id` (hỗ trợ truy vấn theo người gửi).
  - `ix_user_feedbacks_status` trên `status` (hỗ trợ lọc trạng thái xử lý).
  - `ix_user_feedbacks_topic` trên `topic` (hỗ trợ lọc theo chủ đề sản phẩm).
  - `ix_user_feedbacks_rating` trên `rating` (hỗ trợ phân tích độ hài lòng).
  - `ix_user_feedbacks_created_at` trên `created_at DESC` (hỗ trợ sắp xếp thời gian).

### 2.4. Kết quả kiểm tra Upgrade & Downgrade
Đã chạy chu trình `upgrade head` -> `downgrade -1` -> `upgrade head` trên `gjob_db_test`, cấu trúc bảng và các ràng buộc được khôi phục chính xác 100%.

---

## 3. BACKEND ARCHITECTURE & APIS

### 3.1. Models & Schemas
- **SQLAlchemy Model**: `app/models/feedback.py` (`UserFeedback`, `FeedbackTopic`, `FeedbackStatus`).
- **Pydantic Schemas**: `app/schemas/feedback.py`:
  - `FeedbackCreate`: validate `topic`, `content` (1-1000 chars, loại bỏ thẻ HTML `<script>`, `<tags>` chống XSS), `rating` (1-5).
  - `FeedbackSenderResponse`: `id`, `email`, `full_name`, `role`.
  - `FeedbackResponse`: thông tin feedback chi tiết kèm `sender` nếu có.
  - `FeedbackStatusUpdate`: validate chuyển trạng thái `status` (`NEW`, `IN_REVIEW`, `RESOLVED`).
  - `FeedbackListResponse`: danh sách phân trang chuẩn (`items`, `total`, `page`, `page_size`, `total_pages`).

### 3.2. Core Dependencies & Services
- **`get_optional_current_user`** (`app/core/dependencies.py`):
  - Kiểm tra Header `Authorization: Bearer <token>`.
  - Nếu không có token -> trả về `None` (cho phép Guest gửi).
  - Nếu token hợp lệ -> giải mã lấy `User` hiện tại.
  - Nếu token hết hạn hoặc giả mạo -> trả về lỗi `401 Unauthorized` (chống giả mạo danh tính).
- **Rate Limiter & Anti-Spam** (`app/services/feedback_service.py`):
  - In-memory Sliding Window Limiter không phụ thuộc Redis bên ngoài.
  - Tối đa 5 lượt gửi trong 60 giây trên mỗi client (IP hoặc User ID).
  - Chống double-submit (gửi liên tiếp cùng nội dung trong vòng 5 giây).
- **Feedback Repository** (`app/repositories/feedback_repository.py`):
  - Truy vấn tối ưu kết hợp `joinedload(UserFeedback.user)` chống N+1 query.
  - Hỗ trợ đa bộ lọc: `topic`, `status`, `rating`, `search` (tìm kiếm trong content hoặc email/tên người gửi).
  - Phân trang chuẩn với `limit` và `offset`.

### 3.3. API Endpoints
| Phương thức | Đường dẫn | Quyền truy cập | Mục đích |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/feedbacks` | Public (Guest, Candidate, Recruiter) | Gửi góp ý sản phẩm |
| `GET` | `/api/v1/admin/feedbacks` | Admin only | Danh sách góp ý (tìm kiếm, lọc, phân trang) |
| `GET` | `/api/v1/admin/feedbacks/{id}` | Admin only | Chi tiết một phản hồi |
| `PATCH` | `/api/v1/admin/feedbacks/{id}/status` | Admin only | Cập nhật trạng thái xử lý |

---

## 4. FRONTEND IMPLEMENTATION

### 4.1. `FeedbackModal.tsx` (`src/components/feedback/FeedbackModal.tsx`)
- Mở trực tiếp từ **Floating Quick Dock** (`CandidateQuickDock.tsx`) qua sự kiện hoặc callback.
- **Lựa chọn chủ đề (Pill selection)**:
  - Công cụ tạo CV (`CV_TOOL`)
  - Tính năng AI Matching (`AI_MATCHING`)
  - Tìm kiếm và lọc việc làm (`JOB_SEARCH`)
  - Thông báo việc làm (`JOB_NOTIFICATION`)
  - Giao diện / Trải nghiệm web (`WEBSITE_UI_UX`)
  - Khác (`OTHER`)
- **Nội dung góp ý**: Textarea có bộ đếm ký tự thực thời `0/1000`, cảnh báo khi vượt giới hạn hoặc để trống.
- **Đánh giá hài lòng**: 5 mức tương tác kèm emoji:
  - 1: 😡 Rất tệ
  - 2: 😕 Tệ
  - 3: 😐 Bình thường
  - 4: 😊 Tốt
  - 5: 😍 Tuyệt vời
- **Xử lý trải nghiệm (UX)**:
  - Hiển thị spinner khi đang gửi (`Đang gửi...`).
  - Khi thành công: thông báo Toast xanh, reset form về mặc định và tự động đóng modal.
  - Khi gặp lỗi: giữ nguyên nội dung người dùng đã nhập, hiển thị thông báo lỗi rõ ràng, không đóng modal để tránh mất dữ liệu.

### 4.2. `AdminFeedbacksPage.tsx` (`src/pages/admin/AdminFeedbacksPage.tsx`)
- Đặt tại đường dẫn `/admin/feedbacks`.
- Tích hợp vào thanh điều hướng Admin (`adminNavigation.ts`) trong nhóm **Người dùng**.
- Giao diện gồm:
  - Thanh tìm kiếm từ khóa (theo nội dung góp ý hoặc thông tin người gửi).
  - Bộ lọc dropdown theo **Trạng thái**, **Chủ đề** và **Mức độ hài lòng**.
  - Bảng danh sách phản hồi hiển thị: Người gửi (Tên, Email, Phân quyền), Chủ đề (badge màu riêng biệt), Đánh giá emoji, Nội dung rút gọn, Trạng thái xử lý và Thời gian gửi.
  - Modal xem chi tiết phản hồi đầy đủ.
  - Nút chuyển trạng thái nhanh (`Mới tiếp nhận` -> `Đang xem xét` -> `Đã xử lý`).
  - Thanh phân trang linh hoạt.

---

## 5. KẾT QUẢ KIỂM THỬ (TEST RESULTS)

### 5.1. Backend Tests (`tests/test_feedbacks.py`)
Toàn bộ 12 ca kiểm thử tự động đã thực thi thành công:
1. `test_guest_can_submit_feedback_successfully`: Khách vãng lai gửi phản hồi thành công (`user_id = None`).
2. `test_candidate_can_submit_feedback_with_jwt_identity`: Candidate gửi thành công, tự động gán `user_id` từ JWT.
3. `test_recruiter_can_submit_feedback`: Recruiter gửi thành công.
4. `test_client_spoofed_user_id_is_ignored`: Client cố ý gửi `user_id` giả mạo trong body sẽ bị bỏ qua.
5. `test_invalid_topic_is_rejected`: Chủ đề không hợp lệ bị từ chối với mã lỗi `422 Unprocessable Entity`.
6. `test_rating_out_of_bounds_is_rejected`: Đánh giá ngoài khoảng 1-5 (ví dụ: 0 hoặc 6) bị từ chối với `422`.
7. `test_content_validation_rejects_empty_and_excessive_length`: Nội dung rỗng hoặc > 1000 ký tự bị từ chối với `422`.
8. `test_html_script_injection_in_content_is_rejected`: Nội dung chứa mã script `<script>alert(1)</script>` bị từ chối với `422`.
9. `test_double_submit_is_blocked_by_rate_limiter`: Gửi 2 lần liên tiếp cùng nội dung trong 5 giây bị chặn với `429 Too Many Requests`.
10. `test_rapid_submissions_trigger_rate_limit`: Gửi vượt quá 5 lần/phút kích hoạt rate limit với `429`.
11. `test_non_admin_cannot_access_admin_feedback_endpoints`: Guest bị chặn `401`, Candidate và Recruiter bị chặn `403` trên các API Admin.
12. `test_admin_can_list_filter_paginate_and_update_status`: Admin xem danh sách, lọc theo chủ đề/trạng thái/rating, phân trang và cập nhật trạng thái thành công.

*Kết quả chạy backend test*: **12/12 PASSED**.

### 5.2. Frontend Tests (`tests/feedback-ui.test.mjs`)
Toàn bộ 9 ca kiểm thử giao diện và tích hợp frontend đã thực thi thành công:
1. Modal có đầy đủ 6 chủ đề bắt buộc và nhãn tiếng Việt chuẩn.
2. Hỗ trợ đánh giá từ 1 đến 5 với biểu tượng emoji và nhãn chuẩn.
3. Validation textarea, đếm ký tự 0/1000 và giới hạn MAX_CONTENT_LENGTH.
4. Xử lý submit thành công: hiển thị toast, reset form và đóng modal.
5. Xử lý lỗi submit: giữ nguyên nội dung nhập và hiển thị lỗi, không đóng modal.
6. `feedbackService` cung cấp đầy đủ API cho người dùng và Admin.
7. `AdminFeedbacksPage` có bộ lọc status, topic, rating và ô tìm kiếm.
8. `AdminFeedbacksPage` hỗ trợ cập nhật trạng thái (`NEW` -> `IN_REVIEW` -> `RESOLVED`).
9. Admin Navigation và Router được đăng ký đường dẫn `/admin/feedbacks`.

*Kết quả chạy frontend test*: **9/9 PASSED**.

### 5.3. Regression Tests Liên Quan
- `tests/candidate-quick-dock.test.mjs`: **10/10 PASSED** (Bảo toàn tích hợp dock mở feedback).
- `tests/candidate-saved-hub.test.mjs`: **18/18 PASSED** (Bảo toàn Saved Hub).
- `tests/followed-companies-page.test.mjs`: **6/6 PASSED** (Bảo toàn trang theo dõi công ty).
- `tests/notification-ui.test.mjs`: **16/16 PASSED** (Bảo toàn notification UI).
- `tests/test_company_new_job_notifications.py` & `tests/test_job_matching_baseline_contract.py`: **22/22 PASSED** (Bảo toàn matching baseline và thông báo việc làm).
- Frontend Type Check (`npx tsc --noEmit`): **0 errors**.
- Frontend Production Build (`npm run build`): **Thành công (code 0)**.

---

## 6. XÁC NHẬN AN TOÀN DỮ LIỆU
- **Development Database**: Số lần ghi (writes) = **0**. Không chạy bất kỳ migration hay thao tác ghi nào lên DEV DB.
- **Test Database**: Mọi migration, rollback và test đều chạy biệt lập trên `gjob_db_test@loopback:5433`.
- **Thông tin PII**: Hoàn toàn dùng dữ liệu giả lập (synthetic data) trong các ca kiểm thử.

---

## 7. GIỚI HẠN VÀ KHUYẾN NGHỊ TƯƠNG LAI
1. **Hỗ trợ khách hàng trực tiếp (Customer Support)**: Hiện tại GJob đã có modal góp ý sản phẩm hoàn chỉnh và nút "Hỗ trợ" trên Quick Dock (kèm popover/Zalo link). Nếu cần trung tâm hỗ trợ trực tuyến đa kênh hoặc live-chat, có thể mở rộng theo module hỗ trợ riêng biệt không ảnh hưởng tới bảng `user_feedbacks`.
2. **Xuất báo cáo (Export Feedbacks)**: Trong tương lai có thể bổ sung nút Export CSV/Excel cho Admin để phục vụ các cuộc họp đánh giá chất lượng sản phẩm định kỳ.

