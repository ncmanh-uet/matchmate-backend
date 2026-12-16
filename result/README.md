# MatchMate — Cải tiến kiến trúc và kết quả kiểm chứng

Tài liệu trình bày quá trình cải tiến backend tìm kèo cầu lông MatchMate, từ bản Phase 1 dùng SQLite đến bản modular monolith dùng PostgreSQL. Mục tiêu của nhóm là tăng khả năng xử lý tải ghi đồng thời, giữ đúng quy tắc đặt chỗ và hoàn thiện cách triển khai, bảo vệ, phục hồi hệ thống.

Nội dung dựa trên mã nguồn, benchmark Kaggle ngày 10/12/2026 và các đợt nghiệm thu được ghi nhận đến ngày 11/12/2026. Số liệu dưới đây được tổng hợp từ các báo cáo đã lưu trong repo.

## 1. Kiến trúc và design pattern của bản cũ

### 1.1. Kiến trúc cũ

Bản Phase 1 là một ứng dụng FastAPI triển khai chung, chia theo tính năng và phân lớp. Ba nhóm chính trong `app/features/` là `auth`, `discovery` và `sessions`. Trong đó, Discovery phụ trách cả tìm sân, tìm kèo và tạo yêu cầu ghép nhóm.

```text
Client → FastAPI → Router → Service → Repository → SQLite
```

Router nhận request và dựng response. Service xử lý nghiệp vụ. Repository truy cập dữ liệu bằng SQLAlchemy. SQLite lưu dữ liệu trong file và giao dịch ghi sử dụng `BEGIN IMMEDIATE`.

### 1.2. Các design pattern đã có

- **Service Layer** tập trung các ca sử dụng như tạo kèo, tham gia, duyệt và ghép nhóm trong service.
- **Repository** bao bọc truy vấn và thao tác lưu trữ, cung cấp các phương thức phục vụ nghiệp vụ.
- **Unit of Work** quản lý giao dịch đọc, ghi, commit và rollback. Bản cũ đã dùng giao dịch để bảo vệ sức chứa và lịch chơi.
- **Ports & Adapters và Dependency Injection** dùng các `Protocol` như `Clock`, `UnitOfWork`, repository và `MatchingRequestWriter`. Dependency tạo đối tượng cụ thể rồi truyền vào service.
- **Data Mapper và DTO** chuyển ORM model sang record nghiệp vụ, tách dữ liệu lưu trữ khỏi dữ liệu trao đổi giữa các tầng.

JWT middleware, kiểm quyền host/chủ lượt, Argon2 và schema validation cũng đã có. Đây là nền tảng nhóm kế thừa khi cải tiến hệ thống. Phần khảo sát ban đầu và các khoảng trống thiết kế được ghi trong [đề xuất kiến trúc, mục 1.2–1.3](../docs/Architecture_Phase2/de-xuat-kien-truc.md).

## 2. Vấn đề của bản cũ khi đo tải

### 2.1. Tranh chấp quyền ghi trên SQLite

Với `BEGIN IMMEDIATE`, các giao dịch ghi phải chờ quyền ghi của cùng cơ sở dữ liệu. Vì vậy, thao tác trên các sân hoặc người dùng khác nhau vẫn có thể cản nhau. Khi tải ghi tăng, thời gian chờ tích lũy và có thể dẫn đến lỗi DB bận.

Trong benchmark đối chiếu A/C ngày 10/12, Matching ở 100 người dùng ghi nhận tổng cộng **196 lỗi `HTTP_503:DATABASE_BUSY`** trong sáu cửa sổ đo của bản SQLite. P95 lên khoảng **3,7–4,1 giây**. Lifecycle ở 50 người dùng dừng trong warm-up với 28 request lỗi. Ở 100 người dùng, quá trình login gặp `ReadTimeout`, nên chưa đi đến cửa sổ đo nghiệp vụ. [Báo cáo benchmark](bao-cao-benchmark-postgresql.md)

Các lỗi Lifecycle trước cửa sổ đo có mức thông tin khác nhau. JSON tổng hợp chưa ghi mã HTTP của 28 lỗi warm-up ở 50 người dùng, còn lỗi ở 100 người dùng xảy ra tại login. Bằng chứng xác nhận riêng lỗi `DATABASE_BUSY` đến từ bài Matching.

### 2.2. Chi phí tính toán Matching trong giao dịch ghi

Thuật toán cũ sắp xếp ứng viên theo `created_at`, `id`, rồi duyệt tổ hợp để lấy nhóm hợp lệ đầu tiên. Với kèo đôi, người gọi cần thêm ba người, số tổ hợp có thể phải xét là `n(n−1)(n−2)/6`.

Trường hợp nhóm hợp lệ nằm cuối hoặc hoàn toàn không có nhóm phù hợp làm tăng số tổ hợp phải kiểm tra. Việc tính toán diễn ra trước commit nên kéo dài thời gian giữ giao dịch ghi và ảnh hưởng đến các request khác đang chờ.

### 2.3. Ranh giới trách nhiệm và giao dịch cần thống nhất

Discovery vừa thực hiện truy vấn đọc vừa tạo yêu cầu Matching. Một số luồng mở giao dịch trong service, trong khi Auth và tạo kèo mở giao dịch ở dependency. Router tạo kèo còn trực tiếp lắp repository cụ thể. Việc thay đổi nghiệp vụ hoặc kiểm thử transaction vì thế phải xét nhiều điểm khởi tạo khác nhau.

Ở phía triển khai, bản cũ có Docker và health check cơ bản. Phiên bản mới bổ sung cổng HTTPS, giới hạn lưu lượng, readiness kiểm tra DB, đo lường nội bộ và quy trình khôi phục có bằng chứng nghiệm thu. [Khảo sát hiện trạng](../docs/Architecture_Phase2/de-xuat-kien-truc.md)

## 3. Kiến trúc mới

Nhóm phát triển kiến trúc **modular monolith phân lớp theo module, áp dụng dependency inversion**. Một ứng dụng FastAPI phục vụ năm module nghiệp vụ, dùng chung PostgreSQL và ranh giới giao dịch trong tiến trình.

```text
Client → Nginx HTTPS → FastAPI → PostgreSQL
                         │
                         ├── Auth       tài khoản, JWT và hồ sơ người chơi
                         ├── Catalog    danh mục sân
                         ├── Discovery  tìm kiếm kèo
                         ├── Matching   nhu cầu và gợi ý nhóm
                         └── Sessions   tạo, tham gia, duyệt, rút và hủy kèo
```

Trong mỗi module, `routers/` xử lý HTTP, `services/` điều phối ca sử dụng, `rules.py` chứa quy tắc nghiệp vụ và `repositories/` thực hiện truy cập dữ liệu. `records.py` chứa dữ liệu Python, `schemas.py` mô tả request/response và `dependencies.py` lắp ghép đối tượng. Các module có ORM model tại nơi sở hữu dữ liệu. [Cấu trúc hiện tại](../docs/kien-truc.md)

PostgreSQL là cơ sở dữ liệu của luồng triển khai chính. SQLite tiếp tục phục vụ hồi quy và nhập dữ liệu lịch sử. Compose khởi động PostgreSQL, chạy migration Alembic, khởi động API rồi đưa Nginx vào phục vụ. [Cấu hình triển khai](../compose.yaml)

## 4. Pattern và cách tổ chức được bổ sung, hoàn thiện

### 4.1. CQRS ở mức logic

Nhóm tách đường đọc tìm kèo vào Discovery và đường ghi nhu cầu ghép nhóm vào Matching. Query service dùng giao dịch đọc và trả DTO phục vụ hiển thị. Command service quản lý cập nhật, kiểm tra bất biến và commit. Hai đường dùng chung PostgreSQL với tính nhất quán giao dịch. [Discovery service](../src/modules/discovery/services/sessions.py) · [Matching service](../src/modules/matching/services/requests.py)

### 4.2. Tách thuật toán Matching theo hướng Strategy

Thuật toán chọn nhóm được đưa vào hàm thuần `find_group()` trong module Matching. Hàm nhận record Python và trả gợi ý hoặc `None`, giúp kiểm thử thuật toán độc lập với HTTP và DB. Quy tắc chọn nhóm hợp lệ đầu tiên đã có từ bản cũ. Đóng góp mới là tách trách nhiệm và tối ưu việc tìm kiếm.

Trong mã hiện tại, service gọi trực tiếp `rules.find_group()`. Mức áp dụng Strategy thể hiện ở việc tách thuật toán thành một đơn vị riêng. [Thuật toán Matching](../src/modules/matching/rules.py) · [Kiểm thử thuật toán](../tests/matching/test_strategy.py)

### 4.3. Chuẩn hóa Service Layer, Unit of Work và Ports & Adapters

Service sở hữu thời điểm mở giao dịch và commit. Dependency tập trung vào lắp ghép. Các repository tham gia một ca sử dụng dùng chung session và giao dịch. Sessions gọi port `MatchingRequestWriter` để đóng nhu cầu trùng lịch, được nối với adapter SQLAlchemy ở dependency.

Repository, Unit of Work, DTO, DI và các port là các pattern được kế thừa rồi áp dụng nhất quán hơn. Checker kiến trúc kiểm tra import giữa các tầng, truy cập phần nội bộ của module và vòng phụ thuộc giữa module. [Ports](../src/common/ports.py) · [Wiring Sessions](../src/modules/sessions/dependencies.py) · [Checker kiến trúc](../scripts/check_architecture.py)

### 4.4. Reverse Proxy và Rate Limiting ở cổng vào

Nginx đảm nhiệm kết thúc TLS, chuyển tiếp request, giới hạn tần suất và kích thước body. Backend tiếp tục kiểm JWT và quyền thao tác trên dữ liệu. Log Nginx và API dùng mã tương quan để theo dõi request qua hai thành phần. [Cấu hình Nginx](../deploy/nginx/nginx.conf)

## 5. Cách xử lý mới của nhóm

### 5.1. Chuyển cơ chế đồng thời sang khóa theo tài nguyên nghiệp vụ

Trên PostgreSQL, nhóm dùng khóa hàng để tuần tự hóa các thao tác có thể vi phạm cùng một bất biến. Các thao tác trên tài nguyên độc lập có khả năng tiến hành đồng thời.

- **Tạo kèo** khóa người tạo, kiểm lịch chồng rồi ghi kèo, lượt host `ACCEPTED` và đóng Matching chồng lịch trong cùng giao dịch.
- **Duyệt người chơi** khóa session trước rồi khóa người chơi, đọc lại trạng thái và thời gian, kiểm quyền, điều kiện tham gia, sức chứa và lịch chồng trước khi cập nhật.
- **Hủy kèo** khóa session và các người dùng liên quan theo thứ tự ID để áp dụng quy trình khóa thống nhất.

Giao dịch ghi dùng `READ COMMITTED`. Giao dịch đọc dùng `REPEATABLE READ, READ ONLY` để các truy vấn trong một thao tác đọc có cùng snapshot. Các ràng buộc DB tiếp tục giữ tính hợp lệ của dữ liệu. [Unit of Work](../src/common/unit_of_work.py) · [Giao thức khóa](../docs/Implementation/phase3-member1.md#booking-locks)

### 5.2. Giữ nguyên tử giữa đặt chỗ và đóng Matching

Khi duyệt thành công, lượt tham gia chuyển sang `ACCEPTED` và yêu cầu Matching chồng lịch chuyển sang `CLOSED/CONFIRMED` trên cùng connection. Nếu có lỗi trước commit, cả hai thay đổi được rollback. Thao tác hủy kèo cũng cập nhật kèo và các lượt tham gia đang hoạt động trong một giao dịch. [Service duyệt](../src/modules/sessions/services/participations.py) · [Matching writer](../src/modules/matching/repositories/closures.py)

### 5.3. Giảm công việc trong đường xử lý Matching

Nhóm lọc yêu cầu bằng SQL và đọc hồ sơ ứng viên theo lô. Trong thuật toán, bước tiền lọc loại các ứng viên không tương thích với người gọi. Khi xét kèo đôi, nhóm con không hợp lệ được bỏ sớm trước khi ghép thêm người tiếp theo. Phép kiểm nhóm đầy đủ vẫn quyết định kết quả và thứ tự `created_at`, `id` được giữ để đảm bảo kết quả first-valid.

Tính toán Matching hiện vẫn nằm trước commit nhằm rollback được toàn bộ thao tác thay yêu cầu nếu thuật toán lỗi. Giảm chi phí tìm kiếm giúp giảm phần thời gian tính toán trong giao dịch. Với Auth, hash và verify mật khẩu được đưa ra ngoài giao dịch để giảm thời gian chiếm tài nguyên DB. [Luồng Matching](../src/modules/matching/services/requests.py) · [Auth service](../src/modules/auth/services/auth.py)

### 5.4. Hoàn thiện triển khai và khả năng quan sát

Migration Alembic được chạy trước API để kiểm soát phiên bản schema. API và PostgreSQL hoạt động trên mạng nội bộ, Nginx công bố cổng truy cập. `/health` phản ánh tiến trình, `/ready` kiểm tra truy cập DB. Metrics ghi nhận độ trễ HTTP, thời gian giao dịch, chờ kết nối, chờ khóa và thời gian chọn nhóm để hỗ trợ phân tích tải. [Compose](../compose.yaml) · [Telemetry DB](../src/common/db_telemetry.py) · [Hướng dẫn vận hành](../docs/cai-dat-va-tai.md)

## 6. Kết quả đạt được

### 6.1. Hiệu năng nghiệp vụ

#### Điều kiện so sánh

Benchmark A/C so sánh **A — Phase 1 SQLite tại `859df13`** với **C — bản PostgreSQL tại `e69a21e`**. Hai bản chạy xen kẽ trong cùng phiên Kaggle, quota tương đương 4 CPU, giới hạn RAM 30 GiB, một Uvicorn worker. API, DB và Locust chạy cùng máy. Mỗi lần có 15 giây warm-up và 60 giây đo, ở các mức 10, 50 và 100 người dùng ảo.

Read/Lifecycle có một cặp A/C cho mỗi cấu hình. Matching có ba lượt mỗi bản cho mỗi cấu hình, với 24 ứng viên cố định trên sân riêng của từng người dùng. Benchmark gọi trực tiếp FastAPI để đối chiếu ứng dụng và DB. Kết quả qua Nginx HTTPS được nghiệm thu ở phần 6.2. [Thiết kế phép đo](bao-cao-benchmark-postgresql.md#1-thiết-kế-phép-đo)

`req/s` là số request thành công mỗi giây. P95 là mốc độ trễ mà khoảng 95% request có thời gian đáp ứng thấp hơn hoặc bằng mốc đó. Các số Matching dưới đây là trung bình kết quả của ba lượt.

#### Lifecycle hoàn thành được tải ghi cao hơn

- **10 người dùng** — throughput tăng từ **28,88 lên 30,96 req/s**, tương ứng **7,2%**. P95 giảm từ **130 xuống 51 ms**, tương ứng **60,77%**. Cả hai bản có 0 lỗi trong cửa sổ đo.
- **50 người dùng** — bản SQLite dừng tại warm-up với 28 request lỗi. PostgreSQL hoàn thành cửa sổ đo, đạt **59,57 req/s**, p95 **820 ms**, 0 lỗi.
- **100 người dùng** — bản SQLite gặp timeout tại login trong cả lượt đầu và lượt thử lại. PostgreSQL hoàn thành cửa sổ đo, đạt **60,03 req/s**, p95 **1.900 ms**, 0 lỗi.

Đóng góp thể hiện ở khả năng hoàn tất bài tải Lifecycle tại 50 và 100 người dùng. Tỷ lệ tăng throughput ở hai mức này để trống vì bản SQLite thiếu cửa sổ đo hợp lệ. Khi tăng PostgreSQL từ 50 lên 100 người dùng, throughput gần như chững lại và p95 tăng, cho thấy cấu hình đo đã xuất hiện giới hạn. [Kết quả Lifecycle](bao-cao-benchmark-postgresql.md#3-lifecycle) · [Dữ liệu từng lượt](read_lifecycle/results.json)

#### Matching cải thiện rõ ở 100 người dùng

- **Nhóm hợp lệ ở cuối danh sách (`late-valid`)** — throughput thành công tăng **33,60 → 55,32 req/s**, tương ứng **64,63%**. P95 giảm **3.711,70 → 440,12 ms**, tương ứng **88,14%**.
- **Không có nhóm hợp lệ (`no-solution`)** — throughput thành công tăng **31,79 → 57,03 req/s**, tương ứng **79,37%**. P95 giảm **4.133,81 → 356,75 ms**, tương ứng **91,37%**. Phản hồi hợp lệ của kịch bản này chứa `suggestion=null`.
- Qua sáu lượt ở 100 người dùng, SQLite có **196 lỗi `503 DATABASE_BUSY`** trong cửa sổ đo, còn PostgreSQL có **0 lỗi**. PostgreSQL cũng có 0 lỗi trong toàn bộ **34.389 request** đo được của bài Matching.

Ở 50 người dùng, throughput Matching tăng khoảng **2,88–3,86%**, p95 giảm khoảng **80,45–84,93%**. Ở 10 người dùng, throughput thay đổi dưới 1,1%, p95 giảm khoảng 22%, trong khi p99 tăng 11–17%. Lợi ích quan sát được rõ hơn khi tải tăng. [Kết quả Matching](bao-cao-benchmark-postgresql.md#4-matching) · [CSV đối chiếu](matching/comparison.csv)

#### Read có throughput gần như giữ nguyên, độ trễ tăng

Ở 100 người dùng, throughput thay đổi **65,47 → 65,20 req/s**, còn p95 tăng **62 → 100 ms**. Qua ba mức tải, chênh lệch throughput dưới 0,5%, p95 tăng khoảng 28–61%. Cả hai bản hoàn thành bài Read với 0 lỗi trong cửa sổ đo. Chi phí DB riêng tiến trình, pool và giao dịch đọc có thể góp phần vào chênh lệch độ trễ, cần phép đo thành phần để xác định mức đóng góp. [Kết quả Read](bao-cao-benchmark-postgresql.md#2-read) · [CSV Read/Lifecycle](read_lifecycle/comparison.csv)

#### Tính đúng đắn đi cùng kết quả tải

Các lần kiểm tra sau benchmark hoàn tất ghi nhận dữ liệu thỏa các bất biến được kiểm. Trong đợt nghiệm thu cạnh tranh PostgreSQL ngày 06/12, **2.004 ca** đạt, gồm 1.000 lần hai lệnh duyệt tranh chỗ cuối, 1.000 lần duyệt cùng người chơi vào hai lịch chồng và bốn ca vòng đời bổ sung. Kết quả ghi nhận 0 lượt vượt sức chứa, 0 lịch `ACCEPTED` chồng nhau và 0 timeout hạ tầng trong đợt này.

Kiểm thử HTTP trên SQLite và PostgreSQL còn chủ động gây lỗi trước và sau bước đóng Matching, rồi đọc bằng session mới để xác nhận cả quyết định duyệt và yêu cầu Matching được rollback. [Nghiệm thu cạnh tranh và rollback](../docs/Implementation/phase4-member1.md)

#### Phạm vi diễn giải kết quả

Số đo A/C phản ánh tổng hợp thay đổi ứng dụng, transaction, thuật toán và DB. Việc đo riêng biến thể refactor trên SQLite sẽ giúp xác định đóng góp từng phần, nhưng biến thể này chưa có trong kết quả bàn giao. Read/Lifecycle có một cặp mỗi cấu hình, Matching có ba lượt. P95 và p99 Matching là trung bình percentile từng lượt, bao gồm thời gian request lỗi. Workload có thời gian chờ giữa các thao tác, nên throughput ghi nhận gắn với cấu hình bài đo.

### 6.2. Triển khai, bảo vệ và phục hồi hệ thống

Phần này trình bày các kiểm chứng chức năng và vận hành, dùng luồng triển khai sau.

```text
Client → Nginx HTTPS → FastAPI → PostgreSQL
                         ↑
                Alembic hoàn tất trước API
```

#### Triển khai và bảo vệ cổng vào

- **Khởi động có kiểm soát** — Compose chờ PostgreSQL sẵn sàng, chạy Alembic thành công rồi mới khởi động API. API và migration dùng cùng image.
- **HTTPS và mạng nội bộ** — demo qua HTTPS đạt các luồng đăng ký, đăng nhập, Matching và vòng đời Sessions. Cổng API và DB nằm trong mạng nội bộ của stack.
- **Rate limiting** — Nginx giới hạn theo IP với các nhóm login/register, ghi nghiệp vụ và đọc danh sách. Trong smoke test PostgreSQL ngày 06/12, các đợt gửi dồn có **11/15** lượt đăng nhập, **37/60** lệnh Matching và **44/100** lượt tìm sân nhận `429`, kèm `Retry-After: 6` và mã tương quan.
- **Giới hạn đầu vào** — request vượt body limit nhận `413`. `/metrics` qua ingress nhận `404`. Backend xác thực và kiểm quyền chủ kèo/chủ lượt trước thao tác thay đổi dữ liệu.
- **Theo dõi và bảo vệ dữ liệu nhạy cảm** — request ID khớp giữa response, log Nginx và log API. Các giá trị thử nghiệm nhạy cảm được kiểm tra đã được loại khỏi log và phản hồi lỗi. Diễn tập đổi khóa JWT xác nhận token cũ nhận `401`, token mới nhận `200`.

Các phản hồi `429` chứng minh cổng vào thực thi chính sách giới hạn. Số request được nhận ở đợt gửi dồn phụ thuộc tốc độ gửi, burst và thời gian chạy. [Nghiệm thu HTTPS và rate limit](../docs/Implementation/phase4-member3.md#demo-qua-https) · [Cấu hình Nginx](../deploy/nginx/nginx.conf)

#### Backup, phục hồi DB và quay lui image

Đợt nghiệm thu tích hợp ngày 11/12 xác minh backup và restore vào database thứ hai trên cùng máy. Toàn bộ **12 bản ghi mẫu** khớp theo từng trường sau nhập và restore, gồm timestamp và lịch sử trạng thái. Kiểm tra đạt 6 khóa ngoại, hai unique index có điều kiện, revision Alembic và sequence kế tiếp hợp lệ. API trỏ sang DB đã phục hồi chạy đạt demo HTTPS.

Trong đợt này, lệnh backup mất **0,312 giây**, lệnh restore mất **0,256 giây**, gồm chi phí gọi Docker. Số đo restore chỉ bao phủ lệnh phục hồi trên dữ liệu mẫu. Diễn tập ngắt PostgreSQL bằng `SIGKILL` ghi nhận `/health` trả `200`, `/ready` trả `503`, phát hiện sau **4,503 giây** và `/ready` trở lại `200` sau **6,199 giây**, tính từ khi bắt đầu ngắt DB.

Đợt ngày 07/12 kiểm thêm mất DB khi giao dịch duyệt đã cập nhật dữ liệu và đang ở sát commit. Sau DB phục hồi, kết nối mới xác nhận lượt tham gia vẫn `PENDING`, Matching vẫn `ACTIVE`. Bằng chứng này kiểm tra được tính nguyên tử của hai thay đổi trong tình huống sự cố đã diễn tập. Ngày 11/12, nhóm cũng tạo lại API bằng image dự phòng tương thích schema, chạy đạt demo HTTPS rồi chuyển lại image ứng viên. [Nghiệm thu tích hợp ngày 11/12](../docs/Implementation/phase4-final.md) · [Diễn tập mất DB và quay lui ngày 07/12](../docs/Implementation/phase4-member2.md#diễn-tập-mất-postgresql-và-quay-lui-image)

Phạm vi phục hồi đã kiểm là môi trường cục bộ với dữ liệu nhỏ. Khôi phục sang máy khác, lịch backup tự động và mục tiêu RPO/RTO vận hành cần nghiệm thu tiếp. Audit thao tác ghi được bàn giao ở mức đề xuất. [Phạm vi bàn giao](../docs/Implementation/phase4-final.md#hiệu-năng-và-audit)

#### Kiểm thử tích hợp

Báo cáo tích hợp ngày 11/12 ghi nhận **520 test đạt, 0 lỗi, 0 bỏ qua**, bao gồm SQLite và PostgreSQL thực. Ruff lint, format và checker kiến trúc đạt. Đây là kết quả hồi quy tích hợp được ghi nhận riêng với đợt 2.004 ca cạnh tranh ngày 06/12. [Báo cáo kiểm thử tích hợp](../docs/Implementation/phase4-final.md#kiểm-thử-chức-năng-và-bảo-mật)

## 7. Gợi ý trình bày trực tiếp

**Mở đầu.** “Bản cũ đã có phân lớp, Repository và Unit of Work. Khi đo tải ghi đồng thời, SQLite xuất hiện tranh chấp quyền ghi và Matching mất nhiều thời gian xét tổ hợp. Nhóm tập trung cải tiến ranh giới module, quản lý transaction, khóa theo tài nguyên và thuật toán chọn nhóm.”

**Trình bày thiết kế.** Giới thiệu năm module, chỉ ra đường đọc Discovery và đường ghi Matching, sau đó đi qua một luồng duyệt có khóa session, khóa người chơi, kiểm sức chứa và đóng Matching trong cùng giao dịch.

**Trình bày hiệu năng nghiệp vụ.** Bắt đầu bằng Lifecycle hoàn tất 50/100 người dùng, tiếp đến Matching tăng throughput thành công 65–79% và giảm p95 88–91% ở 100 người dùng. Nêu cả Read có throughput gần như giữ nguyên và p95 tăng. Giải thích điều kiện benchmark và phạm vi so sánh A/C.

**Chuyển sang triển khai.** “Phần benchmark vừa rồi cho thấy bản mới xử lý tải nghiệp vụ ra sao. Tiếp theo, em trình bày cách nhóm triển khai HTTPS, giới hạn lưu lượng ở cổng vào và kiểm chứng phục hồi khi PostgreSQL gặp sự cố.”

**Minh họa bằng chứng.** Mở kết quả smoke test `429`, chỉ ra thứ tự migration → API trong Compose, sau đó trình bày backup/restore và kết quả readiness khi mất DB. Gắn từng kết quả với ngày nghiệm thu và dữ liệu thử tương ứng.
