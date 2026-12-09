from functools import partial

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
    uow = SqlAlchemyUnitOfWork(
        session_factory=_session_factory,
        busy_error_factory=DatabaseBusyError,
    )
    # Các adapter lấy DB Session từ cùng UoW, sau khi service mở transaction.
    profile_reader = SqlAlchemyPlayerProfileReader(lambda: uow.session)
    matching_repository = MatchingRepository(uow=uow)
    venue_reader = VenueRepository(session_provider=lambda: uow.session)
    return MatchingService(
        uow=uow,
        clock=SystemClock(),
        matching_repo=matching_repository,
        profile_reader=profile_reader,
        profiles_reader=profile_reader,
        venues=venue_reader,
        lock_user=partial(lock_user, uow),
    )
