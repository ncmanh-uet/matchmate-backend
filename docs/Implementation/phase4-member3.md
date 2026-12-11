# Phase 4 · Nghiệm thu Member 3

Cập nhật ngày 11/12/2026: đã gom luồng chạy vào một Compose PostgreSQL, kiểm lại HTTPS, che dữ liệu, mã tương quan và image ứng viên. Bộ test đầy đủ đạt 520, không bỏ qua test nào. Leader chốt báo cáo A/C và audit ở mức đề xuất. Xem [bàn giao tích hợp cuối](phase4-final.md); các số đo cũ bên dưới thuộc các lần kiểm tra trước.

> Các lệnh Compose mang tên phase/member trong tài liệu này ghi cấu hình lịch sử. Luồng chạy hiện tại dùng một [compose.yaml](../../compose.yaml), xem [hướng dẫn vận hành](../cai-dat-va-tai.md).

Ngày 06/12/2026. Kiểm thử trên mốc tích hợp `5947878` cùng các thay đổi Phase 4 trong bản bàn giao này. Phạm vi gồm Catalog, Discovery, Matching, ranh giới module và cổng HTTPS.

## Matching và Discovery

Toàn bộ suite đạt **463 ca, 0 ca bỏ qua** trên Python 3.14.2, SQLite và PostgreSQL 17.12. Ruff, kiểm tra định dạng và checker kiến trúc đều đạt. Pytest ghi hai cảnh báo từ dependency, gồm alias `BlockingPortal` của AnyIO và độ dài khóa HS512 trong ca kiểm tra từ chối thuật toán. Bản JUnit cục bộ nằm tại `artifacts/member3-phase4/pytest.xml`.

- Corpus chạy qua `POST /matching/requests` với tám bộ dữ liệu cố định trên mỗi DB. Kết quả bao gồm chọn nhóm hợp lệ đầu tiên, thứ tự khi trùng thời điểm tạo, các trường hợp không có nhóm và phí theo giới tính. Gửi lại nhu cầu tạo ID mới và lưu lý do `REPLACED` trên yêu cầu cũ. Gợi ý chỉ công bố dữ liệu cần cho người xem, đồng thời test xác nhận email và ngân sách riêng của ứng viên được giữ kín. [Corpus qua HTTP](../../tests/integration/test_phase1_matching_corpus.py) · [Hàm first-valid](../../src/modules/matching/rules.py)
- Hai ca lỗi thay thế tiêm lỗi vào first-valid, sau khi giao dịch đã đóng yêu cầu cũ và thêm yêu cầu mới. API trả `500 INTERNAL_ERROR` kèm mã tương quan và nội dung lỗi tổng quát. Một phiên đọc riêng sau phản hồi xác nhận chỉ còn yêu cầu cũ ở trạng thái `ACTIVE`, với `closed_reason` và `closed_at` đều rỗng. [Kiểm thử rollback](../../tests/matching/test_service.py)
- Cả tạo kèo và duyệt tham gia đều đóng yêu cầu đang hoạt động của đúng người có lịch chồng lấn, với lý do `CONFIRMED`. Kiểm thử đọc lại DB sau commit và đối chiếu yêu cầu sát biên, yêu cầu của người khác và lịch sử `REPLACED`. [Kiểm thử tạo và duyệt kèo](../../tests/foundation/test_matching_request_writer.py)

Để chạy nghiệm thu, cài `requirements-load.txt` và đặt `MATCHMATE_TEST_POSTGRES_URL` trỏ tới PostgreSQL thử nghiệm có quyền `CREATEDB`. Pytest tạo DB riêng cho mỗi ca PostgreSQL. [Thiết lập PostgreSQL thử nghiệm](phase3-member2.md#migration-và-nhập-lịch-sử-sqlite)

```powershell
python -m pytest -q -rs --junitxml=artifacts/member3-phase4/pytest.xml
python -m ruff check .
python -m ruff format --check .
python -m scripts.check_architecture
```

## Demo qua HTTPS

Khởi động stack PostgreSQL mới theo hướng dẫn rồi chạy hai lệnh từ gốc repo. Hai lệnh dùng chứng chỉ local trong `artifacts/ingress-tls/fullchain.pem`. [Khởi động ingress và seed](../cai-dat-va-tai.md#luồng-chạy-chính)

```powershell
python -m scripts.demo --base-url https://localhost:8443 --ca artifacts/ingress-tls/fullchain.pem
python -m scripts.check_ingress --compose-file compose.yaml
```

Ở bước 2a, `GET /sessions?host_me=true` trả cùng danh sách rỗng trước và sau ba lệnh Matching. Các lệnh Matching tạo nhu cầu, thay thế bằng ID mới và trả gợi ý. Ở bước 4, sau `POST /sessions`, Discovery thấy đúng kèo mới. Discovery dùng giao dịch đọc và trả DTO. Matching dùng giao dịch ghi và gọi first-valid trước khi commit. [Demo HTTP](../../scripts/demo.py) · [Discovery service](../../src/modules/discovery/services/sessions.py) · [Matching service](../../src/modules/matching/services/requests.py)

Smoke test xác minh TLS, ba nhóm rate limit, `Retry-After`, body limit và tuyến metrics nội bộ. Khi có `--compose-file`, script đối chiếu mã tương quan của một lỗi `401` trong response, log Nginx và log API. Script kiểm tra các giá trị thử nghiệm trong bearer token, query string và header request ID đã được loại khỏi phản hồi lỗi cùng log của cả hai dịch vụ. [Smoke test](../../scripts/check_ingress.py) · [Workflow CI](../../.github/workflows/ci.yml)

Lượt chạy PostgreSQL qua Nginx xác minh TLS thành công. Có 11/15 lượt trong đợt đăng nhập, 37/60 lệnh Matching có JWT và 44/100 lượt tìm sân nhận `429`. Mỗi phản hồi `429` có `Retry-After: 6` và mã tương quan. Body vượt giới hạn nhận `413`, còn `/metrics` qua ingress nhận `404`.

Mã `ef3efee089c6472a8fd5fdb70e929dcd` nối `X-Request-ID` và envelope phản hồi `401` với hai bản ghi dưới đây. Cả hai log và envelope đều vượt qua kiểm tra che dữ liệu thử nghiệm.

```text
Nginx  GET  401  request_id=ef3efee089c6472a8fd5fdb70e929dcd
API    GET  401  request_id=ef3efee089c6472a8fd5fdb70e929dcd  route=/sessions  error=UNAUTHORIZED
```

Kết quả gốc của demo và smoke test nằm trong `artifacts/member3-phase4/demo-https.txt` và `artifacts/member3-phase4/ingress.json` trên máy đã chạy.

Cấu hình ingress với SQLite cũng chạy đạt demo và smoke test. Mã `f1a050a12940448b992c2f13358ab1e2` khớp qua cả ba nơi. Ba đợt đăng nhập, ghi và tìm sân có lần lượt 11, 37 và 50 phản hồi `429`, đều có `Retry-After: 6`. Kết quả cục bộ nằm trong `artifacts/member3-phase4/demo-https-sqlite.txt` và `artifacts/member3-phase4/ingress-sqlite.json`.

## Demo lỗi import sai tầng

Checker chạy đạt trên cây `src/`. Để trình diễn lỗi, tạo router mẫu trong thư mục tạm rồi gọi cùng checker. Thư mục tạm tự được dọn sau khi chạy.

```powershell
@'
from pathlib import Path
from tempfile import TemporaryDirectory
from scripts.check_architecture import violations

with TemporaryDirectory() as tmp:
    root = Path(tmp)
    router = root / 'src/modules/discovery/routers/sessions.py'
    router.parent.mkdir(parents=True)
    router.write_text('import src.modules.discovery.repositories.sessions\n', encoding='utf-8')
    findings = violations(root)
    assert len(findings) == 1 and 'router imports data layer' in findings[0], findings
    print(findings[0])
'@ | python -
```

```text
src/modules/discovery/routers/sessions.py: router imports data layer src.modules.discovery.repositories.sessions
```

[Checker](../../scripts/check_architecture.py) · [Các ca kiểm thử kiến trúc](../../tests/test_architecture.py)

## Kiểm tra sau khi tích hợp `main` ngày 07/12/2026

Trên mốc `4c1a524` cùng bản sửa demo Windows, toàn bộ suite đạt **474 ca trên SQLite và PostgreSQL 17.12**, với 0 ca bỏ qua. Ruff, kiểm tra định dạng và checker kiến trúc đều đạt. Demo SQLite cục bộ dừng cả cây tiến trình Uvicorn trước khi xóa DB tạm trên Windows. [Ca hồi quy](../../tests/integration/test_demo.py)

Member 3 đã rà soát phần che dữ liệu và mã tương quan trong quy trình đổi khóa JWT và chính sách audit. Sau khi tạo lại API trên cùng image với khóa mới, JWT cũ nhận `401` và JWT mới nhận `200` trên tuyến cần xác thực. Mã `f728d6e7982a422ab31a4c0460cc50ff` khớp giữa phản hồi lỗi, log Nginx và log API. Email, mật khẩu, JWT, khóa ký và mật khẩu DB tổng hợp không xuất hiện trong các log và phản hồi lỗi đã kiểm. Audit bền vững và thời hạn lưu vẫn thuộc quyết định chung của nhóm. [Quy trình đổi khóa và audit](../cai-dat-va-tai.md#luân-chuyển-khóa-jwt-và-audit-thao-tác-ghi)

Đã chạy bước kiểm tra thông tin xác thực trên image Docker `sha256:3bdb8706a2985e01f8de29dc6da9542d711fe56d9cf18bd2976756ec47e6dc9a`. Cấu hình và các lớp image đều đạt. Hai container API và migration trên stack PostgreSQL dùng cùng image này. Demo và smoke test HTTPS đạt trên cả PostgreSQL và SQLite. Các đợt gửi dồn nhận `429` kèm `Retry-After: 6`, với mã tương quan `2d74642a56464fa9956e24014f7e6057` cho lỗi `401` được theo dõi trên PostgreSQL và `43bb3610f76b4032ae8f0f57c7b65470` trên SQLite. [Kiểm tra image](../../scripts/check_image_credentials.py) · [Smoke test ingress](../../scripts/check_ingress.py)
