# Cải tiến kiến trúc và kết quả kiểm chứng

## 1. Kiến trúc và design pattern của bản cũ

### 1.1. Kiến trúc cũ

Bản Phase 1 là một ứng dụng FastAPI triển khai chung, chia theo tính năng và phân lớp. Ba nhóm chính trong `app/features/` là `auth`, `discovery` và `sessions`. Trong đó, Discovery phụ trách cả tìm sân, tìm kèo và tạo yêu cầu ghép nhóm.

```text
Client → FastAPI → Router → Service → Repository → SQLite
```

Router nhận request và dựng response. Service xử lý nghiệp vụ. Repository truy cập dữ liệu bằng SQLAlchemy. SQLite lưu dữ liệu trong file và write transaction sử dụng `BEGIN IMMEDIATE`.

### 1.2. Các design pattern đã có

- **Service Layer** tập trung các use case như tạo kèo, tham gia, duyệt và ghép nhóm trong service.
- **Repository** bao bọc truy vấn và thao tác lưu trữ, cung cấp các phương thức phục vụ nghiệp vụ.
- **Unit of Work** quản lý read/write transaction, commit và rollback. Bản cũ đã dùng transaction để bảo vệ sức chứa và lịch chơi.
- **Ports & Adapters và Dependency Injection** dùng các `Protocol` như `Clock`, `UnitOfWork`, repository và `MatchingRequestWriter`. Dependency tạo đối tượng cụ thể rồi truyền vào service.
- **Data Mapper và DTO** chuyển ORM model sang record nghiệp vụ, tách dữ liệu lưu trữ khỏi dữ liệu trao đổi giữa các tầng.

JWT middleware, kiểm quyền host/chủ lượt, Argon2 và schema validation cũng đã có. Đây là nền tảng nhóm kế thừa khi cải tiến hệ thống. Phần khảo sát ban đầu và các khoảng trống thiết kế được ghi trong [đề xuất kiến trúc, mục 1.2-1.3](docs/Architecture_Phase2/de-xuat-kien-truc.md).

## 2. Vấn đề của bản cũ khi đo tải

### 2.1. Write contention trên SQLite

Với `BEGIN IMMEDIATE`, các write transaction phải chờ quyền ghi của cùng cơ sở dữ liệu. Vì vậy, thao tác trên các sân hoặc người dùng khác nhau vẫn có thể cản nhau. Khi tải ghi tăng, thời gian chờ tích lũy và có thể dẫn đến lỗi `DATABASE_BUSY`.

Trong benchmark đối chiếu A/C, Matching ở 100 người dùng ghi nhận tổng cộng **196 lỗi `HTTP_503:DATABASE_BUSY`** trong sáu cửa sổ đo của bản SQLite. P95 lên khoảng **3,7-4,1 giây**. Lifecycle ở 50 người dùng dừng trong warm-up với 28 request lỗi. Ở 100 người dùng, quá trình login gặp `ReadTimeout`, nên chưa đi đến cửa sổ đo nghiệp vụ. [Báo cáo benchmark](result/bao-cao-benchmark-postgresql.md)

Các lỗi Lifecycle trước cửa sổ đo có mức thông tin khác nhau. JSON tổng hợp chưa ghi mã HTTP của 28 lỗi warm-up ở 50 người dùng, còn lỗi ở 100 người dùng xảy ra tại login. Bằng chứng xác nhận riêng lỗi `DATABASE_BUSY` đến từ bài Matching.

### 2.2. Chi phí tính toán Matching trong write transaction

Thuật toán cũ sắp xếp ứng viên theo `created_at`, `id`, rồi duyệt tổ hợp để lấy nhóm hợp lệ đầu tiên. Với kèo đôi, người gọi cần thêm ba người, số tổ hợp có thể phải xét là `n(n−1)(n−2)/6`.

Trường hợp nhóm hợp lệ nằm cuối hoặc hoàn toàn không có nhóm phù hợp làm tăng số tổ hợp phải kiểm tra. Việc tính toán diễn ra trước commit nên kéo dài thời gian giữ write transaction và ảnh hưởng đến các request khác đang chờ.

### 2.3. Ranh giới trách nhiệm và transaction boundary cần thống nhất

Discovery vừa thực hiện truy vấn đọc vừa tạo yêu cầu Matching. Một số luồng mở transaction trong service, trong khi Auth và tạo kèo mở transaction ở dependency. Router tạo kèo còn trực tiếp lắp repository cụ thể. Việc thay đổi nghiệp vụ hoặc kiểm thử transaction vì thế phải xét nhiều điểm khởi tạo khác nhau.

Ở phía triển khai, bản cũ có Docker và health check cơ bản. Phiên bản mới bổ sung cổng HTTPS, giới hạn lưu lượng, readiness check với DB, telemetry nội bộ và quy trình recovery có bằng chứng nghiệm thu. [Khảo sát hiện trạng](docs/Architecture_Phase2/de-xuat-kien-truc.md)

## 3. Kiến trúc mới

Nhóm phát triển kiến trúc **modular monolith phân lớp theo module, áp dụng dependency inversion**. Một ứng dụng FastAPI phục vụ năm module nghiệp vụ, dùng chung PostgreSQL và transaction boundary trong cùng process.

```text
Client → Nginx HTTPS → FastAPI → PostgreSQL
                         │
                         ├── Auth       tài khoản, JWT và hồ sơ người chơi
                         ├── Catalog    danh mục sân
                         ├── Discovery  tìm kiếm kèo
                         ├── Matching   nhu cầu và gợi ý nhóm
                         └── Sessions   tạo, tham gia, duyệt, rút và hủy kèo
```

Trong mỗi module, `routers/` xử lý HTTP, `services/` điều phối use case, `rules.py` chứa quy tắc nghiệp vụ và `repositories/` thực hiện truy cập dữ liệu. `records.py` chứa dữ liệu Python, `schemas.py` mô tả request/response và `dependencies.py` lắp ghép đối tượng. Các module có ORM model tại nơi sở hữu dữ liệu. [Cấu trúc hiện tại](docs/kien-truc.md)

PostgreSQL là cơ sở dữ liệu của luồng triển khai chính. Compose khởi động PostgreSQL, chạy migration Alembic, khởi động API rồi đưa Nginx vào phục vụ. [Cấu hình triển khai](compose.yaml)

## 4. Pattern và cách tổ chức được bổ sung, hoàn thiện

### 4.1. CQRS ở mức logic

Nhóm tách đường đọc tìm kèo vào Discovery và đường ghi nhu cầu ghép nhóm vào Matching. Query service dùng read transaction và trả DTO phục vụ hiển thị. Command service quản lý cập nhật, kiểm tra invariant và commit. Hai đường dùng chung PostgreSQL với transactional consistency. [Discovery service](src/modules/discovery/services/sessions.py) · [Matching service](src/modules/matching/services/requests.py)

### 4.2. Tách thuật toán Matching theo hướng Strategy

Thuật toán chọn nhóm được đưa vào pure function `find_group()` trong module Matching. Hàm nhận record Python và trả gợi ý hoặc `None`, giúp kiểm thử thuật toán độc lập với HTTP và DB. Quy tắc chọn nhóm hợp lệ đầu tiên đã có từ bản cũ. Đóng góp mới là tách trách nhiệm và tối ưu việc tìm kiếm.

Trong mã hiện tại, service gọi trực tiếp `rules.find_group()`. Mức áp dụng Strategy thể hiện ở việc tách thuật toán thành một đơn vị riêng. [Thuật toán Matching](src/modules/matching/rules.py)

### 4.3. Chuẩn hóa Service Layer, Unit of Work và Ports & Adapters

Service sở hữu thời điểm mở transaction và commit. Dependency tập trung vào lắp ghép. Các repository tham gia một use case dùng chung session và transaction. Sessions gọi port `MatchingRequestWriter` để đóng nhu cầu trùng lịch, được nối với adapter SQLAlchemy ở dependency.

Repository, Unit of Work, DTO, DI và các port là các pattern được kế thừa rồi áp dụng nhất quán hơn. Architecture checker kiểm tra import giữa các tầng, truy cập phần nội bộ của module và vòng phụ thuộc giữa module. [Ports](src/common/ports.py) · [Wiring Sessions](src/modules/sessions/dependencies.py)

### 4.4. Reverse Proxy và Rate Limiting tại ingress

Nginx đảm nhiệm TLS termination, request forwarding, rate limiting và body size limit. Backend tiếp tục kiểm JWT và quyền thao tác trên dữ liệu. Log Nginx và API dùng correlation ID để theo dõi request qua hai thành phần. [Cấu hình Nginx](deploy/nginx/nginx.conf)

## 5. Cách xử lý mới của nhóm

### 5.1. Kiểm soát concurrency bằng row-level locking theo tài nguyên nghiệp vụ

Trên PostgreSQL, nhóm dùng row-level locking để serialize các thao tác có thể vi phạm cùng một invariant. Các thao tác trên tài nguyên độc lập có thể chạy concurrent.

- **Tạo kèo** khóa người tạo, kiểm lịch chồng rồi ghi kèo, lượt host `ACCEPTED` và đóng Matching chồng lịch trong cùng transaction.
- **Duyệt người chơi** khóa session trước rồi khóa người chơi, đọc lại trạng thái và thời gian, kiểm quyền, điều kiện tham gia, sức chứa và lịch chồng trước khi cập nhật.
- **Hủy kèo** khóa session và các người dùng liên quan theo thứ tự ID để áp dụng locking protocol thống nhất.

Write transaction dùng `READ COMMITTED`. Read transaction dùng `REPEATABLE READ, READ ONLY` để các truy vấn trong một thao tác đọc có cùng snapshot. Các DB constraint tiếp tục giữ tính hợp lệ của dữ liệu. [Unit of Work](src/common/unit_of_work.py) ·

### 5.2. Đảm bảo atomicity giữa booking và đóng Matching

Khi duyệt thành công, lượt tham gia chuyển sang `ACCEPTED` và yêu cầu Matching chồng lịch chuyển sang `CLOSED/CONFIRMED` trên cùng connection. Nếu có lỗi trước commit, cả hai thay đổi được rollback. Thao tác hủy kèo cũng cập nhật kèo và các lượt tham gia đang hoạt động trong một transaction. [Service duyệt](src/modules/sessions/services/participations.py) · [Matching writer](src/modules/matching/repositories/closures.py)

### 5.3. Giảm công việc trong đường xử lý Matching

Nhóm lọc yêu cầu bằng SQL và dùng batch read để lấy hồ sơ ứng viên. Trong thuật toán, bước pre-filter loại các ứng viên không tương thích với người gọi. Khi xét kèo đôi, nhóm con không hợp lệ được bỏ sớm trước khi ghép thêm người tiếp theo. Phép kiểm nhóm đầy đủ vẫn quyết định kết quả và thứ tự `created_at`, `id` được giữ để đảm bảo kết quả first-valid.

Tính toán Matching hiện vẫn nằm trước commit nhằm rollback được toàn bộ thao tác thay yêu cầu nếu thuật toán lỗi. Giảm chi phí tìm kiếm giúp giảm phần thời gian tính toán trong transaction. Với Auth, hash và verify mật khẩu được đưa ra ngoài transaction để giảm thời gian chiếm tài nguyên DB. [Luồng Matching](src/modules/matching/services/requests.py) · [Auth service](src/modules/auth/services/auth.py)

### 5.4. Hoàn thiện deployment và observability

Migration Alembic được chạy trước API để kiểm soát phiên bản schema. API và PostgreSQL hoạt động trên mạng nội bộ, Nginx công bố cổng truy cập. `/health` phản ánh tiến trình, `/ready` kiểm tra truy cập DB. Metrics ghi nhận HTTP latency, transaction duration, connection wait time, lock wait time và thời gian chọn nhóm để hỗ trợ phân tích tải. [Compose](compose.yaml) · [Telemetry DB](src/common/db_telemetry.py) · [Hướng dẫn vận hành](docs/cai-dat-va-tai.md)

## 6. Kết quả đạt được

### 6.1. Hiệu năng nghiệp vụ

#### Điều kiện so sánh

Benchmark A/C so sánh **A - Phase 1 SQLite** với **C - bản PostgreSQL**. Hai bản chạy xen kẽ trong cùng phiên Kaggle, quota tương đương 4 CPU, giới hạn RAM 30 GiB, một Uvicorn worker. API, DB và Locust chạy cùng máy. Mỗi lần có 15 giây warm-up và 60 giây đo, ở các mức 10, 50 và 100 virtual user.

Read/Lifecycle có một cặp A/C cho mỗi cấu hình. Matching có ba lượt mỗi bản cho mỗi cấu hình, với 24 ứng viên cố định trên sân riêng của từng người dùng. Benchmark gọi trực tiếp FastAPI để đối chiếu ứng dụng và DB. Kết quả qua Nginx HTTPS được nghiệm thu ở phần 6.2. [Thiết kế phép đo](result/bao-cao-benchmark-postgresql.md#1-thiết-kế-phép-đo)

`req/s` là số request thành công mỗi giây. P95 là mốc độ trễ mà khoảng 95% request có thời gian đáp ứng thấp hơn hoặc bằng mốc đó. Các số Matching dưới đây là trung bình kết quả của ba lượt.

Chi tiết tại [Benchmark](result/bao-cao-benchmark-postgresql.md)

### 6.2. Deployment, security và recovery

```text
Client → Nginx HTTPS → FastAPI → PostgreSQL
                         ↑
                Alembic hoàn tất trước API
```

#### Deployment và security tại ingress

- **Khởi động có kiểm soát** - Compose chờ PostgreSQL sẵn sàng, chạy Alembic thành công rồi mới khởi động API. API và migration dùng cùng image.
- **Rate limiting** - Nginx giới hạn theo IP với các nhóm login/register, ghi nghiệp vụ và đọc danh sách. Trong smoke test PostgreSQL, các đợt gửi dồn có **11/15** lượt đăng nhập, **37/60** lệnh Matching và **44/100** lượt tìm sân nhận `429`, kèm `Retry-After: 6` và correlation ID.
- **Body size limit** - request vượt body limit nhận `413`. `/metrics` qua ingress nhận `404`. Backend xác thực và kiểm quyền chủ kèo/chủ lượt trước thao tác thay đổi dữ liệu.

#### Backup, restore DB và rollback image

Đợt nghiệm thu tích hợp xác minh backup và restore vào database thứ hai trên cùng máy. Toàn bộ **12 bản ghi mẫu** khớp theo từng trường sau nhập và restore, gồm timestamp và status history. Kiểm tra đạt 6 foreign key, hai partial unique index, revision Alembic và sequence kế tiếp hợp lệ. API trỏ sang DB đã restore chạy đạt demo HTTPS.

Trong đợt này, lệnh backup mất **0,312 giây**, lệnh restore mất **0,256 giây**, gồm chi phí gọi Docker. Số đo restore chỉ bao phủ lệnh restore trên dữ liệu mẫu. Diễn tập ngắt PostgreSQL bằng `SIGKILL` ghi nhận `/health` trả `200`, `/ready` trả `503`, phát hiện sau **4,503 giây** và `/ready` trở lại `200` sau **6,199 giây**, tính từ khi bắt đầu ngắt DB.

Đợt kiểm thêm mất kết nối tới DB khi transaction duyệt đã cập nhật dữ liệu và đang ở sát commit. Sau DB phục hồi, kết nối mới xác nhận lượt tham gia vẫn `PENDING`, Matching vẫn `ACTIVE`. Bằng chứng này kiểm tra được atomicity của hai thay đổi trong tình huống sự cố đã diễn tập. Nhóm cũng tạo lại API bằng image dự phòng tương thích schema, chạy đạt demo HTTPS rồi chuyển lại image ứng viên.

Phạm vi phục hồi đã kiểm là môi trường cục bộ với dữ liệu nhỏ. Restore sang máy khác, lịch backup tự động và mục tiêu RPO/RTO vận hành cần nghiệm thu tiếp. Audit thao tác ghi được bàn giao ở mức đề xuất.
