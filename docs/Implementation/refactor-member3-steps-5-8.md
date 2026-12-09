# Refactor Member 3: bước 5–8

Tiếp nối [bước 1–4](refactor-member3-steps-1-4.md), ngày 09/12/2026.
Commit gốc trước đợt refactor: `e927392d1073925e2663b0cb8f4e586e13c7a811`.

## 5. Làm rõ code Matching

- `records.py` giải thích vai trò DTO đầu vào và ứng viên. `schemas.py` thêm
  comment về kiểm tra dữ liệu HTTP; không thêm docstring làm đổi mô tả OpenAPI.
- `__init__.py` giữ năm DTO được re-export theo yêu cầu trước đó, bổ sung mô tả
  ngắn và sửa format. Kiểm tra các tên export trỏ đúng lớp trong `records.py`,
  wildcard import khớp `__all__`, import package không tải HTTP/ORM/database.
- `dependencies.py` khởi tạo UoW bằng tham số có tên, đặt tên rõ cho repository
  và reader. Reader hồ sơ đơn và batch vẫn là cùng một đối tượng; adapter dùng
  chung UoW. Giữ `_session_factory` và các chữ ký hàm.
- Router dùng tên `suggestion_values` để phân biệt dữ liệu gợi ý được chuyển
  sang response. Giữ cách đổi rank số thành mã trình.
- Service dùng `caller_profile`, `venue_is_active`, `created_request`,
  `candidate_requests`, `player_profiles`; thêm comment về khóa, thay thế nhu cầu
  trong cùng transaction và đọc hồ sơ theo batch.
- Repository tách query khỏi bước execute/scalars, giải thích flush lấy ID.
  Giữ SQL, điều kiện, thứ tự truy vấn và flush/commit.
- `rules.py` chỉ thêm comment về policy của cả nhóm, nguồn phí/ngân sách và
  chọn nhóm hợp lệ đầu tiên. Không đổi thuật toán hay vòng lặp.
- `repositories/closures.py` đã rõ nên giữ nguyên, đặc biệt hợp đồng writer
  được Sessions gọi trong transaction bên ngoài.

## 6. Hướng dẫn đọc

[Hướng dẫn đọc code Member 3](../huong-dan-doc-code-member3.md) đối chiếu cách
viết trong demo KTPM với code Matchmate, gồm:

- Vai trò router, service, repository và provider.
- Luồng tìm sân, tìm kèo và tạo nhu cầu Matching.
- Schema, DTO, ORM, Port và package export.
- UoW, khóa user, rollback, snapshot và writer được Sessions sử dụng.
- Thuật toán chọn nhóm và các test dùng để kiểm chứng từng hành vi.

Các liên kết tương đối trỏ đến code và test trong repo hiện tại. README có
đường dẫn đến hướng dẫn để người mới tìm được tài liệu.

## 7. Kiểm tra tích hợp và phạm vi hiệu năng

- Nhóm test Matching, writer, corpus và kiến trúc trên môi trường chưa bật
  PostgreSQL: **95 passed, 17 skipped**.
- Toàn bộ test trên môi trường chưa bật PostgreSQL: **437 passed, 37 skipped**,
  khớp kết quả bước 1–4. Dùng `PYTHONUTF8=1` trên Windows.
- Toàn bộ test khi bật PostgreSQL kiểm thử riêng: **474 passed, 0 skipped**,
  hai cảnh báo có sẵn từ AnyIO và test JWT HS512. Đã chạy các ca snapshot,
  khóa user, tranh chấp với booking, rollback và corpus trên PostgreSQL.
  PostgreSQL 17 chạy trong container tạm, cổng localhost tự cấp, dữ liệu tmpfs;
  fixture tạo/xóa database kiểm thử. Container được dọn sau khi test xong.
- So sánh query trước/sau bằng source ở commit gốc: 12 trường hợp, 17 câu lệnh,
  biên dịch cho cả SQLite và PostgreSQL. SQL, tham số và số câu lệnh khớp nhau.
  Bao gồm tìm sân, đọc sân theo ID/batch, bộ lọc kèo, lịch ACCEPTED chồng giờ,
  đóng nhu cầu cũ và đọc ứng viên.
- Ruff lint, format toàn repo và kiểm tra kiến trúc đạt.
- Kiểm tra 27 liên kết nội bộ trong ba tài liệu refactor/hướng dẫn đều có đích.

Chưa đo lại benchmark. Kết quả cũ trong `result/` thuộc commit `2e52964`.
Kiểm tra SQL và test chức năng không xác nhận throughput hay latency sau refactor.
Workload benchmark hiện tại không đo trực tiếp `POST /matching/requests`.

## 8. Phạm vi review và chia commit

Code thay đổi chỉ nằm trong Catalog, Discovery và Matching; không di chuyển file
hay đổi đường dẫn import/chữ ký hàm của bên gọi. Auth, Sessions, common, models,
migrations, cấu hình triển khai và workload benchmark giữ nguyên.

Chia commit theo Catalog, Discovery, package export Matching, cách trình bày code
Matching và tài liệu. Các commit dùng dạng `type(scope): description`.
File có sẵn `docs/matchmate-schema.postgresql.sql` được giữ nguyên và để ngoài
các commit refactor.
