# MatchMate Backend

Backend REST API cho người chơi cầu lông. Người chơi tìm sân và kèo theo quận, xin vào kèo và chờ host duyệt. Ai chưa chọn được kèo gửi nhu cầu để nhận gợi ý nhóm 2 hoặc 4 người.

Backend của bài tập lớn môn Kiến trúc phần mềm (UET). Dự án dùng Python 3.11+, FastAPI, SQLAlchemy, PostgreSQL và Docker. SQLite phục vụ kiểm thử hồi quy và nhập dữ liệu lịch sử.

## API

Đặc tả đầy đủ ở [docs/openapi.json](docs/openapi.json), hoặc `/docs` (Swagger) khi chạy ứng dụng. Quy tắc nghiệp vụ và lỗi từng endpoint ở [docs/dac-ta.md](docs/dac-ta.md).

| Endpoint | Chức năng | Quyền |
|---|---|---|
| `POST /auth/register` | Đăng ký | Công khai |
| `POST /auth/login` | Đăng nhập, nhận JWT | Công khai |
| `GET /venues` | Tìm sân | Công khai |
| `GET /sessions` | Tìm kèo (`host_me=true` cần JWT) | Công khai |
| `POST /sessions` | Tạo kèo | JWT |
| `GET /sessions/{session_id}` | Xem chi tiết kèo | JWT |
| `DELETE /sessions/{session_id}` | Hủy kèo | Host |
| `POST /participations` | Xin tham gia | JWT |
| `POST /participations/{participation_id}/decision` | Duyệt hoặc từ chối | Host |
| `DELETE /participations/{participation_id}` | Rút lượt của mình | Chủ lượt |
| `POST /matching/requests` | Gợi ý ghép nhóm | JWT |
| `DELETE /matching/requests/{request_id}` | Hủy nhu cầu tìm nhóm | Chủ nhu cầu |
| `GET /health` | Kiểm tra tiến trình | Công khai |

## Kiến trúc

Backend có năm module trong `src/modules/`. Mỗi module có router, service và repository. Catalog tìm sân, Discovery tìm kèo, Matching tạo nhu cầu và chọn nhóm. Mỗi service dùng một Unit of Work cho các lần đọc, ghi và khóa trong cùng thao tác.

Chi tiết ở [docs/kien-truc.md](docs/kien-truc.md). Kết quả kiểm thử và phạm vi bàn giao mới nhất ở [bàn giao tích hợp ngày 11/12](docs/Implementation/phase4-final.md).

Xem [bàn giao PostgreSQL của Member 2](docs/Implementation/phase3-member2.md), [nghiệm thu Phase 4 của Member 3](docs/Implementation/phase4-member3.md) và [cách chạy HTTPS với PostgreSQL](docs/cai-dat-va-tai.md#luồng-chạy-chính).

## Chạy

Cần Docker, Docker Compose và Python 3 (để tạo file cấu hình):

```bash
python -m scripts.init_env
python -m scripts.prepare_ingress_tls
docker compose up --build -d --wait
docker compose exec -T api python -m scripts.seed
```

Một file `compose.yaml` chạy Nginx HTTPS → API → PostgreSQL. Compose chạy migration trước API. `init_env` tạo hoặc bổ sung `.env` ở gốc repo và chuyển các biến DB mang tên thành viên sang `POSTGRES_*`. Lệnh tạo TLS dùng OpenSSL, chạy lần đầu với thư mục chứng chỉ trống.

Swagger ở https://localhost:8443/docs. Trình duyệt cần tin cậy chứng chỉ local. Hướng dẫn kiểm thử, backup/restore và chính sách audit ở [docs/cai-dat-va-tai.md](docs/cai-dat-va-tai.md).

```bash
python -m scripts.demo --base-url https://localhost:8443 --ca artifacts/ingress-tls/fullchain.pem --step
python -m pytest -q             # kiểm thử
```
