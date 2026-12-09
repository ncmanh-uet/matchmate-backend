# Đọc phần Member 3 từ dự án KTPM

Hướng dẫn này dùng cấu trúc Matchmate hiện tại. Bạn có thể mở file theo các đường
dẫn bên dưới để theo dõi một request từ API đến database rồi quay về response.

## 1. Những chỗ quen thuộc từ KTPM

Trong demo KTPM, `src/modules/catalog/routers/movies.py` vừa nhận HTTP, kiểm tra
nghiệp vụ, vừa truy vấn database. Ví dụ `get_movies()` có đoạn:

```python
result = await db.execute(select(Movie))
movies = result.scalars().all()
return movies
```

Trong Matchmate, các bước đó được phân công cho từng file:

| Việc bạn đã làm trong KTPM | Nơi đọc trong Matchmate |
|---|---|
| Khai báo endpoint, `Depends`, nhận và trả dữ liệu | `routers/venues.py`, `routers/sessions.py`, `routers/requests.py` |
| Khai báo Pydantic để kiểm tra request/response | `schemas.py` và `src/common/schemas.py` |
| Kiểm tra điều kiện nghiệp vụ bằng `if`, báo lỗi khi không hợp lệ | `services/` |
| Tạo `select`, `update`, thực thi và đọc kết quả | `repositories/` |
| Định nghĩa bảng ORM | `models.py` của module sở hữu bảng |
| Cấp dependency qua `Depends` | `dependencies.py` tạo service cùng các adapter cần dùng |
| Truyền dữ liệu giữa các bước xử lý | `records.py` chứa DTO bằng dataclass |

Discovery đọc bảng của Auth, Catalog và Sessions nên không có `models.py` riêng.
Điều này không có nghĩa là module thiếu bảng cần tạo.

Demo dùng `AsyncSession` với `await`; repository hiện tại của Matchmate dùng
`Session` đồng bộ. Khi học theo ví dụ KTPM, chú ý khác biệt này để đọc đúng code.

## 2. Đọc luồng tìm sân trước

Mở lần lượt:

1. [Router tìm sân](../src/modules/catalog/routers/venues.py): `list_venues()` nhận
   `VenueQuery`, tạo `VenueFilter`, gọi service và chuyển kết quả thành schema HTTP.
2. [Provider](../src/modules/catalog/dependencies.py): `provide_catalog_service()`
   tạo UoW, repository và service. Đây là nơi nối các thành phần với nhau.
3. [Service](../src/modules/catalog/services/venues.py): `search_venues()` mở
   transaction đọc rồi gọi repository.
4. [Repository](../src/modules/catalog/repositories/venues.py): `find_venues()`
   lọc sân active, đếm tổng, lấy trang và trả DTO.

Đoạn service hiện tại:

```python
def search_venues(self, filters: VenueFilter) -> Page[VenueSummary]:
    with self._uow.read():
        return self._repository.find_venues(filters)
```

`with` giới hạn vòng đời transaction. Repository lấy DB Session từ UoW đang mở.
Ở repository, bạn sẽ gặp cách viết từng bước tương tự demo:

```python
result = session.execute(query)
rows = result.mappings()
```

`mappings()` cho phép đọc từng hàng theo tên cột. Các cột được chọn nằm trong
`_SUMMARY_COLUMNS`; `VenueSummary(**row)` tạo DTO sân từ hàng đó.

`total` được đếm trước `limit` và `offset`, nên nó là tổng số sân thỏa bộ lọc,
không phải số phần tử trong trang hiện tại. `get_by_id()` và `get_by_ids()` còn
được Sessions dùng để hiển thị lịch sử, vì vậy chúng đọc được cả sân inactive.

Đối chiếu hành vi với [test reader sân](../tests/catalog/test_venue_reader.py)
và [test truy vấn, phân trang](../tests/discovery/test_queries.py).

## 3. Đọc luồng tìm kèo

Đi theo [router](../src/modules/discovery/routers/sessions.py) →
[service](../src/modules/discovery/services/sessions.py) →
[repository](../src/modules/discovery/repositories/sessions.py).

Router chuyển `SessionQuery` thành `SessionFilter`. Service lấy thời gian từ
`Clock` trong transaction và tạo bộ lọc dùng cho truy vấn:

```python
effective_filters = replace(filt, now=now, host_user_id=None)
```

`SessionFilter` là `dataclass(frozen=True)`. `replace()` tạo đối tượng mới với các
trường được chỉ định thay đổi; các trường còn lại giữ giá trị từ `filt`.
Nhánh `host_me` yêu cầu đăng nhập và cho chủ kèo xem cả lịch sử, nên service đặt
`only_listable=False`, `only_available=False` trong nhánh đó.

Repository ghép dữ liệu kèo, sân và những trường công khai của chủ kèo. Biểu thức
`accepted_count` đếm lượt ACCEPTED ngay trong SQL. Nó không gọi thêm một truy vấn
cho từng hàng kết quả. Sau khi tạo điều kiện lọc, bạn sẽ thấy:

```python
count_query = select(func.count()).select_from(filtered_query)
total = session.scalar(count_query) or 0
```

`page_query` sau đó dùng cùng điều kiện, sắp theo `starts_at`, `id`, rồi mới áp
dụng phân trang. Count và trang chạy trong cùng transaction đọc. Với PostgreSQL,
[SqlAlchemyUnitOfWork](../src/common/unit_of_work.py) đặt chế độ đọc
`REPEATABLE READ, READ ONLY` để hai lần đọc nhìn cùng snapshot.

Cuối repository, mỗi hàng được chuyển thành `SessionRecord`. Router đổi rank
trình độ dạng số thành `SkillLevel` trước khi tạo response.

## 4. Phân biệt schema, DTO, ORM và Port

Lấy Matching làm ví dụ:

- [schemas.py](../src/modules/matching/schemas.py): `CreateMatchingRequest` là
  Pydantic model kiểm tra dữ liệu HTTP, gồm kiểu, trường thừa và độ dài khung giờ.
- [records.py](../src/modules/matching/records.py): `CreateMatchingInput` là DTO
  truyền vào service. `MatchingRequestRecord` là dữ liệu nhu cầu được đọc từ DB.
- [models.py](../src/modules/matching/models.py): `MatchingRequestModel` là ORM
  ánh xạ bảng, được repository dùng để đọc/ghi.
- [common/ports.py](../src/common/ports.py): `UnitOfWork`, `Clock` và
  `MatchingRequestWriter` là các `Protocol`, mô tả phương thức mà bên gọi cần.
  Lớp triển khai được nối vào service qua provider.

Router [to_matching_input()](../src/modules/matching/routers/requests.py) chuyển
schema HTTP sang DTO bằng cách truyền từng trường có tên. Việc hợp lệ về kiểu
chưa đủ để tạo nhu cầu: service còn kiểm tra tài khoản, sân, thời gian so với hiện
tại, ngân sách và lịch chơi đã được chấp nhận.

Trong [matching/__init__.py](../src/modules/matching/__init__.py), các DTO công
khai được re-export. Ví dụ sau dùng đúng lớp định nghĩa trong `records.py`:

```python
from src.modules.matching import CreateMatchingInput
```

`__all__` liệt kê tên được xuất khi dùng `from ... import *`. Khi đọc hoặc viết
code ứng dụng, import rõ tên cần dùng giúp bạn biết dependency của file.

## 5. Theo dõi một lần tạo nhu cầu Matching

Mở [MatchingService.create_matching_request()](../src/modules/matching/services/requests.py)
và đọc từ trên xuống:

1. Mở transaction ghi, khóa user rồi đọc hồ sơ. Khóa giúp các thao tác cùng user
   được xử lý tuần tự.
2. Kiểm tra giới tính hồ sơ, sân, khung giờ, policy, ngân sách và lịch ACCEPTED.
   Các nhánh sai báo `DomainError` với mã lỗi tương ứng.
3. Đóng nhu cầu ACTIVE cũ bằng lý do REPLACED, tạo `created_request` mới.
4. Đọc `candidate_requests`, lấy `player_profiles` theo batch, bỏ các hồ sơ thiếu
   hoặc không đủ thông tin giới tính, rồi tạo danh sách `MatchingCandidate`.
5. Gọi thuật toán, ghi thời gian chọn nhóm và kết quả vào telemetry.
6. Commit rồi trả `MatchingResult` chứa nhu cầu cùng gợi ý, nếu có.

Trong [repository](../src/modules/matching/repositories/requests.py), `create()`
dùng `session.flush()` để ghi vào transaction và lấy ID. Nó chưa commit.
Nếu bước đọc ứng viên, thuật toán hay commit gặp lỗi, UoW rollback: nhu cầu cũ
không bị mất chỉ vì quá trình thay thế dở dang.

Kiểm chứng bằng `test_failure_after_replacement_rolls_back_new_request_and_keeps_old`
và các test HTTP trong [test_service.py](../tests/matching/test_service.py).

## 6. Đọc thuật toán tách khỏi database

[rules.py](../src/modules/matching/rules.py) nhận DTO, kiểm tra nhóm và trả DTO.
File này không truy vấn DB, không nhận HTTP và không tự lấy thời gian hiện tại.

`find_group()` sắp ứng viên theo `(created_at, id)`, duyệt tổ hợp và trả nhóm hợp
lệ đầu tiên. Với đánh đơn, nhóm có 2 người; đánh đôi có 4 người. `group_is_valid()`
kiểm tra giới tính, độ lệch rank tối đa 2, policy của từng nhu cầu đối với mọi
thành viên và phí so với ngân sách từng người. Phí dùng đề xuất của người gọi.

Đọc [test_strategy.py](../tests/matching/test_strategy.py) để xem ví dụ nhóm bị
loại hoặc được chọn. [Corpus tích hợp](../tests/integration/test_phase1_matching_corpus.py)
kiểm tra thêm thứ tự chọn qua API và DB thật, gồm trường hợp trùng `created_at`.

Gợi ý nhóm vẫn có `requires_confirmation=True`. Tạo nhu cầu Matching chưa tạo
kèo hoặc tự chấp nhận người chơi.

## 7. Vì sao repository không tự commit như demo?

Trong demo, một router có thể kết thúc thao tác bằng `await db.commit()`.
Matchmate có thao tác phải ghi nhiều phần trong cùng transaction. Ví dụ, khi
người chơi đã có lịch được xác nhận, Sessions dùng
[SqlAlchemyMatchingRequestWriter](../src/modules/matching/repositories/closures.py)
để đóng các nhu cầu chồng giờ với lý do CONFIRMED.

Writer lấy DB Session từ transaction bên gọi và không tự commit. Nếu bước sau
thất bại, thay đổi lịch và thay đổi nhu cầu cùng rollback. Hai lịch chỉ nối tiếp
không chồng nhau vì điều kiện là `starts_at < ends_at` và `ends_at > starts_at`.

Xem [test writer](../tests/foundation/test_matching_request_writer.py) và
[test tranh chấp Matching/booking](../tests/matching/test_concurrency.py).

## 8. Tự kiểm tra khi đọc hoặc sửa code

Chạy từ thư mục gốc dự án:

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe scripts/check_architecture.py
.\.venv\Scripts\python.exe -m pytest -q
```

Các test PostgreSQL cần `MATCHMATE_TEST_POSTGRES_URL` trỏ đến PostgreSQL kiểm thử,
với tài khoản được tạo/xóa database. Fixture tạo database riêng rồi dọn sau test;
hãy dùng server kiểm thử dành riêng cho việc này.

Test chức năng xác nhận hành vi. Kết quả benchmark trong `result/` gắn với commit
được ghi trong `environment.json`; muốn kết luận hiệu năng sau sửa phải đo lại
trước/sau trong cùng điều kiện. Workload hiện tại chưa đo trực tiếp endpoint
`POST /matching/requests`.
