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
    uow = SqlAlchemyUnitOfWork(_session_factory, DatabaseBusyError)
    profiles = SqlAlchemyPlayerProfileReader(lambda: uow.session)
    return MatchingService(
        uow=uow,
        clock=SystemClock(),
        matching_repo=MatchingRepository(uow),
        profile_reader=profiles,
        profiles_reader=profiles,
        venues=VenueRepository(lambda: uow.session),
        lock_user=partial(lock_user, uow),
    )
