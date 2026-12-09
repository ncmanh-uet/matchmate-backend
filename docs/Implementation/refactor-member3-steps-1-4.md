# Refactor Member 3: bước 1–4

Ngày thực hiện: 09/12/2026. Mục tiêu là làm code Catalog và Discovery dễ đọc
hơn theo cách viết từng bước trong dự án học KTPM, giữ kiến trúc ba tầng hiện tại.

## 1. Trạng thái trước khi sửa

- Nhánh local: `minh/phase-4`.
- HEAD: `e927392d1073925e2663b0cb8f4e586e13c7a811`.
- Đã có thay đổi tại `src/modules/matching/__init__.py` và file chưa được Git
  theo dõi `docs/matchmate-schema.postgresql.sql`; giữ nguyên cả hai trong đợt này.
- Benchmark trong `result/environment.json` đo commit `2e52964`, không phải
  kết quả đo sau refactor.
- Test nền: **437 passed, 37 skipped**, hai cảnh báo từ AnyIO và test JWT HS512.
  Các test bỏ qua cần `MATCHMATE_TEST_POSTGRES_URL`.
- Ruff lint và kiểm tra kiến trúc đạt. Kiểm tra format toàn repo phát hiện
  `matching/__init__.py` lệch định dạng từ trước.

Trên Windows hiện tại, chạy test ngoài sandbox để TestClient tạo được socket nội bộ.
Bật UTF-8 cho cả tiến trình con để seed và báo cáo tiếng Việt hoạt động đúng:

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m pytest -q
```

Lượt chạy nền chưa bật UTF-8 có bốn test lỗi (hai test seed, demo và load runner).
Chạy lại với lệnh trên đạt kết quả nền đã ghi, trước khi sửa code ứng dụng.

## 2. Phạm vi và ranh giới tích hợp

Chỉ sửa năm file Python trong Catalog và Discovery; giữ cấu trúc thư mục hiện có.
Không thay đổi code Auth, Sessions, common, Matching, migration, cấu hình triển khai
hay workload benchmark trong đợt này.

Sessions và Matching đang dùng `VenueRepository`; Sessions còn dùng
`SqlAlchemyMatchingRequestWriter`. Giữ đường dẫn import, tên lớp, chữ ký hàm
và hành vi của các thành phần dùng chung. Giữ `_session_factory` để fixture vẫn
thay được DB tạm. Đặc biệt, giữ tên tham số `filt` của `search_sessions()` cho
bên gọi truyền keyword; chỉ đặt tên rõ hơn cho biến cục bộ.

Giữ hợp đồng API/DTO/Port, cách báo lỗi, SQL, số truy vấn, transaction, snapshot
và phân trang. Việc đọc sân theo ID vẫn phục vụ cả lịch sử sân inactive; danh sách
tìm kiếm chỉ hiện sân active.

## 3. Catalog

- `dependencies.py`: truyền tham số khởi tạo có tên và đặt biến `venue_repository`
  trước khi tạo service. Lambda chỉ lấy DB Session khi transaction đã mở.
- `repositories/venues.py`: đổi `batch` thành `batch_ids`, tách bước execute và
  đọc mappings; giải thích lọc sân active và đếm tổng trước phân trang.
- Service, router, model, schema và records hiện đã rõ nên giữ nguyên.
- Kiểm tra Catalog, Sessions, Matching, truy vấn Discovery và kiến trúc:
  **189 passed, 14 skipped** (các test PostgreSQL).

## 4. Discovery

- `dependencies.py`: đặt biến `session_repository` trước khi tạo service;
  repository dùng cùng UoW với service.
- `services/sessions.py`: dùng `effective_filters` cho bộ lọc mới sau khi bổ sung
  thời gian và người xem; giải thích nhánh chủ kèo xem lịch sử.
- `repositories/sessions.py`: đặt tên `count_query`, `page_query`, `result`,
  `rows`, `accepted_player_count` để theo dõi từng bước truy vấn và ánh xạ DTO.
  Giữ nguyên biểu thức đếm ACCEPTED, join, điều kiện và thứ tự sắp xếp.
- Kiểm tra Catalog, Discovery và kiến trúc: **73 passed, 1 skipped**
  (snapshot PostgreSQL). Ruff lint, format của hai module và kiểm tra kiến trúc đạt.

## Đối chiếu sau bước 1–4

- Toàn bộ test với cùng cấu hình nền: **437 passed, 37 skipped, 2 warnings**.
  Không phát sinh test lỗi; PostgreSQL chưa được kiểm chứng lại trong đợt này.
- Ruff lint toàn repo, format của Catalog/Discovery, kiểm tra kiến trúc và
  `git diff --check` đạt. Lệch format sẵn có ở `matching/__init__.py` vẫn giữ nguyên.
- Đối chiếu SHA-256 xác nhận hai file có sẵn từ đầu giữ nguyên nội dung.
- Thay đổi mới gồm năm file Python đã liệt kê và tài liệu này; chưa commit/push.

Đợt này chưa đo lại benchmark. Giữ luồng thực thi và SQL không thay thế cho
việc đo trước/sau trên cùng môi trường khi cần kết luận về hiệu năng.
