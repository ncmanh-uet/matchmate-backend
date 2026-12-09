from src.common.database import create_session_factory, engine
from src.common.errors import DatabaseBusyError
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.catalog.repositories.venues import VenueRepository
from src.modules.catalog.services.venues import CatalogService

_session_factory = create_session_factory(engine)


def provide_catalog_service() -> CatalogService:
    uow = SqlAlchemyUnitOfWork(
        session_factory=_session_factory,
        busy_error_factory=DatabaseBusyError,
    )
    # Chỉ lấy DB Session khi service đã mở transaction qua uow.read().
    venue_repository = VenueRepository(session_provider=lambda: uow.session)
    return CatalogService(uow=uow, repository=venue_repository)
