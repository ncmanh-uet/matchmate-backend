from sqlalchemy.orm import Session

from src.common.database import create_session_factory, engine
from src.common.errors import DatabaseBusyError
from src.common.time_utils import SystemClock
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.auth.repositories.profiles import SqlAlchemyPlayerProfileReader
from src.modules.auth.repositories.users import lock_user
from src.modules.catalog.repositories.venues import VenueRepository
from src.modules.matching.repositories.requests import MatchingRepository
from src.modules.matching.services.requests import MatchingService

_session_factory = create_session_factory(engine)


def provide_matching_service() -> MatchingService:
    uow = SqlAlchemyUnitOfWork(_session_factory, DatabaseBusyError)

    def get_session() -> Session:
        # Hàm được repository gọi khi service đã mở transaction.
        return uow.session

    def lock_matching_user(user_id: int) -> bool:
        return lock_user(uow, user_id)

    matching_repository = MatchingRepository(uow)
    # Cùng reader triển khai cả đọc một hồ sơ và đọc theo lô.
    profile_reader = SqlAlchemyPlayerProfileReader(get_session)
    venue_reader = VenueRepository(get_session)
    clock = SystemClock()
    return MatchingService(
        uow=uow,
        clock=clock,
        matching_repo=matching_repository,
        profile_reader=profile_reader,
        profiles_reader=profile_reader,
        venues=venue_reader,
        lock_user=lock_matching_user,
    )
