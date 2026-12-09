from dataclasses import replace

from src.common.errors import DomainError
from src.common.ports import Clock, UnitOfWork
from src.common.records import Page, SessionRecord
from src.modules.discovery.records import SessionFilter
from src.modules.discovery.repositories.sessions import SessionSearchRepository


class DiscoveryService:
    def __init__(
        self,
        uow: UnitOfWork,
        clock: Clock,
        repository: SessionSearchRepository,
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._repository = repository

    def search_sessions(self, filt: SessionFilter, viewer_id: int | None) -> Page[SessionRecord]:
        if filt.host_me and viewer_id is None:
            raise DomainError(
                "UNAUTHORIZED",
                "Đăng nhập để xem các kèo của bạn.",
            )

        with self._uow.read():
            now = self._clock.now()

            # Bộ lọc là dataclass frozen: tạo bản mới, dùng cùng một mốc thời gian.
            if filt.host_me:
                # Chủ kèo được xem cả kèo đã đóng, hết giờ hoặc hết chỗ.
                effective_filters = replace(
                    filt,
                    now=now,
                    host_user_id=viewer_id,
                    only_listable=False,
                    only_available=False,
                )
            else:
                effective_filters = replace(filt, now=now, host_user_id=None)
            return self._repository.find_sessions(effective_filters)
