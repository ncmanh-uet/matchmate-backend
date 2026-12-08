# Benchmark PostgreSQL so với baseline SQLite

## Kết luận

**Bản PostgreSQL hoàn thành đủ 3/3 lượt Lifecycle ở cả 50 và 100 người dùng ảo.** Baseline SQLite dừng trước cửa sổ đo ở cả hai mức. Trong 18 cửa sổ đo của bản PostgreSQL, Locust ghi nhận **42.937 request, 0 request lỗi** và các kiểm tra sau mỗi lượt ghi nhận **0 vi phạm tính nhất quán**.

Ở **Lifecycle 10 người dùng**, bản mới đạt **29,83 request/s**, tăng **3,6%**, đồng thời p95 giảm **42,2%** và p99 giảm **63,0%**. Với **Read**, throughput gần như giữ nguyên, còn p95 tăng ở cả ba mức tải. Cải thiện rõ nhất nằm ở khả năng hoàn thành workload có ghi đồng thời.

[Kết quả trung bình](results-averages.txt) · [Từng lượt đo](results.csv) · [Chi tiết và lần thử lại](results.json)

## 1. Workload Lifecycle

Lifecycle mô phỏng nhiều bước trong vòng đời kèo, gồm cả thao tác ghi và đọc chi tiết. Throughput bên dưới tính theo **request thành công mỗi giây**, gồm cả đọc và ghi trong workload.

- **10 người dùng.** SQLite đạt **28,79 request/s**, p95 **120 ms**, p99 **270 ms**. PostgreSQL đạt **29,83 request/s**, p95 **69,33 ms**, p99 **100 ms**. Cả hai lần đo đều ghi nhận 0 request lỗi trong cửa sổ đo của mình.
- **50 người dùng.** SQLite dừng ở warm-up với **27 phản hồi HTTP 503**, nên không có throughput hay percentile hợp lệ để so trực tiếp. PostgreSQL hoàn thành **3/3 lượt**, trung bình **54,13 request/s**, p95 **973,33 ms**, p99 **1.200 ms**. Lượt đầu gặp một `ConnectionError` trong warm-up, được chạy lại trên DB mới rồi đo đủ thời gian.
- **100 người dùng.** SQLite dừng lúc chuẩn bị đăng nhập, với **42/100 người dùng ảo** sẵn sàng. PostgreSQL có **100/100 người dùng** sẵn sàng ở cả ba lượt, trung bình **50,97 request/s**, p95 **2.366,67 ms**, p99 **2.666,67 ms**. Đây là bằng chứng bản mới chạy hết workload ở mức này. Baseline chưa có số đo hợp lệ để tính phần trăm tăng tốc.

Từ 50 lên 100 người dùng trên PostgreSQL, throughput giảm **5,8%** và p95 tăng khoảng **2,43 lần**. Hệ thống vẫn hoàn thành tải và giữ đúng dữ liệu trong các lượt này, nhưng người dùng đã phải chờ lâu hơn rõ rệt.

[Baseline Kaggle tháng 10](../docs/Architecture_Phase2/danh-gia-hieu-nang-baseline.md#3-hai-lượt-lifecycle-không-hoàn-tất) · [Kết quả từng lượt](results.csv) · [Chi tiết lỗi warm-up](results.json)

## 2. Workload Read

- **10 người dùng.** Throughput **6,59 → 6,55 request/s**, p95 **14 → 21 ms**, p99 **34 → 24,67 ms**.
- **50 người dùng.** Throughput **32,91 → 32,78 request/s**, p95 **32 → 43,67 ms**, p99 **54 → 58,33 ms**.
- **100 người dùng.** Throughput **65,25 → 64,17 request/s**, p95 **100 → 143,33 ms**, p99 **180 → 200 ms**.

Throughput Read giảm khoảng **0,4–1,7%**. P95 tăng khoảng **36–50%**, trong khi p99 chỉ cải thiện ở mức 10 người dùng. Cả hai bản hoàn thành các lượt Read và không ghi nhận request lỗi trong cửa sổ đo. Workload có thời gian chờ giữa các thao tác, nên thông lượng quan sát được phản ánh bài tải đã cấu hình.

[Số liệu Read của baseline](../docs/Architecture_Phase2/danh-gia-hieu-nang-baseline.md#2-số-liệu-đã-đo-thành-công) · [Kết quả trung bình](results-averages.txt)

## 3. Vì sao có chênh lệch?

### Khóa theo hàng giúp các thao tác ghi ít cản nhau hơn

SQLite dùng `BEGIN IMMEDIATE` cho giao dịch ghi. Khi một giao dịch giữ quyền ghi, các giao dịch ghi khác trên cùng database phải chờ, kể cả khi chúng thao tác trên các kèo khác nhau. Lượt cũ ở 50 người dùng phát sinh nhiều `503` trong các thao tác tạo kèo, tham gia và duyệt, phù hợp với giả thuyết tranh chấp ghi. Log cũ chỉ ghi HTTP status nên chưa xác định nguyên nhân từng phản hồi.

Trên PostgreSQL, các thao tác vòng đời khóa những hàng liên quan bằng `SELECT ... FOR UPDATE`. Ví dụ, luồng duyệt khóa kèo và người chơi liên quan. Các giao dịch trên tài nguyên khác nhau có thể tiến hành đồng thời, trong khi các thao tác trên cùng kèo hoặc người chơi vẫn phải chờ nhau để giữ đúng sức chứa và lịch. Cơ chế này giải thích hợp lý vì sao workload Lifecycle ở 50 người dùng hoàn thành được ở bản mới. Dữ liệu tải chưa tách riêng thời gian chờ khóa, nên chưa thể định lượng mức đóng góp của cơ chế này.

[Thiết kế khóa và giao dịch](../docs/Implementation/phase3-member1.md#booking-locks) · [Unit of Work](../src/common/unit_of_work.py) · [Log Lifecycle 50 người dùng của baseline](https://github.com/datdooo/matchmate-backend/blob/5b9be9fb939de41965eb1f6b290be2b60ea4d28c/docs/load/kaggle-2026-10-29/locust-lifecycle-50u.log)

### Đường đọc và tải cao có chi phí khác

Ở workload Read, khóa theo hàng cho thao tác ghi ít có cơ hội tạo lợi ích. Bản PostgreSQL chạy qua tiến trình DB riêng, lấy connection qua pool có pre-ping và dùng giao dịch đọc `REPEATABLE READ, READ ONLY` trong Unit of Work. Các bước này có thể cộng thêm chi phí so với SQLite nhúng trong tiến trình. P95 tăng phù hợp với khả năng đó, nhưng kết quả hiện có chưa tách thời gian lấy kết nối, thực thi truy vấn và chờ xử lý ở API.

Ở Lifecycle 100 người dùng, API một worker, pool PostgreSQL tối đa 5 kết nối mỗi worker và PostgreSQL lẫn Locust cùng chia sẻ 4 CPU. Các giới hạn này, cùng việc tranh chấp khóa trên cùng tài nguyên, đều có thể góp phần vào độ trễ cao. Báo cáo môi trường ghi cấu hình và cấu hình pool có trong code, còn dữ liệu benchmark chưa đủ để chỉ ra nút thắt chính. Lượt SQLite 100 người dùng dừng ở bước đăng nhập với lỗi transport, vì vậy việc bản mới hoàn thành ở mức này có thể còn liên quan đến runner và bootstrap, ngoài cơ chế khóa DB.

[Cấu hình PostgreSQL và pool](../src/common/database.py) · [Unit of Work](../src/common/unit_of_work.py) · [Môi trường chạy](environment.json) · [Log Lifecycle 100 người dùng của baseline](https://github.com/datdooo/matchmate-backend/blob/5b9be9fb939de41965eb1f6b290be2b60ea4d28c/docs/load/kaggle-2026-10-29/locust-lifecycle-100u.log)

## 4. Điều kiện và giới hạn so sánh

- **SQLite gốc** đo ngày 29/10/2026 trên commit `859df1345a6d5034d2202823232f219f34f87ab4`, Python 3.13.15. Baseline có một lượt cho mỗi cấu hình.
- **PostgreSQL 17.12** đo trong phiên Kaggle bắt đầu ngày 07/12/2026, trên commit `2e52964977a73cf666352123b0494df3a946a3de`, Python 3.13.18. Có 3 lượt cho mỗi cấu hình. Số liệu p95/p99 của bản mới là trung bình các percentile từng lượt.
- Cả hai dùng Kaggle CPU với quota tương đương 4 CPU, giới hạn RAM 30 GiB, một Uvicorn worker, warm-up 15 giây và đo 60 giây. Hai đợt đo dùng commit ứng dụng, phiên bản Python và runner khác nhau, ở hai phiên Kaggle khác nhau.

Kết quả vì vậy xác nhận **bản tích hợp hiện tại hoàn thành workload Lifecycle 50 và 100 người dùng trong điều kiện đã đo**. Để tách riêng tác động của hệ quản trị DB, cần chạy SQLite sau refactor và PostgreSQL trên cùng revision, cùng runner và cùng phiên Kaggle.

[Run summary gốc của SQLite](https://github.com/datdooo/matchmate-backend/blob/5b9be9fb939de41965eb1f6b290be2b60ea4d28c/docs/load/kaggle-2026-10-29/run-summary.json) · [Môi trường đo PostgreSQL](environment.json) · [Kế hoạch benchmark A/B/C](../docs/Architecture_Phase2/ke-hoach-trien-khai.md#shared-benchmark-after-implementation)
