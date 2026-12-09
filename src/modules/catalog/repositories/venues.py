from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.common.records import Page, VenueSummary
from src.modules.catalog.models import VenueModel
from src.modules.catalog.records import VenueFilter

_BATCH_SIZE = 500
_SUMMARY_COLUMNS = (
    VenueModel.id,
    VenueModel.name,
    VenueModel.address,
    VenueModel.district_code,
    VenueModel.is_active,
)


class VenueRepository:
    """Đọc DTO sân, gồm cả inactive, không mở transaction hoặc commit riêng."""

    def __init__(self, session_provider: Callable[[], Session]) -> None:
        self._session_provider = session_provider

    def get_by_id(self, venue_id: int) -> VenueSummary | None:
        session = self._session_provider()
        query = select(*_SUMMARY_COLUMNS).where(VenueModel.id == venue_id)
        result = session.execute(query)
        row = result.mappings().one_or_none()
        if row is None:
            return None

        return VenueSummary(**row)

    def get_by_ids(self, venue_ids: list[int]) -> dict[int, VenueSummary]:
        # Giữ thứ tự ID đầu vào và chỉ đọc mỗi ID một lần trong các batch.
        unique_ids = list(dict.fromkeys(venue_ids))
        if not unique_ids:
            return {}

        session = self._session_provider()
        summaries: dict[int, VenueSummary] = {}
        for offset in range(0, len(unique_ids), _BATCH_SIZE):
            batch_ids = unique_ids[offset : offset + _BATCH_SIZE]
            query = select(*_SUMMARY_COLUMNS).where(VenueModel.id.in_(batch_ids))
            result = session.execute(query)
            rows = result.mappings()
            for row in rows:
                summary = VenueSummary(**row)
                summaries[summary.id] = summary
        return summaries

    def is_active(self, venue_id: int) -> bool | None:
        session = self._session_provider()
        query = select(VenueModel.is_active).where(VenueModel.id == venue_id)
        return session.scalar(query)

    def find_venues(self, filters: VenueFilter) -> Page[VenueSummary]:
        session = self._session_provider()
        # Danh sách tìm kiếm chỉ hiện sân active; các hàm đọc theo ID phục vụ cả lịch sử.
        conditions = [VenueModel.is_active.is_(True)]
        if filters.district_code:
            conditions.append(VenueModel.district_code == filters.district_code)

        # Đếm toàn bộ kết quả trước khi áp dụng limit/offset, trong cùng transaction.
        count_query = select(func.count()).select_from(VenueModel).where(*conditions)
        total = session.scalar(count_query) or 0
        query = (
            select(*_SUMMARY_COLUMNS)
            .where(*conditions)
            .order_by(VenueModel.id)
            .limit(filters.limit)
            .offset(filters.offset)
        )
        result = session.execute(query)
        rows = result.mappings()
        return Page(
            items=[VenueSummary(**row) for row in rows],
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )
