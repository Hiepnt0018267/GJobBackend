# ĐẶC TẢ USE CASE HỆ THỐNG GJOB

Tài liệu này đặc tả 25 Use Case nghiệp vụ tương ứng với 25 sơ đồ chức năng chi tiết. Hai ảnh `usecasetongquan.png` và `usecasetongquat.png` thể hiện cùng một sơ đồ tổng quan nên chỉ dùng để giới thiệu phạm vi hệ thống, không lập bảng đặc tả riêng.

## Quy ước mã

| Tiền tố | Nhóm chức năng |
|---|---|
| UC-COM | Chức năng dùng chung |
| UC-CAN | Chức năng ứng viên |
| UC-REC | Chức năng nhà tuyển dụng |
| UC-ADM | Chức năng quản trị viên |

---

## I. USE CASE DÙNG CHUNG

### UC-COM-01 — Xác thực và đăng ký

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-COM-01 |
| **Tên Use Case** | Xác thực và đăng ký |
| **Mục tiêu** | Cho phép khách tạo tài khoản, xác minh email, đăng nhập, liên kết Google và khôi phục mật khẩu. |
| **Tác nhân chính** | Khách |
| **Tác nhân phụ** | Google Identity, Dịch vụ Email |
| **Tiền điều kiện** | Người dùng chưa có phiên đăng nhập hợp lệ. Với đăng nhập hoặc liên kết Google, tài khoản Google phải sử dụng được. |
| **Kích hoạt** | Khách mở trang đăng nhập hoặc đăng ký và chọn một phương thức xác thực. |
| **Luồng chính** | 1. Hệ thống hiển thị form xác thực.<br>2. Khách chọn đăng ký và nhập thông tin bắt buộc.<br>3. Khách chọn vai trò Ứng viên hoặc Nhà tuyển dụng.<br>4. Hệ thống kiểm tra dữ liệu và tạo tài khoản ở trạng thái chờ xác minh.<br>5. Dịch vụ Email gửi liên kết xác minh.<br>6. Khách mở liên kết xác minh email.<br>7. Hệ thống kích hoạt tài khoản.<br>8. Khách đăng nhập bằng email và mật khẩu.<br>9. Hệ thống xác thực và tạo phiên đăng nhập theo đúng vai trò. |
| **Luồng thay thế** | A1. Khách chọn đăng nhập Google: Google xác thực, hệ thống đăng nhập tài khoản đã liên kết hoặc yêu cầu hoàn tất hồ sơ và chọn vai trò.<br>A2. Email đã tồn tại: hệ thống cho phép liên kết Google với tài khoản hiện có sau khi xác thực phù hợp.<br>A3. Chưa nhận email: khách chọn gửi lại email xác minh.<br>A4. Quên mật khẩu: khách yêu cầu đặt lại, mở liên kết trong email và nhập mật khẩu mới. |
| **Ngoại lệ** | E1. Email, mật khẩu hoặc mã xác minh không hợp lệ.<br>E2. Tài khoản chưa xác minh, bị vô hiệu hóa hoặc không tồn tại.<br>E3. Google credential không hợp lệ, hết hạn hoặc thời gian hệ thống sai.<br>E4. Dịch vụ Email hoặc Google không phản hồi. |
| **Hậu điều kiện** | Tài khoản mới được tạo hoặc người dùng có phiên đăng nhập hợp lệ; mật khẩu được cập nhật nếu thực hiện khôi phục. |
| **Quan hệ** | `Đăng ký tài khoản` include `Chọn vai trò`; `Hoàn tất hồ sơ đăng ký Google` extend `Đăng nhập bằng Google`. |

### UC-COM-02 — Quản lý tài khoản và bảo mật

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-COM-02 |
| **Tên Use Case** | Quản lý tài khoản và bảo mật |
| **Mục tiêu** | Cho phép người dùng xem, cập nhật tài khoản và quản lý thông tin đăng nhập. |
| **Tác nhân chính** | Ứng viên, Nhà tuyển dụng, Quản trị viên thông qua tác nhân tổng quát Người dùng |
| **Tiền điều kiện** | Người dùng đã đăng nhập và tài khoản đang hoạt động. |
| **Kích hoạt** | Người dùng mở trang thông tin tài khoản hoặc menu tài khoản. |
| **Luồng chính** | 1. Hệ thống tải thông tin tài khoản hiện tại.<br>2. Người dùng xem hoặc chỉnh sửa thông tin cá nhân.<br>3. Người dùng gửi yêu cầu cập nhật.<br>4. Hệ thống kiểm tra và lưu thông tin mới.<br>5. Nếu cần, người dùng chọn đổi mật khẩu, nhập mật khẩu hiện tại và mật khẩu mới.<br>6. Hệ thống xác thực và cập nhật mật khẩu.<br>7. Người dùng có thể đăng xuất để kết thúc phiên. |
| **Luồng thay thế** | A1. Tài khoản được tạo bằng Google và chưa có mật khẩu: người dùng chọn thiết lập mật khẩu để có thể đăng nhập bằng email.<br>A2. Người dùng chỉ xem thông tin và rời trang mà không cập nhật. |
| **Ngoại lệ** | E1. Mật khẩu hiện tại không đúng.<br>E2. Mật khẩu mới không đạt yêu cầu.<br>E3. Email hoặc thông tin cập nhật trùng hay sai định dạng.<br>E4. Phiên đăng nhập hết hạn. |
| **Hậu điều kiện** | Thông tin tài khoản hoặc mật khẩu được cập nhật; hoặc phiên đăng nhập được hủy khi đăng xuất. |
| **Quan hệ** | Dùng chung cho ba vai trò Ứng viên, Nhà tuyển dụng và Quản trị viên. |

### UC-COM-03 — Quản lý thông báo

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-COM-03 |
| **Tên Use Case** | Quản lý thông báo |
| **Mục tiêu** | Giúp người dùng theo dõi sự kiện mới và mở nhanh đối tượng có liên quan. |
| **Tác nhân chính** | Ứng viên, Nhà tuyển dụng, Quản trị viên thông qua tác nhân tổng quát Người dùng |
| **Tiền điều kiện** | Người dùng đã đăng nhập. |
| **Kích hoạt** | Người dùng mở hoặc di chuột vào khu vực thông báo. |
| **Luồng chính** | 1. Hệ thống tải danh sách thông báo của người dùng.<br>2. Người dùng xem thông báo theo thời gian mới nhất.<br>3. Người dùng chọn một thông báo.<br>4. Hệ thống đánh dấu thông báo đã đọc.<br>5. Hệ thống điều hướng đến tài khoản, tin tuyển dụng, đơn ứng tuyển, giao dịch hoặc nội dung liên quan. |
| **Luồng thay thế** | A1. Người dùng lọc chỉ các thông báo chưa đọc.<br>A2. Người dùng đánh dấu một thông báo đã đọc mà không mở nội dung.<br>A3. Người dùng chọn đánh dấu tất cả đã đọc. |
| **Ngoại lệ** | E1. Đối tượng liên quan đã bị xóa hoặc người dùng không còn quyền xem.<br>E2. Không tải được danh sách thông báo. |
| **Hậu điều kiện** | Trạng thái đọc được cập nhật và người dùng được chuyển đến đúng nội dung nếu nội dung còn tồn tại. |
| **Quan hệ** | `Lọc thông báo`, `Đánh dấu đã đọc` extend `Xem danh sách thông báo`; `Mở nội dung liên quan` include `Đánh dấu thông báo đã đọc`. |

---

## II. USE CASE ỨNG VIÊN

### UC-CAN-01 — Quản lý hồ sơ ứng viên

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-CAN-01 |
| **Tên Use Case** | Quản lý hồ sơ ứng viên |
| **Mục tiêu** | Cho phép ứng viên xem và cập nhật hồ sơ cá nhân trên GJob. |
| **Tác nhân chính** | Ứng viên |
| **Tiền điều kiện** | Ứng viên đã đăng nhập và tài khoản đang hoạt động. |
| **Kích hoạt** | Ứng viên mở trang hồ sơ cá nhân. |
| **Luồng chính** | 1. Hệ thống tải hồ sơ hiện tại.<br>2. Ứng viên xem thông tin cá nhân.<br>3. Ứng viên chọn chỉnh sửa và nhập dữ liệu mới.<br>4. Hệ thống kiểm tra dữ liệu.<br>5. Hệ thống lưu thay đổi và hiển thị hồ sơ đã cập nhật. |
| **Luồng thay thế** | A1. Ứng viên chỉ xem hồ sơ và không lưu thay đổi.<br>A2. Trường không bắt buộc được để trống. |
| **Ngoại lệ** | E1. Số điện thoại hoặc dữ liệu khác sai định dạng.<br>E2. Phiên đăng nhập hết hạn.<br>E3. Không lưu được dữ liệu. |
| **Hậu điều kiện** | Hồ sơ ứng viên phản ánh dữ liệu mới nhất hoặc giữ nguyên nếu không cập nhật. |
| **Quan hệ** | Gồm `Xem hồ sơ cá nhân` và `Cập nhật hồ sơ cá nhân`. |

### UC-CAN-02 — Quản lý CV

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-CAN-02 |
| **Tên Use Case** | Quản lý CV ứng viên |
| **Mục tiêu** | Cho phép ứng viên tạo, tải lên, chỉnh sửa, lựa chọn và sử dụng nhiều CV. |
| **Tác nhân chính** | Ứng viên |
| **Tiền điều kiện** | Ứng viên đã đăng nhập. Mẫu CV phải đang hoạt động nếu tạo CV từ mẫu. |
| **Kích hoạt** | Ứng viên mở khu vực CV. |
| **Luồng chính** | 1. Hệ thống hiển thị danh sách CV của ứng viên.<br>2. Ứng viên chọn tạo CV từ mẫu hoặc tải PDF/DOCX lên.<br>3. Nếu tạo từ mẫu, hệ thống hiển thị các mẫu đang hoạt động để ứng viên chọn.<br>4. Hệ thống tạo và lưu CV.<br>5. Ứng viên mở chi tiết CV và chỉnh sửa nội dung khi cần.<br>6. Ứng viên có thể quản lý ảnh CV.<br>7. Ứng viên đặt một CV làm mặc định.<br>8. Ứng viên tải CV xuống để sử dụng. |
| **Luồng thay thế** | A1. Ứng viên xóa một CV không còn sử dụng.<br>A2. Khi xóa CV mặc định, hệ thống yêu cầu chọn CV khác hoặc tự chọn CV phù hợp theo quy tắc hệ thống.<br>A3. Ứng viên chỉ xem chi tiết mà không chỉnh sửa. |
| **Ngoại lệ** | E1. File sai định dạng, vượt dung lượng hoặc không đọc được.<br>E2. Mẫu CV đã ngừng hoạt động.<br>E3. CV đang được sử dụng trong nghiệp vụ không cho phép xóa.<br>E4. Ứng viên truy cập CV không thuộc sở hữu. |
| **Hậu điều kiện** | CV được tạo, cập nhật, tải xuống, đặt mặc định hoặc xóa theo thao tác thành công. |
| **Quan hệ** | `Tạo CV từ mẫu` include `Xem danh sách mẫu CV`; các thao tác sửa, tải, đặt mặc định và xóa phát sinh từ danh sách hoặc chi tiết CV. |

### UC-CAN-03 — Phân tích CV bằng AI

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-CAN-03 |
| **Tên Use Case** | Phân tích CV bằng AI |
| **Mục tiêu** | Trích xuất dữ liệu có cấu trúc từ CV và cho phép ứng viên kiểm tra trước khi sử dụng. |
| **Tác nhân chính** | Ứng viên |
| **Tác nhân phụ** | Dịch vụ AI |
| **Tiền điều kiện** | Ứng viên đã đăng nhập và có CV hợp lệ có thể phân tích. |
| **Kích hoạt** | Ứng viên chọn chức năng phân tích AI trên một CV. |
| **Luồng chính** | 1. Ứng viên yêu cầu phân tích CV.<br>2. Hệ thống tiếp nhận file và gửi nội dung cần thiết đến dịch vụ AI.<br>3. AI trả về dữ liệu CV có cấu trúc.<br>4. Hệ thống lưu kết quả và hiển thị kết quả gần nhất.<br>5. Ứng viên kiểm tra từng nhóm thông tin.<br>6. Ứng viên chỉnh sửa dữ liệu chưa chính xác nếu cần.<br>7. Ứng viên xác nhận kết quả phân tích.<br>8. Hệ thống dùng dữ liệu đã xác nhận cho các chức năng phù hợp. |
| **Luồng thay thế** | A1. Đã có kết quả trước đó: hệ thống cho phép xem kết quả gần nhất.<br>A2. Email, số điện thoại hoặc URL được AI đọc sai: hệ thống đánh dấu, chuẩn hóa hoặc để trống trường lỗi để ứng viên sửa thay vì hủy toàn bộ kết quả.<br>A3. Ứng viên chưa xác nhận và quay lại chỉnh sửa sau. |
| **Ngoại lệ** | E1. File không đọc được hoặc không có nội dung CV.<br>E2. Dịch vụ AI quá thời gian, không khả dụng hoặc trả dữ liệu không hợp lệ.<br>E3. Phiên phân tích thất bại; hệ thống giữ CV gốc và thông báo thử lại. |
| **Hậu điều kiện** | Kết quả phân tích được lưu; nếu đã xác nhận, dữ liệu sẵn sàng phục vụ gợi ý và đối chiếu việc làm. |
| **Quan hệ** | `Kiểm tra kết quả AI` include `Xem kết quả gần nhất`; `Chỉnh sửa dữ liệu` extend `Kiểm tra kết quả`; `Xác nhận` include `Kiểm tra kết quả`. |

### UC-CAN-04 — Tìm kiếm và lưu việc làm

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-CAN-04 |
| **Tên Use Case** | Tìm kiếm và lưu việc làm |
| **Mục tiêu** | Giúp khách và ứng viên tìm, xem và ghi nhớ các việc làm phù hợp. |
| **Tác nhân chính** | Khách, Ứng viên |
| **Tiền điều kiện** | Có tin tuyển dụng đang được công khai. Chức năng lưu yêu cầu ứng viên đã đăng nhập. |
| **Kích hoạt** | Tác nhân mở trang việc làm hoặc nhập điều kiện tìm kiếm. |
| **Luồng chính** | 1. Hệ thống hiển thị danh sách việc làm công khai.<br>2. Tác nhân nhập từ khóa và chọn bộ lọc hoặc cách sắp xếp.<br>3. Hệ thống trả về danh sách phù hợp.<br>4. Tác nhân xem nhanh một công việc.<br>5. Tác nhân mở trang chi tiết việc làm.<br>6. Ứng viên chọn lưu việc làm.<br>7. Hệ thống thêm công việc vào danh sách đã lưu. |
| **Luồng thay thế** | A1. Ứng viên mở danh sách việc làm đã lưu.<br>A2. Ứng viên bỏ lưu một công việc.<br>A3. Không nhập điều kiện: hệ thống dùng danh sách và thứ tự mặc định. |
| **Ngoại lệ** | E1. Khách cố lưu việc làm: hệ thống yêu cầu đăng nhập.<br>E2. Tin đã đóng hoặc không còn công khai.<br>E3. Không có kết quả phù hợp với điều kiện tìm kiếm. |
| **Hậu điều kiện** | Danh sách kết quả được hiển thị; trạng thái lưu việc được cập nhật với ứng viên. |
| **Quan hệ** | Tìm kiếm, lọc, sắp xếp và xem nhanh extend `Xem danh sách việc làm`; `Lưu việc làm` extend `Xem chi tiết việc làm`. |

### UC-CAN-05 — Ứng tuyển và theo dõi đơn

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-CAN-05 |
| **Tên Use Case** | Ứng tuyển và theo dõi đơn |
| **Mục tiêu** | Cho phép ứng viên nộp CV vào việc làm, theo dõi trạng thái và rút đơn khi phù hợp. |
| **Tác nhân chính** | Ứng viên |
| **Tiền điều kiện** | Ứng viên đã đăng nhập; tin tuyển dụng còn mở; ứng viên có ít nhất một CV hợp lệ. |
| **Kích hoạt** | Ứng viên chọn Ứng tuyển tại trang việc làm. |
| **Luồng chính** | 1. Hệ thống hiển thị các CV có thể sử dụng.<br>2. Ứng viên chọn CV và xác nhận nộp đơn.<br>3. Hệ thống kiểm tra trạng thái tin và việc ứng tuyển trùng.<br>4. Hệ thống tạo đơn ứng tuyển ở trạng thái ban đầu.<br>5. Ứng viên mở danh sách đơn đã nộp.<br>6. Ứng viên tìm kiếm, lọc và xem chi tiết đơn.<br>7. Hệ thống hiển thị trạng thái xử lý hiện tại. |
| **Luồng thay thế** | A1. Ứng viên sử dụng CV mặc định.<br>A2. Ứng viên rút đơn khi trạng thái hiện tại còn cho phép.<br>A3. Ứng viên chỉ theo dõi trạng thái mà không thay đổi đơn. |
| **Ngoại lệ** | E1. Ứng viên đã ứng tuyển công việc này.<br>E2. Tin đã đóng, hết hạn hoặc bị gỡ.<br>E3. CV đã bị xóa hoặc không hợp lệ.<br>E4. Đơn đã ở trạng thái không cho phép rút. |
| **Hậu điều kiện** | Đơn mới được tạo hoặc đơn được chuyển sang trạng thái đã rút; lịch sử trạng thái được lưu. |
| **Quan hệ** | `Ứng tuyển công việc` include `Chọn CV`; tìm kiếm và xem chi tiết extend `Xem danh sách đơn`; `Theo dõi trạng thái` include `Xem chi tiết đơn`. |

### UC-CAN-06 — Gợi ý việc làm theo CV

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-CAN-06 |
| **Tên Use Case** | Gợi ý việc làm theo CV |
| **Mục tiêu** | Đề xuất việc làm dựa trên nội dung CV và giải thích mức độ phù hợp. |
| **Tác nhân chính** | Ứng viên |
| **Tác nhân phụ** | Dịch vụ AI/Embedding |
| **Tiền điều kiện** | Ứng viên đã đăng nhập, có CV đã đủ dữ liệu để đối chiếu và có việc làm công khai trong hệ thống. |
| **Kích hoạt** | Ứng viên chọn Gợi ý việc làm theo CV hoặc đối chiếu một CV với công việc. |
| **Luồng chính** | 1. Hệ thống yêu cầu ứng viên chọn CV.<br>2. Ứng viên chọn CV cần sử dụng.<br>3. Hệ thống đối chiếu CV với các việc làm đang công khai.<br>4. Hệ thống loại các kết quả không đạt điều kiện phù hợp tối thiểu.<br>5. Hệ thống sắp xếp kết quả từ phù hợp cao xuống thấp.<br>6. Ứng viên xem danh sách gợi ý.<br>7. Ứng viên mở mức độ và lý do phù hợp của một việc làm. |
| **Luồng thay thế** | A1. Ứng viên lọc hoặc sắp xếp lại danh sách gợi ý.<br>A2. Ứng viên đối chiếu CV với một việc làm cụ thể.<br>A3. Không có kết quả đạt ngưỡng: hệ thống hiển thị hướng dẫn cập nhật CV hoặc xem việc làm liên quan. |
| **Ngoại lệ** | E1. CV chưa được phân tích hoặc thiếu dữ liệu cần thiết.<br>E2. Dịch vụ AI/Embedding không khả dụng.<br>E3. Việc làm đã đóng trong khi đang xem kết quả. |
| **Hậu điều kiện** | Danh sách việc làm phù hợp và lý do đối chiếu được hiển thị; dữ liệu CV gốc không bị thay đổi. |
| **Quan hệ** | `Xem danh sách việc làm phù hợp` include `Chọn CV`; lọc và xem lý do extend danh sách gợi ý. |

---

## III. USE CASE NHÀ TUYỂN DỤNG

### UC-REC-01 — Quản lý hồ sơ công ty

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-REC-01 |
| **Tên Use Case** | Quản lý hồ sơ công ty |
| **Mục tiêu** | Cho phép nhà tuyển dụng hoàn thiện và duy trì thông tin doanh nghiệp hiển thị trên GJob. |
| **Tác nhân chính** | Nhà tuyển dụng |
| **Tiền điều kiện** | Nhà tuyển dụng đã đăng nhập và tài khoản đang hoạt động. |
| **Kích hoạt** | Nhà tuyển dụng đăng nhập lần đầu hoặc mở trang hồ sơ công ty. |
| **Luồng chính** | 1. Hệ thống tải hồ sơ công ty hiện tại.<br>2. Nhà tuyển dụng xem các thông tin đã có.<br>3. Nhà tuyển dụng chọn cập nhật hồ sơ.<br>4. Nhà tuyển dụng nhập tên công ty, website, địa chỉ, ngành nghề, quy mô và giới thiệu.<br>5. Nhà tuyển dụng tải logo công ty lên nếu có.<br>6. Hệ thống kiểm tra dữ liệu và file ảnh.<br>7. Hệ thống lưu hồ sơ và xác định trạng thái hoàn thiện. |
| **Luồng thay thế** | A1. Đăng nhập lần đầu: hệ thống ưu tiên hiển thị màn hình hoàn thiện hồ sơ nhưng nhà tuyển dụng có thể rời trang.<br>A2. Nhà tuyển dụng thay logo hiện tại.<br>A3. Nhà tuyển dụng xóa logo và dùng hình đại diện mặc định. |
| **Ngoại lệ** | E1. Logo sai định dạng hoặc vượt dung lượng.<br>E2. Website, quy mô hoặc dữ liệu khác sai định dạng.<br>E3. Không thể tải file hoặc lưu hồ sơ. |
| **Hậu điều kiện** | Thông tin và logo công ty được cập nhật; trạng thái hoàn thiện hồ sơ được tính lại. |
| **Quan hệ** | `Hoàn thiện hồ sơ công ty` include `Cập nhật thông tin công ty`; quản lý logo extend cập nhật hồ sơ. |

### UC-REC-02 — Quản lý tin tuyển dụng

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-REC-02 |
| **Tên Use Case** | Quản lý tin tuyển dụng |
| **Mục tiêu** | Cho phép nhà tuyển dụng tạo, cập nhật và theo dõi vòng đời tin tuyển dụng. |
| **Tác nhân chính** | Nhà tuyển dụng |
| **Tiền điều kiện** | Nhà tuyển dụng đã đăng nhập; hồ sơ công ty đáp ứng yêu cầu đăng tin; tài khoản hoặc gói dịch vụ có quyền tương ứng. |
| **Kích hoạt** | Nhà tuyển dụng mở khu vực tin tuyển dụng hoặc chọn tạo tin mới. |
| **Luồng chính** | 1. Hệ thống hiển thị danh sách tin của nhà tuyển dụng.<br>2. Nhà tuyển dụng tìm kiếm, lọc hoặc mở chi tiết một tin.<br>3. Nhà tuyển dụng chọn tạo tin mới và nhập nội dung tuyển dụng.<br>4. Hệ thống kiểm tra dữ liệu và quyền đăng tin.<br>5. Nhà tuyển dụng gửi tin chờ kiểm duyệt.<br>6. Hệ thống lưu tin ở trạng thái chờ duyệt.<br>7. Nhà tuyển dụng theo dõi kết quả kiểm duyệt.<br>8. Khi được duyệt, tin được công khai theo điều kiện hệ thống. |
| **Luồng thay thế** | A1. Nhà tuyển dụng chỉnh sửa tin; tin được gửi kiểm duyệt lại khi cần.<br>A2. Nhà tuyển dụng đóng một tin đang hoạt động.<br>A3. Nhà tuyển dụng xóa tin nếu trạng thái và dữ liệu liên quan cho phép. |
| **Ngoại lệ** | E1. Hồ sơ công ty chưa hoàn thiện.<br>E2. Gói hiện tại không có quyền hoặc đã hết hạn mức đăng tin.<br>E3. Dữ liệu tin thiếu hoặc sai định dạng.<br>E4. Tin có đơn ứng tuyển hoặc trạng thái không cho phép xóa. |
| **Hậu điều kiện** | Tin được tạo, cập nhật, đóng hoặc xóa; trạng thái kiểm duyệt được lưu và có thể theo dõi. |
| **Quan hệ** | Tìm kiếm và xem chi tiết extend danh sách tin; gửi kiểm duyệt phát sinh sau tạo hoặc chỉnh sửa tin. |

### UC-REC-03 — Quản lý ứng viên và xếp hạng AI

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-REC-03 |
| **Tên Use Case** | Quản lý ứng viên và xếp hạng AI |
| **Mục tiêu** | Giúp nhà tuyển dụng tra cứu, đánh giá và thay đổi trạng thái ứng viên trong quy trình tuyển dụng. |
| **Tác nhân chính** | Nhà tuyển dụng |
| **Tác nhân phụ** | Dịch vụ AI/Embedding |
| **Tiền điều kiện** | Nhà tuyển dụng đã đăng nhập và chỉ truy cập đơn thuộc các tin của mình. Tính năng AI yêu cầu quyền lợi gói phù hợp. |
| **Kích hoạt** | Nhà tuyển dụng mở danh sách đơn ứng tuyển hoặc chức năng xếp hạng ứng viên. |
| **Luồng chính** | 1. Hệ thống hiển thị các đơn ứng tuyển thuộc nhà tuyển dụng.<br>2. Nhà tuyển dụng tìm kiếm, lọc và chọn một ứng viên.<br>3. Hệ thống hiển thị chi tiết đơn cùng CV liên quan.<br>4. Nhà tuyển dụng xem hoặc tải CV.<br>5. Nhà tuyển dụng chuyển ứng viên sang Đang xem xét hoặc Danh sách ngắn.<br>6. Nhà tuyển dụng tiếp tục đánh dấu Đã tuyển hoặc Từ chối theo kết quả xử lý.<br>7. Hệ thống lưu trạng thái mới và thông báo cho ứng viên. |
| **Luồng thay thế** | A1. Nhà tuyển dụng yêu cầu AI xếp hạng danh sách ứng viên.<br>A2. Hệ thống hiển thị thứ tự, ứng viên chưa đủ dữ liệu và lý do phù hợp.<br>A3. Nhà tuyển dụng mở phân tích chi tiết CV với công việc. |
| **Ngoại lệ** | E1. Đơn hoặc tin không thuộc nhà tuyển dụng.<br>E2. Chuyển trạng thái không hợp lệ.<br>E3. CV đã bị hạn chế hoặc không còn khả dụng.<br>E4. Gói không có quyền AI hoặc dịch vụ AI không phản hồi. |
| **Hậu điều kiện** | Trạng thái đơn được cập nhật; nếu dùng AI, kết quả xếp hạng hoặc phân tích được hiển thị mà không tự thay đổi quyết định tuyển dụng. |
| **Quan hệ** | Xem CV include `Xem chi tiết ứng viên`; các thao tác trạng thái extend chi tiết ứng viên; phân tích chi tiết extend xếp hạng AI. |

### UC-REC-04 — Chọn và quản lý gói dịch vụ

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-REC-04 |
| **Tên Use Case** | Chọn và quản lý gói dịch vụ |
| **Mục tiêu** | Cho phép nhà tuyển dụng xem quyền lợi hiện tại, so sánh và chọn gói mới hoặc gia hạn. |
| **Tác nhân chính** | Nhà tuyển dụng |
| **Tiền điều kiện** | Nhà tuyển dụng đã đăng nhập; danh mục có ít nhất một gói đang cho phép cấp mới. |
| **Kích hoạt** | Nhà tuyển dụng mở trang gói dịch vụ. |
| **Luồng chính** | 1. Hệ thống hiển thị gói đang sử dụng.<br>2. Hệ thống hiển thị các quyền lợi hiện có.<br>3. Nhà tuyển dụng mở danh mục gói.<br>4. Nhà tuyển dụng chuyển giữa chu kỳ tháng và năm.<br>5. Hệ thống hiển thị giá gốc, giá khuyến mãi và phần trăm giảm nếu còn hiệu lực.<br>6. Nhà tuyển dụng xem chi tiết và chọn gói cần đăng ký hoặc gia hạn.<br>7. Hệ thống chuyển sang quy trình thanh toán. |
| **Luồng thay thế** | A1. Nhà tuyển dụng đang dùng gói miễn phí và chỉ xem quyền lợi.<br>A2. Không có phiên bản tháng hoặc năm tương ứng: hệ thống chỉ hiển thị gói hiện có.<br>A3. Khuyến mãi chưa bắt đầu hoặc đã kết thúc: hệ thống dùng giá gốc. |
| **Ngoại lệ** | E1. Gói đã ngừng cấp mới trong lúc lựa chọn.<br>E2. Dữ liệu giá hoặc quyền lợi không tải được.<br>E3. Tài khoản không đủ điều kiện mua gói. |
| **Hậu điều kiện** | Gói được chọn và sẵn sàng tạo đơn thanh toán; gói hiện tại chưa thay đổi trước khi thanh toán thành công. |
| **Quan hệ** | `Xem gói đang sử dụng` include `Xem quyền lợi`; lựa chọn chu kỳ, giá và chọn gói extend `Xem danh mục gói`. |

### UC-REC-05 — Thanh toán gói dịch vụ

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-REC-05 |
| **Tên Use Case** | Thanh toán gói dịch vụ |
| **Mục tiêu** | Tạo và theo dõi thanh toán chuyển khoản để kích hoạt hoặc gia hạn gói dịch vụ. |
| **Tác nhân chính** | Nhà tuyển dụng |
| **Tác nhân phụ** | VietQR, Ngân hàng, SePay |
| **Tiền điều kiện** | Nhà tuyển dụng đã chọn một gói trả phí hợp lệ; chưa có đơn chờ thanh toán xung đột theo quy tắc hệ thống. |
| **Kích hoạt** | Nhà tuyển dụng xác nhận mua hoặc gia hạn gói. |
| **Luồng chính** | 1. Hệ thống tạo đơn thanh toán với số tiền và nội dung chuyển khoản riêng.<br>2. Hệ thống hiển thị thông tin tài khoản ngân hàng và mã VietQR.<br>3. Nhà tuyển dụng thực hiện chuyển khoản đúng số tiền và nội dung.<br>4. Hệ thống định kỳ kiểm tra trạng thái đơn.<br>5. SePay gửi giao dịch ngân hàng về hệ thống.<br>6. Hệ thống đối soát tài khoản nhận, số tiền và nội dung.<br>7. Hệ thống xác nhận đơn đã thanh toán.<br>8. Gói được kích hoạt hoặc gia hạn và nhà tuyển dụng nhận thông báo. |
| **Luồng thay thế** | A1. Nhà tuyển dụng sao chép thủ công số tài khoản, số tiền hoặc nội dung.<br>A2. Nhà tuyển dụng hủy đơn khi đơn vẫn đang chờ.<br>A3. Đơn hết thời gian chờ mà chưa có giao dịch: hệ thống chuyển trạng thái hết hạn. |
| **Ngoại lệ** | E1. Chuyển sai số tiền, sai nội dung hoặc sai tài khoản nhận nên chưa thể khớp tự động.<br>E2. Giao dịch trùng hoặc webhook không hợp lệ.<br>E3. Nhà tuyển dụng hủy đơn sau khi giao dịch đã được xác nhận.<br>E4. VietQR hoặc SePay tạm thời không khả dụng. |
| **Hậu điều kiện** | Đơn ở trạng thái đã thanh toán, đã hủy hoặc hết hạn; chỉ đơn đã thanh toán hợp lệ mới làm thay đổi gói. |
| **Quan hệ** | `Tạo đơn thanh toán` include thông tin chuyển khoản và mã QR; `Hủy đơn` extend theo dõi trạng thái; SePay tham gia `Xác nhận giao dịch`. |

---

## IV. USE CASE QUẢN TRỊ VIÊN

### UC-ADM-01 — Dashboard quản trị

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-ADM-01 |
| **Tên Use Case** | Dashboard quản trị |
| **Mục tiêu** | Cung cấp cái nhìn tổng quan về hoạt động và dữ liệu chính của hệ thống. |
| **Tác nhân chính** | Quản trị viên |
| **Tiền điều kiện** | Quản trị viên đã đăng nhập và có quyền truy cập khu vực quản trị. |
| **Kích hoạt** | Quản trị viên mở trang Dashboard. |
| **Luồng chính** | 1. Hệ thống xác thực quyền quản trị.<br>2. Hệ thống tổng hợp số liệu người dùng.<br>3. Hệ thống tổng hợp số liệu tin tuyển dụng.<br>4. Hệ thống tổng hợp số liệu đơn ứng tuyển.<br>5. Hệ thống tổng hợp số liệu mẫu CV.<br>6. Hệ thống tải các hoạt động gần đây.<br>7. Dashboard hiển thị toàn bộ dữ liệu cho quản trị viên. |
| **Luồng thay thế** | A1. Quản trị viên chọn một thống kê để chuyển đến màn hình quản lý tương ứng.<br>A2. Một nhóm dữ liệu chưa có bản ghi: hệ thống hiển thị giá trị 0. |
| **Ngoại lệ** | E1. Một truy vấn thống kê lỗi: hệ thống hiển thị trạng thái không tải được cho khu vực tương ứng.<br>E2. Phiên quản trị hết hạn hoặc tài khoản mất quyền. |
| **Hậu điều kiện** | Không thay đổi dữ liệu; quản trị viên nhận được số liệu mới nhất có thể truy xuất. |
| **Quan hệ** | `Xem dashboard` include các thống kê người dùng, tin tuyển dụng, đơn ứng tuyển, mẫu CV và hoạt động gần đây. |

### UC-ADM-02 — Quản lý người dùng

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-ADM-02 |
| **Tên Use Case** | Quản lý người dùng |
| **Mục tiêu** | Cho phép quản trị viên tra cứu, kiểm tra và điều chỉnh trạng thái tài khoản. |
| **Tác nhân chính** | Quản trị viên |
| **Tiền điều kiện** | Quản trị viên đã đăng nhập và có quyền quản lý người dùng. |
| **Kích hoạt** | Quản trị viên mở trang người dùng hoặc mở thông báo tài khoản mới. |
| **Luồng chính** | 1. Hệ thống hiển thị danh sách người dùng.<br>2. Quản trị viên tìm kiếm và lọc theo vai trò hoặc trạng thái.<br>3. Quản trị viên chọn một tài khoản.<br>4. Hệ thống hiển thị chi tiết và hoạt động theo vai trò.<br>5. Quản trị viên chọn kích hoạt hoặc vô hiệu hóa tài khoản.<br>6. Hệ thống yêu cầu xác nhận thao tác.<br>7. Hệ thống cập nhật trạng thái tài khoản và ghi nhận thay đổi. |
| **Luồng thay thế** | A1. Quản trị viên lọc riêng tài khoản đang chờ xác minh.<br>A2. Quản trị viên chỉ xem chi tiết mà không thay đổi trạng thái.<br>A3. Quản trị viên mở đúng tài khoản từ thông báo tài khoản mới. |
| **Ngoại lệ** | E1. Tài khoản không còn tồn tại.<br>E2. Quản trị viên không được phép thay đổi tài khoản mục tiêu.<br>E3. Trạng thái mới trùng trạng thái hiện tại hoặc vi phạm quy tắc bảo vệ tài khoản quản trị. |
| **Hậu điều kiện** | Trạng thái tài khoản được cập nhật hoặc dữ liệu giữ nguyên nếu quản trị viên không xác nhận. |
| **Quan hệ** | Tìm kiếm, xem tài khoản chờ xác minh và xem chi tiết extend `Xem danh sách người dùng`; chi tiết include hoạt động theo vai trò. |

### UC-ADM-03 — Kiểm duyệt tin tuyển dụng

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-ADM-03 |
| **Tên Use Case** | Kiểm duyệt tin tuyển dụng |
| **Mục tiêu** | Đảm bảo tin tuyển dụng đáp ứng yêu cầu trước khi công khai cho ứng viên. |
| **Tác nhân chính** | Quản trị viên |
| **Tiền điều kiện** | Quản trị viên đã đăng nhập; tin đang ở trạng thái chờ duyệt. |
| **Kích hoạt** | Quản trị viên mở danh sách tin chờ duyệt hoặc thông báo kiểm duyệt. |
| **Luồng chính** | 1. Hệ thống hiển thị danh sách tin chờ duyệt.<br>2. Quản trị viên tìm kiếm, lọc và chọn một tin.<br>3. Hệ thống hiển thị nội dung chi tiết và nhà tuyển dụng đăng tin.<br>4. Quản trị viên kiểm tra nội dung.<br>5. Quản trị viên chọn phê duyệt.<br>6. Hệ thống chuyển tin sang trạng thái được duyệt và công khai theo quy tắc.<br>7. Hệ thống gửi kết quả cho nhà tuyển dụng. |
| **Luồng thay thế** | A1. Tin không đạt yêu cầu: quản trị viên chọn từ chối và nhập lý do.<br>A2. Quản trị viên quay lại danh sách mà chưa đưa ra quyết định.<br>A3. Quản trị viên mở hồ sơ nhà tuyển dụng để kiểm tra thêm thông tin. |
| **Ngoại lệ** | E1. Tin đã được người khác xử lý hoặc không còn chờ duyệt.<br>E2. Lý do từ chối bị bỏ trống.<br>E3. Không cập nhật được trạng thái tin. |
| **Hậu điều kiện** | Tin được phê duyệt hoặc từ chối; quyết định và lý do được lưu; nhà tuyển dụng nhận được thông báo. |
| **Quan hệ** | Tìm kiếm và chi tiết extend danh sách chờ duyệt; xem nhà tuyển dụng, phê duyệt và từ chối extend chi tiết tin. |

### UC-ADM-04 — Giám sát đơn ứng tuyển

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-ADM-04 |
| **Tên Use Case** | Giám sát đơn ứng tuyển |
| **Mục tiêu** | Cho phép quản trị viên tra cứu và kiểm tra dữ liệu đơn ứng tuyển trên toàn hệ thống. |
| **Tác nhân chính** | Quản trị viên |
| **Tiền điều kiện** | Quản trị viên đã đăng nhập và có quyền xem dữ liệu tuyển dụng. |
| **Kích hoạt** | Quản trị viên mở trang giám sát đơn ứng tuyển. |
| **Luồng chính** | 1. Hệ thống hiển thị danh sách đơn ứng tuyển.<br>2. Quản trị viên nhập từ khóa hoặc chọn điều kiện lọc.<br>3. Hệ thống trả về các đơn phù hợp.<br>4. Quản trị viên chọn một đơn.<br>5. Hệ thống hiển thị ứng viên, công việc, nhà tuyển dụng, CV và trạng thái đơn. |
| **Luồng thay thế** | A1. Quản trị viên lọc theo trạng thái, ứng viên, nhà tuyển dụng hoặc công việc.<br>A2. Quản trị viên bỏ điều kiện lọc để trở về toàn bộ danh sách. |
| **Ngoại lệ** | E1. Đơn bị xóa hoặc thay đổi trong lúc đang xem.<br>E2. Không có đơn phù hợp.<br>E3. Không tải được dữ liệu liên quan. |
| **Hậu điều kiện** | Không thay đổi đơn; quản trị viên xem được dữ liệu phục vụ giám sát. |
| **Quan hệ** | `Tra cứu đơn ứng tuyển` và `Xem chi tiết đơn` extend `Xem danh sách đơn ứng tuyển`. |

### UC-ADM-05 — Giám sát CV

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-ADM-05 |
| **Tên Use Case** | Giám sát CV |
| **Mục tiêu** | Cho phép quản trị viên tra cứu và xem CV của ứng viên để giám sát dữ liệu hệ thống. |
| **Tác nhân chính** | Quản trị viên |
| **Tiền điều kiện** | Quản trị viên đã đăng nhập và có quyền xem CV. |
| **Kích hoạt** | Quản trị viên mở trang giám sát CV. |
| **Luồng chính** | 1. Hệ thống hiển thị danh sách CV.<br>2. Quản trị viên tìm kiếm hoặc lọc theo ứng viên, mẫu hay trạng thái mặc định.<br>3. Hệ thống hiển thị kết quả phù hợp.<br>4. Quản trị viên chọn một CV.<br>5. Hệ thống hiển thị nội dung chi tiết CV.<br>6. Quản trị viên xem ảnh CV nếu có. |
| **Luồng thay thế** | A1. CV không có ảnh: hệ thống hiển thị ảnh mặc định hoặc trạng thái không có ảnh.<br>A2. Quản trị viên bỏ điều kiện lọc để xem lại toàn bộ CV. |
| **Ngoại lệ** | E1. CV hoặc ảnh đã bị xóa.<br>E2. File ảnh hỏng hoặc không thể tải.<br>E3. Quản trị viên không còn quyền xem dữ liệu. |
| **Hậu điều kiện** | Không thay đổi CV; thông tin được hiển thị phục vụ kiểm tra. |
| **Quan hệ** | `Tra cứu CV` và `Xem chi tiết CV` extend `Xem danh sách CV`; `Xem ảnh CV` extend `Xem chi tiết CV`. |

### UC-ADM-06 — Quản lý mẫu CV

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-ADM-06 |
| **Tên Use Case** | Quản lý mẫu CV |
| **Mục tiêu** | Cho phép quản trị viên tạo và duy trì các mẫu CV dành cho ứng viên. |
| **Tác nhân chính** | Quản trị viên |
| **Tiền điều kiện** | Quản trị viên đã đăng nhập và có quyền quản lý mẫu CV. |
| **Kích hoạt** | Quản trị viên mở trang mẫu CV. |
| **Luồng chính** | 1. Hệ thống hiển thị danh sách mẫu CV.<br>2. Quản trị viên tìm kiếm, lọc hoặc xem chi tiết mẫu.<br>3. Quản trị viên chọn tạo mẫu mới.<br>4. Quản trị viên nhập thông tin và tải ảnh đại diện mẫu.<br>5. Hệ thống kiểm tra và lưu mẫu.<br>6. Quản trị viên có thể chỉnh sửa mẫu.<br>7. Quản trị viên thay đổi trạng thái hoạt động hoặc trạng thái nổi bật.<br>8. Hệ thống cập nhật danh sách mẫu ứng viên có thể sử dụng. |
| **Luồng thay thế** | A1. Quản trị viên thay hoặc xóa ảnh đại diện mẫu.<br>A2. Quản trị viên xóa một mẫu chưa được sử dụng.<br>A3. Quản trị viên ngừng hoạt động thay vì xóa mẫu đã có dữ liệu liên quan. |
| **Ngoại lệ** | E1. Ảnh sai định dạng hoặc vượt dung lượng.<br>E2. Dữ liệu mẫu không hợp lệ.<br>E3. Không thể xóa mẫu đã được CV sử dụng.<br>E4. Mẫu đã bị thay đổi bởi thao tác khác. |
| **Hậu điều kiện** | Mẫu được tạo hoặc cập nhật; trạng thái hiển thị cho ứng viên phản ánh cấu hình mới. |
| **Quan hệ** | Tìm kiếm và chi tiết extend danh sách mẫu; chỉnh sửa extend chi tiết; ảnh, trạng thái hoạt động và nổi bật extend chỉnh sửa. |

### UC-ADM-07 — Quản lý danh mục gói dịch vụ

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-ADM-07 |
| **Tên Use Case** | Quản lý danh mục gói dịch vụ |
| **Mục tiêu** | Cho phép quản trị viên tạo và cấu hình các gói dịch vụ cung cấp cho nhà tuyển dụng. |
| **Tác nhân chính** | Quản trị viên |
| **Tiền điều kiện** | Quản trị viên đã đăng nhập và có quyền quản lý gói. |
| **Kích hoạt** | Quản trị viên mở trang danh mục gói dịch vụ. |
| **Luồng chính** | 1. Hệ thống hiển thị danh sách gói.<br>2. Quản trị viên xem chi tiết một gói hoặc chọn tạo gói mới.<br>3. Quản trị viên nhập mã, tên và thông tin hiển thị.<br>4. Quản trị viên thiết lập giá và chu kỳ tháng hoặc năm.<br>5. Quản trị viên thiết lập các quyền lợi của gói.<br>6. Hệ thống kiểm tra dữ liệu và tạo gói.<br>7. Quản trị viên cho phép cấp mới để gói xuất hiện trong danh mục mua. |
| **Luồng thay thế** | A1. Quản trị viên chỉnh sửa tên, giá, quyền lợi hoặc thông tin hiển thị của gói.<br>A2. Quản trị viên thiết lập phần trăm và khoảng thời gian khuyến mãi.<br>A3. Quản trị viên ngừng cấp mới; các đăng ký hiện tại vẫn được giữ nguyên. |
| **Ngoại lệ** | E1. Mã gói trùng hoặc cố thay đổi mã không được phép.<br>E2. Giá, phần trăm giảm hoặc thời gian khuyến mãi không hợp lệ.<br>E3. Chu kỳ hoặc quyền lợi thiếu dữ liệu bắt buộc.<br>E4. Cập nhật đồng thời gây xung đột. |
| **Hậu điều kiện** | Gói mới được tạo hoặc cấu hình gói hiện tại được cập nhật; danh mục cho nhà tuyển dụng phản ánh trạng thái cấp mới. |
| **Quan hệ** | `Tạo gói` include `Thiết lập giá và chu kỳ` cùng `Thiết lập quyền lợi`; khuyến mãi và cấp mới extend `Chỉnh sửa gói`. |

### UC-ADM-08 — Quản lý gói của nhà tuyển dụng

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-ADM-08 |
| **Tên Use Case** | Quản lý gói của nhà tuyển dụng |
| **Mục tiêu** | Cho phép quản trị viên xem và điều chỉnh quyền sử dụng gói của từng nhà tuyển dụng. |
| **Tác nhân chính** | Quản trị viên |
| **Tiền điều kiện** | Quản trị viên đã đăng nhập; nhà tuyển dụng mục tiêu tồn tại; gói được cấp đang hợp lệ. |
| **Kích hoạt** | Quản trị viên mở tab Nhà tuyển dụng trong quản lý gói. |
| **Luồng chính** | 1. Hệ thống hiển thị danh sách nhà tuyển dụng.<br>2. Quản trị viên tìm kiếm và lọc theo trạng thái hoặc gói hiện tại.<br>3. Quản trị viên chọn một nhà tuyển dụng.<br>4. Hệ thống hiển thị gói hiện tại, quyền lợi và thời hạn.<br>5. Quản trị viên chọn cấp gói thủ công hoặc đổi gói.<br>6. Quản trị viên chọn gói và xác nhận thời hạn.<br>7. Hệ thống cập nhật đăng ký và quyền sử dụng của nhà tuyển dụng. |
| **Luồng thay thế** | A1. Quản trị viên thu hồi gói trả phí; hệ thống đưa tài khoản về gói mặc định theo quy tắc.<br>A2. Quản trị viên chỉ xem gói hiện tại.<br>A3. Nhà tuyển dụng chưa có đăng ký trả phí: hệ thống hiển thị gói FREE mặc định. |
| **Ngoại lệ** | E1. Gói mục tiêu đã ngừng cấp hoặc không tồn tại.<br>E2. Nhà tuyển dụng bị vô hiệu hóa hoặc không tồn tại.<br>E3. Thời hạn cấp không hợp lệ.<br>E4. Thao tác xung đột với giao dịch hoặc thay đổi đăng ký khác. |
| **Hậu điều kiện** | Gói, thời hạn và quyền lợi của nhà tuyển dụng được cập nhật; thay đổi được ghi nhận để kiểm tra. |
| **Quan hệ** | Tìm kiếm và xem gói hiện tại extend danh sách nhà tuyển dụng; cấp, đổi và thu hồi extend `Xem gói hiện tại`. |

### UC-ADM-09 — Quản lý doanh thu

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-ADM-09 |
| **Tên Use Case** | Quản lý doanh thu |
| **Mục tiêu** | Giúp quản trị viên theo dõi doanh thu phát sinh từ các gói dịch vụ. |
| **Tác nhân chính** | Quản trị viên |
| **Tiền điều kiện** | Quản trị viên đã đăng nhập và có quyền xem dữ liệu tài chính. |
| **Kích hoạt** | Quản trị viên mở trang tổng quan doanh thu. |
| **Luồng chính** | 1. Hệ thống tổng hợp các giao dịch thanh toán hợp lệ.<br>2. Hệ thống hiển thị tổng doanh thu và các chỉ số liên quan.<br>3. Quản trị viên chọn khoảng thời gian cần xem.<br>4. Quản trị viên có thể lọc theo gói hoặc nhà tuyển dụng.<br>5. Hệ thống tính toán lại và hiển thị kết quả. |
| **Luồng thay thế** | A1. Không chọn bộ lọc: hệ thống dùng phạm vi mặc định.<br>A2. Không có doanh thu trong kỳ: hệ thống hiển thị giá trị 0. |
| **Ngoại lệ** | E1. Khoảng thời gian không hợp lệ.<br>E2. Không thể tổng hợp dữ liệu giao dịch.<br>E3. Quản trị viên không có quyền xem thông tin tài chính. |
| **Hậu điều kiện** | Không thay đổi dữ liệu; báo cáo doanh thu theo điều kiện đã chọn được hiển thị. |
| **Quan hệ** | `Lọc doanh thu theo gói, nhà tuyển dụng và thời gian` extend `Xem tổng quan doanh thu`. |

### UC-ADM-10 — Quản lý đơn thanh toán

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-ADM-10 |
| **Tên Use Case** | Quản lý đơn thanh toán |
| **Mục tiêu** | Cho phép quản trị viên tra cứu và kiểm tra các đơn mua gói của nhà tuyển dụng. |
| **Tác nhân chính** | Quản trị viên |
| **Tiền điều kiện** | Quản trị viên đã đăng nhập và có quyền xem thanh toán. |
| **Kích hoạt** | Quản trị viên mở danh sách đơn thanh toán. |
| **Luồng chính** | 1. Hệ thống hiển thị danh sách đơn thanh toán.<br>2. Quản trị viên tìm kiếm theo mã đơn hoặc thông tin nhà tuyển dụng.<br>3. Quản trị viên lọc theo trạng thái, gói hoặc thời gian.<br>4. Hệ thống trả về danh sách phù hợp.<br>5. Quản trị viên chọn một đơn.<br>6. Hệ thống hiển thị gói, số tiền, nội dung chuyển khoản, thời gian và trạng thái đơn. |
| **Luồng thay thế** | A1. Quản trị viên bỏ bộ lọc để xem toàn bộ đơn.<br>A2. Đơn có giao dịch khớp: hệ thống cung cấp liên kết đến giao dịch tương ứng.<br>A3. Đơn đã hủy hoặc hết hạn vẫn được xem ở chế độ lịch sử. |
| **Ngoại lệ** | E1. Đơn không tồn tại hoặc vừa bị thay đổi.<br>E2. Không có kết quả phù hợp.<br>E3. Không tải được dữ liệu giao dịch liên quan. |
| **Hậu điều kiện** | Không thay đổi đơn; thông tin chi tiết được hiển thị phục vụ đối soát và hỗ trợ. |
| **Quan hệ** | `Tìm kiếm và lọc đơn` cùng `Xem chi tiết đơn` extend `Xem danh sách đơn thanh toán`. |

### UC-ADM-11 — Quản lý giao dịch ngân hàng

| Thuộc tính | Đặc tả |
|---|---|
| **Mã Use Case** | UC-ADM-11 |
| **Tên Use Case** | Quản lý giao dịch ngân hàng |
| **Mục tiêu** | Cho phép quản trị viên kiểm tra giao dịch nhận từ ngân hàng và kết quả đối soát với đơn thanh toán. |
| **Tác nhân chính** | Quản trị viên |
| **Tiền điều kiện** | Quản trị viên đã đăng nhập và có quyền xem giao dịch; hệ thống đã nhận dữ liệu giao dịch từ cổng tích hợp. |
| **Kích hoạt** | Quản trị viên mở lịch sử giao dịch ngân hàng. |
| **Luồng chính** | 1. Hệ thống hiển thị lịch sử giao dịch đã nhận.<br>2. Quản trị viên tìm kiếm theo mã giao dịch, nội dung hoặc tài khoản.<br>3. Quản trị viên lọc theo thời gian hoặc kết quả đối soát.<br>4. Hệ thống trả về danh sách phù hợp.<br>5. Quản trị viên chọn một giao dịch.<br>6. Hệ thống hiển thị số tiền, tài khoản, nội dung, thời gian và dữ liệu nguồn.<br>7. Hệ thống hiển thị đơn thanh toán được khớp hoặc lý do chưa khớp. |
| **Luồng thay thế** | A1. Giao dịch chưa khớp đơn: hệ thống hiển thị trạng thái chờ hoặc không khớp.<br>A2. Giao dịch trùng: hệ thống đánh dấu và không kích hoạt gói lần thứ hai.<br>A3. Quản trị viên mở đơn thanh toán liên quan từ chi tiết giao dịch. |
| **Ngoại lệ** | E1. Dữ liệu giao dịch thiếu hoặc không hợp lệ.<br>E2. Không tải được đơn thanh toán liên quan.<br>E3. Quản trị viên không có quyền xem dữ liệu tài chính. |
| **Hậu điều kiện** | Không tự sửa giao dịch; quản trị viên xem được kết quả đối soát và đối tượng liên quan. |
| **Quan hệ** | `Tìm kiếm và lọc giao dịch` cùng `Xem chi tiết và kết quả đối soát` extend `Xem lịch sử giao dịch`. |

---

## V. MA TRẬN ĐỐI CHIẾU SƠ ĐỒ VÀ BẢNG ĐẶC TẢ

| File sơ đồ | Mã đặc tả | Tên Use Case |
|---|---|---|
| `xacthucvadangki.png` | UC-COM-01 | Xác thực và đăng ký |
| `taikhoanvabaomat.png` | UC-COM-02 | Quản lý tài khoản và bảo mật |
| `qlthongbao.png` | UC-COM-03 | Quản lý thông báo |
| `hosoungvien.png` | UC-CAN-01 | Quản lý hồ sơ ứng viên |
| `quanlycv.png` | UC-CAN-02 | Quản lý CV |
| `phantichcvai.png` | UC-CAN-03 | Phân tích CV bằng AI |
| `timkiemvaluujob.png` | UC-CAN-04 | Tìm kiếm và lưu việc làm |
| `ungtuyenvatheodoidon.png` | UC-CAN-05 | Ứng tuyển và theo dõi đơn |
| `goiyjobtheocv.png` | UC-CAN-06 | Gợi ý việc làm theo CV |
| `hosocongty.png` | UC-REC-01 | Quản lý hồ sơ công ty |
| `qlytintuyendung.png` | UC-REC-02 | Quản lý tin tuyển dụng |
| `qlyvaxephangai.png` | UC-REC-03 | Quản lý ứng viên và xếp hạng AI |
| `chonvaquanlygoidichvu.png` | UC-REC-04 | Chọn và quản lý gói dịch vụ |
| `thanhtoangoidichvu.png` | UC-REC-05 | Thanh toán gói dịch vụ |
| `dashboraquantri.png` | UC-ADM-01 | Dashboard quản trị |
| `quanlyuser.png` | UC-ADM-02 | Quản lý người dùng |
| `kiemduyettuyendung.png` | UC-ADM-03 | Kiểm duyệt tin tuyển dụng |
| `giamsatdonungtuyen.png` | UC-ADM-04 | Giám sát đơn ứng tuyển |
| `giamsatcv.png` | UC-ADM-05 | Giám sát CV |
| `quanlymaucv.png` | UC-ADM-06 | Quản lý mẫu CV |
| `quanlygoidichvu.png` | UC-ADM-07 | Quản lý danh mục gói dịch vụ |
| `quanlygoicuanhatuyendung.png` | UC-ADM-08 | Quản lý gói của nhà tuyển dụng |
| `quanlydoanhthu.png` | UC-ADM-09 | Quản lý doanh thu |
| `quanlydonthanhtoan.png` | UC-ADM-10 | Quản lý đơn thanh toán |
| `quanlygiaodichnganhang.png` | UC-ADM-11 | Quản lý giao dịch ngân hàng |

> `usecasetongquan.png` và `usecasetongquat.png` là hai bản của cùng một sơ đồ tổng quan, không phải hai Use Case nghiệp vụ độc lập.
