# Cài đặt, kiểm thử và vận hành

## Luồng chạy chính

Cần Docker Desktop, Python 3 và OpenSSL. Chạy từ gốc repo.

```powershell
python -m scripts.init_env
python -m scripts.prepare_ingress_tls
docker compose up --build -d --wait
docker compose exec -T api python -m scripts.seed
```

Lệnh TLS chạy lần đầu với thư mục chứng chỉ trống. Chứng chỉ local có hạn 7 ngày. Khi cần gia hạn, tạo vào thư mục mới bằng `--output`, cập nhật `MATCHMATE_TLS_DIR` và tạo lại ingress.

Một file `compose.yaml` chạy PostgreSQL 17 → Alembic → API → Nginx. Chỉ ingress công bố cổng localhost. Swagger ở https://localhost:8443/docs. HTTP cổng 8080 chuyển sang HTTPS.

`init_env` tạo secret ngẫu nhiên, bổ sung biến thiếu và chuyển cấu hình cũ sang `POSTGRES_*`. Mật khẩu và khóa JWT đã có được giữ lại. `.env` được Git và Docker build bỏ qua. Với volume DB đã có dữ liệu, sử dụng mật khẩu đã thiết lập cho volume đó.

Các biến trong `.env.example` điều khiển tên project, database, user, password, URL kết nối, image API, thời hạn JWT, timeout PostgreSQL, cổng ingress, thư mục TLS và mạng backend. `DATABASE_URL` của luồng Docker dùng host `postgres`, cổng 5432. API và migration dùng cùng URL và image.

`MATCHMATE_BACKEND_SUBNET`, `MATCHMATE_PROXY_IP` và `MATCHMATE_API_IP` phải thuộc cùng subnet và tránh trùng mạng Docker đang có. API chỉ tin forwarded header từ IP của ingress. Địa chỉ API được giữ cố định khi tạo lại container để Nginx tiếp tục gọi được upstream.

Ứng dụng nạp `.env` ở gốc repo trước khi tạo engine. Biến môi trường đã có của tiến trình được ưu tiên. Khi chạy Python trên máy với một PostgreSQL riêng, đặt `DATABASE_URL` tới địa chỉ máy đó trước khi chạy Alembic/API.

Dữ liệu chính nằm trong volume `postgres_data` của project. Dùng `docker compose down` để dừng và giữ DB. `docker compose down -v` xóa dữ liệu của project.

## Demo và kiểm tra HTTPS

Cài dependency Python cho các script kiểm tra.

```powershell
python -m pip install -r requirements-dev.txt
python -m scripts.demo --base-url https://localhost:8443 --ca artifacts/ingress-tls/fullchain.pem
python -m scripts.check_ingress --compose-file compose.yaml
docker compose logs -f api ingress
```

Demo đi qua đăng ký, đăng nhập, Matching, tạo kèo, tham gia, duyệt, rút và hủy. Smoke test kiểm TLS, chống header giả, body limit 413, rate limit 429, Retry-After, che dữ liệu và cùng request ID giữa phản hồi, Nginx và API.

`/metrics` trả 404 qua ingress. Đọc metrics từ API nội bộ bằng lệnh sau.

```powershell
docker compose exec -T api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/metrics').read().decode())"
```

## Kiểm thử

```powershell
python -m pip install -r requirements-load.txt
python -m ruff check .
python -m ruff format --check .
python -m scripts.check_architecture
python -m pytest -q -rs
```

Test hồi quy tạo SQLite riêng. Để chạy đủ các ca PostgreSQL, đặt `MATCHMATE_TEST_POSTGRES_URL` tới server thử nghiệm có quyền CREATEDB. Mỗi ca tạo, migrate và xóa một database riêng. Stack chính giữ DB trong mạng nội bộ, vì vậy có thể chạy một PostgreSQL thử nghiệm riêng công bố cổng localhost, hoặc dùng server CI.

Đặt `MATCHMATE_SESSION_RACE_REPETITIONS=1000` khi nghiệm thu lặp tranh chấp chỗ cuối và lịch chồng của Member 1. Hướng dẫn và bằng chứng lịch sử nằm trong [bàn giao Member 1](Implementation/phase4-member1.md).

## Nhập lịch sử, backup và restore

Để nhập SQLite vào PostgreSQL mới, sao chép bản nguồn nhất quán vào container API và chạy importer sau migration, trước seed hoặc phục vụ.

```powershell
docker compose cp ./migration-source.db api:/tmp/migration-source.db
docker compose exec -T api python -m scripts.import_sqlite_to_postgres --source /tmp/migration-source.db
```

Importer từ chối DB đích đã có bản ghi. Nó kiểm khóa ngoại, so sánh toàn bộ dữ liệu và cập nhật sequence trong cùng giao dịch.

Tạo backup trong container DB rồi chép ra máy.

```powershell
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --file=/tmp/matchmate.dump'
docker compose cp postgres:/tmp/matchmate.dump ./matchmate.dump
Get-FileHash -Algorithm SHA256 ./matchmate.dump
```

Khôi phục vào database mới để kiểm tra.

```powershell
docker compose cp ./matchmate.dump postgres:/tmp/restore.dump
docker compose exec -T postgres sh -c 'createdb -U "$POSTGRES_USER" -T template0 matchmate_restore'
docker compose exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" --dbname=matchmate_restore --single-transaction --exit-on-error --no-owner --no-privileges /tmp/restore.dump'
```

Sau restore, đối chiếu số bản ghi và dữ liệu, schema Alembic, khóa ngoại, index unique, timestamp và sequence. Trên stack thử nghiệm riêng, đổi URL sang database restore, tạo lại API và chạy demo HTTPS. Các phép đo backup/restore và diễn tập mất DB trước đây nằm trong [bàn giao Member 2](Implementation/phase4-member2.md).

## Hiệu năng

[Báo cáo Kaggle ngày 10/12](../result/bao-cao-benchmark-postgresql.md) so sánh Phase 1 SQLite với bản PostgreSQL. Các số liệu này thuộc commit và môi trường ghi trong báo cáo.

Kế hoạch gốc yêu cầu ba bản A/B/C và các bài đo bổ sung. Leader đã chốt phạm vi bàn giao A/C ngày 11/12 và ghi rõ giới hạn trong báo cáo. Biến thể B và phần ma trận còn thiếu là công việc mở rộng sau này. Thay đổi Compose và tài liệu bàn giao không tạo ra số đo mới.

Runner `scripts/run_kaggle_load_test.sh` cũ phục vụ hồi quy SQLite. Kết quả và log mới được lưu dưới `artifacts/`, Git bỏ qua.

## Luân chuyển khóa JWT và audit thao tác ghi

### Luân chuyển khóa JWT

- Backend hiện dùng một khóa HS256 qua `JWT_SECRET_KEY`. Lưu khóa trong kho bí mật của môi trường triển khai hoặc file `.env` cục bộ được giới hạn quyền đọc. Truyền khóa khi khởi động API. Giữ khóa, mật khẩu PostgreSQL và khóa TLS ngoài build context được đóng gói, tham số build và log.
- Với stack một API, lên lịch đổi khóa để người dùng đăng nhập lại. Khi nghi khóa bị lộ, thay khóa ngay. Thành viên 1 xác nhận hành vi token và Thành viên 2 cập nhật secret rồi tạo lại API bằng cùng digest image. Với Compose chính, chạy `up -d --wait --no-build --no-deps --force-recreate api`. Chờ `/ready` đạt, xác nhận JWT cũ nhận `401`, đăng nhập lại và dùng JWT mới gọi tuyến được bảo vệ. Khi quay lui image, tiếp tục dùng khóa mới.
- Nếu cần đổi khóa theo lịch mà phiên đăng nhập vẫn hoạt động, phương án cần duyệt là triển khai bộ xác minh nhiều khóa có `kid` trước khi ký bằng khóa mới. Giữ khóa cũ trong bộ xác minh đến khi token cuối cùng ký bằng khóa đó hết hạn theo TTL đã cấu hình. Thu hồi ngay khóa bị lộ, kể cả trong thời gian chuyển tiếp.

### Chính sách audit thao tác ghi

- Phạm vi gồm tạo tài khoản, tạo hoặc hủy kèo, xin tham gia, duyệt, từ chối, rút lượt và tạo hoặc thay thế yêu cầu Matching. Ghi thời điểm UTC, mã tương quan, ID nội bộ của actor đã xác thực nếu có, loại và ID tài nguyên, hành động và kết quả.
- Ghi thành công sau khi commit. Phân biệt từ chối, rollback và kết quả commit chưa xác định. Khi triển khai audit bền vững, lưu sự kiện thành công trong cùng giao dịch với thao tác ghi để có thể đối chiếu với dữ liệu đã commit. Loại mật khẩu, hash mật khẩu, JWT, khóa ký, DSN, header Authorization, nội dung hoặc query thô và chi tiết SQL khỏi sự kiện audit. Dùng mã tương quan để nối audit với log HTTP.
- Theo phạm vi bàn giao đã thống nhất, audit được giữ ở mức đề xuất phát triển tiếp. Phương án dự kiến là lưu 30 ngày trong kho ghi bổ sung, giới hạn quyền đọc cho người vận hành và cho phép gia hạn khi điều tra sự cố. Thành viên 1 phụ trách ngữ nghĩa hành động và kết quả, Thành viên 2 phụ trách lưu trữ, quyền đọc và retention, Thành viên 3 phụ trách che dữ liệu và đối chiếu với log ingress. Stack hiện có log HTTP theo mã tương quan. Kho audit bền vững và API tra cứu sẽ được triển khai khi nhóm mở rộng phạm vi. Chi phí ghi audit chưa nằm trong benchmark hiện tại.

CI kiểm tra cấu hình và các lớp của image ứng viên trước khi chạy HTTPS smoke test. Kiểm tra log dùng thông tin đăng nhập và JWT tổng hợp. [Kiểm tra image](../scripts/check_image_credentials.py) · [Smoke test ingress](../scripts/check_ingress.py) · [Yêu cầu bảo mật và vận hành](Architecture_Phase2/de-xuat-kien-truc.md#5-bảo-mật-và-vận-hành)
