# Phase 3 · Bàn giao Member 3

Ngày 02/12/2026. Mốc trước refactor là `8643e05`. Các kết quả SQLite tháng 11 nằm trong [báo cáo Phase 2](phase2-member3.md).

## Catalog, Discovery và Matching

Catalog xử lý `GET /venues`. Service đọc danh sách sân trong một Unit of Work. Repository lọc sân đang hoạt động, đếm số kết quả, lấy trang theo ID và trả DTO. Cùng repository đó cung cấp trạng thái sân và projection dùng cho Sessions và Matching. [Catalog router](../../src/modules/catalog/routers/venues.py) · [Catalog repository](../../src/modules/catalog/repositories/venues.py)

Discovery xử lý `GET /sessions`. Repository join phiên chơi, sân và hồ sơ host để trả DTO. Truy vấn đếm và lấy trang dùng cùng giao dịch đọc. `host_me=true` tiếp tục yêu cầu JWT và chỉ trả phiên của người gọi. Các schema và DTO tóm tắt phiên dùng chung với Sessions nằm trong `src/common/`. [Discovery service](../../src/modules/discovery/services/sessions.py) · [Discovery repository](../../src/modules/discovery/repositories/sessions.py)

Matching xử lý `POST /matching/requests`. Service gọi hàm first-valid trong `rules.py`. Hàm duyệt ứng viên theo `(created_at, id)`, kiểm độ chênh trình độ của cả nhóm, quy tắc giới tính và ngân sách. Test corpus vẫn kiểm cùng kết quả HTTP. [Matching service](../../src/modules/matching/services/requests.py) · [Quy tắc chọn nhóm](../../src/modules/matching/rules.py) · [Corpus](../../tests/integration/test_phase1_matching_corpus.py)

Mỗi module có `routers/`, `services/`, `repositories/` và `dependencies.py`. Điểm khởi động nằm tại `src.main:app`. Docker sao chép `src/`. Checker kiểm luật import trên cấu trúc mới, gồm truy cập ORM từ router, repository gọi tầng trên và vòng phụ thuộc giữa các module. [Kiểm tra kiến trúc](../../scripts/check_architecture.py)

## Giao dịch và tranh chấp

Matching lấy khóa user ngay khi mở giao dịch ghi, trước khi đọc đồng hồ, hồ sơ và lịch `ACCEPTED`. Tạo kèo và duyệt dùng cùng khóa user. Duyệt lấy khóa session trước. Repository dùng kết nối của bên gọi và service commit một lần.

- Nếu đặt chỗ commit trước, tạo Matching chồng lịch trả `409 TIME_CONFLICT`.
- Nếu Matching commit trước, đặt chỗ đóng yêu cầu chồng lịch với lý do `CONFIRMED`.
- Nếu thay yêu cầu hoặc đóng Matching gặp lỗi, rollback khôi phục trạng thái đã commit trước thao tác.

Các test chạy cả hai thứ tự với tạo và duyệt kèo. Bốn ca SQLite đạt. Bốn biến thể PostgreSQL đã được đưa vào job CI của dự án. [Test tranh chấp](../../tests/matching/test_concurrency.py) · [Test rollback](../../tests/matching/test_service.py) · [CI](../../.github/workflows/ci.yml)

## Ingress và số đo

Log JSON tại stdout ghi mốc UTC, `request_id`, mẫu route, method, status, thời lượng và mã lỗi nếu có. Log Matching có thêm số ứng viên sau lọc, thời lượng chọn nhóm và kết quả chọn. Đo cả trường hợp có và không có gợi ý. Request ID dùng để nối với response, còn nhãn metrics dùng các giá trị hữu hạn như mẫu route, method, status và kết quả. [HTTP telemetry](../../src/common/http_telemetry.py) · [Histogram](../../src/common/metrics.py)

`/metrics` xuất histogram từ API để collector có thể đọc trên mạng nội bộ. Nginx trả `404` với tuyến này qua ingress. [Cấu hình Nginx](../../deploy/nginx/nginx.conf) · [Kiểm tra ingress](../../scripts/check_ingress.py)

File Compose bổ sung cho demo HTTPS đặt API và PostgreSQL trên mạng backend. CI chạy migration, seed, khởi động API rồi chạy kiểm tra HTTPS, phân quyền, body limit và rate limit. [Compose PostgreSQL ingress](../../compose.ingress.postgres.yaml) · [Cách chạy](../cai-dat-va-tai.md#https-với-postgresql)

## Kiểm thử tại máy phát triển

Toàn bộ suite đạt **422 ca**, với **16 ca PostgreSQL bị bỏ qua** vì chưa có DB thử nghiệm. Các ca kiểm log xác nhận request ID khớp trên lỗi `401`, `422`, `503`. Hai ca Matching xác nhận số ứng viên và độ trễ khi có hoặc không có nhóm.

OpenAPI sinh từ ứng dụng khớp mốc `8643e05`. Ruff, checker kiến trúc và kiểm tra cấu hình Compose đều đạt. Docker daemon không khởi động, nên kiểm thử PostgreSQL thật, demo Nginx HTTPS và diễn tập restore còn chờ môi trường chạy. Số đo DB từ exporter ngoài ứng dụng thuộc phần tích hợp vận hành chung.

## Kiểm tra tải local

| Workload | Người dùng ảo | Kết quả |
| --- | ---: | --- |
| Đọc | 10 | Đo đủ 60 giây. 392 request, 0 lỗi, 6,55 req/s, p95 37 ms và p99 61 ms. |
| Vòng đời | 10 | Đo đủ 60 giây. 1.384 request, 1 lỗi `503 DATABASE_BUSY`, 22,86 req/s tính cả lỗi, p95 360 ms và p99 2.000 ms. |
| Đọc | 50 | Dừng ở warm-up với 1 lỗi transport `HTTP_0`. |
| Vòng đời | 50 | Dừng ở warm-up với 17 phản hồi `503`. |
| Đọc | 100 | Đo đủ 60 giây. 3.565 request, 0 lỗi, 59,86 req/s, p95 460 ms và p99 680 ms. |
| Vòng đời | 100 | Dừng ở warm-up với 11 phản hồi `503` và 1 lỗi transport `HTTP_0`. |

Sau mỗi lượt, kiểm tra SQLite ghi nhận 0 vi phạm về vượt sức chứa, lịch `ACCEPTED` chồng nhau, lượt còn hoạt động trong kèo đã hủy và kèo mở thiếu host.

Các lượt đo chạy trên bản làm việc sau refactor tại mốc nền `8643e05`, trên Windows, Python 3.14.2, SQLite và một tiến trình Uvicorn. Dữ liệu khởi tạo với seed 42, warm-up 15 giây và đo 60 giây nếu workload vào được cửa sổ đo. API và Locust dùng chung máy. Đây là lượt chẩn đoán local, còn nghiệm thu A/B/C cần cùng môi trường Kaggle và PostgreSQL.

Phép đo riêng hàm chọn nhóm dùng dữ liệu tổng hợp cho kèo đôi và lấy trung vị ba lần. Với 10, 50, 100 và 200 ứng viên, ca không có nhóm do lệch trình độ lần lượt mất khoảng 0,15 ms, 18,72 ms, 161,95 ms và 2.718,46 ms. Ca có nhóm ở tổ hợp đầu mất dưới 0,1 ms mỗi mức. Phép đo này chỉ tính lời gọi hàm, nên số liệu khác độ trễ toàn endpoint.

Kết quả chi tiết lưu cục bộ ở `artifacts/member3-refactor-check-20261202/`.
