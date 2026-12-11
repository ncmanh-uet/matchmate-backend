# Phase 1 · Thành viên 1 · Hiện trạng, hợp đồng và bàn giao

> Các lệnh Compose mang tên phase/member trong tài liệu này ghi cấu hình lịch sử. Luồng chạy hiện tại dùng một [compose.yaml](../../compose.yaml), xem [hướng dẫn vận hành](../cai-dat-va-tai.md).

Ngày cập nhật: **19/11/2026**.

Cấu trúc Auth và Sessions sau khi chuyển sang `src/` được ghi trong [báo cáo Phase 2](phase2-member1.md).

Tài liệu chỉ theo dõi phạm vi **Phase 1: khảo sát hiện trạng, kiểm thử làm mốc,
thống nhất hợp đồng và chuẩn bị bàn giao**. Các đầu việc xây adapter, refactor,
migration/import, wiring, cấu hình ingress thực tế và kiểm chứng PostgreSQL được
quản lý trong [kế hoạch triển khai](../Architecture_Phase2/kehoachtrienkhai-VN.md).

Nguồn đối chiếu:

- [Báo cáo hiện trạng thành viên 1](#6-hiện-trạng-và-hợp-đồng-tại-mốc-phase-1), commit làm mốc
  `696fbb1683eff430012f4db9db0701ec9a98fb01`.
- [Báo cáo thành viên 2](phase1-member2.md), đặc biệt mục 11 và đặc tả telemetry
  tại `7475ef9`.
- [Báo cáo thành viên 3](phase1-member3.md), đặc biệt mục 11–12 và xác nhận
  telemetry tại `43cd47e`.
- [Báo cáo tổng và bằng chứng bàn giao](phase1.md).

`[x]` nghĩa là đã có tài liệu, xác nhận hoặc bằng chứng được dẫn cụ thể.
`[ ]` nghĩa là đầu ra Phase 1 còn thiếu hoặc chưa đủ bằng chứng.
Kết quả kiểm thử bên dưới là kết quả đã ghi nhận, không phải lần chạy lại khi
rút gọn tài liệu này.

## 1. Phạm vi và trạng thái Phase 1

| Thành viên | Đã có | Còn cần để đóng Phase 1 |
| --- | --- | --- |
| **1 — Identity và Sessions** | Truy vết transaction/invariant, kiểm thử, quyền truy cập, xác nhận năm nhóm hợp đồng, đồng bộ tài liệu và checklist | Hoàn thành. |
| **2 — Persistence và vận hành** | Khảo sát SQLite/PostgreSQL, nguồn SQLite tổng hợp, PostgreSQL cục bộ, hợp đồng khóa/snapshot/lỗi, đích backup, đặc tả telemetry | Hoàn thành. |
| **3 — Catalog, Matching và Discovery** | Truy vết Matching, Catalog/profile/writer, phạm vi join đọc, ingress, xác nhận telemetry và bộ ca làm mốc | Hoàn thành. |

### 1.1. Điều kiện đóng Phase 1

- [x] Đã ghi commit khảo sát ban đầu, hành vi API và các invariant cần giữ.
- [x] Đã có bằng chứng kiểm thử Auth/Sessions và nguồn dữ liệu migration thử.
- [x] Đã ghi nhận lựa chọn của thành viên 2/3 và xác nhận của thành viên 1.
- [x] Đủ bộ ca Matching làm mốc theo mục 4.
- [x] Có đích backup ngoài máy ứng dụng cụ thể và người quản lý (mục 3).
- [x] Có danh sách telemetry đã thống nhất giữa thành viên 2/3.
- [x] Đồng bộ checklist/tài liệu và ghi bàn giao chung tại [báo cáo tổng](phase1.md).

### 1.2. Xác nhận chính thức từ thành viên 1

Người xác nhận: **người dùng phụ trách thành viên 1**, ngày **19/11/2026**.
Nguồn: xác nhận trực tiếp “Ok lets confirm them” sau khi rà soát năm nhóm hợp đồng.
Các lựa chọn dưới đây dựa trên phản hồi đã ghi của thành viên 2 và 3.

- [x] **UoW và khóa hàng:** mỗi command sở hữu transaction; repository, reader,
  locks và writer dùng chung UoW. Giữ `write()`, `read()`, `commit()`;
  `TransactionLocks.lock_session()` / `lock_user()` trả bool tồn tại/đã khóa.
  Khóa session trước user, theo ID tăng dần khi có nhiều hàng; đọc lại Clock và
  trạng thái sau khóa. PostgreSQL write dùng READ COMMITTED, read dùng
  REPEATABLE READ, READ ONLY; snapshot đọc bắt đầu ở truy vấn đầu tiên.
- [x] **Identity:** chấp nhận `PlayerProfile` bốn trường `id`, `display_name`,
  `skill_level: SkillLevel`, `gender: Gender`; reader đơn và batch do Identity
  sở hữu. `get_by_id()` trả DTO hoặc None; `get_by_ids()` trả dict, bỏ ID thiếu,
  loại ID trùng, đầu vào rỗng trả `{}`. Giữ `skill_to_rank()` và thứ tự ứng viên;
  loại candidate thiếu profile/UNSPECIFIED, giữ lỗi caller hiện hành.
- [x] **Catalog:** chấp nhận `VenueStatusReader.is_active() -> bool | None`,
  `VenueSummary` năm trường và `VenueReader` đơn/batch tại
  `app/features/catalog/contracts.py`. Đọc cả sân inactive cho lịch sử; batch
  tối đa 500 ID/câu, không giới hạn tổng kết quả. Giữ filter/count/order trước
  phân trang; chỉ cho phép join projection đọc đã thống nhất.
- [x] **Matching writer:** giữ
  `MatchingRequestWriter.close_overlapping(user_id, starts_at, ends_at, now)`;
  cùng transaction với tạo kèo/duyệt, không tự commit. CONFIRMED chỉ đóng ACTIVE
  chồng lịch; REPLACED dùng khi thay yêu cầu cũ. Chấp nhận đường dẫn đích
  `app/features/matching/infrastructure/matching_request_writer.py`, giữ tên lớp
  `SqlAlchemyMatchingRequestWriter` và composition root do thành viên 1 phụ trách.
- [x] **Error contract:** chấp nhận bảng phản hồi ở mục 1.3, gồm generic 500 cho
  cancellation chưa rõ nguồn hủy, `outcome=unknown` khi mất kết nối trong commit
  và không tự replay command. Trong các lỗi DB nêu dưới đây, chỉ BUSY có
  `Retry-After` mặc định.

Đây là xác nhận hợp đồng ở Phase 1; trạng thái xây các thành phần mới được theo
dõi ở kế hoạch triển khai riêng.

### 1.3. Hành vi lỗi đã thống nhất để bàn giao

Giữ envelope `error={code, message, details, request_id}` và header `X-Request-ID`.

| Tình huống | Phản hồi đã thống nhất | Details / header |
| --- | --- | --- |
| SQLite BUSY; PostgreSQL 55P03; pool timeout; 40P01/40001 | `503 DATABASE_BUSY` — `Hệ thống đang bận, vui lòng thử lại` | `{}`, `Retry-After: 1`; không tự retry command. |
| Statement timeout có ngữ cảnh tin cậy | `503 DATABASE_TIMEOUT` — `Thao tác dữ liệu vượt quá thời gian cho phép` | `{}`, không `Retry-After` mặc định. |
| Mất kết nối trước commit | `503 DATABASE_UNAVAILABLE` — `Không thể kết nối cơ sở dữ liệu` | `{}`, không `Retry-After`. |
| Mất kết nối trong commit, chưa rõ kết quả | `503 DATABASE_UNAVAILABLE` — `Chưa xác định được kết quả thao tác dữ liệu` | `{"outcome": "unknown"}`, không `Retry-After`; không khẳng định mutation chưa xảy ra. |
| SQLSTATE 57014 chưa rõ nguồn hủy | `500 INTERNAL_ERROR` — `Không thể xử lý yêu cầu` | `{}`, không `Retry-After` hoặc nội dung SQL/driver. |

Chỉ SQLSTATE 57014 hoặc việc đã cấu hình statement_timeout chưa đủ chứng minh
nguyên nhân timeout. Nhánh chưa rõ dùng generic handler; telemetry nội bộ phân
loại `query_cancelled_unknown`, không thêm exception domain cho cancellation.
Unique/FK/CHECK không tự đổi thành DATABASE_BUSY. Chi tiết thiết kế lỗi ở mục 9.2
và 10.2 của báo cáo thành viên 2.

## 2. Thành viên 1 · Checklist Phase 1

- [x] Truy vết nơi bắt đầu/commit transaction trong Auth và Sessions; liệt kê
  create, join, approve/reject, withdraw/cancel và các invariant.
- [x] Chạy các kiểm thử làm mốc, ghi phản hồi payload sai, thiếu xác thực,
  yêu cầu trùng và DELETE lặp; bổ sung ca commit thất bại.
- [x] Kiểm kê nơi sử dụng hồ sơ Identity và quyền truy cập route, gồm tìm kiếm
  công khai có chế độ `host_me=true` yêu cầu đăng nhập.
- [x] Thống nhất hợp đồng UoW/khóa với thành viên 2 và profile/Catalog/writer
  với thành viên 3; xác nhận được ghi ở mục 1.2.
- [x] Đồng bộ xác nhận trong hai bản báo cáo hiện trạng và checklist Phase 1
  của kế hoạch tổng.
- [x] Ghi bàn giao chung tại [báo cáo tổng](phase1.md).

Bằng chứng: [báo cáo thành viên 1](#6-hiện-trạng-và-hợp-đồng-tại-mốc-phase-1) ghi **160 ca đạt**,
gồm 29 ca mới; Ruff đạt. Các ca mới kiểm lỗi commit của bảy lệnh, ưu tiên 401,
khác biệt 422/503 và quyền riêng tư của chi tiết kèo. Mốc hiện tại: payload sai
khi DB đang bị khóa có thể trả 503 ở đăng ký/tạo kèo, nhưng trả 422 ở xin tham gia;
401 vẫn được ưu tiên trên route yêu cầu đăng nhập.

## 3. Thành viên 2 · Checklist Phase 1

- [x] Khảo sát `session.py`, `models.py`, `types.py`, `unit_of_work.py` và lỗi DB;
  ghi PRAGMA, timestamp, Boolean, partial index và sequence cần xử lý theo dialect.
- [x] Chuẩn bị [script nguồn SQLite tổng hợp](../../scripts/prepare_member2_phase1.py),
  manifest và [kiểm thử fixture](../../tests/foundation/test_member2_phase1_fixture.py).
  Bộ dữ liệu có lịch sử participation và matching đã thay thế; counts
  venues=1, users=3, sessions=1, participations=4, matching_requests=3.
- [x] Báo cáo đã chạy PostgreSQL cục bộ bằng
  [Compose riêng](https://github.com/ncmanh-uet/matchmate-backend/blob/7482d98/compose.phase1-member2.yaml): PostgreSQL 17.11, UTC,
  cổng loopback 55432, lock timeout 5s và statement timeout 15s.
- [x] Thống nhất thao tác khóa, lỗi timeout và thiết kế kiểm thử bằng connection
  độc lập: A/B có UoW riêng, kiểm `pg_backend_pid()`, điều phối Event/Barrier,
  đọc trạng thái cuối bằng connection C.
- [x] Phác thảo HTTPS proxy → API → PostgreSQL, mạng ingress/DB private, migration
  một lần trước API startup, liveness/readiness và quy trình backup/restore.
- [x] Ghi mục tiêu diễn tập: phát hiện DB mất kết nối 30 giây, API phục hồi 60 giây
  sau khi DB khỏe, RTO 30 phút, RPO 24 giờ nếu backup hằng ngày thành công.
- [x] Người dùng chốt ngày **19/11/2026**: app/DB trên máy thành viên 1;
  backup trên máy thành viên 2, tại `artifacts/backups/` tính từ gốc dự án
  `matchmate-backend/`, do thành viên 2 quản lý, không ghi ký tự ổ đĩa.
  Chi tiết tại [hồ sơ backup](phase1-member2.md#2-đích-backup-đã-chốt).
  Đây là xác nhận đích lưu Phase 1; chưa phải bằng chứng truyền tệp/restore đạt.
- [x] Chốt danh sách trường telemetry theo mục 4.1.

Bằng chứng do thành viên 2 báo cáo: hai ca fixture đạt; kết quả mới nhất của suite
foundation/architecture chọn lọc là **73 passed**, Ruff đạt, sau khi sửa khả năng
chạy trên Windows. Nguồn SQLite là dữ liệu tổng hợp; kết quả này chưa phải bằng
chứng import hoặc concurrency PostgreSQL.

## 4. Thành viên 3 · Checklist Phase 1

- [x] Truy vết tạo Matching, query sân/kèo và các phản hồi hiện tại: tạo thành công
  trả 201, gửi lại tạo ID mới và đóng bản cũ bằng REPLACED; không có nhóm hợp lệ
  trả `suggestion=null` nhưng vẫn lưu yêu cầu.
- [x] Ghi thứ tự ứng viên `(created_at, id)`, chọn first-valid, rank spread tối đa
  2, bộ lọc request/lịch và quy tắc hồ sơ thiếu/UNSPECIFIED theo query hiện hành.
- [x] Ghi quy tắc privacy: chỉ host có `management`, mỗi người chỉ thấy lượt của
  mình trong `my_participations`, gợi ý không lộ email hoặc ngân sách người khác.
- [x] Thống nhất port đóng matching chồng lịch trong UoW bên gọi, quyền sở hữu
  Catalog và projection đọc/join Discovery được phép; thành viên 1 đã xác nhận.
- [x] Ghi nhận topology private của thành viên 2 và mốc response timeout ingress
  demo 30 giây, không retry upstream POST; đây là lựa chọn thiết kế đã được chấp nhận.
- [x] Hoàn thiện bộ ca Matching với dữ liệu cố định, thứ tự ứng viên và kết quả
  tại [báo cáo tổng, mục 3](phase1.md#3-bộ-ca-matching-làm-mốc).
- [x] Cùng thành viên 2 chốt danh sách telemetry ở mục 4.1.

| Ca cần chuẩn bị | Kết quả mong đợi |
| --- | --- |
| Không có ứng viên | Lưu yêu cầu; không có gợi ý. |
| Thiếu ứng viên để đủ nhóm đơn/đôi | Lưu yêu cầu; không có gợi ý. |
| Đủ ứng viên nhưng không có nhóm hợp lệ | Lưu yêu cầu; không có gợi ý; ghi rõ điều kiện trình độ/giới tính/ngân sách làm nhóm bị loại. |
| Có nhiều nhóm hợp lệ | Chọn đúng nhóm hợp lệ đầu tiên theo thứ tự hiện hành. |
| Ứng viên cùng `created_at` | Dùng ID để phân xử thứ tự và chọn nhóm nhất quán. |

[Corpus tích hợp](../../tests/integration/test_phase1_matching_corpus.py) kiểm
các ca trên qua API và SQLite tạm.

### 4.1. Telemetry đã chốt

Ghi một danh sách chung cho benchmark và truy vết, phân công rõ bên cung cấp:

| Nhóm | Trường/số đo cần chốt |
| --- | --- |
| Request, thành viên 3 phụ trách | Correlation/request ID, route template, HTTP status, duration, error code. |
| Matching, thành viên 3 phụ trách | Candidate count và thời gian chọn nhóm. |
| DB, thành viên 2 phụ trách | Thời lượng lấy connection, lấy khóa và transaction. Chỉ đo thời gian chờ thuần nếu có hook phù hợp. |

Member 2 đặc tả tại `7475ef9`, Member 3 xác nhận tại `43cd47e` và Tech Lead chốt
context/export theo [đặc tả telemetry](phase1-member2.md#12-đặc-tả-telemetry-và-quy-trình-backuprestore).
Instrumentation nằm trong kế hoạch triển khai.

## 5. Checklist ghi nhận và xác nhận bàn giao

- [x] Đã có commit khảo sát, báo cáo hành vi và bằng chứng Auth/Sessions của thành viên 1.
- [x] Đã có dữ liệu nguồn, môi trường PostgreSQL cục bộ và khảo sát persistence của thành viên 2.
- [x] Đã ghi nhận năm nhóm hợp đồng được thành viên 1 xác nhận, cùng các phản hồi thành viên 2/3.
- [x] Corpus Matching làm mốc có ca nhiều nhóm hợp lệ và đồng hạng.
- [x] Thành viên 2 ghi đích backup trên máy thành viên 2, thư mục
  `artifacts/backups/` từ gốc dự án, do thành viên 2 quản lý (nguồn ở máy thành viên 1).
- [x] Chốt danh sách telemetry và bên cung cấp từng trường/số đo.
- [x] Đồng bộ trạng thái hợp đồng trong tài liệu cũ và checklist tổng.
- [x] Bàn giao chung tại [phase1.md](phase1.md), liên kết corpus, dữ liệu mẫu,
  kết quả kiểm thử và hợp đồng đã chốt.

Các mục trên hoàn thành phạm vi Phase 1 theo kế hoạch.

## 6. Hiện trạng và hợp đồng tại mốc Phase 1

Rà soát ngày **19/11/2026**, dựa trên commit ban đầu
`696fbb1683eff430012f4db9db0701ec9a98fb01`.
Thư mục làm việc đã có một thay đổi về ký tự xuống dòng trong `pyproject.toml`;
đợt rà soát này giữ nguyên thay đổi đó. Phần bàn giao bổ sung tài liệu và kiểm thử
hồi quy; chưa thay đổi hành vi ứng dụng hoặc cấu trúc cơ sở dữ liệu.

### Trạng thái checklist

| Hạng mục Phase 1 | Trạng thái | Bằng chứng / việc tiếp theo |
| --- | --- | --- |
| Truy vết transaction và liệt kê các điều kiện luôn phải đúng trong vòng đời kèo/lượt tham gia | Hoàn thành | Các phần bên dưới chỉ rõ nơi quản lý transaction và điều kiện của từng lệnh. |
| Chạy kiểm thử Auth/vòng đời, ghi nhận phản hồi và xác định kiểm thử cần có khi commit thất bại | Hoàn thành | Bộ kiểm thử hiện có và các ca mới xác minh rollback cùng phản hồi lỗi khi commit thất bại. Có lệnh chạy lại bên dưới. |
| Thống nhất UoW và thao tác khóa session/user với thành viên 2 | Hoàn thành | Chữ ký và bảo đảm transaction đã chốt trong báo cáo tổng. |
| Kiểm kê nơi sử dụng hồ sơ, quyền truy cập route và thống nhất hợp đồng hồ sơ/Catalog với thành viên 3 | Hoàn thành | Có bảng nơi sử dụng và bảng route bên dưới. Giao diện đã chốt trong báo cáo tổng. |

[Báo cáo tổng và quyết định bàn giao Phase 1](phase1.md).

### 1. Ranh giới transaction hiện tại

| Thao tác | Nơi mở transaction | Nơi commit | Công việc trong transaction |
| --- | --- | --- | --- |
| Đăng ký | `provide_registration_service()` trong [Auth dependencies](https://github.com/ncmanh-uet/matchmate-backend/blob/696fbb1683eff430012f4db9db0701ec9a98fb01/app/features/auth/dependencies.py) gọi `uow.write()` trước khi `yield` | Dependency commit sau khi hàm xử lý route trả về, với phạm vi dependency `function` của FastAPI | Kiểm tra email trùng, băm Argon2, insert/flush, dựng phản hồi. Hiện tại transaction ghi vẫn được giữ trong lúc băm mật khẩu. |
| Đăng nhập | `provide_login_service()` gọi `uow.read()` trước khi `yield` | Không commit; rollback/đóng transaction đọc khi thoát phạm vi | Đọc thông tin xác thực, kiểm tra mật khẩu, cấp token. Hiện tại transaction đọc vẫn được giữ trong lúc kiểm tra mật khẩu. |
| Tra cứu user từ JWT | `lookup_authenticated_user()` mở UoW đọc riêng trong middleware | Không commit | Đọc tài khoản hiện tại rồi đóng transaction trước khi chạy endpoint. Kết quả này không thay thế việc kiểm tra lại trạng thái bên trong transaction thay đổi dữ liệu. |
| Tạo kèo | `provide_create_session_service()` trong [session router](https://github.com/ncmanh-uet/matchmate-backend/blob/696fbb1683eff430012f4db9db0701ec9a98fb01/app/features/sessions/session_router.py) gọi `uow.write()` | Dependency commit sau khi endpoint dựng dữ liệu chi tiết | Kiểm tra thời gian/sân/hồ sơ/trùng lịch, tạo kèo và lượt của host, đóng yêu cầu matching chồng lịch, dựng dữ liệu chi tiết. |
| Hủy kèo | Cùng dependency ghi của thao tác tạo kèo | Cùng dependency đó | Kiểm tra quyền host trước khi xử lý yêu cầu lặp, hủy kèo và các lượt đang hoạt động, dựng dữ liệu chi tiết. |
| Xem chi tiết kèo | `provide_read_session_service()` trong session router gọi `uow.read()` | Không commit | Đọc nhiều lần để lấy kèo, host, sân và các lượt tham gia. SQLite hiện dùng transaction tường minh để giữ cùng ảnh chụp dữ liệu. |
| Xin tham gia / duyệt / từ chối / rút lượt | [ParticipationService](https://github.com/ncmanh-uet/matchmate-backend/blob/696fbb1683eff430012f4db9db0701ec9a98fb01/app/features/sessions/participation_service.py) tự mở `uow.write()` | `_finish()` dựng dữ liệu chi tiết, gọi `uow.commit()`, rồi trả kết quả | Dependency chỉ lắp các adapter; repository và matching writer dùng chung UoW này. |
| Tìm kiếm qua Discovery | [DiscoveryService](../../app/features/discovery/service.py) mở `uow.read()` | Không commit | Truy vấn trả DTO, gồm cả đếm tổng số và lấy dữ liệu phân trang. |
| Tạo yêu cầu matching | Discovery service mở `uow.write()` | Service commit sau khi thay yêu cầu cũ, thêm yêu cầu mới và chọn nhóm | Hiện là một lệnh nguyên tử, bao gồm cả tính gợi ý. Thành viên 3 phụ trách tách phần này. |

[SqlAlchemyUnitOfWork](../../app/db/unit_of_work.py) mở `BEGIN IMMEDIATE` khi ghi
và `BEGIN` khi đọc. Khối `finally` rollback và giải phóng DB session, kể cả khi
commit phát sinh lỗi. Repository gọi flush nhưng không commit. Lỗi SQLite bận
được chuyển thành `DatabaseBusyError`. Chưa có khóa hàng PostgreSQL.

#### Các lệnh vòng đời và điều kiện phải giữ nguyên

| Lệnh | Quy tắc cần bảo toàn |
| --- | --- |
| Đăng ký | Chuẩn hóa email; DB bảo đảm email duy nhất; lưu mật khẩu đã băm; không để lộ thông tin xác thực. Commit thất bại không được để lại tài khoản. |
| Tạo kèo | Thời gian ở tương lai, kéo dài 60–240 phút; sân tồn tại và hoạt động; hồ sơ host đầy đủ và đủ điều kiện; không trùng lịch đã được chấp nhận. Trong cùng transaction, thêm kèo OPEN, lượt ACCEPTED của host kèm phí/giới tính tại thời điểm tạo, và đóng các yêu cầu matching ACTIVE chồng lịch. |
| Xin tham gia | Kèo tồn tại, OPEN và chưa bắt đầu; còn chỗ; hồ sơ hiện tại đủ điều kiện; chưa có lượt đang hoạt động của cùng user/kèo; không trùng lịch đã được chấp nhận. Thêm lượt PENDING kèm phí/giới tính tại thời điểm xin. PENDING không giữ chỗ và có thể chồng lịch với một yêu cầu PENDING khác. |
| Duyệt | Chỉ host; lượt đang PENDING; kèo OPEN và chưa bắt đầu. Kiểm tra lại hồ sơ hiện tại, số chỗ và lịch đã được chấp nhận. Chuyển sang ACCEPTED và đóng matching chồng lịch trong cùng commit. Giữ nguyên phí/giới tính đã ghi nhận lúc xin tham gia. |
| Từ chối | Chỉ host; lượt đang PENDING; kèo OPEN và chưa bắt đầu. Chuyển sang REJECTED mà không yêu cầu người chơi còn đủ điều kiện, kèo còn chỗ hoặc người chơi không trùng lịch. Giữ nguyên phí/giới tính đã ghi nhận. |
| Rút lượt | Chỉ chủ lượt; host phải hủy kèo thay vì rút lượt của mình. PENDING/ACCEPTED chuyển thành CANCELLED trước giờ bắt đầu. Nếu lượt đã CANCELLED, trả lại trạng thái hiện có kể cả sau giờ bắt đầu; không đổi thời điểm hủy và không mở lại matching. Không thể rút lượt REJECTED. |
| Hủy kèo | Chỉ host, kể cả khi gọi lặp. Hủy trước giờ bắt đầu; cập nhật kèo và mọi lượt PENDING/ACCEPTED một cách nguyên tử, giữ lịch sử REJECTED/CANCELLED và phí/giới tính đã ghi nhận. Kèo đã CANCELLED trả lại kết quả hiện có kể cả sau giờ bắt đầu. Không mở lại matching. |

Với mọi lệnh vòng đời: số lượt được chấp nhận không vượt sức chứa, tính cả host
(2 người khi đánh đơn, 4 người khi đánh đôi). Hai khoảng thời gian được coi là
chồng nhau khi `start_a < end_b and start_b < end_a`; vì vậy hai lịch nối tiếp
được phép, còn một người không được có hai lượt ACCEPTED chồng lịch.
Mỗi user/kèo chỉ có một lượt đang hoạt động, đồng thời vẫn giữ các bản ghi lịch sử.
Trạng thái hiển thị tiếp tục được tính từ thời gian/số người, không lưu trạng thái
FULL/STARTED để làm căn cứ quyết định.

### 2. Hành vi HTTP làm mốc và bằng chứng kiểm thử hồi quy

Lỗi dùng cấu trúc `{"error": {"code", "message", "details", "request_id"}}`,
với header phản hồi `X-Request-ID` trùng `request_id`. Không cố định các ID và
thời điểm được sinh động trong dữ liệu kiểm thử.
[Bộ xử lý lỗi](../../app/api/error_handlers.py) quy định ánh xạ mã lỗi.

| Tình huống | Phản hồi hiện tại |
| --- | --- |
| Body/query/path không hợp lệ, đã đáp ứng yêu cầu xác thực và không phải chờ khóa | `422 VALIDATION_ERROR`; khoảng thời gian sai quy tắc nghiệp vụ dùng `422 INVALID_TIME_WINDOW`. Chi tiết lỗi kiểm tra đầu vào không chứa dữ liệu nhạy cảm gốc. |
| Thiếu/sai JWT trên route yêu cầu đăng nhập, kể cả khi body/path sai | `401 UNAUTHORIZED`, `WWW-Authenticate: Bearer`, trước bước kiểm tra đầu vào của endpoint. |
| Email đăng nhập không tồn tại hoặc sai mật khẩu | `401 INVALID_CREDENTIALS`, `WWW-Authenticate: Bearer`; hai trường hợp dùng cùng thông báo. |
| Đăng ký bằng email đã tồn tại sau chuẩn hóa | `409 EMAIL_ALREADY_EXISTS`. |
| Xin tham gia lặp khi lượt trước vẫn hoạt động và đã qua các bước kiểm tra điều kiện/sức chứa | `409 PARTICIPATION_ALREADY_EXISTS`. Thứ tự kiểm tra có ý nghĩa: nếu kèo đầy, có thể trả `SESSION_FULL` trước. |
| Tạo lại kèo cho cùng host và khoảng thời gian | Logic hiện tại từ chối vì trùng lịch đã được chấp nhận, trả `409 TIME_CONFLICT`; chưa có cơ chế phát lại kết quả theo khóa yêu cầu. |
| Quyết định lại một lượt không còn PENDING | `409 INVALID_STATE`. |
| Tạo yêu cầu matching lặp | `201` với ID mới; yêu cầu ACTIVE cũ chuyển thành CLOSED với lý do REPLACED. Thành viên 3 phụ trách kiểm thử giữ nguyên kết quả matching. |
| Chủ thể có quyền gọi rút lượt / hủy kèo lặp | `200`, cùng bản ghi/trạng thái/thời điểm, kể cả sau giờ bắt đầu. Vẫn kiểm tra quyền sở hữu. |
| Người không có quyền duyệt/hủy/rút đối tượng của người khác | `403 FORBIDDEN`; không thay đổi dữ liệu. Host tự rút lượt của mình nhận `409 HOST_PARTICIPATION_REQUIRED`. |
| Hết thời gian chờ khóa ghi SQLite | `503 DATABASE_BUSY`, `Retry-After: 1`; không để lại dữ liệu ghi dở dang. |
| Commit gặp lỗi ngoài dự kiến | `500 INTERNAL_ERROR`, thông tin kỹ thuật được ẩn; không trả thành công và không để lại dữ liệu ghi dở dang. |

**Điểm khác biệt về thứ tự ưu tiên lỗi cần xử lý trong Phase 2:** khi một bên ghi
khác đang giữ `BEGIN IMMEDIATE`, body `{}` không hợp lệ hiện trả `503` ở đăng ký
và tạo kèo, vì dependency mở transaction ghi trước khi kiểm tra body. Cùng body
đó ở thao tác xin tham gia lại trả `422`, vì use case mở transaction sau bước
kiểm tra đầu vào. Đợt refactor đề xuất chủ động đổi hai trường hợp đầu thành
`422`; phải giữ ưu tiên `401` trên route yêu cầu đăng nhập và cập nhật kiểm thử
mốc này khi triển khai thay đổi.

Bằng chứng hiện có gồm:

- [Kiểm thử Auth](../../tests/auth/): đăng ký, chuẩn hóa, tính duy nhất, claims/chữ
  ký JWT và Authorization không hợp lệ trên route công khai.
- [Kiểm thử Sessions](../../tests/sessions/): chuyển trạng thái, phí/giới tính đã
  ghi nhận, trùng lịch/sức chứa, quyền truy cập, rút lượt lặp không đổi kết quả,
  các tình huống tranh chấp đồng thời trên SQLite và hết thời gian chờ khóa.
- [Kiểm thử các route tích hợp](../../tests/integration/test_main.py): giữ lịch sử
  khi hủy và gọi hủy lặp, đóng matching, tìm kiếm công khai và thống nhất trạng
  thái hiển thị.
- [Kiểm thử UoW](../../tests/foundation/test_unit_of_work.py): commit, rollback khi
  chưa commit, rollback khi có ngoại lệ, transaction đọc và hết thời gian chờ khóa.
- [Các kiểm thử mốc mới của thành viên 1](../../tests/integration/test_member1_baseline.py):
  chủ động gây lỗi tại `Session.commit()` sau khi flush thật cho đăng ký, tạo kèo,
  hủy kèo, xin tham gia, duyệt, từ chối và rút lượt. Mỗi lệnh được kiểm tra với cả
  lỗi SQLite bận lẫn lỗi ngoài dự kiến; một DB session mới xác minh cả năm bảng
  khớp ảnh chụp trước lệnh, gồm trạng thái matching và các mốc thời gian. Các ca
  này còn kiểm tra ưu tiên 401 trước kiểm tra đầu vào, khác biệt 422/503, đăng nhập
  không hợp lệ và quyền xem dữ liệu chi tiết.

Các lỗi commit được chủ động gây ra chứng minh khả năng rollback khi commit
**chưa thành công**. Chúng chưa chứng minh khả năng phục hồi khi mất kết nối làm
cho kết quả commit không xác định. Kiểm thử tranh chấp SQLite chưa chứng minh
tính đúng đắn khi xử lý đồng thời trên PostgreSQL.

#### Cách kiểm chứng

Dùng Python 3.11+ và cài `requirements-dev.txt` trong môi trường riêng.
Đợt rà soát dùng Python 3.12.3 cùng các phiên bản thư viện bị ràng buộc trong repo.

```bash
python -m pytest tests/auth tests/sessions tests/foundation/test_unit_of_work.py tests/integration/test_main.py tests/integration/test_member1_baseline.py -q
ruff check tests/integration/test_member1_baseline.py
```

Kết quả ngày 19/11/2026: **160 ca đạt trong 6,39 giây**, gồm 29 ca kiểm thử mốc
mới của thành viên 1; Ruff đạt. Còn hai cảnh báo từ thư viện/kiểm thử: Starlette
dùng bí danh AnyIO portal đã bị đánh dấu ngừng khuyến nghị, và khóa kiểm thử ngắn
được cố ý dùng trong ca từ chối token HS512. Không có ca thất bại hoặc bị bỏ qua.

### 3. Đề xuất hợp đồng ban đầu với thành viên 2

[UoW port](../../app/domain/ports.py) dự kiến giữ `write()`, `read()` và `commit()`.
Sửa tài liệu của port để mô tả bảo đảm transaction, thay vì câu SQL riêng cho
SQLite. Lệnh ở tầng ứng dụng mở phạm vi ghi và chủ động commit đúng một lần sau
khi dựng kết quả. Không tự động commit, không lồng UoW, không mở transaction riêng
trong repository. Mọi ngoại lệ hoặc thoát phạm vi mà chưa commit đều rollback;
lỗi commit phải được truyền ra trước khi trả phản hồi thành công. DB session của
adapter chỉ dùng được trong phạm vi UoW và trước commit. Dependency chỉ lắp adapter.

`read()` phải công bố rõ bảo đảm về ảnh chụp dữ liệu cho các thao tác đọc chi tiết,
đếm tổng và phân trang gồm nhiều truy vấn. SQLite đã cung cấp bảo đảm này. Thành
viên 2 cần cấu hình PostgreSQL REPEATABLE READ cho các phạm vi đọc đó, hoặc thống
nhất phạm vi đọc snapshot riêng / cách triển khai bằng một câu SQL. Chỉ dùng
PostgreSQL READ COMMITTED không tạo cùng ảnh chụp dữ liệu cho toàn transaction.
Phạm vi ghi dùng READ COMMITTED kết hợp khóa hàng.

Port dự kiến được inject, đặt tại `app/domain/ports.py` (chưa triển khai):

```python
class TransactionLocks(Protocol):
    def lock_session(self, session_id: int) -> bool: ...
    def lock_user(self, user_id: int) -> bool: ...
```

- `True`: hàng tồn tại và được khóa đến khi UoW kết thúc. `False`: hàng không tồn
  tại, để tầng ứng dụng chọn lỗi không tìm thấy/xác thực theo hành vi hiện có.
- Adapter dùng connection và transaction của bên gọi; không commit, không mở UoW
  mới. Với SQLite, khóa ghi toàn DB hiện có kết hợp kiểm tra tồn tại có thể đáp ứng
  yêu cầu đồng bộ. PostgreSQL dùng khóa hàng trong adapter của mình.
- Đọc lại trạng thái sau khi lấy khóa. Tra cứu participation trước khóa chỉ để
  xác định session/user ID; không dùng kết quả đó để quyết định quyền hoặc chuyển
  trạng thái. Bảo đảm bộ nhớ đệm ORM không trả trạng thái cũ trước khi khóa.
- Khóa các session đã tồn tại theo ID tăng dần, rồi user theo ID tăng dần, tiếp
  đến participation và matching. Không lấy khóa session đã tồn tại sau khi đã giữ
  khóa user. Đọc đồng hồ sau khi lấy đủ các khóa cần thiết.
- Xin tham gia/duyệt hoặc từ chối/rút lượt: khóa session rồi user đích. Hủy kèo:
  khóa session, lấy các user có lượt đang hoạt động, loại trùng và khóa theo ID
  tăng dần. Tạo kèo: chỉ khóa host trước khi thêm session mới. Tạo matching: chỉ
  khóa user gọi lệnh. Tuân theo
  [thiết kế nhất quán](../Architecture_Phase2/du-lieu-va-nhat-quan.md#32-quy-tắc-thứ-tự-và-từng-use-case).
- Thời gian chờ khóa, chờ connection từ pool và thực thi câu lệnh phải có giới hạn.
  Thành viên 2 cần ánh xạ rõ lỗi timeout PostgreSQL; không dùng lại cách nhận diện
  mã lỗi SQLite. Rollback toàn bộ thao tác khi thất bại. Không tự động thử lại khi
  chưa biết commit đã thành công hay chưa.
- Thành viên 1 phụ trách hợp đồng tầng ứng dụng và thứ tự gọi; thành viên 2 phụ
  trách SQL, xử lý từng hệ quản trị DB và fixture tích hợp dùng các connection độc lập.

Đề xuất giữ nguyên chữ ký hợp đồng writer hiện có của Matching:
`MatchingRequestWriter.close_overlapping(user_id, starts_at, ends_at, now)`.
Writer phải dùng cùng transaction, không tự commit, xét chồng lịch theo bất đẳng
thức nghiêm ngặt, chỉ đóng ACTIVE thành CLOSED với lý do CONFIRMED và dùng thời
điểm được truyền vào. Inject writer trực tiếp vào thao tác tạo kèo và duyệt, thay
vì để `SessionRepository` kế thừa writer. Thành viên 3 cung cấp adapter thuộc
module Matching; thành viên 2 xác minh adapter dùng chung transaction lưu trữ.

### 4. Nơi sử dụng Identity và đề xuất hợp đồng ban đầu với thành viên 3

| Nơi sử dụng hiện tại | Phụ thuộc / thông tin hiện dùng | Đích refactor |
| --- | --- | --- |
| Tạo kèo | `SessionService.users: UserRepository`, được lắp bằng `SqlAlchemyUserRepository`; cần ID, giới tính, trình độ | Inject bộ đọc hồ sơ của Identity, không dùng repository có cả chức năng truy cập thông tin xác thực. |
| Xin tham gia/duyệt | `ParticipationRepository.get_user()` gọi repository SQLAlchemy nội bộ của Auth; cần giới tính và trình độ | Inject cùng bộ đọc hồ sơ Identity vào application service. |
| Người gọi matching | Matching repository đọc `UserModel` và trả `PlayerSummary` | Dùng hợp đồng hồ sơ đã thống nhất; giữ cách hiểu trình độ dạng số hiện tại khi chọn nhóm. |
| Ứng viên matching | Matching repository join các yêu cầu với `UserModel` | Thống nhất hợp đồng đọc/phép chiếu công khai do Identity sở hữu để join ứng viên; tránh tra cứu từng hồ sơ riêng lẻ. |
| Chi tiết kèo/lượt và tìm kiếm Discovery | Read adapter join `UserModel` để lấy ID, tên hiển thị, trình độ, giới tính của host/người chơi | Dùng phép chiếu công khai đã thống nhất và trả DTO; không để email, hash hoặc đối tượng ORM thoát ra ngoài. |
| JWT middleware và đăng ký/đăng nhập Auth | Auth repository / thông tin xác thực | Giữ trong Identity; use case thay đổi dữ liệu đọc lại hồ sơ liên quan sau khi khóa. |

Giao diện công khai đề xuất của Identity trong `app/features/auth/contracts.py`:

```python
@dataclass(frozen=True)
class PlayerProfile:
    id: int
    display_name: str
    skill_level: SkillLevel
    gender: Gender


class PlayerProfileReader(Protocol):
    def get_by_id(self, user_id: int) -> PlayerProfile | None: ...
```

Không có email, password hash hoặc phương thức tra cứu thông tin xác thực. Trả
`None` khi không có tài khoản; chấp nhận giá trị giới tính `UNSPECIFIED` trong dữ
liệu cũ để kiểm tra PROFILE_INCOMPLETE hiện có vẫn hoạt động. Sessions dùng
`skill_to_rank()` để kiểm tra khoảng trình độ do host đặt; Matching hiện dùng
trình độ số nguyên trong `PlayerSummary`, nên adapter phải chuyển đổi rõ ràng,
không làm đổi thứ tự hoặc quy tắc chênh lệch trình độ nhóm. Gắn reader với UoW của
bên gọi để kiểm tra trạng thái có hiệu lực khi thay đổi dữ liệu. Các phép join chỉ
phục vụ hiển thị có thể dùng phép chiếu đọc đã thống nhất trong cùng snapshot.

Giao diện Catalog tối thiểu đề xuất, do thành viên 3 sở hữu:

```python
class VenueStatusReader(Protocol):
    def is_active(self, venue_id: int) -> bool | None: ...
```

`None` tương ứng VENUE_NOT_FOUND (404); `False` tương ứng VENUE_INACTIVE (409);
`True` cho phép tiếp tục tạo kèo. Dùng cùng transaction. Hiện Sessions thực hiện
qua `SessionRepository.venue_is_active()`, còn Matching đọc `VenueRecord` của
Discovery. Catalog cũng sở hữu phép chiếu dữ liệu sân đầy đủ hơn (ID, tên, địa chỉ,
quận, trạng thái hoạt động) cho Discovery và đọc chi tiết. Tách phép chiếu đó khỏi
kiểm tra trạng thái tối thiểu; không cần thêm API quản trị sân mới.

### 5. Quy tắc truy cập route và đối tượng hiện tại

| Phương thức / đường dẫn | Xác thực | Quy tắc đối tượng/dữ liệu |
| --- | --- | --- |
| POST `/auth/register`, POST `/auth/login` | Công khai | Nếu có gửi Authorization nhưng không hợp lệ, middleware vẫn từ chối. |
| GET `/venues` | Công khai | Trả DTO sân công khai. |
| GET `/sessions` | Mặc định công khai | `host_me=true` yêu cầu JWT; lấy ID người xem từ principal đã xác thực và chỉ trả kèo do người đó làm host. Tìm kiếm thông thường không lộ dữ liệu quản lý lượt riêng tư. |
| POST `/sessions` | JWT | Người dùng đã xác thực trở thành host; payload không được chọn host khác. |
| GET `/sessions/{id}` | JWT | Mọi người dùng đã xác thực đều có thể xem; chỉ host nhận `management`; mỗi người chỉ thấy các lượt của mình trong `my_participations`, gồm cả lịch sử. |
| DELETE `/sessions/{id}` | JWT | Chỉ host, kể cả khi hủy lặp. |
| POST `/participations` | JWT | Người dùng đã xác thực là người xin tham gia. |
| POST `/participations/{id}/decision` | JWT | Chỉ host của kèo. |
| DELETE `/participations/{id}` | JWT | Chỉ chủ lượt; host không được rút lượt host của mình. |
| POST `/matching/requests` | JWT | Người dùng đã xác thực sở hữu yêu cầu/yêu cầu thay thế; gợi ý không chứa email hoặc ngân sách của người khác. |
| GET `/health` | Công khai | Kiểm tra tiến trình còn hoạt động. |
| `/docs`, `/redoc`, `/openapi.json`, `/docs/oauth2-redirect` | Tài liệu tự sinh công khai | Các route hiện có do framework tạo; cần tính đến khi kiểm tra khai báo chính sách truy cập. |

[JWT middleware](https://github.com/ncmanh-uet/matchmate-backend/blob/696fbb1683eff430012f4db9db0701ec9a98fb01/app/features/auth/middleware.py) hiện suy ra route yêu cầu
đăng nhập từ phương thức HTTP và biểu thức chính quy của đường dẫn. Khi tìm kèo,
nó nhận các giá trị đúng của `host_me` là `true`, `1`, `yes`, `on`, `t`, `y`, không
phân biệt hoa thường. Authorization được gửi nhưng sai bị từ chối ngay cả trên
route công khai; OPTIONS bỏ qua xác thực. Phase 2 cần khai báo chính sách truy cập
tường minh và có kiểm thử thất bại nếu route mới chưa được khai báo, đồng thời
giữ các quy tắc xác thực có điều kiện này.

### Quyết định bàn giao đã chốt

[Báo cáo tổng](phase1.md) ghi hợp đồng UoW/khóa, Identity, Catalog, Matching writer
và lỗi DB đã thống nhất. Trong refactor Phase 2, thành viên 1 và 2 áp dụng thay
đổi ưu tiên `503 → 422` cho dữ liệu đăng ký/tạo kèo không hợp lệ và giữ ưu tiên
`401` trên route yêu cầu đăng nhập.
