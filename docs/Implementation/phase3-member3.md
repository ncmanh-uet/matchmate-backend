# Phase 3 · Bàn giao Member 3

> Các lệnh Compose mang tên phase/member trong tài liệu này ghi cấu hình lịch sử. Luồng chạy hiện tại dùng một [compose.yaml](../../compose.yaml), xem [hướng dẫn vận hành](../cai-dat-va-tai.md).

Bản refactor bàn giao ngày 02/12/2026, với mốc trước refactor tại `8643e05`. Lượt nghiệm thu Phase 3 ngày 06/12/2026 dùng bản tích hợp `b7efaaa` cùng các kiểm thử bổ sung trong lần bàn giao này. Các kết quả SQLite tháng 11 nằm trong [báo cáo Phase 2](phase2-member3.md).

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

Các test chạy cả hai thứ tự với tạo và duyệt kèo, bốn ca trên mỗi DB. Cả tám ca đạt trên SQLite và PostgreSQL 17.12. Sau khi cả hai lệnh hoàn tất, test mở session khác để kiểm tra lịch `ACCEPTED` đã được lưu và không còn yêu cầu Matching chồng giờ ở trạng thái `ACTIVE`. [Test tranh chấp](../../tests/matching/test_concurrency.py) · [Test rollback](../../tests/matching/test_service.py) · [CI](../../.github/workflows/ci.yml)

## Ingress và số đo

Log JSON tại stdout ghi mốc UTC, `request_id`, mẫu route, method, status, thời lượng và mã lỗi nếu có. Log Matching có thêm số ứng viên sau lọc, thời lượng chọn nhóm và kết quả chọn. Đo cả trường hợp có và không có gợi ý. Request ID dùng để nối với response, còn nhãn metrics dùng các giá trị hữu hạn như mẫu route, method, status và kết quả. [HTTP telemetry](../../src/common/http_telemetry.py) · [Histogram](../../src/common/metrics.py)

`/metrics` xuất histogram từ API để collector có thể đọc trên mạng nội bộ. Nginx trả `404` với tuyến này qua ingress. [Cấu hình Nginx](../../deploy/nginx/nginx.conf) · [Kiểm tra ingress](../../scripts/check_ingress.py)

File Compose bổ sung cho demo HTTPS đặt API và PostgreSQL trên mạng backend. CI chạy migration, seed, khởi động API rồi chạy kiểm tra HTTPS, phân quyền, body limit và rate limit. [Compose PostgreSQL ingress](https://github.com/ncmanh-uet/matchmate-backend/blob/7482d98/compose.ingress.postgres.yaml) · [Cách chạy](../cai-dat-va-tai.md#luồng-chạy-chính)

Nginx giới hạn theo IP cho ba nhóm tuyến. Đăng ký/đăng nhập dùng 10 request/phút (burst 5), ghi dùng 10 request/giây (burst 20), tìm kiếm công khai dùng 20 request/giây (burst 40). Proxy ghi đè `X-Forwarded-For` và `X-Forwarded-Proto`, xóa header định danh do client gửi. Uvicorn chỉ tin địa chỉ của proxy trên mạng backend. [Chính sách ingress](phase2-member3.md#152-giới-hạn-và-danh-tính) · [Cấu hình tin cậy proxy](https://github.com/ncmanh-uet/matchmate-backend/blob/7482d98/compose.ingress.yaml)

API áp thêm **5 lượt đăng nhập trong 60 giây** theo email đã chuẩn hóa và **60 lệnh ghi trong 10 giây** theo ID của người dùng đã xác thực. Lượt đăng nhập hợp lệ về cấu trúc được đếm trước khi tra mật khẩu. Lệnh ghi được đếm sau khi xác thực JWT và trước khi vào handler. Khi vượt giới hạn, API trả `429 RATE_LIMITED` cùng `Retry-After` và request ID. Thời gian chờ hết theo cửa sổ hiện tại. Gửi thêm request bị từ chối trong cửa sổ không kéo dài hạn chờ.

Bộ đếm nằm trong bộ nhớ của tiến trình API, phù hợp với Compose demo một worker. Mỗi loại giữ tối đa 10.000 khóa còn hiệu lực. Khi đầy, khóa mới phải chờ đến lúc cửa sổ cũ nhất hết hạn. Khóa đăng nhập dùng bản băm của email đã chuẩn hóa. Log và nhãn metrics không chứa email, token hay ID người dùng. Nếu triển khai nhiều worker hoặc replica và cần giữ cùng hạn mức, cần dùng bộ đếm dùng chung. [Limiter](../../src/modules/auth/rate_limits.py) · [Kiểm thử theo danh tính](../../tests/auth/test_rate_limits.py)

## Nghiệm thu PostgreSQL ngày 06/12/2026

Toàn bộ suite đạt **453 ca, 0 ca bỏ qua** trên Windows với Python 3.14.2 và PostgreSQL 17.12 chạy bằng Docker.

- Cùng tám ca corpus Matching qua HTTP trên mỗi DB giữ kết quả chọn nhóm, phí, dữ liệu riêng tư và trạng thái `REPLACED` sau commit.
- Ca Discovery đổi trạng thái sân trên kết nối khác ngay sau truy vấn đếm. Trang đang đọc vẫn thấy sân và có `total` khớp snapshot cũ. Request mới thấy sân đã ngừng hoạt động.
- Kiểm thử telemetry đối chiếu request ID trên lỗi `401`, `422`, `503` và kiểm tra số ứng viên, thời gian chọn nhóm cho cả hai kết quả có và không có gợi ý.

Ruff, kiểm tra định dạng và checker kiến trúc đều đạt. Các ca kiểm thử âm xác nhận checker phát hiện import sai tầng và vòng phụ thuộc. Cấu trúc phản hồi thành công của Catalog, Discovery và Matching khớp bản OpenAPI tại `b7efaaa`. OpenAPI bổ sung lỗi `429` cho đăng nhập và các lệnh ghi cần JWT. [Corpus](../../tests/integration/test_phase1_matching_corpus.py) · [Discovery snapshot](../../tests/discovery/test_queries.py) · [Kiểm thử kiến trúc](../../tests/test_architecture.py)

Sau khi đặt `MATCHMATE_TEST_POSTGRES_URL` theo [hướng dẫn Member 2](phase3-member2.md#migration-và-nhập-lịch-sử-sqlite), chạy lại các kiểm tra của Member 3 bằng:

```powershell
python -m pytest -q -rs tests/matching tests/discovery tests/catalog tests/integration/test_phase1_matching_corpus.py tests/auth/test_rate_limits.py tests/foundation/test_matching_request_writer.py tests/foundation/test_telemetry.py tests/test_architecture.py
```

## Nghiệm thu HTTPS ngày 06/12/2026

Đã chạy demo qua Nginx với TLS được xác minh và PostgreSQL mới. Luồng HTTP hoàn thành bước tìm sân, tạo và thay thế Matching, nhận gợi ý, tạo kèo, tham gia, duyệt, rút và hủy. Các ca từ chối trả đúng `401`, `403`, `409` và `422`.

Sau demo, smoke test trả `413` cho body vượt giới hạn. Tải dồn nhận `429` ở 15/15 lượt đăng nhập, 40/60 lệnh ghi có JWT và 48/100 lượt tìm sân. Các phản hồi `429` ở ingress có `Retry-After: 6` cùng request ID. Gọi thẳng API từ container xác nhận lượt đăng nhập thứ sáu của cùng email chuẩn hóa và lệnh ghi thứ 61 của cùng người dùng nhận `429`.

Request `a6b414d750ac4f10839a366ac96e5a13` trả `401` khi thử header định danh giả. ID đó khớp giữa response, log Nginx và log API. Tuyến `/metrics` trả `404` qua Nginx. Khi đọc từ container API, cả histogram HTTP và hai histogram Matching đều có mẫu, gồm hai lần không có gợi ý và một lần có gợi ý. [Script demo](../../scripts/demo.py) · [Smoke test ingress](../../scripts/check_ingress.py) · [Hướng dẫn chạy](../cai-dat-va-tai.md#luồng-chạy-chính)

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

## Hoàn thiện nghiệp vụ Member 3 ngày 09/12/2026

Bản làm việc trên nền `e927392` giữ nguyên cấu trúc thư mục và hoàn thiện Catalog,
Matching, Discovery theo kế hoạch bảy bước. Cách viết tham chiếu mẫu local trong
`docs/style_code_of_mine`: biến rõ nghĩa, kiểm tra điều kiện trực tiếp và truy vấn
SQLAlchemy theo từng bước. Các điểm gọi và test được cập nhật cùng thay đổi nội bộ.

Matching lọc ứng viên theo caller trước, rồi duyệt kèo đôi theo thứ tự `i < j < k`.
Nhóm ba người gồm caller và hai ứng viên được kiểm trước vòng lặp người thứ tư.
Cặp sai trình hoặc policy bị loại sớm; nhóm đủ bốn người vẫn được kiểm lại. Giữ
first-valid, thứ tự `(created_at, id)`, phí của caller và ngân sách riêng từng người.
Test đối chiếu với vét cạn chạy 400 tình huống cố định. Các ca rank và policy với
400 ứng viên xác nhận chỉ cần kiểm một nhóm đủ bốn người thay vì duyệt những nhóm
chứa cặp đã biết không hợp lệ. [Thuật toán](../../src/modules/matching/rules.py) ·
[Test Strategy](../../tests/matching/test_strategy.py)

Service Matching chuyển datetime thiếu timezone thành `INVALID_TIME_WINDOW`, giữ
thứ tự lỗi hiện hành và không thay nhu cầu cũ khi kiểm tra thất bại. Mapper Matching
trả đúng Enum; hai truy vấn lịch chồng giờ chỉ xét kèo `OPEN` có lượt `ACCEPTED`.
Ca dữ liệu lệch trạng thái sau import xác nhận kèo đã hủy không chặn Matching.
[Service và repository tests](../../tests/matching/test_service.py)

Discovery nhận `SessionSearchInput` từ router. Service bổ sung thời gian từ Clock
và danh tính đã xác thực để tạo `SessionFilter`. Mapper phiên trả `PlayType`.
Truy vấn count dùng cùng điều kiện và snapshot với page, bỏ projection và join host;
chỉ cần subquery đếm lượt khi lọc chỗ trống. SQLite `EXPLAIN QUERY PLAN` khi không
lọc chỗ chỉ còn scan `sessions` và tìm `venues` theo khóa chính. Khi lọc chỗ,
subquery dùng index `ix_participations_session_status`. Các ca count/page và đổi
trạng thái sân giữa hai truy vấn đạt trên PostgreSQL.
[Discovery tests](../../tests/discovery/test_queries.py)

Đặc tả làm rõ hành vi đã có: quận rỗng tương đương không lọc; `host_me=true` lấy
lịch sử và bỏ qua `only_available`; `effective_status=ACTIVE` của POST mô tả nhu
cầu vừa tạo tại thời điểm xử lý. Không thêm endpoint đọc hoặc thay quy tắc đầu vào.
[Đặc tả](../dac-ta.md)

### Kiểm chứng tích hợp

Toàn bộ suite đạt **513 passed, 0 failed, 0 skipped** trên Windows, Python 3.14.2,
SQLite và PostgreSQL 17.12. PostgreSQL dùng container tạm riêng, mỗi fixture tạo
và xóa DB riêng. Các ca tích hợp Sessions/Identity, corpus, rollback và tranh chấp
đều đạt. Ruff, kiểm tra định dạng và checker kiến trúc đều đạt. Bằng chứng JUnit
lưu cục bộ tại [member3-seven-steps-tests.xml](../../artifacts/member3-seven-steps-tests.xml).

Đặt `MATCHMATE_TEST_POSTGRES_URL` tới PostgreSQL kiểm thử theo
[hướng dẫn Member 2](phase3-member2.md#migration-và-nhập-lịch-sử-sqlite), rồi chạy:

```powershell
$env:PYTHONUTF8 = '1'
.venv/Scripts/python.exe -B -m pytest -q -rs --tb=short -p no:cacheprovider --junitxml=artifacts/member3-seven-steps-tests.xml
.venv/Scripts/python.exe -m ruff check .
.venv/Scripts/python.exe -m ruff format --check .
.venv/Scripts/python.exe -B -m scripts.check_architecture
git diff --check
```

### Phép đo riêng hàm chọn nhóm

So sánh nguồn `rules.py` tại `e927392` với bản làm việc trên cùng dữ liệu, lấy
trung vị ba lần. Caller rank 9; ứng viên cũ nhất rank 7, những người còn lại rank 11;
tất cả là nam, policy ANY và đủ ngân sách. Mọi ứng viên hợp riêng với caller,
nhưng ứng viên đầu không hợp với các ứng viên sau. Kết quả ở cả hai bản đều là
caller và ba ứng viên rank 11 đầu tiên.

- 400 ứng viên: bản nền **81,726 ms**, bản mới **1,153 ms**.
- 800 ứng viên: bản nền **325,729 ms**, bản mới **2,329 ms**.

Đây là số đo hàm thuần trên máy local, không bao gồm DB, HTTP hoặc tranh chấp khóa.
Kết quả này không thay thế benchmark tải chính thức của phiên bản sẽ nộp báo cáo.

## Hướng dẫn đọc code Member 3 sau refactor ngày 11/12/2026

### Bắt đầu từ cấu trúc quen thuộc trong KTPM

`routers/`, `schemas.py` và `models.py` có vai trò tương tự dự án rạp phim.
MatchMate tách thêm `services/` để giữ nghiệp vụ và transaction, `repositories/`
để giữ SQL, `records.py` để truyền dữ liệu nội bộ. Cấu trúc thư mục được giữ nguyên.
Luồng chung: HTTP → router → service → repository → record → schema HTTP.

Các kiểu dữ liệu Matching cần phân biệt:

- `matching_schemas.CreateMatchingRequest`: Pydantic kiểm body HTTP, gồm timezone,
  kiểu số, phí và thời lượng. Dữ liệu không hợp lệ bị chặn trước service.
- `matching_records.CreateMatchingInput`: dữ liệu thuần router chuyển cho service.
- `MatchingRequestModel`: đối tượng SQLAlchemy đại diện hàng trong database.
- `MatchingRequestRecord`: bản dữ liệu thuần do repository dựng, các trạng thái là Enum.
- `MatchingCandidate`: ghép một request với thông tin công khai của người chơi.
- `matching_records.MatchingResult`: kết quả nghiệp vụ; router chuyển thành
  `matching_schemas.MatchingResult` để trả HTTP. Hai kiểu cùng tên nhưng khác vai trò.

`dependencies.py` là nơi lắp service. Trong Matching, `get_session()` trả session của
UoW khi repository gọi; `lock_matching_user()` gọi khóa với chính UoW đó. Việc khai
báo hàm chưa mở DB transaction. Service mở `with self._uow.write()` trước khi gọi
khóa và reader. Một profile reader thực hiện cả đọc một hồ sơ và đọc theo lô.
[Dependency Matching](../../src/modules/matching/dependencies.py)

### Lần theo GET /venues và GET /sessions

Đọc Catalog trước: router nhận query → tạo `VenueFilter` → service mở `uow.read()`
→ repository lọc sân active, đếm tổng và lấy trang theo ID → router dựng response.
Reader Catalog còn trả cả sân inactive khi module khác cần hiển thị lịch sử.
[Router sân](../../src/modules/catalog/routers/venues.py) ·
[Repository sân](../../src/modules/catalog/repositories/venues.py)

Discovery nhận `SessionSearchInput`, chưa có thời gian hoặc user ID nội bộ. Service
lấy Clock và principal để dựng `SessionFilter`. Public search chỉ lấy kèo mở,
chưa bắt đầu, sân active; `host_me` chỉ lấy kèo của người gọi, có cả lịch sử và bỏ
qua `only_available`. Count và page dùng cùng snapshot. SQL đếm chỗ dựa trên lượt
ACCEPTED, không dựa trên PENDING. Router chuyển rank số thành mã trình tại response;
việc chuyển này không sửa dữ liệu đã lưu.
[Service tìm kèo](../../src/modules/discovery/services/sessions.py) ·
[Test count/page](../../tests/discovery/test_queries.py)

### Lần theo POST /matching/requests

1. Router nhận body đã kiểm bởi schema và actor ID từ JWT; tạo input nội bộ.
2. Dependency cấp một service với các repository/reader dùng chung UoW.
3. Service mở giao dịch ghi, khóa user, rồi mới lấy Clock và đọc hồ sơ.
4. Kiểm hồ sơ, sân, thời gian, policy giới tính, phí của caller và lịch ACCEPTED
   chồng giờ theo thứ tự hiện hành. Chưa có thay đổi request nếu các kiểm tra này lỗi.
5. Đóng request ACTIVE cũ bằng REPLACED, tạo `new_request`; chưa commit.
6. Repository lấy `candidate_requests` cùng sân, giờ chính xác và loại kèo, còn
   ACTIVE, chưa bắt đầu, loại caller và người có lịch OPEN/ACCEPTED chồng giờ.
7. Reader đọc `candidate_profiles` theo lô. `build_candidates()` ghép theo thứ tự
   request, bỏ hồ sơ thiếu hoặc chưa có giới tính; không gọi DB trong từng vòng lặp.
8. `rules.find_group()` chạy trên dữ liệu thuần. Kèo đơn cần một ứng viên, kèo đôi
   cần ba. Giữ thứ tự `(created_at, id)`, lọc ứng viên không hợp caller và loại cặp
   sai trước khi xét người thứ ba. Kiểm chênh trình toàn nhóm ≤ 2, policy của mọi
   người và ngân sách riêng theo phí caller đề xuất; chọn nhóm hợp lệ đầu tiên.
9. Ghi số đo chọn nhóm; commit một lần. Không có nhóm vẫn lưu request và trả null.
10. Router dựng từng phần response, đổi rank thành mã trình. Gợi ý không chứa ngân
    sách của ứng viên và chưa tạo kèo, giữ chỗ hoặc xác nhận lịch cho bất kỳ ai.

[Router Matching](../../src/modules/matching/routers/requests.py) ·
[Service Matching](../../src/modules/matching/services/requests.py) ·
[Strategy](../../src/modules/matching/rules.py)

### Giao dịch, khóa và các trường hợp cần tự giải thích

UoW rollback khi có exception hoặc thoát mà chưa commit. Vì thay request, đọc ứng
viên và chọn nhóm vẫn trong cùng giao dịch, lỗi tại các bước đó khôi phục request
cũ. Clock là dependency để test điều khiển thời gian, tránh test phụ thuộc giờ máy.
Protocol mô tả phương thức mà service cần; adapter là phần thực hiện bằng SQLAlchemy.

- Tạo kèo/phê duyệt lấy khóa user chung với Matching. Nếu lịch được xác nhận trước,
  tạo Matching chồng giờ trả TIME_CONFLICT. Nếu Matching tạo trước, xác nhận lịch
  đóng nhu cầu bằng CONFIRMED trong cùng transaction với việc đặt chỗ.
- `SqlAlchemyMatchingRequestWriter.close_overlapping()` không tự commit; Sessions
  sở hữu commit. Hai lịch nối tiếp không chồng nhau theo khoảng `[start, end)`.
- Hủy nhu cầu kiểm đúng chủ sở hữu; gọi lại trên bản đã CLOSED giữ nguyên lý do và
  thời điểm đóng. Hủy kèo hoặc rút tham gia không tự mở lại nhu cầu Matching cũ.
- DATABASE_BUSY là lỗi tranh chấp/hạ tầng, khác lỗi nghiệp vụ TIME_CONFLICT.
  `finally` ghi telemetry cả khi thuật toán lỗi; telemetry không biến lỗi thành null.

[Test rollback](../../tests/matching/test_service.py) ·
[Test tranh chấp](../../tests/matching/test_concurrency.py) ·
[Test writer](../../tests/foundation/test_matching_request_writer.py)

### Trình tự tự học trong ba ngày

Ngày 1: lần luồng Catalog rồi Discovery; phân biệt model/schema/record, dependency
và UoW. Tự giải thích vì sao count/page cần cùng snapshot và host_me cần JWT.

Ngày 2: lần toàn bộ POST Matching, tự chọn nhóm với rank 7/9/11 và các policy khác
nhau. Giải thích vì sao hợp riêng caller chưa chắc hợp toàn nhóm, vì sao tỉa cặp vẫn
giữ first-valid, và vì sao ngân sách từng người không được cộng chung.

Ngày 3: lần các ca rollback, tranh chấp và writer xuyên Sessions; tự trình bày
request nào thắng khóa trước và trạng thái sau commit. Đọc báo cáo benchmark để
phân biệt thông lượng thành công, p95, lỗi 503, đo hàm và đo toàn HTTP. Không quy
toàn bộ cải thiện A/C cho riêng thuật toán hoặc riêng PostgreSQL. Các kết quả cũ
vẫn gắn đúng commit được ghi trong [báo cáo](../../result/bao-cao-benchmark-postgresql.md).

### Kiểm chứng đợt refactor dễ đọc

Bản trước refactor được chụp từ workspace ngày 11/12, gồm cấu hình PostgreSQL và
Compose mới của nhóm. Sau refactor, toàn bộ suite đạt **520 passed, 0 failed,
0 skipped** trên SQLite và PostgreSQL tạm, trong 99,63 giây. Ruff, format, checker
kiến trúc và kiểm tra whitespace đạt. OpenAPI khớp hoàn toàn bản chụp trước sửa;
8 trường hợp Matching và 57 trường hợp Discovery cho JSON giống bản trước.

Phép đo riêng dựng response thực hiện sau khi suite đã dừng, gồm 5 cặp đo luân
phiên thứ tự trước/sau, 2.000 lời gọi mỗi mẫu, lấy trung vị thời gian mỗi lời gọi:

- Matching có gợi ý kèo đôi: **101,933 µs → 28,156 µs**.
- Discovery một phiên: **40,398 µs → 13,517 µs**.

Đây là số đo chuyển dữ liệu trong Python, không phải độ trễ HTTP hoặc benchmark
tải. Thuật toán chọn nhóm và các truy vấn SQL không thay đổi trong đợt này.
Bằng chứng local: `artifacts/member3-readability-tests-20261211.xml` và
`artifacts/member3-readability-comparison-20261211.json`. Kết quả benchmark A/C
đã nộp trước đó vẫn thuộc các commit được ghi trong báo cáo riêng.
