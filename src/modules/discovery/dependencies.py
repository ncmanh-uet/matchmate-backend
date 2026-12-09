from src.common.database import create_session_factory, engine
from src.common.errors import DatabaseBusyError
from src.common.time_utils import SystemClock
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.discovery.repositories.sessions import SessionSearchRepository
from src.modules.discovery.services.sessions import DiscoveryService

_session_factory = create_session_factory(engine)


def provide_discovery_service() -> DiscoveryService:
    uow = SqlAlchemyUnitOfWork(
        session_factory=_session_factory,
        busy_error_factory=DatabaseBusyError,
    )
    # Repository dùng transaction do service mở, để count và trang đọc cùng snapshot.
    session_repository = SessionSearchRepository(uow=uow)
    return DiscoveryService(uow=uow, clock=SystemClock(), repository=session_repository)
