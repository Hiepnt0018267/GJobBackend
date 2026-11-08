# Báo Cáo Đánh Giá Hiện Trạng & Sự Chồng Lấn: experience_level, level & experience_requirement

> **Mã công việc:** `JOB-EXPERIENCE-LEVEL-AUDIT-01`  
> **Phạm vi:** Backend `C:\DATN\GJobBackend`  
> **Chế độ thực hiện:** Read-only / Audit Only (Không migration, không ghi database, không sửa code matching, không sửa frontend).  
> **Ngày thực hiện:** 01/11/2026  
> **Mục tiêu:** Khảo sát toàn diện sự chồng lấn, luồng dữ liệu, ảnh hưởng matching và ma trận phân bố giữa 3 trường: `jobs.experience_level`, `jobs.level` và `jobs.experience_requirement`.

---

## 1. Hiện trạng Schema

Bảng `jobs` trong cơ sở dữ liệu hiện tồn tại 3 trường liên quan đến trình độ, cấp bậc và thâm niên:

| Tên trường trong DB | Kiểu dữ liệu / PostgreSQL Enum | Khởi tạo từ Migration | Giá trị định nghĩa trong Enum | Mục đích thiết kế ban đầu |
| :--- | :--- | :--- | :--- | :--- |
| `jobs.experience_level` | `ENUM ('ENTRY', 'MID', 'SENIOR', 'LEAD', 'MANAGER')` (name: `experiencelevel`) | `8ba721abef74_create_jobs_table.py` (Task 04) | `ENTRY`, `MID`, `SENIOR`, `LEAD`, `MANAGER` | Trộn lẫn giữa số năm kinh nghiệm và cấp bậc chức danh chung. Đã lỗi thời (Legacy). |
| `jobs.level` | `ENUM ('INTERN', 'JUNIOR', 'STAFF', 'SENIOR', 'LEAD', 'MANAGER', 'DIRECTOR', 'EXECUTIVE')` (name: `joblevel`) | `295df5fd2621` (Task 06A) và mở rộng ở `c3f6a8d0e2b4` | `INTERN`, `JUNIOR`, `STAFF`, `SENIOR`, `LEAD`, `MANAGER`, `DIRECTOR`, `EXECUTIVE` | **Cấp bậc chức danh / cấp quản lý** theo thang phân cấp chuẩn hóa của doanh nghiệp. |
| `jobs.experience_requirement` | `ENUM ('NO_EXPERIENCE', 'LESS_THAN_ONE_YEAR', 'ONE_TO_THREE_YEARS', 'THREE_TO_FIVE_YEARS', 'MORE_THAN_FIVE_YEARS')` (name: `experiencerequirement`) | `295df5fd2621` (Task 06A) | `NO_EXPERIENCE`, `LESS_THAN_ONE_YEAR`, `ONE_TO_THREE_YEARS`, `THREE_TO_FIVE_YEARS`, `MORE_THAN_FIVE_YEARS` | **Yêu cầu thâm niên / số năm làm việc thực tế** độc lập với vị trí chức danh. |

### Nhận xét kiến trúc Schema:
- Cột `experience_level` được thiết kế ở giai đoạn sơ khai của dự án (Task 04). Cột này gom chung hai khái niệm khác nhau: cấp bậc vị trí (Senior, Lead, Manager) và số năm kinh nghiệm (Entry, Mid).
- Tại Task 06A, hệ thống đã phân tách độc lập thành hai trục trực giao:
  1. **Trục cấp bậc (`level`)**: Chức vụ/cấp bậc đảm nhiệm (`INTERN` $\rightarrow$ `EXECUTIVE`).
  2. **Trục thâm niên (`experience_requirement`)**: Khoảng thời gian kinh nghiệm thực tế (`NO_EXPERIENCE` $\rightarrow$ `MORE_THAN_FIVE_YEARS`).
- Cột `experience_level` cũ không bị drop để tránh phá vỡ tương thích ngược đối với các truy vấn hoặc client cũ, dẫn đến tình trạng tồn tại song song 3 trường.

---

## 2. Luồng Đọc/Ghi (Read/Write Data Flows)

### 2.1. Luồng Ghi (Write Flow)
- **Giao diện Nhà tuyển dụng (`RecruiterJobForm.tsx`):**
  - Form tạo/chỉnh sửa tin chỉ hiển thị và thu thập 2 trường:
    - `level` (Cấp bậc: Intern $\rightarrow$ Executive).
    - `experience_requirement` (Kinh nghiệm: Chưa có kinh nghiệm $\rightarrow$ Trên 5 năm).
  - Form **hoàn toàn không có trường `experience_level`** và không gửi trường này trong payload.
- **Backend API Schema (`JobCreateRequest`, `JobUpdateRequest`):**
  - Sử dụng `model_config = ConfigDict(extra="forbid")`.
  - Chỉ định nghĩa `level: Optional[JobLevel]` và `experience_requirement: Optional[ExperienceRequirement]`.
  - **Không chấp nhận `experience_level`**. Bất kỳ client nào gửi `experience_level` khi tạo/sửa tin sẽ bị Pydantic từ chối với mã lỗi `422 Unprocessable Entity`.
  - **Hệ quả:** 100% tin tuyển dụng được tạo hoặc chỉnh sửa từ Task 06A đến nay đều có `experience_level = NULL`.

### 2.2. Luồng Đọc & Serialize (Read & Serialization Flow)
- Các DTO response của tin tuyển dụng:
  - [`JobResponse`](file:///C:/DATN/GJobBackend/app/schemas/job.py)
  - [`JobDetailResponse`](file:///C:/DATN/GJobBackend/app/schemas/job.py)
  - [`RecruiterJobResponse`](file:///C:/DATN/GJobBackend/app/schemas/job.py)
  - [`AdminJobResponse`](file:///C:/DATN/GJobBackend/app/schemas/admin_job.py)
  - Đều khai báo cả 3 trường (`experience_level`, `level`, `experience_requirement`) và trả về cho client.
- Trên giao diện Frontend (`JobCard.tsx`, `JobDetailPage.tsx`, `AdminJobReviewContent.tsx`, `RecruiterJobDetailPage.tsx`):
  - Chỉ hiển thị `level` (ví dụ: *"Chuyên viên cao cấp"*) và `experience_requirement` (ví dụ: *"3 – 5 năm"*).
  - Không còn thành phần UI nào render giá trị của `experience_level`.

### 2.3. Luồng Lọc (Filter Flow)
- **`GET /api/v1/jobs` & `GET /api/v1/job-recommendations`:**
  - Nhận query param cũ `experience_level: Optional[ExperienceLevel] = Query(None)`.
  - Nhận query param mới `level: Optional[JobLevel] = Query(None)` và `experience_requirement: Optional[ExperienceRequirement] = Query(None)`.
  - Lọc database thực hiện theo mệnh đề `AND` độc lập cho từng param nếu param đó khác `None`.
  - Vì hầu hết tin hiện tại có `experience_level IS NULL`, việc ứng viên filter theo `?experience_level=...` sẽ không trả về kết quả cho các tin mới.
- **Giao diện bộ lọc Ứng viên (`JobFilters.tsx`):**
  - Bộ lọc chỉ cung cấp dropdown lọc "Cấp bậc" (`level`) và "Kinh nghiệm" (`experience_requirement`).
  - Đã loại bỏ hoàn toàn dropdown lọc `experience_level`.

---

## 3. Ma Trận Dữ Liệu (Data Distribution Matrix)

Dữ liệu được trích xuất trực tiếp thông qua truy vấn Read-Only từ cơ sở dữ liệu hiện tại (`gjob_db_test`):

### 3.1. Phân bố hiện diện của `experience_level` và `level`

| Chỉ số phân loại | Số lượng tin | Tỷ lệ (%) | Ý nghĩa kỹ thuật |
| :--- | :---: | :---: | :--- |
| **Tổng số tin tuyển dụng (`total_jobs`)** | **15** | **100.0%** | Toàn bộ tập dữ liệu Job hiện có trong hệ thống. |
| **Chỉ có `experience_level`** (`experience_level IS NOT NULL` và `level IS NULL`) | **0** | **0.0%** | Không có tin tuyển dụng nào chỉ dựa vào trường cũ mà thiếu trường mới. |
| **Chỉ có `level`** (`experience_level IS NULL` và `level IS NOT NULL`) | **14** | **93.33%** | Chiếm đa số tuyệt đối; dữ liệu đã được nhập theo chuẩn mới của Task 06A. |
| **Có cả hai trường** (`experience_level IS NOT NULL` và `level IS NOT NULL`) | **0** | **0.0%** | Không tồn tại bản ghi nào được điền đồng thời cả hai trường. |
| **Cả hai trường đều NULL** (`experience_level IS NULL` và `level IS NULL`) | **1** | **6.67%** | Tin tuyển dụng cũ / tin test tối giản không khai báo cấp bậc. |

### 3.2. Kiểm tra xung đột & trùng lặp giữa các cặp giá trị

- **Các cặp giá trị trùng nhau (`experience_level == level`):** `0` tin (Do không có tin nào tồn tại đồng thời cả 2 trường).
- **Các cặp giá trị mâu thuẫn (`experience_level != level`):** `0` tin.

### 3.3. Phân bố chi tiết theo `JobLevel`

| Giá trị `level` | Số lượng tin | Tỷ lệ (%) |
| :--- | :---: | :---: |
| `JUNIOR` | 6 | 40.00% |
| `INTERN` | 3 | 20.00% |
| `STAFF` | 2 | 13.33% |
| `SENIOR` | 2 | 13.33% |
| `LEAD` | 1 | 6.67% |
| `MANAGER` | 0 | 0.00% |
| `DIRECTOR` | 0 | 0.00% |
| `EXECUTIVE` | 0 | 0.00% |
| *(NULL / Chưa phân loại)* | 1 | 6.67% |

### 3.4. Phân bố chi tiết theo `ExperienceRequirement`

| Giá trị `experience_requirement` | Số lượng tin | Tỷ lệ (%) |
| :--- | :---: | :---: |
| `LESS_THAN_ONE_YEAR` (Dưới 1 năm) | 4 | 26.67% |
| `MORE_THAN_FIVE_YEARS` (Trên 5 năm) | 4 | 26.67% |
| `NO_EXPERIENCE` (Chưa có kinh nghiệm) | 3 | 20.00% |
| `ONE_TO_THREE_YEARS` (1 – 3 năm) | 2 | 13.33% |
| `THREE_TO_FIVE_YEARS` (3 – 5 năm) | 1 | 6.67% |
| *(NULL / Chưa phân loại)* | 1 | 6.67% |

### 3.5. Ma trận kết hợp giữa `level` và `experience_requirement`

| Cấp bậc (`level`) | Yêu cầu kinh nghiệm (`experience_requirement`) | Số lượng tin | Đánh giá tính hợp lý nghiệp vụ |
| :--- | :--- | :---: | :--- |
| `INTERN` | `NO_EXPERIENCE` | 3 | Hoàn toàn hợp lý (Thực tập sinh không yêu cầu kinh nghiệm). |
| `JUNIOR` | `LESS_THAN_ONE_YEAR` | 4 | Hoàn toàn hợp lý (Mới tốt nghiệp / dưới 1 năm). |
| `JUNIOR` | `ONE_TO_THREE_YEARS` | 1 | Hợp lý (Junior có 1 - 2 năm kinh nghiệm). |
| `JUNIOR` | `MORE_THAN_FIVE_YEARS` | 1 | **Bất thường / Cần rà soát:** Junior nhưng yêu cầu trên 5 năm kinh nghiệm (dữ liệu mock/test nhập tự do). |
| `STAFF` | `ONE_TO_THREE_YEARS` | 1 | Hoàn toàn hợp lý (Chuyên viên kinh nghiệm 1 - 3 năm). |
| `STAFF` | `THREE_TO_FIVE_YEARS` | 1 | Hoàn toàn hợp lý (Chuyên viên kinh nghiệm 3 - 5 năm). |
| `SENIOR` | `MORE_THAN_FIVE_YEARS` | 2 | Hoàn toàn hợp lý (Senior trên 5 năm kinh nghiệm). |
| `LEAD` | `MORE_THAN_FIVE_YEARS` | 1 | Hoàn toàn hợp lý (Trưởng nhóm trên 5 năm kinh nghiệm). |
| *NULL* | *NULL* | 1 | Tin không khai báo tiêu chí cấp bậc. |

---

## 4. Ảnh Hưởng Đến Hệ Thống AI Matching & Recommendation

Phân tích mã nguồn của toàn bộ pipeline Matching (`matching_input_mapper.py`, `baseline_matching_engine.py`, `semantic_matching_service.py`, `matching_fingerprint.py`):

1. **Thuật toán Baseline Matching (`BaselineMatchingEngine`):**
   - Hoàn toàn dựa trên độ phủ kỹ năng (`job.skills` đối chiếu với `cv.skills` và `cv.projects.technologies`).
   - Không sử dụng `experience_level`, `level` hay `experience_requirement` trong bất kỳ công thức tính điểm nào.
2. **Biểu diễn Văn bản Ngữ nghĩa (`semantic_text` trong `matching_input_mapper.py`):**
   - Hàm `build_job_matching_input(job)` xây dựng ngữ nghĩa văn bản phục vụ Embedding:
     ```python
     _section("LEVEL", [job.level.value if job.level else None]),
     _section("EXPERIENCE REQUIREMENT", [job.experience_requirement.value if job.experience_requirement else None]),
     ```
   - **Cột `job.experience_level` hoàn toàn KHÔNG được đưa vào `semantic_text`**.
3. **Mã băm kiểm định (`fingerprint_job` trong `matching_fingerprint.py`):**
   - Fingerprint được tính từ hash SHA-256 của `canonical_version`, `semantic_text` và `skills`. Do `semantic_text` không chứa `experience_level`, mã fingerprint hoàn toàn không phụ thuộc vào `experience_level`.
4. **Kết luận ảnh hưởng Matching:**
   - Việc loại bỏ, giữ nguyên hoặc migrate `experience_level` **đảm bảo 100% không làm thay đổi điểm số, thứ hạng (ranking) hay vector embeddings** của hệ thống AI Matching.

---

## 5. Ảnh Hưởng Đến API & Hệ Thống Filter

1. **Endpoint `GET /api/v1/jobs`:**
   - Param `experience_level` vẫn tồn tại trên chữ ký API (`app/routers/jobs.py:39`).
   - Nếu client gọi `?experience_level=MID`, do toàn bộ các tin hiện có đều có `experience_level IS NULL`, API sẽ trả về danh sách rỗng (hoặc chỉ trả về tin nếu có mock trong unit test).
2. **Endpoint `GET /api/v1/job-recommendations`:**
   - Tương tự, query param `experience_level` được chấp nhận nhưng không có dữ liệu thực tế để khớp.
3. **Mẫu CV (`CVTemplateExperienceLevel`):**
   - Hệ thống Mẫu CV sử dụng bảng riêng `cv_template_experience_levels` và enum riêng `cvtemplateexperiencelevel` (`STUDENT`, `FRESHER`, `JUNIOR`, `EXPERIENCED`).
   - **Không bị ảnh hưởng** và không dùng chung bảng hay cột với `jobs.experience_level`.

---

## 6. Khả Năng Ánh Xạ Xác Định Chắc Chắn (Deterministic Mappings)

Khi thực hiện ánh xạ từ `ExperienceLevel` (cũ) sang `JobLevel` (mới):

| Giá trị `ExperienceLevel` cũ | Ánh xạ sang `JobLevel` mới | Độ tin cậy | Cơ sở xác định |
| :--- | :--- | :---: | :--- |
| `SENIOR` | `JobLevel.SENIOR` | **100% (CONFIRMED)** | Ngữ nghĩa tương đương tuyệt đối, cùng tên gọi chức danh cấp cao. |
| `LEAD` | `JobLevel.LEAD` | **100% (CONFIRMED)** | Ngữ nghĩa tương đương tuyệt đối, chức danh Trưởng nhóm/Team Lead. |
| `MANAGER` | `JobLevel.MANAGER` | **100% (CONFIRMED)** | Ngữ nghĩa tương đương tuyệt đối, chức danh Quản lý/Trưởng phòng. |

---

## 7. Các Trường Hợp Ánh Xạ Mơ Hồ (Ambiguous Mappings — `NEEDS_DECISION`)

Các giá trị sau đây trong `ExperienceLevel` cũ có tính đa nghĩa, không thể ánh xạ 1-1 tự động mà không có quyết định nghiệp vụ:

### 7.1. Trường hợp `ENTRY` $\rightarrow$ `NEEDS_DECISION`
- **Sự mơ hồ:**
  - `ENTRY` trong hệ thống cũ vừa ám chỉ người chưa có kinh nghiệm (sinh viên thực tập $\rightarrow$ `INTERN`), vừa ám chỉ người mới tốt nghiệp đi làm 0 - 1 năm (`JUNIOR`), vừa có thể là nhân viên chính thức bậc đầu vào (`STAFF`).
  - Về mặt kinh nghiệm, có thể tương ứng với `NO_EXPERIENCE` hoặc `LESS_THAN_ONE_YEAR`.
- **Rủi ro:** Nếu tự động ép `ENTRY` $\rightarrow$ `JUNIOR`, các tin thực tập sinh (`INTERN`) sẽ bị phân loại sai cấp bậc, gây lỗi vi phạm Position-Level Policy (ví dụ vị trí không cho phép Junior).
- **Trạng thái:** **`NEEDS_DECISION`** (Cần quyết định quy tắc từ Product Owner / Business Analyst).

### 7.2. Trường hợp `MID` $\rightarrow$ `NEEDS_DECISION`
- **Sự mơ hồ:**
  - `MID` (Mid-level) thường chỉ nhân sự có từ 2 - 4 năm kinh nghiệm.
  - Trong phân cấp chức danh mới, nhân sự này có thể là `STAFF` (Chuyên viên vững vàng) hoặc đã được phong hàm `SENIOR` (Chuyên viên cao cấp) tùy vào quy mô công ty tuyển dụng.
  - Về mặt kinh nghiệm, có thể rơi vào `ONE_TO_THREE_YEARS` hoặc `THREE_TO_FIVE_YEARS`.
- **Rủi ro:** Tự động gán `MID` thành `STAFF` hay `SENIOR` đều có thể làm sai lệch phân cấp chức danh của tin tuyển dụng.
- **Trạng thái:** **`NEEDS_DECISION`** (Không tự ý gán cứng).

### 7.3. Các giá trị cấp bậc mới không có nguồn gốc từ `ExperienceLevel`
- `INTERN`: Cũ bị gộp trong `ENTRY`.
- `DIRECTOR`, `EXECUTIVE`: Cũ bị gộp trong `MANAGER` hoặc hoàn toàn chưa được hỗ trợ.

---

## 8. Đề Xuất Kế Hoạch Chuyển Đổi (Proposed Migration Strategy for Task 10)

Vì dữ liệu thực tế trong DB hiện tại cho thấy **0 tin chỉ có `experience_level`** và **14/15 tin đã có sẵn `level` chuẩn**, chiến lược khuyến nghị như sau:

```mermaid
flowchart TD
    A["Giai đoạn 1: Khảo sát & Đóng băng (Task 9 - Đã hoàn thành)"] --> B["Giai đoạn 2: Deprecation API (Task 10)"]
    B --> C["Giai đoạn 3: Adapter Tương thích ngược (Task 10)"]
    C --> D["Giai đoạn 4: Schema Cleanup (Tương lai)"]
    
    B -.->|"Đánh dấu deprecated query param experience_level"| B1["Giữ param nhưng cảnh báo"]
    C -.->|"Nếu request có experience_level: fallback map sang level"| C1["SENIOR/LEAD/MANAGER -> map tự động; ENTRY/MID -> log cảnh báo"]
    D -.->|"Alembic migration drop column experience_level"| D1["Chỉ thực hiện khi không còn client cũ phụ thuộc"]
```

1. **Giai đoạn 1 (Đã hoàn thành qua Task 9):**
   - Đã xác nhận dữ liệu database hiện hữu không có tin tuyển dụng nào bị phụ thuộc độc quyền vào `experience_level`.
2. **Giai đoạn 2 (Deprecate API Parameter — Đề xuất cho Task 10):**
   - Đánh dấu `@deprecated` trên query param `experience_level` của `GET /api/v1/jobs` và `GET /api/v1/job-recommendations` trong OpenAPI docs.
   - Thêm bộ chuyển đổi (Adapter) mềm: nếu client gửi `experience_level=SENIOR`, hệ thống tự động suy diễn sang lọc theo `level=SENIOR`.
3. **Giai đoạn 3 (Xóa bỏ hoàn toàn — Schema Cleanup sau này):**
   - Khi các hệ thống tích hợp hoặc mobile app cũ (nếu có) đã nâng cấp hoàn toàn, thực hiện Alembic migration xóa cột `jobs.experience_level` và loại bỏ khỏi DTO `JobResponse`.

---

## 9. Điều Kiện Go / No-Go Cho Task 10

| Tiêu chí đánh giá | Trạng thái hiện tại | Quyết định |
| :--- | :---: | :---: |
| **Frontend Form:** Không gửi `experience_level` khi tạo/sửa tin. | **ĐẠT** (`RecruiterJobForm` chỉ gửi `level` và `experience_requirement`) | **GO** |
| **Frontend Filter:** Không còn UI control nào bắt buộc dùng `experience_level`. | **ĐẠT** (`JobFilters` chỉ dùng `level` và `experience_requirement`) | **GO** |
| **Tính độc lập của Matching Engine:** AI Matching và Embeddings không phụ thuộc vào `experience_level`. | **ĐẠT** (`semantic_text` chỉ nhúng `LEVEL` và `EXPERIENCE REQUIREMENT`) | **GO** |
| **Dữ liệu Database:** Không có dữ liệu mồ côi chỉ chứa `experience_level` mà thiếu `level`. | **ĐẠT** (0 tin bị tình trạng này trong DB) | **GO** |
| **Quy tắc ánh xạ mơ hồ (`ENTRY`, `MID`):** Chưa có quyết định kinh doanh từ Product Owner. | **CHƯA ĐẠT** (`NEEDS_DECISION`) | **NO-GO cho việc tự động ghi đè dữ liệu; GO cho việc Deprecate API/Filter** |

### Kết luận cuối cùng cho Task 10:
- **ĐƯỢC PHÉP TIẾN HÀNH (GO):** Tiến hành deprecate query param `experience_level`, làm sạch serializer (hoặc giữ null-safe), và chuẩn hóa API contract chuyển hẳn sang `level` và `experience_requirement`.
- **KHÔNG ĐƯỢC PHÉP (NO-GO):** Không được tự động chạy script ghi đè gán cứng `ENTRY -> JUNIOR/STAFF` hoặc `MID -> STAFF/SENIOR` mà không có văn bản chốt quy tắc từ Product Owner.

