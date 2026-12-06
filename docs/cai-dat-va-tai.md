# Cài đặt, kiểm thử và kiểm thử tải

## Docker

Cần Docker, Docker Compose và Python 3 (chỉ để tạo file cấu hình). Tại thư mục gốc:

```bash
python3 -m scripts.init_env
docker compose build
docker compose run --rm api python -m scripts.seed
docker compose up -d
```

`init_env` tạo `.env` với JWT secret ngẫu nhiên và không ghi đè file có sẵn. Compose chạy một worker, lưu DB trong volume `matchmate_data`. Swagger ở http://localhost:8000/docs.

| Việc | Lệnh |
|---|---|
| Xem log | `docker compose logs -f api` |
| Build lại sau khi sửa code | `docker compose up --build -d` |
| Dừng, giữ dữ liệu | `docker compose down` |
| Dừng và xóa dữ liệu | `docker compose down -v` |

Seed tạo bảng và 10 sân mẫu, không reset DB và không cập nhật cấu trúc bảng đã có.

### API và PostgreSQL trong Docker

Chạy `python3 -m scripts.init_env`, rồi thêm các biến sau vào `.env` trên Linux hoặc macOS. Thay `your_local_password` bằng mật khẩu local chỉ gồm ký tự an toàn cho URL. Nếu đã có volume `matchmate-local_member2_postgres_data`, dùng lại mật khẩu đã tạo volume đó.

```dotenv
COMPOSE_FILE=compose.yaml:compose.postgres.yaml
COMPOSE_PROJECT_NAME=matchmate-local
MEMBER2_POSTGRES_DB=matchmate_local
MEMBER2_POSTGRES_PASSWORD=your_local_password
MATCHMATE_DOCKER_DATABASE_URL=postgresql+psycopg://matchmate:${MEMBER2_POSTGRES_PASSWORD}@postgres:5432/${MEMBER2_POSTGRES_DB}
```

Khởi tạo schema và dữ liệu mẫu, rồi khởi động API:

```bash
docker compose build api
docker compose run --rm api python -m alembic upgrade head
docker compose run --rm api python -m scripts.seed
docker compose up -d --wait
```

Sau lần đầu, khởi động lại bằng `docker compose up -d --wait`. API dùng `postgres:5432` trong mạng Docker. PostgreSQL có thể truy cập từ máy local qua `127.0.0.1:55432`.

## Python

Cần Python 3.11 trở lên:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m scripts.init_env
python -m scripts.seed
python -m uvicorn src.main:app --reload --no-access-log
```

| Biến môi trường | Mặc định | Ý nghĩa |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./app.db` | Đường dẫn DB. Seed và app phải dùng cùng giá trị, đặt qua biến môi trường |
| `JWT_SECRET_KEY` | không có | Bắt buộc, ít nhất 32 byte |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 60 | Thời hạn token |
| `SQLITE_BUSY_TIMEOUT_MS` | 5000 | Thời gian chờ khóa ghi |

## Demo

```bash
python -m scripts.demo --step
```

Script tự mở server với DB tạm rồi đi qua 9 bước: đăng ký, đăng nhập hai tài khoản, tạo kèo, xin tham gia, duyệt, rút lượt, hủy kèo. Nhấn Enter để sang bước tiếp theo, bỏ `--step` để chạy một mạch. Hai bước nhập lịch sai (422) và xin vào kèo đã đầy (409) là cố ý.

## Kiểm thử

```bash
python -m ruff check .
python -m ruff format --check .
python -m pytest -q
```

CI chạy ba lệnh này trên Python 3.11, đã cài cả `requirements-load.txt` nên test tải cũng chạy. Một job riêng build Docker image, seed và chạy thử API bằng Compose. Thư mục `tests/` chia theo module: `auth/`, `discovery/`, `sessions/` (gồm test hai yêu cầu chạy đồng thời), `foundation/` (DB, UnitOfWork, thời gian, xử lý lỗi), `integration/`, `load/`, và `test_architecture.py`. Muốn chạy test tải ở máy mình, cài thêm `requirements-load.txt`.

## Kiểm thử tải trên Kaggle CPU

Kết quả đo (Locust, 10/50/100 người, notebook đã chạy và dữ liệu thô) nằm ở [commit `5b9be9f`](https://github.com/datdooo/matchmate-backend/tree/5b9be9fb939de41965eb1f6b290be2b60ea4d28c/docs/load/kaggle-2026-10-29). Tải ghi (`lifecycle`) với 50 và 100 người chưa đo được, lý do ghi trong báo cáo ở commit đó.

Chạy lại (cần Internet):

```bash
python -m pip install -r requirements-load.txt
bash scripts/run_kaggle_load_test.sh --profile full
```

Kết quả từng lượt và `summary.md` được ghi vào `artifacts/` (Git bỏ qua).

## HTTPS với PostgreSQL

Đặt `MEMBER2_POSTGRES_PASSWORD` và `MATCHMATE_DOCKER_DATABASE_URL` trong môi trường hoặc `.env`. DSN của API dùng host `postgres`, cổng `5432` và DB cùng tên với `MEMBER2_POSTGRES_DB`. URL dùng mật khẩu đã mã hóa ký tự đặc biệt nếu có. Nếu dùng lại volume demo, giữ mật khẩu lúc tạo volume.

```bash
python -m scripts.init_env
python -m scripts.prepare_ingress_tls
docker compose -f compose.ingress.yaml -f compose.ingress.postgres.yaml build api
docker compose -f compose.ingress.yaml -f compose.ingress.postgres.yaml up -d --wait --no-build
docker compose -f compose.ingress.yaml -f compose.ingress.postgres.yaml exec -T api python -m scripts.seed
python -m scripts.demo --base-url https://localhost:8443 --ca artifacts/ingress-tls/fullchain.pem
python -m scripts.check_ingress --compose-file compose.ingress.yaml --compose-file compose.ingress.postgres.yaml
```

Compose chờ PostgreSQL sẵn sàng rồi chạy tác vụ `migrate`. API chỉ khởi động sau khi Alembic thoát với mã 0. Lệnh seed trong ví dụ dành cho DB demo mới. Để nhập lịch sử SQLite vào DB trống, chạy quy trình import trước khi đưa stack vào phục vụ và dùng dữ liệu sân đã nhập. Với image phát hành, đặt `MATCHMATE_API_IMAGE` bằng tham chiếu `repository@sha256:…`, pull tham chiếu đó và bắt đầu từ lệnh `up --no-build`. Tác vụ migration và API dùng chung tham chiếu. [Quy trình import và kiểm chứng image](Implementation/phase3-member2.md)

Compose công bố cổng của Nginx. Nginx gọi API qua mạng backend, còn API và tác vụ `migrate` kết nối PostgreSQL qua mạng database riêng. `/metrics` chỉ dùng trực tiếp qua API nội bộ, ví dụ từ container API để kiểm tra việc xuất histogram.

Smoke test dùng các file Compose để kiểm tra cùng mã tương quan xuất hiện trong log Nginx và API, đồng thời xác nhận thông tin thử nghiệm nhạy cảm đã được loại khỏi log và phản hồi lỗi. [Kết quả nghiệm thu Phase 4](Implementation/phase4-member3.md#demo-qua-https)

```bash
docker compose -f compose.ingress.yaml -f compose.ingress.postgres.yaml exec -T api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/metrics').read().decode())"
```

## Luân chuyển khóa JWT và audit thao tác ghi

### Luân chuyển khóa JWT

- Backend hiện dùng một khóa HS256 qua `JWT_SECRET_KEY`. Lưu khóa trong kho bí mật của môi trường triển khai hoặc file `.env` cục bộ được giới hạn quyền đọc. Truyền khóa khi khởi động API. Giữ khóa, mật khẩu PostgreSQL và khóa TLS ngoài build context được đóng gói, tham số build và log.
- Với stack một API, lên lịch đổi khóa để người dùng đăng nhập lại. Khi nghi khóa bị lộ, thay khóa ngay. Thành viên 1 xác nhận hành vi token và Thành viên 2 cập nhật secret rồi tạo lại API bằng cùng digest image. Với Compose HTTPS, dùng hai file Compose ở trên và chạy `up -d --wait --no-build --no-deps --force-recreate api`. Chờ `/ready` đạt, xác nhận JWT cũ nhận `401`, đăng nhập lại và dùng JWT mới gọi tuyến được bảo vệ. Khi quay lui image, tiếp tục dùng khóa mới.
- Nếu cần đổi khóa theo lịch mà phiên đăng nhập vẫn hoạt động, phương án cần duyệt là triển khai bộ xác minh nhiều khóa có `kid` trước khi ký bằng khóa mới. Giữ khóa cũ trong bộ xác minh đến khi token cuối cùng ký bằng khóa đó hết hạn theo TTL đã cấu hình. Thu hồi ngay khóa bị lộ, kể cả trong thời gian chuyển tiếp.

### Chính sách audit thao tác ghi

- Phạm vi gồm tạo tài khoản, tạo hoặc hủy kèo, xin tham gia, duyệt, từ chối, rút lượt và tạo hoặc thay thế yêu cầu Matching. Ghi thời điểm UTC, mã tương quan, ID nội bộ của actor đã xác thực nếu có, loại và ID tài nguyên, hành động và kết quả.
- Ghi thành công sau khi commit. Phân biệt từ chối, rollback và kết quả commit chưa xác định. Khi triển khai audit bền vững, lưu sự kiện thành công trong cùng giao dịch với thao tác ghi để có thể đối chiếu với dữ liệu đã commit. Loại mật khẩu, hash mật khẩu, JWT, khóa ký, DSN, header Authorization, nội dung hoặc query thô và chi tiết SQL khỏi sự kiện audit. Dùng mã tương quan để nối audit với log HTTP.
- Phương án demo để nhóm duyệt là lưu audit 30 ngày trong kho ghi bổ sung, giới hạn quyền đọc cho người vận hành được phân quyền và cho phép gia hạn khi đang điều tra sự cố. Thành viên 1 phụ trách ngữ nghĩa hành động và kết quả, Thành viên 2 phụ trách lưu trữ, quyền đọc và retention, Thành viên 3 phụ trách che dữ liệu và đối chiếu với log ingress. Stack hiện có log HTTP theo mã tương quan. Kho audit bền vững và thời hạn lưu đang chờ nhóm duyệt.

CI kiểm tra cấu hình và các lớp của image ứng viên trước khi chạy HTTPS smoke test. Kiểm tra log dùng thông tin đăng nhập và JWT tổng hợp. [Kiểm tra image](../scripts/check_image_credentials.py) · [Smoke test ingress](../scripts/check_ingress.py) · [Yêu cầu bảo mật và vận hành](Architecture_Phase2/de-xuat-kien-truc.md#5-bảo-mật-và-vận-hành)
