# Kiến trúc và dữ liệu MatchMate

Backend chạy trên Python 3.11+, FastAPI, Pydantic và SQLAlchemy. Luồng chạy chính dùng Nginx HTTPS → API → PostgreSQL trong một `compose.yaml`. SQLite phục vụ kiểm thử hồi quy và nhập dữ liệu lịch sử. API và PostgreSQL nằm trong mạng nội bộ, chỉ Nginx công bố cổng.

## Cấu trúc code

```text
src/
├── main.py                 đăng ký router và middleware
├── common/                 kết nối DB, transaction, DTO và xử lý HTTP dùng chung
└── modules/
    ├── auth/               tài khoản, JWT và hồ sơ đọc
    ├── catalog/            danh mục sân và GET /venues
    ├── discovery/          tìm phiên chơi qua GET /sessions
    ├── matching/           tạo nhu cầu, chọn nhóm và đóng yêu cầu chồng lịch
    └── sessions/           tạo, duyệt, rút và hủy lượt chơi
```

Mỗi module có `routers/`, `services/` và `repositories/`. Router đọc đầu vào HTTP và dựng phản hồi. Service chạy quy tắc nghiệp vụ và quản lý transaction. Repository dùng SQLAlchemy và ánh xạ kết quả sang dữ liệu thuần. `schemas.py` chứa request/response, `records.py` chứa DTO và dữ liệu nghiệp vụ. Mỗi `dependencies.py` tạo service và repository dùng chung Unit of Work của thao tác. Bộ kiểm tra kiến trúc quét `src/` để phát hiện import sai lớp và vòng phụ thuộc. [Kiểm tra kiến trúc](../scripts/check_architecture.py)

Model SQLAlchemy nằm tại module sở hữu bảng. Catalog sở hữu sân, Auth sở hữu người dùng, Sessions sở hữu phiên chơi và lượt tham gia, Matching sở hữu nhu cầu ghép nhóm. Registry nạp các model vào cùng một metadata để Alembic, fixture và script dùng chung. Discovery đọc các bảng này để phục vụ tìm kèo. [Registry](../src/common/model_registry.py)

## Transaction

SQLite mở luồng ghi bằng `BEGIN IMMEDIATE`, luồng đọc bằng `BEGIN`. PostgreSQL ghi ở `READ COMMITTED` và đọc ở `REPEATABLE READ, READ ONLY`. Service commit một lần sau khi cập nhật xong. Nếu có lỗi, Unit of Work rollback. Password hash và verify chạy ngoài giao dịch. Router xác thực trên tuyến được bảo vệ trước khi kiểm body. Đăng ký hoặc tạo kèo với dữ liệu sai trả `422` trước khi chờ khóa ghi. [Unit of Work](../src/common/unit_of_work.py) · [Báo cáo Auth và Sessions](Implementation/phase2-member1.md)

Hai lịch chồng nhau khi `start_a < end_b` và `start_b < end_a`. Tạo kèo và tạo nhu cầu Matching dùng cùng khóa user trên PostgreSQL. Duyệt khóa session trước rồi khóa user. Sau khi lấy khóa, service đọc lại thời gian và trạng thái. Khi tạo hoặc duyệt kèo thành công, lệnh đóng Matching chồng lịch dùng chung transaction với thao tác đặt chỗ. [Khóa PostgreSQL](Implementation/phase3-member1.md) · [Tích hợp Matching](Implementation/phase3-member3.md)

## Dữ liệu

```mermaid
erDiagram
    users ||--o{ sessions : "host_user_id"
    venues ||--o{ sessions : "venue_id"
    users ||--o{ participations : "user_id"
    sessions ||--o{ participations : "session_id"
    users ||--o{ matching_requests : "user_id"
    venues ||--o{ matching_requests : "venue_id"
```

Giờ lưu theo UTC dưới dạng TEXT trên SQLite và `TIMESTAMPTZ` trên PostgreSQL. Số người đã nhận được tính từ các lượt `ACCEPTED`. Khóa ngoại, `CHECK` và index unique có điều kiện giữ tính hợp lệ của bản ghi. Mỗi user chỉ có một lượt tham gia đang hoạt động trong một kèo và một nhu cầu Matching `ACTIVE` tại một thời điểm. [Lược đồ PostgreSQL](../migrations/versions/0001_postgres_schema.py)

## Kiểm tra vận hành

`/health` kiểm tra tiến trình. `/ready` kiểm tra truy cập DB. Log HTTP và Matching có chung request ID với response lỗi. Metrics nội bộ có histogram độ trễ HTTP, số ứng viên và thời gian chọn nhóm. Nginx chặn truy cập `/metrics` qua cổng demo. [Cài đặt và kiểm thử tải](cai-dat-va-tai.md)
