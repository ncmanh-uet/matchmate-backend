# Phase 3 · Bàn giao Member 2

> Các lệnh Compose mang tên phase/member trong tài liệu này ghi cấu hình lịch sử. Luồng chạy hiện tại dùng một [compose.yaml](../../compose.yaml), xem [hướng dẫn vận hành](../cai-dat-va-tai.md).

Ngày 03/12/2026 · Tích hợp PostgreSQL trên nền `main` tại `726dfe6`.

## Migration và nhập lịch sử SQLite

Chạy từ gốc repo bằng PowerShell 7 trong môi trường Python đã cài `requirements-dev.txt`. Ví dụ dùng một project Compose mới, cổng localhost 55434 và một bản SQLite mẫu có lịch sử tham gia và Matching.

```powershell
$env:PYTHONUTF8 = '1'
$project = 'matchmate-phase3-import-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$env:MEMBER2_POSTGRES_DB = 'matchmate_phase3'
$env:MEMBER2_POSTGRES_PORT = '55434'
$env:MEMBER2_POSTGRES_PASSWORD = Read-Host 'Mật khẩu PostgreSQL local' -MaskInput
$pgPassword = [uri]::EscapeDataString($env:MEMBER2_POSTGRES_PASSWORD)
$env:DATABASE_URL = "postgresql+psycopg://matchmate:${pgPassword}@127.0.0.1:55434/matchmate_phase3"
docker compose -p $project -f compose.phase1-member2.yaml up -d --wait postgres

$sourceDir = "artifacts/$project"
python -m scripts.prepare_member2_phase1 --output $sourceDir
python -m alembic upgrade head
python -m alembic current
python -m scripts.import_sqlite_to_postgres --source "$sourceDir/migration-source.db"
python -m alembic check
```

Để nhập dữ liệu của nhóm, thay đường dẫn ở lệnh import bằng bản sao SQLite nhất quán và dùng DB đích trống. Script mở SQLite ở chế độ chỉ đọc, kiểm tra toàn vẹn và khóa ngoại, đối chiếu toàn bộ bản ghi theo lô và cập nhật sequence trong cùng giao dịch. Import từ chối DB đã có dữ liệu. Khi nghiệm thu lại trên cùng server, tạo database mới rồi trỏ `DATABASE_URL` sang đích mới.

Dùng DSN của server thử nghiệm cho fixture PostgreSQL. Role này cần quyền `CREATEDB` vì mỗi ca dùng một DB riêng.

```powershell
$env:MATCHMATE_TEST_POSTGRES_URL = $env:DATABASE_URL
Remove-Item Env:DATABASE_URL
python -m pytest -q -rs tests/integration/test_member2_postgres.py
python -m pytest -q -rs tests/sessions/test_concurrency.py -k postgres
python -m pytest -q -rs tests/matching/test_concurrency.py -k postgres
python -m pytest -q -rs
```

Các ca kiểm thử bao gồm ID được cấp sau import, lịch sử và ràng buộc duy nhất, rollback khi import lỗi, tranh chấp trên hai kết nối độc lập, snapshot chi tiết kèo và luồng HTTP tạo kèo → tham gia → duyệt → đóng yêu cầu Matching trùng lịch. [Script nhập](../../scripts/import_sqlite_to_postgres.py) · [Test PostgreSQL](../../tests/integration/test_member2_postgres.py)

## Triển khai qua HTTPS

Stack ingress chạy theo thứ tự PostgreSQL sẵn sàng → tác vụ Alembic `migrate` thành công → API sẵn sàng → Nginx. API và `migrate` truy cập PostgreSQL qua mạng database nội bộ. Nginx gọi API qua mạng backend riêng. `/health` kiểm tra tiến trình, `/ready` kiểm tra DB. PostgreSQL dùng statement timeout 1 giây cho truy vấn readiness và Compose đặt timeout 2 giây ở phía HTTP client. [Compose PostgreSQL](https://github.com/ncmanh-uet/matchmate-backend/blob/7482d98/compose.ingress.postgres.yaml) · [Hướng dẫn HTTPS](../cai-dat-va-tai.md#luồng-chạy-chính)

Khi có image release, đặt `MATCHMATE_API_IMAGE` thành tham chiếu có digest `repository@sha256:…`, pull image đó rồi chạy Compose với `up -d --wait --no-build`. Khi chạy CI, workflow build một lần và đối chiếu image ID của hai container `migrate` và `api` với image đã build trước khi kiểm thử HTTPS. [Workflow CI](../../.github/workflows/ci.yml)

## Số đo DB cho benchmark

API xuất ba histogram tính bằng giây tại `/metrics` trên mạng backend. Bucket hữu hạn là 0,001 · 0,005 · 0,01 · 0,025 · 0,05 · 0,1 · 0,25 · 0,5 · 1 · 2,5 · 5 · 15 giây.

- `db_acquire_duration_seconds` đo từ lúc Unit of Work yêu cầu connection đến khi nhận được hoặc gặp lỗi. Giá trị bao gồm cả chi phí mở kết nối mới hoặc pre-ping khi phát sinh. Nhãn gồm `dialect` và `outcome`.
- `db_lock_acquire_duration_seconds` đo toàn bộ lời gọi khóa hàng PostgreSQL, gồm thời gian gửi và thực thi truy vấn. Nhãn gồm `dialect`, `lock_target` (`session` hoặc `user`) và `outcome` (`acquired`, `missing`, `timeout`, `error`). SQLite lấy khóa ghi lúc `BEGIN IMMEDIATE`, nằm trong thời lượng giao dịch.
- `db_transaction_duration_seconds` đo từ sau khi lấy connection đến lúc commit hoặc rollback và dọn Unit of Work. Nhãn gồm `dialect`, `mode` (`read` hoặc `write`) và `outcome` (`committed`, `rolled_back`, `failed`, `unknown`). Giao dịch đọc kết thúc bằng rollback dùng `rolled_back`.

Hai phép đo acquire bao gồm cả phần chờ và chi phí thực thi, theo ranh giới đã thống nhất ở Phase 1. Log HTTP ghi lỗi DB trong mảng `db_errors` với `db_phase`, `db_error_kind`, `db_sqlstate` và dùng chung `request_id` của response. Nhãn histogram chỉ dùng các giá trị hữu hạn kể trên. [Hợp đồng telemetry](phase1-member2.md#12-đặc-tả-telemetry-và-quy-trình-backuprestore) · [Unit of Work](../../src/common/unit_of_work.py) · [Định nghĩa histogram](../../src/common/metrics.py)

## Kết quả nghiệm thu

PostgreSQL 17.11 áp dụng revision `0001_postgres_schema`. Alembic xác nhận schema khớp metadata hiện hành. Từ bản SQLite mẫu đã nhập `venues=1`, `users=3`, `sessions=1`, `participations=4` và `matching_requests=3`. Lệnh INSERT kiểm chứng vào `venues` nhận ID 11 sau ID lớn nhất đã nhập là 10 rồi được rollback.

Toàn bộ suite với PostgreSQL thật đạt **441 ca, 0 ca bỏ qua**. Các ca về telemetry xác nhận timeout khi pool hết connection, kết quả lấy khóa hàng, trạng thái commit chưa xác định khi mất kết nối và request ID chung giữa lỗi DB và HTTP. Ruff, định dạng và `git diff --check` đều đạt.

Stack HTTPS trên DB mới chạy `migrate` thành công trước khi API khởi động. Hai container dùng cùng digest image ứng viên cục bộ `sha256:39a24d33a4ab4738ef731ff07b684406f4f4ccc1ffca2ab74b1f4e97c184cbcd`. Docker chỉ công bố các cổng Nginx trên localhost. Demo HTTP hoàn thành luồng đăng ký, Matching, tạo kèo, tham gia, duyệt, rút và hủy. Kiểm tra ingress xác nhận chặn header định danh giả, giới hạn kích thước trả `413`, giới hạn tần suất trả `429` và `/metrics` chỉ truy cập từ phía API. Cả ba histogram DB có mẫu PostgreSQL trong lượt demo.

Kết quả trên dùng bản SQLite tổng hợp và image ứng viên cục bộ. Việc nhập dữ liệu triển khai, xuất bản image và CI trên GitHub nằm ngoài lượt nghiệm thu cục bộ này.
