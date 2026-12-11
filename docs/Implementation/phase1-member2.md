# Phase 1 · Thành viên 2 · Lưu trữ, triển khai và khôi phục

> Các lệnh Compose mang tên phase/member trong tài liệu này ghi cấu hình lịch sử. Luồng chạy hiện tại dùng một [compose.yaml](../../compose.yaml), xem [hướng dẫn vận hành](../cai-dat-va-tai.md).

Ngày lập: **19/11/2026**. Phạm vi: giai đoạn 1 trong
[kế hoạch](../Architecture_Phase2/kehoachtrienkhai-VN.md).
Commit khảo sát: `9046444e0a420da3f205c99a39c9641512dcb57b`.

Đã đọc [bàn giao Member 1](phase1-member1.md),
[báo cáo Member 1](phase1-member1.md#6-hiện-trạng-và-hợp-đồng-tại-mốc-phase-1),
[hợp đồng Member 3](phase1-member3.md) và code hiện tại.
Đây là phản hồi và cam kết triển khai **từ phía Member 2**. Không thay mặt Member 1/3
xác nhận đồng thuận, không coi adapter PostgreSQL/migration đã được triển khai.
Các thay đổi runtime thuộc giai đoạn 2–3; giai đoạn này chuẩn bị hợp đồng,
dữ liệu đầu vào và môi trường. Kết quả thực thi được ghi ở cuối tài liệu.

## 1. Khảo sát persistence hiện tại và việc cần chuyển

### `app/db/session.py`

- `create_db_engine()` luôn truyền `check_same_thread=False`, cài listener nhận
  `sqlite3.Connection` và chạy `PRAGMA foreign_keys`, `PRAGMA busy_timeout`.
  Vì vậy chưa dùng được với PostgreSQL chỉ bằng cách đổi URL.
- Tách cấu hình theo dialect. PostgreSQL dự kiến dùng driver psycopg 3,
  URL `postgresql+psycopg://...`, không chạy PRAGMA/check_same_thread.
- Session factory hiện `autoflush=False`, `expire_on_commit=False`.
  Giữ repository flush chủ động; không dựa vào ORM cache để đọc lại sau khóa.
- Chưa có giới hạn pool/statement/lock dành cho PostgreSQL.

### `app/db/types.py`

- `UTCDateTimeText` lưu chuỗi 27 ký tự, định dạng
  `%Y-%m-%dT%H:%M:%S.%fZ`; giá trị trả về là datetime UTC aware.
- PostgreSQL dùng `TIMESTAMP WITH TIME ZONE` qua adapter theo dialect;
  SQLite tiếp tục giữ định dạng cũ. Parse nguồn bằng `from_db_utc()`, giữ microsecond,
  chuẩn hóa UTC khi trả về; từ chối datetime naive theo quy tắc domain hiện có.
- Kiểm round-trip và hai lịch nối tiếp; không dựa vào timezone hiển thị của DB
  để thay đổi ý nghĩa thời gian API.

### `app/db/models.py`

- Có năm bảng: `venues`, `users`, `sessions`, `participations`, `matching_requests`.
- `venues.is_active` là Boolean nhưng CHECK `is_active IN (0, 1)` riêng SQLite.
  PostgreSQL giữ Boolean/NOT NULL, bỏ CHECK số nguyên này theo dialect.
- `uq_participations_active`: unique `(user_id, session_id)` với predicate
  `status IN ('PENDING', 'ACCEPTED')`.
- `uq_matching_requests_active_user`: unique `user_id` với predicate
  `status = 'ACTIVE'` (bao gồm yêu cầu quá giờ chưa đóng).
- Hai index hiện chỉ có `sqlite_where`; phải có `postgresql_where` tương đương.
  Nếu bỏ predicate, lịch sử nhiều lượt/request của cùng user sẽ không nhập được.
- Giữ các CHECK enum, rank 1..19, thời gian, phí và trạng thái đóng/hủy;
  giữ FK và không thêm cascade xóa lịch sử. Dữ liệu gender UNSPECIFIED vẫn hợp lệ ở users.
- ID Integer phải giữ nguyên khi nhập; đồng bộ sequence theo `MAX(id)` rồi thử
  INSERT không truyền ID. Bảng rỗng phải dùng trạng thái sequence chưa được gọi
  (`setval(..., 1, false)`), bảng có dữ liệu dùng max ID với `is_called=true`.
- Unique email hiện có phải tiếp tục phân xử đăng ký đồng thời.
  Sức chứa và lịch chồng là invariant liên bảng, không được tuyên bố các unique
  index trên tự bảo vệ được chúng.

### `app/db/unit_of_work.py` và `errors.py`

- UoW hiện bắt đầu bằng `BEGIN IMMEDIATE`/`BEGIN`, rollback khi thoát,
  chặn lồng UoW, truy cập ngoài phạm vi và truy cập sau commit.
- `is_database_busy()` chỉ nhận `sqlite_errorcode`; chưa nhận SQLSTATE PostgreSQL.
- `SqlAlchemyMatchingRequestWriter` nhận session provider và không commit riêng;
  giữ bảo đảm này khi Member 3 chuyển adapter về module Matching.
- Chưa có migration versioned. `scripts/seed.py` dùng `create_all()` cho demo,
  không thay thế migration. Giai đoạn 2 bổ sung Alembic; không chạy seed để nâng schema.

## 2. Xác nhận phía Member 2 về hợp đồng dùng chung

### UoW và quyền sở hữu transaction

Chấp nhận giữ `write()`, `read()`, `commit()` theo đề nghị Member 1/3:

- Mỗi command có UoW riêng; use case mở và commit đúng một lần.
- Repository, profile reader, Catalog reader, locks và Matching writer nhận
  `lambda: uow.session`; dùng cùng Session/connection/transaction của lệnh.
- Không auto-commit khi thoát, không commit trong repository/locks/writer,
  không mở UoW lồng. Ngoại lệ hoặc thiếu commit rollback toàn bộ.
- Lỗi commit phải truyền ra, không trả DTO thành công; không truy cập session sau commit.
- SQLite tiếp tục `BEGIN IMMEDIATE` cho ghi. PostgreSQL `write()` dùng
  READ COMMITTED và khóa hàng; không phát `BEGIN IMMEDIATE`.
- Member 1 sở hữu định nghĩa port và sửa docstring đang ghi cứng SQLite;
  Member 2 triển khai adapter ở giai đoạn 2. Không sửa port chung trong bàn giao này.

### Port khóa

Member 2 chấp nhận chữ ký Member 1 đề xuất trong `app/domain/ports.py`:

```python
class TransactionLocks(Protocol):
    def lock_session(self, session_id: int) -> bool: ...
    def lock_user(self, user_id: int) -> bool: ...
```

- Chỉ gọi trong UoW ghi đang hoạt động. True: hàng tồn tại, giữ khóa đến cuối
  transaction. False: không tìm thấy hàng; use case quyết định lỗi HTTP/nghiệp vụ.
- Adapter PostgreSQL dùng SELECT ID ... FOR UPDATE trên connection hiện tại.
  SQLite kiểm tồn tại sau khi UoW lấy khóa ghi. Không commit/đọc đồng hồ trong adapter khóa.
- Quy tắc: session tồn tại theo ID tăng dần → user theo ID tăng dần → participation
  → matching. Tạo kèo khóa host trước khi thêm session mới; tạo Matching chỉ khóa user.
  Không lấy khóa session đã tồn tại sau khi giữ khóa user.
- Member 1 điều khiển thứ tự khóa Sessions; Member 3 dùng cùng khóa user khi tạo
  Matching. Member 2 cung cấp primitive, không chuyển luật nghiệp vụ vào SQL adapter.
- Đọc lại bằng truy vấn mới sau khóa; nếu lấy ORM entity dùng `populate_existing=True`
  hoặc refresh tường minh. SELECT ID để lấy khóa không tự làm mới entity đã cache.
  Sau khóa use case đọc lại Clock, trạng thái, số chỗ và lịch trước khi quyết định.

### Snapshot đọc

Chọn `read()` PostgreSQL là **REPEATABLE READ, READ ONLY** cho toàn phạm vi,
thiết lập trước SELECT đầu tiên; SQLite giữ BEGIN tường minh hiện tại.
Như vậy count + page và các phần chi tiết dùng cùng snapshot. Snapshot PostgreSQL
được thiết lập ở truy vấn đầu tiên, không phải cam kết dữ liệu mới nhất lúc trả response.
`write()` vẫn READ COMMITTED để truy vấn sau khi chờ khóa thấy dữ liệu vừa commit.
Không dùng `read()` cho command; không khóa FOR UPDATE trong transaction read-only.

### Timeout, lỗi và retry (quyết định triển khai từ phía Member 2)

Thông số khởi điểm để kiểm thử, chưa phải cấu hình đã đo tối ưu:
pool_size=5, max_overflow=0, pool_timeout=5 giây; connect_timeout=5 giây;
lock_timeout=5 giây; statement_timeout=15 giây. Với N worker, tổng pool API tối đa
là N×5, phải tính thêm migration/monitor/test và giới hạn kết nối DB.

- SQLite BUSY và PostgreSQL SQLSTATE `55P03` (lock timeout/unavailable): rollback,
  `503 DATABASE_BUSY`, `Retry-After: 1` như contract hiện tại.
- Pool checkout timeout: `503 DATABASE_BUSY`, `Retry-After: 1`; bắt riêng
  `sqlalchemy.exc.TimeoutError`, không chỉ DBAPIError.
- `40P01` (deadlock), `40001` (serialization failure): rollback toàn lệnh,
  trả `503 DATABASE_BUSY`, `Retry-After: 1`; giai đoạn đầu không tự retry command.
- `57014` do statement timeout: rollback, dự kiến `503 DATABASE_TIMEOUT`.
  Không gán mọi `57014` thành lock timeout; driver có thể báo cùng mã khi query bị hủy.
- Lỗi kết nối (class 08/driver OperationalError do mất kết nối): dự kiến
  `503 DATABASE_UNAVAILABLE`. Mất kết nối lúc commit có thể chưa biết commit thành
  công hay chưa: không tự replay, không tuyên bố chắc chắn đã rollback trên server.
- Unique/FK/CHECK không đổi thành DATABASE_BUSY. Chỉ map unique constraint đã biết
  sang lỗi nghiệp vụ; lỗi toàn vẹn bất ngờ giữ ở error handler, không lộ SQL/credentials.
- `DATABASE_TIMEOUT`/`DATABASE_UNAVAILABLE` là mã **đề xuất bổ sung**, Member 1 cần
  xác nhận error contract trước tích hợp; chưa tồn tại trong runtime hiện tại.

Nhận diện SQLSTATE từ driver (`sqlstate` của psycopg 3), không so text thông báo.
Các giá trị timeout trên không cộng thành cam kết deadline HTTP; proxy/backend
phải phối hợp deadline với Member 3 ở giai đoạn 3.

## 3. Dữ liệu SQLite để chuyển thử

Script [prepare_member2_phase1.py](../../scripts/prepare_member2_phase1.py) tạo
DB **tổng hợp**, không đọc/sao chép dữ liệu người dùng thật và không thay `app.db`.
Vì workspace không có bản DB nghiệp vụ được cung cấp, đây là bộ dữ liệu kiểm tra
đặc trưng lịch sử, không phải bằng chứng đã nhập dữ liệu production.

```powershell
.venv/Scripts/python.exe -m scripts.prepare_member2_phase1
```

Đầu ra nằm trong `artifacts/member2-phase1/` (đã gitignore):
`migration-source.db` và `migration-source.manifest.json`. Script từ chối ghi đè;
chạy lại với `--output artifacts/member2-phase1-run2` để giữ bằng chứng cũ.

Số lượng dự kiến: venues=1, users=3, sessions=1, participations=4,
matching_requests=3. ID cố định, không liên tiếp để phát hiện lỗi reset sequence:
max ID lần lượt 10/40/50/90/120. Các điểm kiểm tra:

- Session 50 có host 20 ACCEPTED và player 30 ACCEPTED; chưa vượt sức chứa đôi.
- Cùng player/session còn lượt REJECTED 70, CANCELLED 80 và ACCEPTED 90:
  nhập thành công chỉ khi unique index giữ đúng predicate.
- User 40 có Matching 100 CLOSED/REPLACED, 110 CLOSED/CONFIRMED,
  120 ACTIVE; vẫn giữ hồ sơ UNSPECIFIED để kiểm tương thích dữ liệu cũ.
- Timestamp chuẩn `2030-11-01T10:00:00.123456Z`, giữ microsecond và UTC.
- Giữ snapshot phí 60000/40000, giới tính MALE/FEMALE; không tạo hash đăng nhập thật.
- Script kiểm `PRAGMA foreign_key_check`, `PRAGMA integrity_check` trước ghi manifest.

Giai đoạn 2 nhập venues + users → sessions → participations + matching_requests;
so counts/ID/trạng thái/timestamp với manifest, kiểm predicate thực trong catalog
PostgreSQL, điều chỉnh sequence rồi thử INSERT trên DB thử nghiệm.

## 4. PostgreSQL cục bộ và cách cấp fixture

[compose.phase1-member2.yaml](https://github.com/ncmanh-uet/matchmate-backend/blob/7482d98/compose.phase1-member2.yaml) là stack DB
độc lập với Compose SQLite hiện tại. PostgreSQL 17, cổng loopback 55432,
volume riêng; mật khẩu lấy từ môi trường và không ghi vào Git.

```powershell
$env:MEMBER2_POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
docker compose -f compose.phase1-member2.yaml config --quiet
docker compose -f compose.phase1-member2.yaml up -d --wait postgres
docker compose -f compose.phase1-member2.yaml exec -T postgres psql -U matchmate -d matchmate_phase1 -c 'SELECT version(), current_database(), current_setting(''TimeZone'');'
```

Giữ mật khẩu cục bộ cho lần chạy sau: thay env không đổi mật khẩu role trong
volume đã khởi tạo. Không cấu hình API hiện tại trỏ DB này khi adapter chưa hỗ trợ.
Image `postgres:17` là lựa chọn dev; giai đoạn phát hành phải ghi lại digest thực.

Fixture PostgreSQL giai đoạn 2–3 sẽ dùng DB test riêng, migrate schema trước test;
không dùng một outer transaction bao cả test cạnh tranh. A/B mở connection vật lý
khác nhau tới cùng DB (kiểm `pg_backend_pid()` khác nhau), mỗi tác vụ UoW riêng.
Dùng Event/Barrier để A giữ khóa trước khi B thử; timeout test phải lớn hơn lock
timeout; kiểm kết quả cuối bằng connection C sau khi A/B kết thúc. Không suy luận
tính đúng từ sleep hoặc test trên SQLite.

Các ca bàn giao: tồn tại/không tồn tại; B chờ A rồi thấy trạng thái commit mới;
timeout; nhả khóa sau commit/rollback; lỗi flush/commit; đọc lại không stale;
REPEATABLE READ giữ count/page; writer và participation rollback cùng nhau.
Các race nghiệp vụ do Member 1/3 chủ trì, Member 2 hỗ trợ fixture/adapter.

## 5. Phác thảo triển khai và khôi phục

Topology đích: Internet → reverse proxy HTTPS → API → PostgreSQL.
Chỉ proxy publish cổng. Proxy/API chia sẻ mạng ingress nội bộ; API/migrate/DB
chia sẻ mạng DB private; metrics không publish ra Internet.

- Member 3 cung cấp proxy/TLS/rate limit và request metrics; Member 2 cung cấp
  Compose, DB, readiness, DB telemetry. Backend Member 1 giữ JWT/object authorization.
- Tác vụ `migrate` chạy một lần từ cùng image phát hành, `alembic upgrade head`,
  đợi DB healthy; API phụ thuộc migrate hoàn tất thành công. Không để mỗi worker
  tự migrate. Migration lỗi chặn release. Đây là phác thảo, chưa có service migrate.
- `/health` giữ liveness; readiness dùng SELECT 1 với timeout ngắn, lỗi DB làm
  ngừng nhận traffic, không liên tục restart API chỉ vì DB đang mất kết nối.
- Không cần Redis/Kafka/Kubernetes cho giai đoạn này.

Backup demo đã được người dùng chốt ngày **19/11/2026**: app/DB chạy trên
**máy Member 1**, backup lưu trên **máy Member 2**, do **Member 2 quản lý**.
Thư mục đích tính từ gốc dự án trên máy Member 2 là
`artifacts/backups/<release-commit>/<UTC timestamp>/`, không ghi ký tự ổ đĩa.
`artifacts/` trên máy Member 1 chỉ là staging; bản trên máy Member 2 sau khi truyền
và kiểm checksum mới là backup off-host. Đã chọn đích lưu, chưa cấu hình kênh
truyền hoặc có bằng chứng backup/restore; chi tiết ở
[hồ sơ backup](#2-đích-backup-đã-chốt).
Dump PostgreSQL dạng custom bằng `pg_dump -Fc`, checksum, lưu quyền truy cập hạn chế;
khôi phục bằng `pg_restore` vào DB thứ hai, không ghi đè DB nguồn/backup.
SQLite đang ghi phải dùng SQLite backup API hoặc dừng ghi khi chụp, không copy
mỗi file `.db` và bỏ qua WAL. Fixture tổng hợp đã đóng connection khi bàn giao.

Mục tiêu diễn tập: phát hiện DB mất kết nối ≤30 giây; API phục hồi ≤60 giây sau
khi DB khỏe; RTO ≤30 phút; RPO ≤24 giờ khi backup thành công hằng ngày. Đo từ mốc
sự cố đến khi smoke test dữ liệu/nghiệp vụ đạt, không chỉ thời gian chạy restore.
Quay lui image chỉ khi schema tương thích; sau khi PostgreSQL nhận ghi mới,
không quay về SQLite cũ bằng cách đổi URL vì sẽ mất các ghi mới.

## 6. Tình trạng bàn giao và việc còn phụ thuộc

- [x] Khảo sát bốn file persistence, lỗi DB và writer; ghi khác biệt theo dialect.
- [x] Phản hồi phía Member 2 cho UoW/locks/snapshot, thứ tự khóa và cách test connection.
- [x] Chuẩn bị script nguồn SQLite tổng hợp, manifest và Compose PostgreSQL riêng.
- [x] Tạo dữ liệu SQLite và xác minh PostgreSQL cục bộ healthy (bằng chứng ở phần 8).
- [x] Phác thảo migration một lần, mạng private, backup off-host và mục tiêu khôi phục.
- [x] Member 1 ghi nhận phản hồi Member 2 ở `a5402b4`; Member 2 đối chiếu lại ở phần 9.
- [x] Đối chiếu Member 3 tại `6ba6c60` và Member 1 tại `7c9a400`; bổ sung phương án
  cho cancellation, projection sân và hồ sơ thiếu ở phần 10.
- [x] Member 1 xác nhận năm nhóm hợp đồng tại `40f0ee3`, được giữ trong `e9c696e`;
  Member 3 đã xác nhận phần giao tiếp tại `89978d6`. Trạng thái mới ở mục 11.
- [ ] Công bố port/error handler/wiring và triển khai adapter: giai đoạn 2–3;
  không đồng nhất xác nhận thiết kế với code đã tồn tại.
- [ ] Adapter PostgreSQL, Alembic/import và fixture cạnh tranh: giai đoạn 2–3.
- [ ] Chạy migration/import thật, restore và đo phục hồi: chưa có bằng chứng ở Phase 1.

Không sửa checkbox trong docs của Member 1/3 thay cho xác nhận của họ.
Không gửi thông điệp tới thành viên khác. Member 1 đã sửa link báo cáo về cùng
thư mục implementation ở commit `a5402b4`.

## 7. Liên hệ học liệu

- Persistence Layer trang 2–4, 6–9: boundary, Repository/UoW, Data Mapper, migration
  → phần 1–3 và hợp đồng transaction của Member 2.
- Kiểu kiến trúc trang 3–7; Designing Architecture trang 27–29: hướng phụ thuộc,
  giao diện giữa lớp → SQL/khóa nằm ở adapter, use case gọi port.
- Docker trang 2–8: container/Dockerfile/CI → môi trường DB và release có thể tái lập.
- Quality Attributes trang 7–19, 24: phát hiện/phục hồi, deployability, performance
  → readiness, backup/restore, rollout và số đo pool/lock/transaction.
- CQRS là phần phối hợp: hỗ trợ snapshot đọc nhất quán cho query của Member 1/3,
  không xây read replica hay database đọc riêng.

Khóa PostgreSQL, SQLSTATE, sequence và TIMESTAMPTZ là chi tiết cần tài liệu bổ sung:
[Transaction isolation](https://www.postgresql.org/docs/17/transaction-iso.html),
[Explicit locking](https://www.postgresql.org/docs/17/explicit-locking.html),
[Error codes](https://www.postgresql.org/docs/17/errcodes-appendix.html).
Không coi các kỹ thuật này là nội dung đã được slide hướng dẫn đầy đủ.

## 8. Kết quả thực thi ngày 19/11/2026

Môi trường: Windows, Python 3.14, SQLAlchemy 2.1.4 theo constraints của repo;
Docker Engine 29.8.0. Đã cài `requirements-dev.txt` vào `.venv`.

### PostgreSQL cục bộ

- `docker compose ... config --quiet`: thành công.
- `docker compose ... up -d --wait postgres`: container healthy.
- Server thực tế: PostgreSQL **17.11**, database `matchmate_phase1`, timezone UTC;
  `SHOW lock_timeout` = 5s, `SHOW statement_timeout` = 15s.
- Image đã chạy:
  `postgres@sha256:b8faeff7712663c2773a190181e1246e37e364b887611c04658c28b44e2408fe`.
- Container `matchmate-member2-phase1-postgres-1` được giữ chạy để tiếp tục giai đoạn 2;
  chỉ bind `127.0.0.1:55432`. Chưa có schema nghiệp vụ/migration trong DB này.
- Mật khẩu demo ngẫu nhiên lưu cục bộ ở
  `artifacts/member2-phase1/postgres.env` (gitignored), không chép vào tài liệu.
  Dùng lại đúng file này cho stack đã khởi tạo:

```powershell
docker compose --env-file artifacts/member2-phase1/postgres.env -f compose.phase1-member2.yaml ps
docker compose --env-file artifacts/member2-phase1/postgres.env -f compose.phase1-member2.yaml exec -T postgres psql -U matchmate -d matchmate_phase1
# Dừng khi không dùng; giữ volume và dữ liệu:
docker compose --env-file artifacts/member2-phase1/postgres.env -f compose.phase1-member2.yaml stop
```

### SQLite và kiểm thử

- Đã chạy script tạo DB nguồn: counts users=3, venues=1, sessions=1,
  participations=4, matching_requests=3; max ID và timestamp đúng phần 3.
- `foreign_key_check` và `integrity_check`: đạt.
- Hai test mới tại
  [test_member2_phase1_fixture.py](../../tests/foundation/test_member2_phase1_fixture.py):
  **2 passed**. Kiểm lịch sử cùng user/session vẫn tồn tại, active trùng bị từ chối
  ở cả hai partial unique index, và không ghi đè bằng chứng cũ.
- Ruff check hai file Python mới: đạt; đã format bằng Ruff.
- Kiểm nền tảng + kiến trúc:

```powershell
$env:PYTHONUTF8 = '1'
.venv/Scripts/python.exe -m pytest tests/foundation tests/test_architecture.py -q
```

Kết quả lần bàn giao đầu: **72 passed, 1 failed**, một cảnh báo deprecation của Starlette/AnyIO.
Test cũ `test_runtime_engine_uses_explicit_test_database` tại
`tests/foundation/test_session.py:58` so sánh nguyên chuỗi URL: SQLAlchemy biểu diễn
đường dẫn Windows bằng percent-encoding, khác chuỗi backslash đầu vào; timeout vẫn
đúng 1200. Assertion đã được sửa trong lượt đối chiếu cập nhật ở phần 9.
Lần chạy thiếu `PYTHONUTF8=1` còn lỗi đọc file tiếng Việt ở test kiến trúc; dùng UTF-8
thì test kiến trúc đạt. Không tuyên bố toàn bộ regression suite đã xanh.

Đã chạy `git diff --check`: đạt. Chưa chạy toàn bộ suite/API, PostgreSQL concurrency,
import/migration hay restore; các kết quả SQLite trên không thay bằng chứng PostgreSQL.

## 9. Đối chiếu cập nhật Member 1 tại `a5402b4`

Đã đọc toàn bộ bản cập nhật `phase1-member1.md` ngày 19/11/2026. Bản cập nhật
**ghi nhận** các đề nghị của Member 2/3; vẫn để mở xác nhận của chủ sở hữu contract.
Phần này cung cấp phương án đủ cụ thể để triển khai, tách việc chọn thiết kế khỏi
việc chứng minh runtime. Không đánh dấu thay xác nhận của Member 1/3.

### 9.1. Các điểm không còn khác biệt từ phía Member 2

Member 2 xác nhận giữ nguyên phần 2: use case sở hữu UoW; locks/reader/writer chung
transaction; port khóa trả bool; session trước user; đọc mới và Clock sau khóa;
read REPEATABLE READ READ ONLY, write READ COMMITTED; timeout/pool như đã nêu;
không tự retry command. Nội dung cập nhật của Member 1 không mâu thuẫn các lựa chọn này.

Member 1 công bố `TransactionLocks` ở `app/domain/ports.py`; Member 2 dự kiến đặt
adapter tại `app/db/transaction_locks.py`, nhận `Callable[[], Session]` giống writer
hiện tại. Đây là vị trí đã chọn từ phía Member 2 để chuẩn bị giai đoạn 2, chưa có file
adapter và chưa có SQL khóa trong service. Các kiểm thử PostgreSQL ở phần 4 vẫn là
điều kiện tích hợp, không phải phần thiếu xác nhận hợp đồng.

### 9.2. Error contract gửi Member 1 để công bố

Giữ envelope `make_error_response()` hiện tại:
`error = {code, message, details, request_id}` và header `X-Request-ID`.
Đề nghị Member 1 công bố hai exception thuần Python trong `app/domain/errors.py`:
`DatabaseTimeoutError` và `DatabaseUnavailableError`; Member 2 nhận diện lỗi driver
ở infrastructure, không đưa SQLSTATE/SQLAlchemy vào domain hoặc service.
Member 1 đăng ký handler trong `app/api/error_handlers.py` với phản hồi chính xác:

- `DatabaseBusyError`: HTTP 503, `DATABASE_BUSY`, message hiện tại
  `Hệ thống đang bận, vui lòng thử lại`, `details={}`, `Retry-After: 1`.
- `DatabaseTimeoutError`: HTTP 503, `DATABASE_TIMEOUT`, message
  `Thao tác dữ liệu vượt quá thời gian cho phép`, `details={}`;
  không thêm Retry-After mặc định để tránh khuyến khích retry command chưa có idempotency.
- `DatabaseUnavailableError`: HTTP 503, `DATABASE_UNAVAILABLE`, message
  `Không thể kết nối cơ sở dữ liệu`, `details={}` khi lỗi xảy ra trước commit.
  Trường hợp mất kết nối **trong commit**, exception nhận `outcome_unknown=True`;
  handler trả `details={"outcome": "unknown"}` và message
  `Chưa xác định được kết quả thao tác dữ liệu`.
  Không thêm Retry-After và không tự replay trong cả hai trường hợp unavailable.

Không thêm trường outcome vào response thành công hoặc các lỗi khác. Client gặp
outcome unknown phải đối chiếu trạng thái tài nguyên; chưa có API idempotency thì
không tự gửi lại lệnh tạo. Busy có Retry-After giữ tương thích hiện hành, không có
nghĩa adapter sẽ retry tự động.

Tiêu chí test chung trước tích hợp: status/code/message/header đúng; cùng envelope
và request_id; không lộ SQL, connection URL/password; timeout/flush lỗi xác minh
rollback bằng connection khác. Commit-unknown phải được test riêng và không khẳng
định mutation chưa xảy ra. `57014` là query cancellation: chỉ gán nguyên nhân
statement timeout khi có ngữ cảnh xác định; không so text driver, không đổi thành
DATABASE_BUSY. Nếu không phân biệt được nguồn hủy, chỉ công bố lỗi thực thi bị hủy,
không ghi log/metrics như đã chứng minh lock timeout.

Đây là bản đề nghị cuối từ Member 2; các mã mới vẫn chưa được Member 1 xác nhận
hay triển khai. Các mã HTTP/nghiệp vụ hiện có không đổi trong lượt sửa tài liệu này.

### 9.3. Projection hồ sơ ứng viên: phương án tránh N+1

Member 2 đề nghị Member 1/3 dùng bước đọc theo lô trước khi cần tối ưu join:
Identity công bố thêm port ở `app/features/auth/contracts.py`:

```python
class PlayerProfilesReader(Protocol):
    def get_by_ids(self, user_ids: list[int]) -> dict[int, PlayerProfile]: ...
```

- `PlayerProfile` dùng đúng bốn trường và enum Member 3 đề xuất. Thiếu ID thì
  không có key trong kết quả; danh sách rỗng trả `{}` không truy vấn. Loại ID trùng.
- Query Matching lấy request/candidate ID theo thứ tự `(created_at, id)`, rồi đọc
  profile theo lô trong **cùng UoW**, dựng DTO theo thứ tự candidate ban đầu.
  Không lấy thứ tự của dict/SQL IN làm thứ tự xếp ứng viên.
- Identity chỉ SELECT id/display_name/skill_level/gender, không SELECT nguyên
  UserModel rồi truyền ra ngoài; trả DTO, giữ UNSPECIFIED, dùng skill_to_rank khi
  chuyển sang PlayerSummary. Matching xử lý hồ sơ thiếu bằng luật hiện hành,
  không tự thay đổi ý nghĩa suggestion.
- Adapter do Identity sở hữu; composition root inject qua port, Matching không
  import adapter nội bộ Auth. Với tập ID lớn được chia batch có giới hạn tham số;
  số query theo số batch, không gọi get_by_id cho từng người.
- Đây là phương án batch thay thế join xuyên module cho hồ sơ. Nếu đo cho thấy
  cần join trực tiếp, Identity phải công bố projection đọc với bốn cột trên trước;
  không tự cấp quyền SELECT credential hoặc thay pagination/total của Discovery.

Member 1/3 sở hữu quyết định công bố port này. Member 2 xác nhận hỗ trợ adapter,
kiểu dữ liệu và transaction; không tự tạo port Identity thay Member 1 trong Phase 1.

### 9.4. Catalog, vị trí writer và wiring

Member 2 không có yêu cầu thay `VenueStatusReader.is_active() -> bool | None` tại
`app/features/catalog/contracts.py`. Reader được inject với session provider
của UoW bên gọi; False/None giữ ý nghĩa Member 1/3 đã ghi.

Đề nghị vị trí đích cụ thể của writer là
`app/features/matching/infrastructure/matching_request_writer.py`, lớp
`SqlAlchemyMatchingRequestWriter`, giữ port ở `app/domain/ports.py`.
Member 3 tạo package và chuyển adapter; composition root của Member 1 import/lắp
implementation, Sessions service chỉ import port. Member 2 hỗ trợ SQL/dialect,
không tạo bản writer thứ hai ở `app/db` hoặc sửa hành vi CONFIRMED/REPLACED.
Adapter cũ chỉ xóa sau khi mọi wiring/test chuyển sang đường dẫn mới. Vị trí này
là đề nghị để Member 1/3 chốt, chưa phải file đã tồn tại.

### 9.5. Timeout với ingress: đề nghị cho giai đoạn 3

Các timeout 5/15 giây giới hạn từng thao tác DB, không giới hạn tổng request.
Không lấy phép cộng chúng làm bằng chứng request luôn kết thúc đúng hạn.
Member 2 đề nghị proxy upstream response timeout ban đầu 30 giây cho demo đồng bộ;
Member 3 công bố cấu hình thực, đo riêng Matching và xác nhận phù hợp workload.
Nếu proxy trả 504/ngắt kết nối, command trong backend có thể vẫn commit; không tự
retry, không suy luận timeout HTTP đồng nghĩa rollback. Chỉ áp deadline toàn command
khi đã thiết kế cancellation/kiểm kết quả rõ ràng. Chưa bật retry upstream cho POST.

### 9.6. Đã xử lý điều kiện kiểm thử trên Windows

- `test_runtime_engine_uses_explicit_test_database`: subprocess trả
  `engine.url.database`, so với đường dẫn file dự kiến và vẫn kiểm timeout=1200.
  Kiểm đúng DB đích, không phụ thuộc percent-encoding của chuỗi URL.
- Test kiến trúc đọc source bằng UTF-8 tường minh, không phụ thuộc codepage Windows.
  Không thay luật import hoặc bỏ qua test.
- Ruff check hai file test sửa: đạt.
- Chạy lại `.venv/Scripts/python.exe -m pytest tests/foundation tests/test_architecture.py -q`
  **không cần đặt PYTHONUTF8**: **73 passed**, 1 cảnh báo deprecation Starlette/AnyIO.
  Đây là suite chọn lọc, chưa phải toàn bộ test của dự án.

### 9.7. Phần còn phải được chủ sở hữu xác nhận tại thời điểm `abfc916`

Phía Member 2 đã có chữ ký, bảo đảm, đường dẫn dự kiến và tiêu chí kiểm chứng cho
các phụ thuộc đang mở. Còn Member 1 công bố port/error handler; Member 1/3 chọn
projection/vị trí writer; Member 3 xác nhận timeout ingress. Đây là quyết định
thuộc chủ sở hữu tương ứng, không tự chuyển thành đồng thuận toàn nhóm bằng việc
sửa checkbox. Adapter/migration/concurrency vẫn triển khai theo giai đoạn 2–3;
không cần đợi phần 9 được coi là bằng chứng runtime mới bắt đầu phần adapter độc lập.

## 10. Đối chiếu `7c9a400` của Member 1 và `6ba6c60` của Member 3

Ngày đối chiếu: **19/11/2026**. Phần này cập nhật trạng thái phần 9, không thay
các bằng chứng chạy test trước đó bằng kết quả chạy mới. Hai commit trên chỉ sửa
tài liệu, chưa công bố port/exception/adapter trong mã nguồn.

### 10.1. Những lựa chọn Member 2 và 3 đã cùng chấp nhận

Đã đọc xác nhận mục 9 của Member 3 và phần tổng hợp/checklist mới của Member 1:

- UoW/khóa: session provider dùng chung, bool tồn tại/đã khóa, thứ tự khóa và
  vị trí adapter `app/db/transaction_locks.py`.
- Snapshot: read REPEATABLE READ READ ONLY, write READ COMMITTED; không dùng
  read-only để khóa/ghi và không coi snapshot là dữ liệu mới nhất lúc trả response.
- Identity: `PlayerProfilesReader.get_by_ids()` đọc theo lô, giữ enum/rank,
  không lộ credential, không dùng thứ tự SQL IN/dict để chọn nhóm.
- Catalog status reader và Matching writer ở vị trí phần 9.4; chỉ một implementation
  writer, chuyển wiring/test trước khi bỏ đường cũ.
- Error envelope/commit-unknown và cấu hình timeout/pool khởi điểm như phần 9.2/9.5;
  ingress 30 giây để đo demo, không retry upstream POST.

Như vậy không còn chờ Member 3 xác nhận lại các lựa chọn trên. Member 1 đã ghi nhận
chúng nhưng trong checklist của mình vẫn để mở xác nhận/công bố contract và wiring.
Member 2 giữ nguyên cam kết triển khai, không tự ghi rằng Member 1 đã công bố.

### 10.2. Bổ sung dứt điểm phương án cho `57014` chưa rõ nguồn hủy

Member 1 mục 2.3 yêu cầu nêu phản hồi cuối khi chưa phân biệt được query cancellation.
Member 2 chọn đề nghị sau để không nhận diện sai nguyên nhân hoặc phát sinh thêm mã
API chưa cần thiết:

- Chỉ tạo `DatabaseTimeoutError` khi có ngữ cảnh tin cậy xác định statement timeout,
  ví dụ nhánh deadline do adapter quản lý; **SQLSTATE `57014` riêng lẻ chưa đủ**.
  Có cấu hình statement_timeout không chứng minh mọi cancellation đều do timeout.
- `57014` không xác định được nguồn hủy: rollback transaction nếu thất bại đã rõ,
  truyền lỗi kỹ thuật tới generic error handler hiện tại. Client nhận **HTTP 500,
  `INTERNAL_ERROR`, message `Không thể xử lý yêu cầu`, details `{}`**, giữ request_id
  và `X-Request-ID`; không `Retry-After`, không SQL/driver message trong response.
- Telemetry nội bộ phân loại `query_cancelled_unknown`, có SQLSTATE và phase
  (`execute`/`commit`) nhưng không ghi SQL/params/URL/password; không gán nó thành
  metric statement_timeout hay lock_timeout. Đây là tên loại lỗi trong telemetry,
  không phải nhãn request/user có cardinality cao hoặc mã API mới.
- Giai đoạn đầu chỉ có SQLSTATE mà chưa xác định được nguyên nhân thì dùng nhánh
  unknown này; không cần trì hoãn adapter để cố phân loại bằng chuỗi thông báo.
- Lỗi mất kết nối **trong commit** vẫn áp dụng `DATABASE_UNAVAILABLE` với
  `outcome=unknown`; không gộp nó với query cancellation chỉ vì cùng là lỗi DB.
  SQLSTATE deadlock/serialization/lock và lỗi toàn vẹn giữ mapping phần 2/9.2.

Test cần có khi triển khai: giả lập `57014` không có ngữ cảnh → generic 500;
nguồn timeout xác định → 503 DATABASE_TIMEOUT; hai nhánh không có Retry-After;
rollback khi kết quả thất bại xác định; commit-unknown không tự replay và không
assert mutation chắc chắn chưa xảy ra. Member 1 cần ghi nhận nhánh generic này khi
công bố handler; không cần thêm `DatabaseCancelledError` ở domain.

### 10.3. Projection sân đầy đủ để Member 1/3 chốt

Code hiện tại đã có DTO `VenueRecord` trong Discovery gồm năm trường
`id`, `name`, `address`, `district_code`, `is_active`; detail Sessions trả đúng
năm trường này. Member 2 đề nghị Catalog công bố kiểu tương ứng và reader tại
`app/features/catalog/contracts.py` do Member 3 sở hữu:

```python
@dataclass(frozen=True)
class VenueSummary:
    id: int
    name: str
    address: str
    district_code: str
    is_active: bool


class VenueReader(Protocol):
    def get_by_id(self, venue_id: int) -> VenueSummary | None: ...
    def get_by_ids(self, venue_ids: list[int]) -> dict[int, VenueSummary]: ...
```

Quy tắc dữ liệu và persistence Member 2 hỗ trợ:

- SELECT đúng năm cột; trả DTO thuần và cùng transaction bên gọi; không commit,
  mở UoW riêng hoặc trả ORM. Danh sách rỗng không query; loại ID trùng; thiếu ID
  không có key; batch tối đa đề nghị 500 ID/câu để dùng được cả SQLite/PostgreSQL.
  Đây là kích thước batch, **không phải giới hạn số kết quả nghiệp vụ**.
- `get_by_id/get_by_ids` trả cả sân inactive để xem lịch sử. Không lọc inactive
  ở reader chung. Danh sách sân công khai hiện chỉ lấy sân active, lọc quận,
  order ID, count/page: Discovery phải giữ riêng hành vi này.
- Không dùng VenueReader thay VenueStatusReader cho command: status reader vẫn
  None → VENUE_NOT_FOUND, False → VENUE_INACTIVE, True → tiếp tục kiểm nghiệp vụ.
- Discovery/detail ánh xạ VenueSummary sang DTO API hiện hành, không đổi tên
  trường hoặc thêm wrapper. Catalog không import contracts nội bộ Discovery/Sessions.
  Khi chuyển quyền sở hữu DTO, có thể giữ mapper tương thích trong read adapter,
  không duy trì hai model lưu trữ venue độc lập.

Phạm vi query/join để giữ bộ lọc và pagination:

- Discovery read adapter được đọc/join **projection năm cột Catalog trên** với
  Sessions theo hợp đồng đọc; chỉ đọc, không ghi venue hoặc import repository
  nội bộ Catalog. SQL/ORM vẫn ở infrastructure; shared storage metadata có thể
  dùng trong adapter trong cấu trúc repo hiện tại.
- Không thay join lọc sân bằng lấy một trang session trước rồi lọc sân bằng
  Python: làm sai total, limit/offset và số kết quả. Nếu dùng reader batch để enrich,
  bộ lọc/count/order phải đã được áp đúng trước phân trang.
- Detail đã có session nhưng mất venue FK: giữ lỗi kỹ thuật hiện hành, không
  biến thành SESSION_NOT_FOUND, không trả venue giả hoặc âm thầm bỏ trường.
  Sân inactive vẫn đọc được trong detail nếu endpoint hiện tại cho xem session đó.
- Member 3 công bố DTO/reader và phạm vi read adapter; Member 1 xác nhận dùng
  cho detail/wiring. Member 2 xác nhận khả năng SELECT/batch/FK/snapshot trên cả DB.

Tiêu chí kiểm chứng: active/inactive/missing; batch rỗng/trùng; chỉ năm cột;
filter quận và count/page giữ nguyên; detail không có N+1 theo từng sân khi đọc
danh sách; dữ liệu venue và session cùng snapshot. Đây là đề nghị cụ thể thay cho
mục projection sân còn mở, chưa phải Member 3 đã công bố port mới.

### 10.4. Hồ sơ ứng viên thiếu: kết luận từ query cũ

Đã đối chiếu `SqlAlchemyMatchingRepository.candidates()` trong
`app/features/discovery/repository.py`: dùng **INNER JOIN UserModel**,
lọc gender MALE/FEMALE, ACTIVE, sân/loại/lịch khớp, chưa bắt đầu, loại caller và
lịch ACCEPTED chồng nhau, order `(created_at, id)`.

Do đó Member 2 đề nghị contract tương thích khi Member 3 chuyển sang batch:

- Candidate không có profile: bỏ khỏi tập ứng viên, tương ứng INNER JOIN cũ;
  không KeyError/hồ sơ giả và không đóng/xóa matching request vì thiếu profile.
- Candidate UNSPECIFIED: loại trước Strategy, tương ứng bộ lọc gender cũ.
  Caller thiếu vẫn UNAUTHORIZED; caller UNSPECIFIED vẫn PROFILE_INCOMPLETE.
- Giữ mọi bộ lọc request/overlap và thứ tự tương đối của ứng viên còn hợp lệ.
  Không giới hạn top-K để vừa batch, không tự biến lỗi truy vấn thành suggestion=null.
- Thiếu hồ sơ ở DB đã bật FK thường không xảy ra: kiểm tương thích bằng fake
  reader hoặc dữ liệu legacy được kiểm soát; không tắt FK trong app để tạo test.
- Các truy vấn batch trong command ở READ COMMITTED vẫn theo isolation đã chọn;
  không tuyên bố chúng có snapshot chung như read REPEATABLE READ. Khóa caller
  bảo vệ lịch của caller, không phải khóa toàn bộ hồ sơ ứng viên. Gợi ý không giữ chỗ.

Điều này cung cấp kết quả đối chiếu mà Member 1 mục 3.5 và Member 3 mục 9.2 yêu cầu;
Member 3 thêm test first-valid/thứ tự/profile thiếu khi hiện thực batch reader.

### 10.5. Bàn giao để chuyển sang giai đoạn 2

- [x] Member 2 ghi nhận xác nhận thực tế của Member 3, không yêu cầu xác nhận lại
  UoW/locks/batch/writer/timeout đã có ở `6ba6c60`.
- [x] Member 2 bổ sung nhánh phản hồi cancellation chưa rõ nguyên nhân.
- [x] Member 2 đề nghị chữ ký/semantics projection sân đầy đủ và phạm vi join đọc.
- [x] Member 2 đối chiếu query cũ và nêu quy tắc candidate thiếu/UNSPECIFIED.
- [ ] Member 1 công bố port khóa/UoW, profile/batch reader, error handler và wiring;
  ghi nhận nhánh cancellation unknown ở mục 10.2.
- [x] Member 1/3 xác nhận projection sân cụ thể ở mục 10.3.
- [ ] Member 3 đưa projection đã chốt vào contract Catalog ở Phase 2.
- [ ] Member 3 hiện thực/test batch và Matching theo quy tắc tương thích mục 10.4.
- [ ] Member 2 hiện thực adapter/migration/import/fixture theo giai đoạn 2–3;
  phối hợp proxy/backend và đo connection budget trước demo.

Phần 10 chỉ thay đổi tài liệu Member 2; không sửa mã runtime, docs/checklist của
Member 1/3 hay coi port chưa tạo là đã hoàn thành. Chưa chạy lại test vì không đổi
code; bằng chứng gần nhất vẫn là **73 passed** ở mục 9.6. Những mục runtime chưa
đánh dấu là việc triển khai/nghiệm thu, không phải lý do phải thảo luận lại các
lựa chọn Member 2/3 đã cùng chấp nhận.

## 11. Xử lý bàn giao sau cập nhật mới nhất của Member 1

Ngày thực hiện: **19/11/2026**. Đã đọc `daf3856`, `40f0ee3` và bản rút gọn
`e9c696e` của Member 1, đối chiếu `89978d6` của Member 3. Mục này thay trạng thái
"chờ Member 1 xác nhận" ở các mục lịch sử 2/9/10: Member 1 **đã xác nhận**
UoW/locks/snapshot, Identity batch, Catalog projection/join, writer và error
contract. Chưa công bố code là việc giai đoạn 2–3, không phải quyết định còn mở.

### 11.1. Việc cần thực hiện theo tài liệu mới

- Member 2 ghi đích backup ngoài máy ứng dụng, đường dẫn và người quản lý thực
  (đã chốt theo cập nhật người dùng ngày 19/11/2026 ở mục 5).
- Member 2/3 thống nhất danh sách telemetry cho request, Matching và DB.
- Member 3 hoàn thiện corpus Matching có đầu vào/thứ tự/kết quả cố định.
- Member 1 đồng bộ xác nhận trong hai báo cáo cũ và checklist tổng; cả nhóm ghi
  commit bàn giao chung khi đủ đầu ra. Không tự xác nhận thay các chủ sở hữu.

### 11.2. Việc Member 2 đã làm trong đợt này

- [x] Đối chiếu cập nhật Member 1/3; bỏ trạng thái chờ xác nhận thiết kế đã lỗi thời
  ở checklist mục 6 của báo cáo này. Không sửa tài liệu của thành viên khác.
- [x] Viết [đặc tả telemetry và quy trình backup/restore](#12-đặc-tả-telemetry-và-quy-trình-backuprestore).
  Chốt phía Member 2 đơn vị, ranh giới đo acquire/lock/transaction, outcome,
  SQLSTATE/phase, commit-unknown, nhãn hữu hạn và tiêu chí kiểm chứng.
- [x] Làm rõ pool acquisition/lock acquisition latency không phải thời gian chờ
  thuần; không ghi số đo chưa có thành 0 hoặc dùng checkout event để suy ra pool wait.
- [x] Ghi đích off-host đã chốt: máy Member 2, thư mục `artifacts/backups/`
  từ gốc dự án, Member 2 quản lý; nguồn app/DB trên máy Member 1. Chuẩn bị
  manifest/checksum, các bước xác minh truyền tệp và restore DB riêng.
- [x] Kiểm tra chỉ đọc Docker: container `matchmate-member2-phase1-postgres-1`
  đang chạy và healthy trong lần đối chiếu này. Chưa kiểm lại version/SQL,
  migration/import, khóa đồng thời hoặc restore PostgreSQL.

### 11.3. Trạng thái bàn giao và công việc triển khai

- **Member 1:** đã đồng bộ báo cáo/checklist. Khi triển khai, công bố port,
  exception/handler và wiring, đồng thời phối hợp cấu hình kênh truyền backup
  từ máy Member 1 sang máy Member 2.
- **Member 3:** xác nhận telemetry tại `43cd47e`. Tech Lead chốt context qua
  `ContextVar`, log stdout và metrics qua collector nội bộ. Corpus Matching
  và bằng chứng đã ghi trong [báo cáo tổng](phase1.md). Cấu hình ingress và số
  worker thuộc giai đoạn triển khai.
- **Member 1/2 khi triển khai:** hostname/IP, kênh truyền, quyền truyền/restore;
  Member 2 chốt retention, lịch chạy và DB restore riêng. Đã chọn máy Member 2
  làm kho backup và Member 2 quản lý; các cấu hình vận hành còn thiếu không
  phải yêu cầu xác nhận lại đích lưu Phase 1. Chưa có bằng chứng diễn tập restore.

- [x] Phía Member 2 đã bàn giao đặc tả telemetry và quy trình backup cụ thể.
- [x] Member 3 xác nhận telemetry chung. Tech Lead ghi nhận context/export vào
  [đặc tả dùng chung](#12-đặc-tả-telemetry-và-quy-trình-backuprestore).
- [x] Có đích backup off-host và người quản lý: máy Member 2,
  `artifacts/backups/` từ gốc dự án, Member 2 quản lý; app/DB trên máy Member 1.
- [x] Đủ corpus, đồng bộ tài liệu và ghi [bàn giao chung](phase1.md).

Đợt này thực hiện phạm vi Phase 1 theo tài liệu mới nhất; không sửa runtime hoặc
tự mở rộng sang adapter/migration của giai đoạn 2–3. Kết quả kiểm thử chạy lại
trong đợt này được ghi dưới đây, tách khỏi bằng chứng lịch sử ở mục 8–10.

### 11.4. Kiểm tra thực tế trong đợt cập nhật

- `.venv/Scripts/python.exe -m pytest tests/foundation/test_member2_phase1_fixture.py tests/test_architecture.py -vv -s`:
  **3 passed**, 1 cảnh báo deprecation Starlette/AnyIO. Kiểm nguồn tổng hợp giữ
  lịch sử/unique đang hoạt động, không ghi đè bằng chứng và hướng import hiện có.
- `.venv/Scripts/python.exe -m ruff check app tests scripts`: **đạt**.
- `git diff --check`: **đạt** trước khi bàn giao.
- Lệnh chạy toàn thư mục foundation cùng architecture không trả kết quả trong
  phiên công cụ, đã ngắt. Không dùng lần chạy chưa hoàn tất này để xác nhận lại
  mốc 73 test cũ; chưa xác định nguyên nhân và không sửa/bỏ test.
- Docker chỉ xác nhận trạng thái container healthy; không phải bằng chứng
  migration/import/concurrency/backup/restore hoặc telemetry runtime đã đạt.

## 12. Đặc tả telemetry và quy trình backup/restore

Ngày cập nhật: **19/11/2026**. Đối chiếu Member 1 tại `e9c696e` (mục 3–5)
và Member 3 tại `43cd47e` (mục 11).

Đây là đặc tả bàn giao phía Member 2, chưa phải instrumentation hoặc backup đã
triển khai. Không yêu cầu xác nhận lại các hợp đồng Member 1 đã chốt tại mục 1.2
của [báo cáo mới](phase1-member1.md).

### 1. Danh sách telemetry đã chốt

Member 2 đặc tả tên trường, đơn vị và cách đo tại `7475ef9`. Member 3 xác nhận tại
`43cd47e`. Tech Lead chốt cách ghép context và export trong [báo cáo tổng](phase1.md).
Thời lượng dùng đồng hồ monotonic, đơn vị giây. Timestamp sự kiện dùng UTC.
Trường chưa đo được phải bỏ hoặc dùng null.

- `request_id`: lấy từ request state hiện có, giữ cùng giá trị với envelope lỗi
  và `X-Request-ID`. Member 3 truyền context này tới hook DB; Member 2 không sinh
  ID thứ hai. Chỉ dùng trong log/trace, không làm nhãn metrics.
- `route_template`, `method`, `http_status`, `request_duration_seconds`,
  `error_code`: Member 3 cung cấp ở lớp HTTP. Route dùng template đã match,
  không dùng raw URL/query string; route không match dùng giá trị cố định
  `unmatched`. `error_code` lấy mã API thực trả, thành công dùng null.
- `matching_candidate_count`, `matching_selection_duration_seconds`: Member 3
  cung cấp. Count là số ứng viên sau bộ lọc request/lịch/profile, trước Strategy
  và không tính caller. Duration chỉ bao lời gọi Strategy. Đo cả khi không có
  gợi ý. Nếu chưa chạy đến điểm đo thì dùng null hoặc bỏ trường.
- `db_acquire_duration_seconds`: Member 2 cung cấp, tính từ yêu cầu lấy connection
  đến lấy được hoặc thất bại. Có thể gồm tạo connection mới; **không gọi đây là
  pool wait thuần**. Muốn tách `db_pool_wait_seconds` phải có hook đo riêng lúc
  đợi slot; chỉ dùng sự kiện checkout sau khi lấy được connection là chưa đủ.
  Ghi cả lần timeout với outcome, không chỉ các lần lấy thành công.
- `db_lock_acquire_duration_seconds`: Member 2 cung cấp, bao lời gọi primitive
  khóa đến khi trả kết quả hoặc lỗi. Nhãn `lock_target` chỉ `session`/`user`,
  outcome `acquired`/`missing`/`timeout`/`error`. Số đo gồm round trip và execute,
  không chứng minh toàn bộ thời gian là lock wait. Lock wait thực trên PostgreSQL
  có thể lấy mẫu `pg_stat_activity.wait_event_type=Lock` với khoảng lấy mẫu được
  ghi rõ; không suy ra thời lượng chính xác từ một mẫu hoặc thu SQL text.
- `db_transaction_duration_seconds`: Member 2 cung cấp, từ trước bước BEGIN
  đến lúc kết thúc commit/rollback và thu dọn UoW; không bao bước lấy connection
  đã đo riêng. Phân biệt mode `read`/`write` và outcome
  `committed`/`rolled_back`/`failed`/`unknown`. Transaction đọc đóng bình thường
  bằng rollback là `rolled_back`, không tự tính thành lỗi request.
- `db_error_kind`, `db_sqlstate`, `db_phase`: Member 2 cung cấp khi có lỗi.
  Phase dùng `acquire`/`begin`/`execute`/`commit`/`rollback`; SQLSTATE không có
  thì null. Error kind dùng tập hữu hạn `busy`, `pool_timeout`, `lock_timeout`,
  `deadlock`, `serialization_failure`, `statement_timeout`,
  `query_cancelled_unknown`, `unavailable`, `integrity`, `other`.
  Chỉ gán `statement_timeout` khi có ngữ cảnh tin cậy; 57014 riêng lẻ dùng
  `query_cancelled_unknown`. Mất kết nối trong commit giữ outcome `unknown`;
  lỗi cleanup sau đó không được ghi đè nguyên nhân/kết quả chưa biết.

Histogram metrics dùng tên và đơn vị tương ứng, công bố bucket khi triển khai.
Chỉ dùng nhãn hữu hạn: route template, method, status, dialect, mode, outcome,
lock target, error kind. Không dùng request/user/session/venue ID, backend PID,
SQLSTATE tùy ý, URL, SQL/params, email, token hoặc credential làm nhãn. SQLSTATE
chỉ thuộc log/trace đã lọc. Không log password, URL kết nối hoặc nội dung dump.
Telemetry lỗi không được làm command thất bại hoặc tự phát query trên transaction
đã lỗi; exporter không giữ transaction chờ I/O mạng.

HTTP truyền `request_id`, `route_template` và `method` qua `ContextVar` riêng
mỗi request. Hook DB dùng cùng context, giữ giá trị khi sang threadpool và dọn
sau request. Log có cấu trúc xuất stdout. Metrics HTTP/Matching/DB gửi tới
collector trên mạng riêng. Thư viện, histogram bucket và cấu hình thu thập sẽ
được chọn khi triển khai.

#### Tiêu chí kiểm chứng khi triển khai giai đoạn 2–3

1. Member 3 chứng minh cùng request ID từ HTTP qua DB đến error envelope; route
   chưa match/401/422/503 vẫn được ghi, không chỉ request thành công.
2. Member 2 dùng connection độc lập tạo pool contention/row-lock contention,
   đo thành công và timeout; không gán execute latency thành thời gian chờ thuần.
3. Kiểm outcome commit, rollback do thiếu commit/lỗi và commit-unknown. Một UoW
   phát đúng một kết quả cuối; exporter hỏng không đổi kết quả nghiệp vụ.
4. Member 3 kiểm candidate count ở tập đầu vào Strategy, duration first-valid
   gồm cả ca không có nhóm; không log profile hoặc ngân sách người khác.
5. Cả hai kiểm nhãn hữu hạn và soát log không chứa dữ liệu nhạy cảm. Những ca này
   là tiêu chí nghiệm thu tương lai, chưa phải test đã chạy trong Phase 1.

### 2. Đích backup đã chốt

Người dùng xác nhận ngày **19/11/2026**: app/DB chạy trên **máy Member 1**;
backup lưu trên **máy Member 2**, do **Member 2 quản lý**. Thư mục đích là
`artifacts/backups/`, tính từ gốc dự án `matchmate-backend/` trên máy Member 2;
không phụ thuộc ký tự ổ đĩa. Đây là đích lưu đã chọn cho Phase 1, chưa phải bằng
chứng đã cấu hình truyền tệp hoặc đã backup/restore thành công.

- Máy chạy ứng dụng/DB nguồn: **máy Member 1**.
- Máy lưu backup độc lập với nguồn: **máy Member 2**.
- Thư mục đích: **`matchmate-backend/artifacts/backups/` trên máy Member 2**.
- Người quản lý kho backup: **Member 2**; quyền truy cập phục vụ restore cần được
  cấu hình khi triển khai.
- Kênh truyền, tài khoản dịch vụ và cách cấp secret ngoài Git:
  **chưa được cung cấp**; không gửi mật khẩu/private key vào báo cáo/chat.
- Chính sách lưu giữ, dung lượng, mã hóa và lịch chạy backup:
  **chưa được xác nhận**. Đề nghị hằng ngày để kiểm mục tiêu RPO 24 giờ.
- DB/host restore riêng và người cấp quyền tạo DB: **chưa được cung cấp**.

Cấu trúc lưu tính từ gốc dự án trên máy Member 2:
`artifacts/backups/<release-commit>/<UTC timestamp>/`, gồm dump custom,
checksum SHA-256 và manifest. `artifacts/` đã được gitignore; không commit dump
vào Git. Bản nằm trên máy Member 1 chỉ là staging; chỉ bản đã truyền tới máy
Member 2 và kiểm checksum mới được tính là backup off-host thành công.
Manifest ghi release commit/image digest, migration revision, PostgreSQL/pg_dump
version, UTC bắt đầu/kết thúc dump, checksum, kích thước, thời điểm off-host
upload/verify hoàn tất và người vận hành; không chứa secret. Nếu cần đối chiếu
counts trong lúc nguồn còn ghi, phải lấy cùng snapshot với dump hoặc đóng ghi;
không so counts từ một lần query khác rồi tuyên bố bản dump sai/đúng.

### 3. Quy trình backup/restore bàn giao

1. Kiểm DB nguồn, phiên bản công cụ phù hợp server, release/schema và quyền
   dump. Secret lấy từ cấu hình cục bộ, không đặt trong lệnh/báo cáo. Ghi mốc UTC;
   tạo tên output mới, không ghi đè bằng chứng cũ.
2. Dùng `pg_dump -Fc` ra staging có quyền truy cập hạn chế; kiểm exit code,
   kích thước và đọc TOC bằng `pg_restore --list`. Tính SHA-256, ghi manifest.
   Đọc được TOC chưa chứng minh restore thành công.
3. Chuyển dump/checksum/manifest qua kênh đã cấp đến kho ngoài máy; tính lại
   checksum tại đích và so sánh. Chỉ ghi backup thành công khi đích xác nhận đủ
   tệp và checksum trùng. Staging cục bộ chưa đáp ứng RPO off-host.
4. Lấy chính bản off-host về môi trường restore; kiểm checksum. Người vận hành
   xác minh host/DB đích khác nguồn. Tạo DB trống riêng và restore bằng
   `pg_restore --exit-on-error --no-owner --no-privileges`; không dùng `--clean`
   trên DB nghiệp vụ. Dump schema/data này không sao lưu role cấp cluster;
   chuẩn bị role và cấp lại quyền ứng dụng theo cấu hình triển khai.
5. Kiểm migration revision, FK/CHECK/partial index, ID/lịch sử/timestamp UTC,
   sequence bằng insert trong DB restore, rồi chạy smoke test Auth/Sessions/
   Matching phù hợp dữ liệu thử. Với fixture tổng hợp, so manifest ở
   `prepare_member2_phase1.py`; dữ liệu đó không có hash đăng nhập thật.
6. Ghi thời điểm phát hiện sự cố, DB khỏe, API sẵn sàng và smoke test đạt.
   Đối chiếu phát hiện ≤30 giây, phục hồi API ≤60 giây sau DB khỏe và RTO ≤30
   phút từ sự cố đến smoke test đạt. RPO tính từ điểm dữ liệu phục hồi được;
   nếu không có snapshot timestamp chính xác, dùng mốc bắt đầu dump làm cận
   bảo thủ. Một bản backup mới chưa chứng minh lịch hằng ngày/RPO luôn đạt.
7. Giữ log diễn tập đã lọc secret, checksum, manifest và kết quả smoke test làm
   bằng chứng. Chỉ xóa DB restore/staging theo chính sách đã thống nhất sau đó;
   quy trình này chưa thực hiện xóa hay thay đổi DB nào.

### 4. Trách nhiệm khi triển khai

- **Member 1:** công bố port/error handler/composition root khi triển khai Phase 2.
- **Member 3:** triển khai telemetry HTTP/Matching theo mục 1, xác minh tương
  thích với corpus, cung cấp cấu hình ingress và số worker để tính connection budget.
- **Member 1/2:** khi triển khai, cung cấp hostname/IP và kênh truyền từ máy
  Member 1 sang máy Member 2, cấu hình quyền truy cập/restore; Member 2 chốt
  retention, lịch chạy và môi trường restore. Đích lưu/người quản lý đã chốt
  theo mục 2, không cần xác nhận lại lựa chọn này.

Phase 1 đã chốt telemetry và đích backup. Kiểm chứng truyền tệp và restore nằm
trong kế hoạch nghiệm thu triển khai.
