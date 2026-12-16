# Benchmark MatchMate · Phase 1 SQLite và bản hiện tại PostgreSQL

Ngày 10/12/2026 · Read, Lifecycle và Matching qua HTTP trên Kaggle CPU.

## Kết luận

- **Read giữ gần nguyên thông lượng, với độ trễ cao hơn.** Ở 10, 50 và 100 người dùng ảo, chênh lệch throughput giữa hai bản dưới **0,5%**. P95 của bản PostgreSQL cao hơn **28–61%**, tương ứng tăng **4–38 ms** trong bài đo.
- **Lifecycle cải thiện khả năng hoàn thành tải ghi đồng thời.** Ở 10 người dùng, throughput tăng **7,2%** và p95 giảm **60,77%**. Ở 50 và 100 người dùng, PostgreSQL đo đủ 60 giây và đạt **59,57** và **60,03 request thành công/giây**. SQLite dừng trước cửa sổ đo ở cả hai mức.
- **Matching cải thiện rõ nhất ở 100 người dùng.** Throughput thành công tăng **64,63–79,37%**, p95 giảm **88,14–91,37%**. Qua sáu lượt ở mức tải này, SQLite có **196 lỗi HTTP 503 `DATABASE_BUSY`** trong cửa sổ đo, còn PostgreSQL có **0**.

[So sánh Read và Lifecycle](read_lifecycle/comparison.csv) · [So sánh Matching](matching/comparison.csv)

## 1. Thiết kế phép đo

**A** là repo Phase 1 `859df1345a6d5034d2202823232f219f34f87ab4` dùng SQLite. **C** là repo `e69a21e4e1ed47dcb98243ea4a15049aeecd427c` dùng PostgreSQL 17.12. Mỗi notebook chạy A và C xen kẽ trong cùng phiên Kaggle. Read/Lifecycle và Matching chạy thành hai bài đo riêng. Hai môi trường ghi quota tương đương **4 CPU**, giới hạn RAM **30 GiB**, một Uvicorn worker và cùng máy chạy API, database và Locust.

Cả hai bài có mức **10/50/100 người dùng ảo**, tốc độ tăng tải **2/5/10 người dùng/giây**, **15 giây warm-up**, **60 giây đo** và DB mới mỗi lần thử. Read/Lifecycle chạy **một cặp A/C cho mỗi cấu hình**, dùng chung môi trường Python, task Locust và seed 42. Hash dữ liệu seed khớp ở cả sáu cặp. Matching chạy **ba lượt mỗi bản cho mỗi cấu hình**, cấp token trước và tạo **24 ứng viên cố định mỗi người dùng**, trên sân riêng. Phần trăm thay đổi lấy SQLite làm mốc.

[Môi trường Read/Lifecycle](read_lifecycle/environment.json) · [Môi trường Matching](matching/environment.json) · [Chi tiết Read/Lifecycle](read_lifecycle/results.json)

## 2. Read

**SQLite**

| Người dùng | Throughput (req/s) | P95 (ms) | P99 (ms) |
| ---: | ---: | ---: | ---: |
| 10 | 6,61 | 13 | 19 |
| 50 | 33,17 | 25 | 37 |
| 100 | 65,47 | 62 | 120 |

**PostgreSQL**

| Người dùng | Throughput (req/s) | P95 (ms) | P99 (ms) |
| ---: | ---: | ---: | ---: |
| 10 | 6,64 | 17 | 20 |
| 50 | 33,04 | 32 | 48 |
| 100 | 65,20 | 100 | 160 |

Cả hai bản hoàn tất cả ba mức tải và có 0 request lỗi trong cửa sổ đo. Kết quả cho thấy hai bản xử lý được gần như cùng số request mỗi giây với cấu hình hiện tại, trong khi các request đọc chậm hơn trên bản PostgreSQL. Bài tải có thời gian chờ giữa các thao tác, nên các mức throughput trên mô tả workload đã chạy. [Kết quả theo cấu hình](read_lifecycle/comparison.csv)

## 3. Lifecycle

Lifecycle gồm tạo kèo, tham gia, duyệt, xem chi tiết, rút và hủy. Vì có cả đọc lẫn ghi, throughput là thông lượng của toàn luồng.

- **10 người dùng:** SQLite đạt **28,88 req/s**, p95 **130 ms**, p99 **360 ms**. PostgreSQL đạt **30,96 req/s**, p95 **51 ms**, p99 **65 ms**. Cả hai có **0 lỗi** trong cửa sổ đo. Qua cặp này, PostgreSQL có throughput cao hơn **7,2%**, p95 thấp hơn **60,77%** và p99 thấp hơn **81,94%**.
- **50 người dùng:** SQLite đăng nhập đủ 50 người dùng, sau đó dừng ở warm-up với **28 request lỗi**, đều được runner phân loại ngoài nhóm transport. JSON tổng hợp chưa chứa mã HTTP của 28 lỗi đó. PostgreSQL hoàn thành **3.576 request**, **59,57 req/s**, p95 **820 ms**, p99 **990 ms** và **0 lỗi**.
- **100 người dùng:** SQLite dừng ở login với một `ReadTimeout` khi mới có **35/100** người dùng sẵn sàng. Lần thử lại cũng có một `ReadTimeout` với **33/100** người dùng sẵn sàng. PostgreSQL hoàn thành **3.600 request**, **60,03 req/s**, p95 **1.900 ms**, p99 **2.200 ms** và **0 lỗi**.

Hai mức tải cao có bằng chứng PostgreSQL chạy hết cửa sổ đo. SQLite thiếu cửa sổ đo hợp lệ, vì vậy `comparison.csv` để trống tỷ lệ tốc độ ở 50 và 100 người dùng. Tăng từ 50 lên 100 người dùng trên PostgreSQL chỉ nhích **59,57 → 60,03 req/s**, trong khi p95 tăng **820 → 1.900 ms**. Điều này phù hợp với việc workload bắt đầu chạm giới hạn của cấu hình đo.

Trong toàn bộ bài Read/Lifecycle, PostgreSQL hoàn thành **6/6 lượt**, gồm **15.326 request**. SQLite hoàn thành **4/6 lượt**, gồm **8.045 request** trong các cửa sổ hợp lệ. Không có lỗi trong các cửa sổ đo hoàn tất và không thấy vi phạm bất biến dữ liệu ở các lần kiểm tra sau chạy. Tổng request của hai bản bao phủ số cửa sổ đo khác nhau. [Chi tiết từng lượt và lỗi trước đo](read_lifecycle/results.json) · [Kết quả theo cặp](read_lifecycle/comparison.csv)

## 4. Matching

Bài đo gọi `POST /matching/requests` để ghép kèo đôi. Kịch bản `late-valid` tìm nhóm hợp lệ ở cuối thứ tự ứng viên. Kịch bản `no-solution` nhận phản hồi hợp lệ với `suggestion=null` vì ngân sách ứng viên thấp hơn phí yêu cầu. Cả **36/36 lượt** đo hoàn tất, với **3 lượt cho mỗi bản ở từng mức tải và kịch bản**.

Throughput, P95 và P99 là trung bình của ba lượt; số request lỗi là tổng của ba lượt trong cửa sổ đo.

**SQLite**

| Người dùng | Kịch bản | Throughput (req/s) | P95 (ms) | P99 (ms) | Request lỗi |
| ---: | --- | ---: | ---: | ---: | ---: |
| 10 | `late-valid` | 6,50 | 40,34 | 45,94 | 0 |
| 10 | `no-solution` | 6,50 | 40,31 | 47,25 | 0 |
| 50 | `late-valid` | 31,56 | 221,38 | 910,22 | 0 |
| 50 | `no-solution` | 31,89 | 153,48 | 704,15 | 0 |
| 100 | `late-valid` | 33,60 | 3.711,70 | 5.914,19 | 80/6.128 (1,31%) |
| 100 | `no-solution` | 31,79 | 4.133,81 | 6.062,64 | 116/5.839 (1,99%) |

**PostgreSQL**

| Người dùng | Kịch bản | Throughput (req/s) | P95 (ms) | P99 (ms) | Request lỗi |
| ---: | --- | ---: | ---: | ---: | ---: |
| 10 | `late-valid` | 6,56 | 31,38 | 51,15 | 0 |
| 10 | `no-solution` | 6,57 | 31,39 | 55,22 | 0 |
| 50 | `late-valid` | 32,78 | 33,37 | 42,33 | 0 |
| 50 | `no-solution` | 32,81 | 30,01 | 37,71 | 0 |
| 100 | `late-valid` | 55,32 | 440,12 | 528,86 | 0 |
| 100 | `no-solution` | 57,03 | 356,75 | 422,08 | 0 |

Ở 10 người dùng, throughput thay đổi dưới **1,1%**, P95 giảm khoảng **22%**, còn P99 tăng **11–17%**. Ở 50 người dùng, throughput tăng **2,88–3,86%** và P99 giảm khoảng **95%**. Ở 100 người dùng, throughput thành công tăng **64,63%** với `late-valid` và **79,37%** với `no-solution`; P95 giảm tương ứng **88,14%** và **91,37%**.

Cả 196 lỗi SQLite trong cửa sổ đo đều là **`HTTP_503:DATABASE_BUSY`**. Có thêm **72 lỗi cùng mã** trong warm-up ở 100 người dùng. PostgreSQL có **0 lỗi** trong cả warm-up lẫn **34.389 request** đo được. Không phát hiện user nào có nhiều yêu cầu `ACTIVE` hoặc ứng viên nào thiếu hay trùng yêu cầu sau các lượt đo.

Ở 100 người dùng, sự cải thiện xuất hiện trong cả ba lượt. Với `late-valid`, throughput từng lượt của SQLite nằm trong **32,77–34,13 req/s**, còn PostgreSQL trong **53,52–56,22 req/s**. Với `no-solution`, hai khoảng tương ứng là **31,60–32,05** và **56,72–57,45 req/s**. [CSV Matching](matching/comparison.csv) · [Chi tiết lỗi, biến động và bất biến từng lượt](matching/results.json)

## 5. Giải thích nguyên nhân và giới hạn kết luận

**Tranh chấp ghi giải thích một phần mức chênh tải cao.** SQLite mở giao dịch ghi bằng `BEGIN IMMEDIATE`, nên các thao tác ghi trên những kèo, sân hoặc người dùng khác nhau vẫn phải chia sẻ quyền ghi của cùng DB. PostgreSQL khóa các hàng theo tài nguyên nghiệp vụ, cho phép các thao tác trên tài nguyên khác nhau tiến hành đồng thời. Việc lỗi Matching trên SQLite đều có mã `DATABASE_BUSY` phù hợp với cơ chế này. Lỗi Lifecycle 100 người dùng xảy ra ở bước login, nên lượt đó chưa kiểm chứng khả năng chịu tải của giao dịch đặt kèo ở 100 người dùng. [Unit of Work](../src/common/unit_of_work.py) · [Thiết kế khóa PostgreSQL](../docs/Implementation/phase3-member1.md#booking-locks)

**Matching cũng đổi chi phí chọn nhóm.** Hàm first-valid trên bản mới có thể loại ứng viên hoặc nhóm con không hợp lệ sớm rồi giữ nguyên phép kiểm nhóm đầy đủ. Điều này phù hợp với hai kịch bản nhóm hợp lệ xuất hiện muộn và không có lời giải. Bài HTTP đo cả truy vấn, transaction và thuật toán, nên không tách được số phần trăm cải thiện riêng của từng thành phần. Mỗi người dùng có sân riêng với 24 ứng viên. Kết quả mô tả yêu cầu chạy đồng thời trên các tập ứng viên độc lập. [Hàm chọn nhóm](../src/modules/matching/rules.py) · [Môi trường và cấu hình Matching](matching/environment.json)

**Đường đọc có chi phí khác.** PostgreSQL là tiến trình DB riêng và đường đọc đi qua pool kết nối cùng transaction đọc. Điều đó có thể góp phần vào chênh lệch latency so với SQLite nhúng. Bài đo chưa có số liệu tách riêng chi phí pool, truy vấn, CPU và I/O để xác định mức đóng góp. [Kết nối DB](../src/common/database.py) · [Unit of Work](../src/common/unit_of_work.py)

Các kết quả trên là so sánh **toàn bộ bản Phase 1 với toàn bộ bản hiện tại**. Read/Lifecycle chỉ có một cặp mỗi cấu hình nên chưa đo được mức dao động giữa các lượt. Matching có ba lượt mỗi cấu hình. Các p95 và p99 Matching trong báo cáo là trung bình percentile từng lượt và có tính thời gian của request lỗi. Chỉ số hoàn thành và lỗi được đọc theo đúng cửa sổ đo. [Kết quả gốc Read/Lifecycle](read_lifecycle/results.json) · [Kết quả gốc Matching](matching/results.json)

## Phạm vi chốt khi bàn giao ngày 11/12/2026

Leader chọn bàn giao kết quả A/C hiện có. Biến thể B chưa được đo, vì vậy báo cáo không tách được phần cải thiện riêng do refactor trên SQLite. Các bài đo bổ sung trong kế hoạch ban đầu tiếp tục là hướng thử nghiệm sau. Cấu hình Compose hợp nhất ngày 11/12 được kiểm tra chức năng và vận hành riêng, chưa tạo ra số đo hiệu năng Kaggle mới. Audit giữ ở mức đề xuất, nên số liệu chưa bao gồm chi phí ghi audit.
