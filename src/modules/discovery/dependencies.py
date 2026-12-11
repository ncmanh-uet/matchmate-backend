from src.common.database import create_session_factory, engine
from src.common.errors import DatabaseBusyError
from src.common.time_utils import SystemClock
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.discovery.repositories.sessions import SessionSearchRepository
from src.modules.discovery.services.sessions import DiscoveryService

_session_factory = create_session_factory(engine)


def provide_discovery_service() -> DiscoveryService:
    uow = SqlAlchemyUnitOfWork(_session_factory, DatabaseBusyError)
    session_repository = SessionSearchRepository(uow)
    clock = SystemClock()
    return DiscoveryService(uow=uow, clock=clock, repository=session_repository)
