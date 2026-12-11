# Bàn giao bản tích hợp ngày 11/12/2026

Phạm vi do leader chốt: một stack HTTPS → API → PostgreSQL, giữ SQLite cho test hồi quy và nhập lịch sử; dùng báo cáo hiệu năng A/C hiện có; audit được bàn giao ở mức đề xuất. Đây là kết quả kiểm tra bản thay đổi trong workspace, chưa phải một commit phát hành mới.

## Cấu hình chạy

Repo chỉ còn [compose.yaml](../../compose.yaml). PostgreSQL chạy trước, Alembic hoàn tất rồi API và Nginx mới khởi động. API và migration dùng cùng image và URL PostgreSQL. Chỉ ingress công bố cổng localhost 8080/8443; API, DB và metrics nằm bên trong stack.

Đã tạo `.env` cục bộ với biến `POSTGRES_*`, JWT, timeout, cổng, TLS, image và mạng. File được Git và Docker build bỏ qua. Ứng dụng đọc `.env` ở gốc repo trước khi tạo engine, ưu tiên biến môi trường của tiến trình. Script `init_env` giữ secret đã có và chuyển các biến Compose cũ sang tên thống nhất. CI đã được cập nhật theo Compose duy nhất; chưa chạy GitHub Actions từ workspace này.

Stack chính `matchmate` đang chạy tại https://localhost:8443/docs. Đã nhập bản sao lịch sử từ volume cũ: 2 users, 10 venues, 3 matching requests, 1 session và 2 participations. Các số lượng đã được đối chiếu. Volume SQLite nguồn `matchmate-phase2-ingress_ingress_data` được giữ lại. Chứng chỉ local hiện có hạn đến 13/12/2026; xem [hướng dẫn chạy và gia hạn](../cai-dat-va-tai.md).

## Kiểm thử chức năng và bảo mật

- Bộ kiểm thử đầy đủ: **520 passed, 0 failed, 0 skipped** trong 92,16 giây, gồm hồi quy SQLite và tích hợp PostgreSQL thực. Có hai cảnh báo dependency/test JWT. Ruff lint, format và kiểm tra ranh giới kiến trúc đạt.
- Demo HTTPS đạt các luồng đăng ký, đăng nhập, Matching và vòng đời Sessions. Ingress từ chối header giả, giới hạn body trả `413`, đợt tải dồn trả `429`. `/metrics` trả `404` từ bên ngoài. Mã tương quan khớp giữa phản hồi lỗi, log Nginx và API; dữ liệu riêng tư tổng hợp không xuất hiện trong log đã kiểm.
- Đổi khóa JWT trên stack thử nghiệm: token cũ trả `401`, token mới trả `200`. Kiểm tra cấu hình và toàn bộ lớp image ứng viên không tìm thấy các thông tin xác thực được kiểm. API và migration cùng dùng image `sha256:00903b1819caeedd2e6a6263941c5110cad73f69249b2bedd42766d4f987d600`.

Lượt 520 test dùng số lần tranh chấp mặc định. Bằng chứng **2.004 ca**, gồm 1.000 lần tranh chấp chỗ cuối và 1.000 lần tranh chấp lịch chồng, thuộc đợt nghiệm thu ngày 06/12 trong [bàn giao Member 1](phase4-member1.md). Không tính chúng là một lượt chạy mới ngày 11/12.

## Nhập lịch sử, backup và khôi phục

Diễn tập dùng stack riêng với PostgreSQL 17.12, database nguồn và database khôi phục tách biệt. Dữ liệu mẫu có lịch sử gồm 3 users, 1 venue, 3 matching requests, 1 session và 4 participations, tổng cộng 12 bản ghi.

Sau nhập và restore, toàn bộ trường dữ liệu khớp nguồn. Đạt kiểm tra schema Alembic, 6 khóa ngoại, 2 unique index có điều kiện và sequence kế tiếp lớn hơn ID đã nhập. Việc đối chiếu toàn bộ trường bao gồm timestamp và trạng thái lịch sử. API chạy demo HTTPS trên database đã restore; database nguồn giữ nguyên.

Bản dump custom có 19.226 byte, SHA-256 `7170c3d27f1a9a352d3e9f53117b1712492fc73ad196d8237352de2ec98c73f4`. Thời gian lệnh backup là **0,312 giây**, restore là **0,256 giây**, gồm chi phí gọi Docker. Số đo restore không bao gồm khởi động API hoặc chạy demo.

Khi gửi SIGKILL tới PostgreSQL thử nghiệm, `/health` vẫn trả `200`, `/ready` trả `503`. Phát hiện sau **4,503 giây**, `/ready` trở lại `200` sau **6,199 giây**, đều tính từ lúc bắt đầu ngắt DB. Đây là phép đo cục bộ với dữ liệu nhỏ. Diễn tập rollback giao dịch đang ghi khi DB sập ngày 07/12 nằm trong [bàn giao Member 2](phase4-member2.md#diễn-tập-mất-postgresql-và-quay-lui-image).

Đã tạo lại API bằng image dự phòng `matchmate-postgres-default-check:local` trên database tương thích và chạy demo HTTPS đạt, sau đó chuyển lại image ứng viên. Image cũ hơn `matchmate-member3-phase4:local` bị loại khỏi phương án rollback vì trả `401` ở bước demo mong đợi `403`.

Các stack và volume diễn tập đã được xóa sau kiểm tra. Stack chính giữ nguyên. Lệnh tái lập migration, import, backup và restore nằm trong [hướng dẫn vận hành](../cai-dat-va-tai.md#nhập-lịch-sử-backup-và-restore).

## Hiệu năng và audit

Leader chấp nhận [báo cáo A/C trên Kaggle](../../result/bao-cao-benchmark-postgresql.md). Báo cáo chưa có biến thể B và chưa bao phủ toàn bộ ma trận tải trong kế hoạch gốc. Không suy ra tác động hiệu năng của Compose mới từ các số đo cũ.

Audit chưa có bảng lưu bền vững hoặc API tra cứu. [Chính sách đề xuất](../cai-dat-va-tai.md#chính-sách-audit-thao-tác-ghi) ghi phạm vi sự kiện, dữ liệu cần loại bỏ, trách nhiệm thành viên và thời hạn lưu dự kiến. Đây là phần phát triển tiếp đã được thống nhất, chi phí ghi audit chưa nằm trong benchmark.

Backup/restore mới được kiểm trên hai database cùng máy; chưa kiểm khôi phục sang máy khác, chưa thiết lập backup hằng ngày. Chưa đủ bằng chứng để cam kết RPO 24 giờ hoặc RTO vận hành thực tế.

## Dọn Docker và bằng chứng

Theo xác nhận của người dùng, đã xóa ba volume Streamora: PostgreSQL, RabbitMQ và Redis. Đã dọn container/image/network Hello và WAF không dùng, stack MatchMate cũ sau khi nhập dữ liệu, và khoảng **15,7 GB build cache** tại thời điểm dọn. Build kiểm thử sau đó tạo lại một phần cache. Giữ hai volume DBMS lab, volume nguồn MatchMate và dữ liệu PostgreSQL chính.

Bằng chứng mới nằm trong `artifacts/leader-final-20261211/`: `pytest.xml`, `pytest.txt`, `ingress.json`, các log demo, `image-credentials.txt`, `restore-schema.txt`, `summary.json`, `main-stack.json` và `backup.dump`. Thư mục này bị Git bỏ qua; cần chép riêng khi nộp bằng chứng. Log từ image rollback bị loại được giữ trong `demo-rollback-phase4-rejected.txt`.
