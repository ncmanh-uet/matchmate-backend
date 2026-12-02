"""Connect public ports to adapters. Feature use cases never select implementations."""

from app.features.catalog.venue_reader import (
    SqlAlchemyVenueStatusReader,
)
from app.features.discovery.repository import SqlAlchemyDiscoveryRepository
from app.features.discovery.service import DiscoveryService
from app.features.matching.repository import SqlAlchemyMatchingRepository
from app.features.matching.service import MatchingService
from app.features.matching.strategy import find_group
from src.common.database import create_session_factory, engine
from src.common.errors import DatabaseBusyError
from src.common.time_utils import SystemClock
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.auth.repositories.profiles import SqlAlchemyPlayerProfileReader

_session_factory = create_session_factory(engine)


def provide_discovery_service() -> DiscoveryService:
    uow = SqlAlchemyUnitOfWork(_session_factory, DatabaseBusyError)
    return DiscoveryService(
        uow=uow,
        clock=SystemClock(),
        discovery_repo=SqlAlchemyDiscoveryRepository(uow),
    )


def provide_matching_service() -> MatchingService:
    uow = SqlAlchemyUnitOfWork(_session_factory, DatabaseBusyError)
    profiles = SqlAlchemyPlayerProfileReader(lambda: uow.session)
    return MatchingService(
        uow=uow,
        clock=SystemClock(),
        matching_repo=SqlAlchemyMatchingRepository(uow),
        profile_reader=profiles,
        profiles_reader=profiles,
        venues=SqlAlchemyVenueStatusReader(lambda: uow.session),
        strategy=find_group,
    )
