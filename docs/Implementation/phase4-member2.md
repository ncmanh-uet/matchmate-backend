# Phase 4 · Member 2 · Diễn tập backup và restore cục bộ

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

Lượt chạy này xác minh backup và restore trên một máy. Chuyển bản backup sang máy thứ hai, diễn tập mất DB và rollback image thuộc các lượt nghiệm thu tiếp theo. [Checklist Phase 4](../Architecture_Phase2/ke-hoach-trien-khai.md#phase-4--verification-and-delivery--2527-november)
