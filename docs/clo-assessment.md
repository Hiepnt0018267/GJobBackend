# ĐÁNH GIÁ MỨC ĐỘ ĐÁP ỨNG CHUẨN ĐẦU RA CLO CỦA ĐỒ ÁN GJOB

## 1. Khái quát

Đồ án GJob xây dựng một nền tảng tuyển dụng trực tuyến kết nối ứng viên, nhà tuyển dụng và quản trị viên. Ngoài các nghiệp vụ tuyển dụng cơ bản, hệ thống hỗ trợ phân tích CV bằng AI, gợi ý việc làm theo CV, đối chiếu CV với mô tả công việc, xếp hạng ứng viên, quản lý gói dịch vụ và thanh toán chuyển khoản. Quá trình thực hiện đồ án bao gồm khảo sát yêu cầu, phân tích nghiệp vụ, thiết kế kiến trúc và dữ liệu, triển khai phần mềm, xây dựng kiểm thử và hoàn thiện tài liệu kỹ thuật.

## 2. Bảng đánh giá tổng hợp

| CLO | Mức tự đánh giá | Minh chứng chính |
|---|---|---|
| CLO1 | Đáp ứng tốt | Mô tả bài toán; yêu cầu theo ba vai trò; Use Case tổng quan và chi tiết; ràng buộc nghiệp vụ, AI, dữ liệu và thanh toán |
| CLO2 | Đáp ứng tốt | Kiến trúc frontend–backend–database; 116 API route; 27 migration; mô hình dữ liệu; tích hợp Google, Email, Ollama/Gemini, VietQR và SePay |
| CLO3 | Đáp ứng tốt | React, FastAPI, SQLAlchemy, PostgreSQL; kiến trúc phân lớp; RBAC; AI provider abstraction; canonical matching; cosine similarity; kiểm soát quyền lợi gói |
| CLO4 | Đáp ứng khá | Sản phẩm đã triển khai nhiều phân hệ; 67 file test với 648 hàm test; tài liệu vận hành và migration. Lần chạy xác nhận hiện tại bị chặn vì PostgreSQL test chưa hoạt động |
| CLO5 | Chưa đủ minh chứng để kết luận | Cần bổ sung bảng phân công, biên bản họp, lịch sử nhánh/PR và đóng góp của từng thành viên |
| CLO6 | Đáp ứng khá | README kỹ thuật, sơ đồ PlantUML, 25 bảng đặc tả Use Case và khả năng trình diễn sản phẩm; phần thuyết trình và phản biện cần được đánh giá tại buổi bảo vệ |

---

## 3. Đánh giá chi tiết

### 3.1. CLO1 — Xác định và phát biểu rõ ràng đề tài

Đề tài được xác định là **xây dựng nền tảng tuyển dụng thông minh GJob**, nhằm giải quyết nhu cầu tìm kiếm việc làm, ứng tuyển, đăng tin và quản lý quy trình tuyển dụng trên một hệ thống thống nhất. Bài toán xuất phát từ thực tế ứng viên thường phải tìm kiếm thông tin trên nhiều nguồn, khó đánh giá mức độ phù hợp giữa CV và công việc; trong khi nhà tuyển dụng phải xử lý nhiều CV thủ công và khó sắp xếp ứng viên theo mức độ liên quan.

Hệ thống xác định ba nhóm người dùng chính:

- **Ứng viên:** quản lý hồ sơ và CV, phân tích CV bằng AI, tìm kiếm và lưu việc làm, ứng tuyển, theo dõi đơn và nhận gợi ý việc làm.
- **Nhà tuyển dụng:** hoàn thiện hồ sơ công ty, đăng và quản lý tin tuyển dụng, quản lý ứng viên, sử dụng xếp hạng AI, đăng ký gói và thanh toán.
- **Quản trị viên:** quản lý người dùng, kiểm duyệt tin, giám sát dữ liệu tuyển dụng, quản lý mẫu CV, gói dịch vụ, doanh thu, đơn thanh toán và giao dịch ngân hàng.

Các yêu cầu và ràng buộc thực tế đã được nhận diện tương đối đầy đủ:

- Tài khoản đăng ký thông thường cần xác minh email; hệ thống cũng hỗ trợ đăng nhập Google.
- Nhà tuyển dụng có thể truy cập hệ thống sau khi đăng ký nhưng phải hoàn thiện hồ sơ công ty trước khi đăng tin.
- Tin tuyển dụng phải được quản trị viên kiểm duyệt trước khi công khai.
- Các chức năng nâng cao phải tuân theo quyền lợi và thời hạn của gói dịch vụ.
- Thanh toán chuyển khoản chỉ kích hoạt gói khi tài khoản nhận, số tiền và nội dung giao dịch được đối soát chính xác.
- AI chỉ hỗ trợ trích xuất, đối chiếu và sắp xếp thông tin; không thay thế quyết định tuyển dụng của con người.
- Việc phân tích CV chịu giới hạn về định dạng tài liệu, thời gian xử lý, kích thước ngữ cảnh mô hình và cấu hình phần cứng.
- Dữ liệu cá nhân trong CV phải được hạn chế khi tạo đầu vào đối sánh và không được ghi log tùy tiện.

Kết quả phân tích được thể hiện thông qua sơ đồ Use Case tổng quan, các sơ đồ Use Case chi tiết và tài liệu đặc tả 25 nhóm nghiệp vụ. Vì vậy, đồ án đáp ứng tốt yêu cầu xác định phạm vi, yêu cầu chức năng và các ràng buộc thực tế của CLO1.

### 3.2. CLO2 — Phân tích bài toán và các vấn đề kỹ thuật

Đồ án đã phân tích bài toán trên nhiều góc độ thay vì chỉ dừng ở giao diện người dùng.

#### a. Phân tích chức năng

Các chức năng được phân chia theo vai trò và phân hệ nghiệp vụ. Quyền truy cập được kiểm soát để ứng viên chỉ thao tác trên hồ sơ, CV và đơn của mình; nhà tuyển dụng chỉ xem ứng viên thuộc các tin do mình quản lý; quản trị viên truy cập các chức năng kiểm duyệt và quản trị hệ thống. Những luồng có trạng thái như xác minh tài khoản, kiểm duyệt tin, xử lý đơn ứng tuyển, thanh toán và đăng ký gói đều có điều kiện chuyển trạng thái rõ ràng.

#### b. Phân tích kiến trúc hệ thống

Hệ thống sử dụng mô hình web client–server:

- Frontend được xây dựng bằng **React, TypeScript, Vite và Tailwind CSS**.
- Backend sử dụng **FastAPI**, tổ chức theo các lớp router, schema, service, repository và model.
- Giao tiếp frontend–backend thông qua REST API.
- Cơ sở dữ liệu sử dụng **PostgreSQL**, truy cập qua **SQLAlchemy** và quản lý thay đổi lược đồ bằng **Alembic**.
- Thành phần AI được trừu tượng hóa để có thể sử dụng **Ollama cục bộ hoặc Gemini**.
- Hệ thống tích hợp Google Identity, dịch vụ email, VietQR và SePay cho các luồng bên ngoài.

Tại thời điểm rà soát, backend có 21 tệp router với **116 khai báo API route**, 18 tệp model và **27 migration**, cho thấy phạm vi chức năng và dữ liệu đã được triển khai thành các thành phần tương đối rõ ràng.

#### c. Phân tích dữ liệu

Những nhóm dữ liệu chính gồm tài khoản người dùng, hồ sơ công ty, tin tuyển dụng, kỹ năng, CV, kết quả trích xuất CV, đơn ứng tuyển, việc làm đã lưu, thông báo, mẫu CV, gói dịch vụ, đăng ký gói, đơn thanh toán và giao dịch ngân hàng. Các quan hệ sở hữu và giới hạn truy cập được đưa vào tầng dịch vụ và kiểm thử. Migration được dùng để kiểm soát sự thay đổi cấu trúc dữ liệu theo từng phiên bản.

Đối với dữ liệu AI, hệ thống phân biệt CV gốc, dữ liệu trích xuất chưa xác nhận và dữ liệu đã được ứng viên xác nhận. Văn bản CV thô, prompt, phản hồi gốc của nhà cung cấp và vector embedding không được lưu trữ tùy tiện. Đây là biện pháp giảm rủi ro lộ dữ liệu cá nhân.

#### d. Hạ tầng mạng, phần cứng và phần mềm

Các thành phần cần thiết để vận hành gồm trình duyệt web, Node.js cho frontend, Python cho backend, PostgreSQL, Docker và tùy chọn Ollama cho AI cục bộ. PostgreSQL được cấu hình bằng Docker Compose và ánh xạ cổng phát triển `5433`. Các dịch vụ Google, email, Gemini, VietQR và SePay cần kết nối mạng ổn định và thông tin xác thực phù hợp.

Với cấu hình AI cục bộ ban đầu, dự án hướng tới máy có GPU khoảng 8 GB VRAM và giới hạn Ollama chạy một yêu cầu song song để tránh vượt tài nguyên. Nếu không có phần cứng phù hợp, hệ thống có thể sử dụng nhà cung cấp AI bên ngoài, nhưng phải cân nhắc chi phí, độ trễ, giới hạn API và quyền riêng tư.

Như vậy, CLO2 được đáp ứng tốt vì đồ án đã xem xét chức năng, kiến trúc, dữ liệu, tích hợp mạng, phần cứng và phần mềm cần thiết cho toàn bộ giải pháp.

### 3.3. CLO3 — Áp dụng quy trình, phương pháp và công nghệ để phát triển giải pháp

Đồ án áp dụng quy trình phát triển lặp: xác định yêu cầu, mô hình hóa Use Case, thiết kế dữ liệu và API, triển khai từng phân hệ, kiểm thử, tiếp nhận phản hồi giao diện và tiếp tục điều chỉnh. Việc chia hệ thống thành các module nhỏ giúp giảm phụ thuộc và thuận lợi cho việc mở rộng.

Các phương pháp và công nghệ chính được áp dụng gồm:

- **Kiến trúc phân lớp:** router xử lý giao tiếp HTTP, schema kiểm tra dữ liệu, service chứa nghiệp vụ, repository thực hiện truy vấn và model ánh xạ cơ sở dữ liệu.
- **Xác thực và phân quyền:** mật khẩu được băm; phiên truy cập và vai trò được kiểm tra trước khi thực hiện nghiệp vụ; Google Identity được xác minh ở backend.
- **Thiết kế dữ liệu có phiên bản:** Alembic quản lý migration, giúp triển khai thay đổi lược đồ có kiểm soát.
- **Provider abstraction:** Ollama và Gemini tuân theo hợp đồng chung, cho phép thay đổi nhà cung cấp mà không viết lại toàn bộ nghiệp vụ.
- **Trích xuất có cấu trúc:** kết quả AI phải tuân theo Pydantic schema và được ứng viên kiểm tra, chỉnh sửa, xác nhận.
- **Đối sánh CV–công việc:** đầu vào được chuẩn hóa; baseline dựa trên độ bao phủ kỹ năng; semantic matching dùng embedding và cosine similarity.
- **Xếp hạng có kiểm soát:** AI chỉ sắp thứ tự theo độ liên quan; điểm cosine không được diễn giải thành xác suất trúng tuyển hay chất lượng con người.
- **Cơ chế cache và snapshot:** giảm gọi embedding lặp lại và giữ thứ tự phân trang ổn định trong một phiên xếp hạng.
- **Thanh toán an toàn:** webhook SePay được kiểm tra chữ ký và thời gian; giao dịch được đối soát trước khi cập nhật đăng ký gói.
- **Quyền lợi gói:** nghiệp vụ trả phí kiểm tra entitlement ở backend, tránh chỉ ẩn chức năng trên giao diện.

Giải pháp có tính khả thi vì phần lớn công nghệ là mã nguồn mở, có thể chạy trên máy phát triển thông thường; AI có thể chạy cục bộ để giảm chi phí và tăng kiểm soát dữ liệu. Trong bối cảnh kỹ thuật–xã hội, hệ thống chủ động loại thông tin nhận dạng như tên, email, số điện thoại, ảnh, vị trí và danh tính công ty khỏi đầu vào semantic matching. Quyết định tuyển dụng cuối cùng vẫn thuộc về nhà tuyển dụng nhằm hạn chế việc lạm dụng AI và giảm rủi ro thiên lệch tự động.

Do đó, CLO3 được đánh giá đáp ứng tốt cả về lựa chọn công nghệ, thiết kế kỹ thuật, tính khả thi và cân nhắc tác động xã hội.

### 3.4. CLO4 — Triển khai, thử nghiệm và diễn giải kết quả

Sản phẩm đã triển khai được các luồng nghiệp vụ chính của một nền tảng tuyển dụng:

- Đăng ký, xác minh email, đăng nhập thông thường và Google, đặt lại mật khẩu.
- Hồ sơ ứng viên, hồ sơ công ty, quản lý và tải CV.
- Phân tích CV bằng AI với bước kiểm tra và xác nhận dữ liệu.
- Đăng, chỉnh sửa, đóng và kiểm duyệt tin tuyển dụng.
- Tìm kiếm, lưu việc làm, ứng tuyển và theo dõi trạng thái đơn.
- Gợi ý việc làm, đối chiếu CV–công việc và xếp hạng ứng viên bằng AI.
- Thông báo điều hướng đến đối tượng liên quan.
- Quản lý mẫu CV, người dùng, gói dịch vụ, quyền lợi và khuyến mãi.
- Tạo đơn chuyển khoản, VietQR, webhook SePay, đối soát và kích hoạt gói.

Backend hiện có **67 tệp kiểm thử với 648 hàm test**. Nội dung kiểm thử bao phủ xác thực, người dùng, việc làm, CV, đơn ứng tuyển, thông báo, gói dịch vụ, thanh toán, AI provider, token budget, dữ liệu ngày tháng, quyền riêng tư đầu vào matching, độ bền của xếp hạng và an toàn cơ sở dữ liệu test. Dự án còn có cơ chế bắt buộc dùng `TEST_DATABASE_URL`, từ chối chạy nếu URL trỏ vào cơ sở dữ liệu phát triển hoặc tên cơ sở dữ liệu không kết thúc bằng `_test`.

Tại thời điểm lập báo cáo ngày **23/10/2026**, lệnh kiểm thử đã được gọi bằng môi trường ảo của dự án nhưng dừng trước giai đoạn thu thập test với thông báo không thể kết nối tới `gjob_db_test` tại loopback cổng `5433`. Đây là lỗi sẵn sàng của hạ tầng kiểm thử, không phải một test case nghiệp vụ thất bại. Trước khi chốt báo cáo, cần khởi động PostgreSQL test, áp dụng migration và chạy lại toàn bộ bộ test để bổ sung số lượng pass/fail và thời gian chạy thực tế.

Kết quả hiện tại cho thấy sản phẩm đã đạt phạm vi chức năng lớn và có chiến lược kiểm thử nghiêm túc. Tuy nhiên, do chưa có kết quả chạy toàn bộ test trong môi trường hiện tại, CLO4 được tự đánh giá ở mức đáp ứng khá thay vì khẳng định hoàn toàn.

### 3.5. CLO5 — Làm việc nhóm có tổ chức và phối hợp

Để đáp ứng CLO5, báo cáo cần chứng minh không chỉ kết quả sản phẩm mà còn cả quá trình phối hợp. Các minh chứng phù hợp gồm:

- Bảng phân công công việc theo thành viên và theo giai đoạn.
- Kế hoạch sprint hoặc danh sách task có người phụ trách và thời hạn.
- Quy ước nhánh Git, commit, pull request và review code.
- Biên bản họp, nội dung trao đổi kỹ thuật và quyết định chung.
- Minh chứng hỗ trợ chéo như review, kiểm thử chéo, xử lý xung đột tích hợp và cùng chuẩn bị báo cáo.

Có thể sử dụng bảng sau trong báo cáo chính thức:

| Thành viên | Vai trò | Công việc chính | Công việc phối hợp | Minh chứng |
|---|---|---|---|---|
| `[Họ tên 1]` | `[Vai trò]` | `[Module phụ trách]` | `[Review hoặc hỗ trợ]` | `[Task, commit, PR]` |
| `[Họ tên 2]` | `[Vai trò]` | `[Module phụ trách]` | `[Review hoặc hỗ trợ]` | `[Task, commit, PR]` |
| `[Họ tên 3]` | `[Vai trò]` | `[Module phụ trách]` | `[Review hoặc hỗ trợ]` | `[Task, commit, PR]` |

Trong bản sao Git hiện được rà soát, lịch sử `shortlog` chỉ thể hiện một tác giả là `KingofSoldier`. Vì vậy, mã nguồn hiện tại chưa đủ để xác minh mức độ đóng góp của nhiều thành viên. CLO5 chỉ nên được đánh giá đạt sau khi nhóm bổ sung minh chứng phân công và phối hợp thực tế; không nên tự tạo tên thành viên hoặc số liệu đóng góp không có căn cứ.

### 3.6. CLO6 — Trình bày và bảo vệ đồ án hiệu quả

Đồ án đã chuẩn bị được nhiều thành phần hỗ trợ trình bày bằng văn bản:

- README mô tả cách chạy kiểm thử an toàn và cơ chế AI/matching.
- Sơ đồ Use Case tổng quan và các sơ đồ chi tiết bằng PlantUML.
- Bộ 25 bảng đặc tả Use Case theo nhóm dùng chung, ứng viên, nhà tuyển dụng và quản trị viên.
- Mã nguồn được chia module, đặt tên theo nghiệp vụ và có kiểm thử làm minh chứng.
- Giao diện có thể dùng để trình diễn trực tiếp các luồng từ đăng ký đến tuyển dụng và thanh toán.

Để phần thuyết trình đạt hiệu quả, nội dung nên được tổ chức theo trình tự: vấn đề thực tế, yêu cầu, kiến trúc, luồng nghiệp vụ chính, điểm kỹ thuật nổi bật, kết quả kiểm thử, hạn chế và hướng phát triển. Phần demo nên sử dụng dữ liệu chuẩn bị trước, tập trung vào một luồng xuyên suốt thay vì trình bày toàn bộ màn hình. Nhóm cần phân công người trình bày, người điều khiển demo và người hỗ trợ trả lời câu hỏi; đồng thời chuẩn bị phương án dự phòng bằng ảnh hoặc video nếu dịch vụ AI hay mạng gặp sự cố.

CLO6 hiện được đánh giá đáp ứng khá đối với phần tài liệu viết. Khả năng thuyết trình, thảo luận, tiếp thu phản hồi và giải đáp chỉ có thể đánh giá đầy đủ thông qua buổi báo cáo hoặc bảo vệ đồ án.

---

## 4. Kết luận chung

GJob đáp ứng tốt các chuẩn đầu ra liên quan đến xác định bài toán, phân tích kỹ thuật và thiết kế giải pháp. Hệ thống có phạm vi chức năng tương đối hoàn chỉnh, kiến trúc rõ ràng, dữ liệu có migration, nhiều tích hợp thực tế và cách tiếp cận AI có chú ý đến quyền riêng tư và vai trò quyết định của con người.

Hai nội dung cần hoàn thiện trước khi nộp báo cáo là:

1. Khởi động cơ sở dữ liệu test và chạy lại toàn bộ bộ kiểm thử để bổ sung kết quả pass/fail thực tế cho CLO4.
2. Bổ sung bảng phân công, lịch sử phối hợp và minh chứng đóng góp của từng thành viên để đánh giá CLO5 có căn cứ.

Sau khi hoàn thiện hai nội dung trên và chuẩn bị kịch bản bảo vệ, đồ án có cơ sở để chứng minh đầy đủ mức độ đáp ứng cả sáu CLO.

## 5. Tài liệu minh chứng trong dự án

- [Đặc tả Use Case](./use-case-specifications.md)
- [Danh mục sơ đồ PlantUML](./plantuml/use-cases/README.md)
- [README kỹ thuật backend](../README.md)
