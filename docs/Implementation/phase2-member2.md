# Phase 2 · Bàn giao của Member 2

> Các lệnh Compose mang tên phase/member trong tài liệu này ghi cấu hình lịch sử. Luồng chạy hiện tại dùng một [compose.yaml](../../compose.yaml), xem [hướng dẫn vận hành](../cai-dat-va-tai.md).

Member 2 phụ trách kết nối SQLite và PostgreSQL, migration, nhập dữ liệu, Unit of Work và cấu hình chạy. Đợt refactor ngày 02/12/2026 chuyển phần dùng chung sang `src/common/` và đặt ORM model cạnh module sở hữu bảng.

## Kết nối và lược đồ

`src/common/database.py` chứa `Base`, engine và session factory. PostgreSQL kết nối qua Psycopg 3, dùng UTC và tối đa 5 kết nối mỗi tiến trình. Pool chờ 5 giây và không mở thêm kết nối vượt giới hạn. Mặc định, PostgreSQL chờ khóa 5 giây và giới hạn câu lệnh ở 15 giây. Hai biến `POSTGRES_LOCK_TIMEOUT_MS` và `POSTGRES_STATEMENT_TIMEOUT_MS` dùng để đổi các ngưỡng này. [Kết nối DB](../../src/common/database.py)

Auth sở hữu `users`, Catalog sở hữu `venues`, Sessions sở hữu `sessions` và `participations`, Matching sở hữu `matching_requests`. Cả năm bảng đăng ký vào cùng `Base.metadata`. Alembic, fixture và các script khởi tạo DB nạp registry trước khi đọc metadata. Repository nhập model từ module sở hữu bảng. [Registry](../../src/common/model_registry.py) · [Môi trường Alembic](../../migrations/env.py)

Revision `0001_postgres_schema` khai báo năm bảng, khóa ngoại và hai chỉ mục unique có điều kiện cho lượt tham gia và nhu cầu Matching đang hoạt động. PostgreSQL dùng `TIMESTAMPTZ`, Boolean gốc và `BIGINT` cho ID và số tiền. Đối chiếu SQL sinh từ metadata cũ và mới trên cả hai dialect cho kết quả giống nhau ở cả năm bảng, constraint và index. [Revision Alembic](../../migrations/versions/0001_postgres_schema.py)

## Giao dịch, khóa và nhập dữ liệu

PostgreSQL dùng `READ COMMITTED` cho giao dịch ghi và `REPEATABLE READ, READ ONLY` cho giao dịch đọc. SQLite mở giao dịch ghi với `BEGIN IMMEDIATE`. Repository Auth chọn hàng user cần khóa, repository Sessions chọn hàng session. Unit of Work thực hiện `SELECT ... FOR UPDATE` trên kết nối của bên gọi, chỉ trong giao dịch ghi. Thao tác khóa trả `False` nếu hàng đã biến mất hoặc ID không tồn tại. [Unit of Work](../../src/common/unit_of_work.py) · [Khóa user](../../src/modules/auth/repositories/users.py) · [Khóa session](../../src/modules/sessions/repositories/sessions.py)

Hết thời gian chờ pool hoặc khóa, deadlock và serialization failure trả `503 DATABASE_BUSY`. Khi mã và thông báo của PostgreSQL xác định được statement timeout, API trả `503 DATABASE_TIMEOUT`. Câu lệnh bị hủy mà chưa rõ nguyên nhân dùng phản hồi 500 chung. Mất kết nối lúc commit có thể trả `outcome: unknown`. [Hợp đồng Phase 1](phase1.md#2-hành-vi-và-hợp-đồng-đã-chốt) · [Xử lý lỗi DB](../../src/common/error_handlers.py)

Script nhập mở bản sao SQLite ở chế độ chỉ đọc và kiểm tra toàn vẹn cùng khóa ngoại. Nó nhập vào các bảng PostgreSQL trống theo thứ tự phụ thuộc, đối chiếu dữ liệu theo từng lô, giữ ID và lịch sử, rồi đặt lại số bắt đầu của mỗi cột ID. Dữ liệu và thay đổi sequence nằm trong một giao dịch. Lỗi giữa chừng làm rollback cả đợt nhập. CLI in số bản ghi từng bảng. [Script nhập](../../scripts/import_sqlite_to_postgres.py)

## Chạy thử trên máy phát triển

Các lệnh sau chạy từ gốc repo bằng PowerShell 7. Stack mẫu dùng project và cổng riêng. Khi dùng lại volume đã tạo, nhập lại cùng mật khẩu.

```powershell
python -m pip install -r requirements-dev.txt
$env:PYTHONUTF8 = '1'
$env:MEMBER2_POSTGRES_PASSWORD = Read-Host 'Mật khẩu PostgreSQL local' -MaskInput
$env:MEMBER2_POSTGRES_DB = 'matchmate_phase2'
$env:MEMBER2_POSTGRES_PORT = '55433'

docker compose -p matchmate-member2-phase2 -f compose.phase1-member2.yaml up -d --wait postgres
$pgPassword = [uri]::EscapeDataString($env:MEMBER2_POSTGRES_PASSWORD)
$env:DATABASE_URL = "postgresql+psycopg://matchmate:${pgPassword}@127.0.0.1:55433/matchmate_phase2"

python -m alembic upgrade head
python -m alembic current
$sourceDir = 'artifacts/member2-phase2/source-' + [guid]::NewGuid().ToString('N')
python -m scripts.prepare_member2_phase1 --output $sourceDir
python -m scripts.import_sqlite_to_postgres --source "$sourceDir/migration-source.db"
```

Bộ mẫu có `venues=1`, `users=3`, `sessions=1`, `participations=4` và `matching_requests=3`. Nếu nhập lại, tạo DB đích trống, trỏ `DATABASE_URL` đến DB đó rồi chạy migration trước.

Khởi tạo JWT secret bằng `python -m scripts.init_env` nếu cần. Sau đó chạy `python -m uvicorn src.main:app --host 127.0.0.1 --port 8000` trong cùng shell. Docker, Compose ingress, script demo và runner đo tải dùng cùng điểm khởi động. [Dockerfile](../../Dockerfile) · [Compose ingress](https://github.com/ncmanh-uet/matchmate-backend/blob/7482d98/compose.ingress.yaml)

`GET /health` kiểm tra tiến trình API. `GET /ready` chạy `SELECT 1` và trả `503 DATABASE_UNAVAILABLE` nếu kết nối hoặc truy vấn lỗi. PostgreSQL áp dụng statement timeout 1 giây riêng cho truy vấn này. Healthcheck của Compose dùng `/ready` với thời hạn 2 giây ở phía client. [Điểm khởi động](../../src/main.py) · [Compose](../../compose.yaml)

## Kiểm thử và bàn giao

Fixture PostgreSQL cần vai trò có quyền `CREATEDB`. Mỗi ca tạo một DB có tên ngẫu nhiên, chạy Alembic và dọn DB đó sau khi xong. Job PostgreSQL của GitHub Actions cấp sẵn server và URL cho hai nhóm test dưới đây. [Workflow CI](../../.github/workflows/ci.yml)

```powershell
$env:MATCHMATE_TEST_POSTGRES_URL = $env:DATABASE_URL
Remove-Item Env:DATABASE_URL
python -m pytest -q -rs tests/integration/test_member2_postgres.py
python -m pytest -q -rs tests/sessions/test_concurrency.py -k postgres
python -m pytest -q -rs
python -m ruff check .
python -m ruff format --check .
```

Các ca PostgreSQL đối chiếu schema với metadata, kiểm dữ liệu lịch sử và ID cấp sau nhập, rollback khi nhập lỗi, hai chỉ mục unique có điều kiện, tranh chấp khóa trên hai kết nối, snapshot đọc và statement timeout. Ca API tạo kèo và nhu cầu Matching, xin tham gia, duyệt, rồi kiểm nhu cầu Matching trùng lịch đã đóng. [Test PostgreSQL](../../tests/integration/test_member2_postgres.py)

Ngày 23/11/2026, lần chạy trên PostgreSQL Docker **17.11** đã áp dụng Alembic và nhập bộ SQLite Phase 1 vào DB sạch. Số bản ghi khớp cả năm bảng. Suite đạt **417 ca**, gồm 6 ca PostgreSQL mới của đợt đó. Ruff và `git diff --check` đạt.

Ngày 02/12/2026, suite sau refactor đạt **419 ca**, bỏ qua **12 ca PostgreSQL** vì máy chưa có DB test. DDL từ ORM khớp mốc `210ca32`, Alembic sinh được SQL offline, OpenAPI giữ nguyên và ba cấu hình Compose qua bước kiểm tra cú pháp. Docker Desktop không khởi động được trong đợt này. Job PostgreSQL mới, build image, HTTPS ingress và diễn tập restore còn chờ chạy trên môi trường có Docker.

Member 1 đã nối giao thức khóa vào Sessions. Member 3 dùng lại hàm khóa user khi tạo nhu cầu Matching. [Kiểm thử tranh chấp Matching](phase3-member3.md) Kịch bản ngắt DB, đo phục hồi và diễn tập backup/restore tiếp tục theo [bàn giao vận hành Phase 1](phase1-member2.md#12-đặc-tả-telemetry-và-quy-trình-backuprestore).

Kết quả chạy lại PostgreSQL sau refactor và quy trình triển khai hiện hành ở [bàn giao Phase 3](phase3-member2.md).
