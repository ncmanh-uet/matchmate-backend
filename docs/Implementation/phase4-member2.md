# Phase 4 · Member 2 · Diễn tập backup và restore cục bộ

Cập nhật ngày 11/12/2026: đã kiểm lại import lịch sử, backup/restore vào DB thứ hai, mất PostgreSQL và quay lui image trên Compose chính trong stack thử nghiệm riêng. Các số đo mới, image dự phòng được chọn và giới hạn khôi phục cục bộ nằm trong [bàn giao tích hợp cuối](phase4-final.md). Nội dung ngày 07/12 bên dưới được giữ làm bằng chứng lịch sử.

Ngày 07/12/2026, trên commit `732f55a` và PostgreSQL 17.12. Hai database thử nghiệm nằm trong cùng một container trên máy local. Database `matchmate_phase4_source` nhận dữ liệu SQLite mẫu có lịch sử. Database `matchmate_phase4_restore` được tạo trống để nhận bản backup.

## Kết quả

- Alembic xác nhận revision `0001_postgres_schema` và schema khớp metadata ở cả hai DB. Sau restore, toàn bộ **12 bản ghi** khớp theo từng trường trên năm bảng. Kiểm tra đạt **6 khóa ngoại**, hai chỉ mục unique có điều kiện, timestamp UTC đến microsecond và ID kế tiếp trên cả năm bảng.
- Bản dump định dạng custom có **19.225 byte**. SHA-256 khớp sau khi chép ra máy và chép lại vào container để restore. `pg_dump` mất **0,212 giây**, `pg_restore` mất **0,170 giây**. Số đo restore tính riêng lệnh `pg_restore`.
- API trỏ tới database đã restore trả `200` ở `/ready`. Demo HTTP chạy đạt đăng nhập, Matching, tạo kèo, tham gia, duyệt, rút và hủy. Khởi động API và chạy demo mất **2,284 giây**. Đọc lại database nguồn sau demo xác nhận dữ liệu nguồn giữ nguyên.

Bản dump, checksum, danh sách nội dung dump và kết quả chi tiết nằm trong thư mục Git-ignored `artifacts/member2-phase4/732f55a-local-20261207/`.

## Lệnh tái lập

Tạo và nạp dữ liệu vào PostgreSQL nguồn theo [hướng dẫn Phase 3](phase3-member2.md#migration-và-nhập-lịch-sử-sqlite), dùng tên DB `matchmate_phase4_source`. Ví dụ dưới đây chạy trong PowerShell với tài khoản `postgres` của container thử nghiệm. Nếu dùng stack Phase 3, thay `-U postgres` bằng `-U matchmate`. Đặt `$container` thành tên container và `$dir` thành thư mục bằng chứng đã tạo.

```powershell
docker exec $container pg_dump -U postgres --format=custom --file=/tmp/phase4-source.dump matchmate_phase4_source
docker cp "${container}:/tmp/phase4-source.dump" "$dir/matchmate-phase4.dump"
Get-FileHash -Algorithm SHA256 "$dir/matchmate-phase4.dump"
docker cp "$dir/matchmate-phase4.dump" "${container}:/tmp/phase4-restore-input.dump"
docker exec $container sha256sum /tmp/phase4-restore-input.dump
docker exec $container pg_restore --list /tmp/phase4-restore-input.dump
docker exec $container createdb -U postgres -T template0 matchmate_phase4_restore
Measure-Command {
  docker exec $container pg_restore -U postgres --dbname=matchmate_phase4_restore --single-transaction --exit-on-error --no-owner --no-privileges /tmp/phase4-restore-input.dump
}
```

Đối chiếu hai giá trị SHA-256 trước khi restore. Sau đó trỏ `DATABASE_URL` sang database restore, chạy `alembic current`, `alembic check` và khởi động API. Kiểm tra `/ready` rồi gọi `python -m scripts.demo --base-url http://127.0.0.1:8000` nếu API nghe ở cổng 8000.

Lượt này xác minh backup và restore trên một máy. Xác minh bản backup chuyển sang máy thứ hai vẫn là một bước nghiệm thu riêng.

## Diễn tập mất PostgreSQL và quay lui image

Diễn tập dùng project Compose riêng với API, Nginx HTTPS và PostgreSQL. Image ứng viên build từ code `732f55a`. Image quay lui build từ `b7efaaa`, mốc đã nghiệm thu Phase 3. Chỉ Nginx công bố cổng localhost. Probe được gắn riêng vào container API thử nghiệm, bên ngoài image ứng viên.

1. Tạo kèo, một lượt tham gia `PENDING` và một yêu cầu Matching chồng lịch ở trạng thái `ACTIVE`.
2. Gọi API duyệt. Probe kiểm tra trên kết nối của Unit of Work rằng lượt tham gia đã là `ACCEPTED` và Matching đã là `CLOSED/CONFIRMED`, sau đó giữ giao dịch ngay trước commit. PostgreSQL báo kết nối `idle in transaction`. Kết nối độc lập vẫn thấy trạng thái cũ.
3. Gửi `SIGKILL` đến đúng container PostgreSQL thử nghiệm. Kiểm tra `/ready`, `/health` và cho lệnh duyệt tiếp tục khi DB vẫn đang dừng. Sau khi PostgreSQL khởi động lại, đọc qua kết nối mới và so sánh với trạng thái trước khi duyệt.
4. Tạo lại container API bằng image ứng viên, tháo probe, đợi `/ready` rồi chạy demo HTTPS. Tạo lại riêng container API với digest của bản trước, giữ nguyên DB và kiểm tra `alembic check` trước khi chạy lại demo.

### Kết quả ngày 07/12/2026

Trong lúc PostgreSQL 17.12 dừng, `/health` trả `200` và `/ready` trả `503 DATABASE_UNAVAILABLE`. Lệnh duyệt trả `503` với `outcome: unknown` vì kết nối mất lúc commit. Sau phục hồi, kết nối mới xác nhận lượt tham gia vẫn `PENDING` với `decided_at` rỗng. Matching vẫn `ACTIVE` với lý do và thời điểm đóng đều rỗng.

- Từ lúc bắt đầu ngắt DB đến khi thấy `/ready` lỗi: **2,411 giây**. PostgreSQL nhận kết nối trở lại ở mốc **5,469 giây**.
- Từ lúc DB nhận kết nối trở lại đến khi API trả `/ready` 200: **3,493 giây**, trong đó thao tác restart API đến readiness mất **3,306 giây**. Demo HTTPS hoàn tất sau **69,201 giây** tính từ lúc bắt đầu ngắt DB.
- Image `b7efaaa` sẵn sàng sau **3,300 giây** kể từ lúc bắt đầu đổi image và qua demo HTTPS sau **64,704 giây**. Database OID và revision `0001_postgres_schema` khớp trước và sau khi quay lui. `alembic check` đạt với image cũ.

Image ứng viên dùng digest `sha256:a7921e5d655e11b49fc78aef88d32498f44ee8e99ebb27625148e80d49673da2`. Image quay lui dùng digest `sha256:e605d1e08b7c0424d780f62482bbbd49a9267065fde04bbc9dbbb8c54ebf5e8d`. Kết quả JSON, log Compose và probe cục bộ nằm dưới `artifacts/member2-phase4/outage-drill/`.

[Checklist Phase 4](../Architecture_Phase2/ke-hoach-trien-khai.md#phase-4--verification-and-delivery--2527-november)
