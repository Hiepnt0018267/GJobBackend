# Bộ sơ đồ Use Case GJob

Bộ tài liệu gồm **1 sơ đồ tổng quan** và **22 sơ đồ chi tiết**. Mỗi file PlantUML có thể render độc lập.

## Thứ tự sử dụng trong báo cáo

1. Dùng `00-system-overview.puml` để trình bày phạm vi toàn hệ thống và bốn nhóm người dùng.
2. Sau đó đưa các sơ đồ chi tiết vào chương phân tích chức năng theo từng phân hệ.
3. Các xử lý nội bộ như đọc PDF, gọi mô hình AI, tạo embedding, ghi log hoặc tự động gửi thông báo nên trình bày bằng activity diagram hoặc sequence diagram.

## Danh mục sơ đồ

| Nhóm | File | Phạm vi nghiệp vụ |
|---|---|---|
| Tổng quan | `00-system-overview.puml` | Toàn bộ hệ thống GJob |
| Dùng chung | `01-authentication.puml` | Đăng ký, xác minh, đăng nhập và đặt lại mật khẩu |
| Dùng chung | `02-account-security.puml` | Thông tin tài khoản, mật khẩu và đăng xuất |
| Dùng chung | `03-notifications.puml` | Xem và xử lý thông báo |
| Ứng viên | `04-candidate-profile.puml` | Hồ sơ cá nhân và thông tin nghề nghiệp |
| Ứng viên | `05-candidate-cv-management.puml` | Tạo, tải lên, chỉnh sửa và quản lý CV |
| Ứng viên | `06-candidate-cv-ai.puml` | Phân tích và xác nhận dữ liệu CV bằng AI |
| Ứng viên | `07-candidate-job-discovery.puml` | Tìm kiếm, xem và lưu việc làm |
| Ứng viên | `08-candidate-applications.puml` | Ứng tuyển và theo dõi đơn |
| Ứng viên | `09-candidate-recommendations.puml` | Gợi ý và đối chiếu việc làm theo CV |
| Nhà tuyển dụng | `10-recruiter-company-profile.puml` | Hoàn thiện và cập nhật hồ sơ công ty |
| Nhà tuyển dụng | `11-recruiter-job-management.puml` | Tạo, quản lý và theo dõi kiểm duyệt tin |
| Nhà tuyển dụng | `12-recruiter-candidate-pipeline.puml` | Quản lý trạng thái và xếp hạng ứng viên |
| Nhà tuyển dụng | `13-recruiter-subscriptions.puml` | Xem, so sánh và chọn gói dịch vụ |
| Nhà tuyển dụng | `14-recruiter-payments.puml` | Chuyển khoản, QR, theo dõi và hủy đơn |
| Admin | `15-admin-dashboard.puml` | Dashboard và số liệu tổng quan |
| Admin | `16-admin-user-management.puml` | Tra cứu và quản lý trạng thái người dùng |
| Admin | `17-admin-job-moderation.puml` | Phê duyệt hoặc từ chối tin tuyển dụng |
| Admin | `18-admin-recruitment-audit.puml` | Giám sát đơn ứng tuyển và CV |
| Admin | `19-admin-cv-templates.puml` | Quản lý mẫu CV |
| Admin | `20-admin-plan-catalog.puml` | Quản lý danh mục, giá, quyền lợi và khuyến mãi |
| Admin | `21-admin-recruiter-subscriptions.puml` | Cấp, đổi và thu hồi gói của nhà tuyển dụng |
| Admin | `22-admin-revenue-payments.puml` | Doanh thu, đơn thanh toán và giao dịch |

## Quy ước vẽ

- Actor chỉ liên kết với mục tiêu mà họ trực tiếp thực hiện.
- `<<include>>` dùng cho bước bắt buộc và được tái sử dụng.
- `<<extend>>` dùng cho hành vi tùy chọn hoặc chỉ phát sinh trong một điều kiện.
- Điều kiện nghiệp vụ được ghi bằng `note`, không biến thành Use Case kỹ thuật.
- Mỗi sơ đồ chi tiết nên giữ khoảng 5–10 Use Case chính.

## Render

```bash
plantuml docs/plantuml/use-cases/*.puml
```
