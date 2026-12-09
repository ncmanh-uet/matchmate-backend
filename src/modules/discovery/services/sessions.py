from src.common.errors import DomainError
from src.common.ports import Clock, UnitOfWork
from src.common.records import Page, SessionRecord
from src.modules.discovery.records import SessionFilter, SessionSearchInput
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

    def search_sessions(
        self, data: SessionSearchInput, viewer_id: int | None
    ) -> Page[SessionRecord]:
        if data.host_me and viewer_id is None:
            raise DomainError(
                "UNAUTHORIZED",
                "Đăng nhập để xem các kèo của bạn.",
            )

        with self._uow.read():
            host_user_id = None
            only_listable = True
            only_available = data.only_available
            if data.host_me:
                host_user_id = viewer_id
                only_listable = False
                only_available = False

            filters = SessionFilter(
                now=self._clock.now(),
                district_code=data.district_code,
                venue_id=data.venue_id,
                play_type=data.play_type,
                available_from=data.available_from,
                available_to=data.available_to,
                skill_level=data.skill_level,
                gender=data.gender,
                max_fee_vnd=data.max_fee_vnd,
                only_available=only_available,
                host_me=data.host_me,
                host_user_id=host_user_id,
                only_listable=only_listable,
                limit=data.limit,
                offset=data.offset,
            )
            return self._repository.find_sessions(filters)
