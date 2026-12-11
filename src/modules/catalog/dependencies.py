from sqlalchemy.orm import Session

from src.common.database import create_session_factory, engine
from src.common.errors import DatabaseBusyError
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.catalog.repositories.venues import VenueRepository
from src.modules.catalog.services.venues import CatalogService

_session_factory = create_session_factory(engine)


def provide_catalog_service() -> CatalogService:
    uow = SqlAlchemyUnitOfWork(_session_factory, DatabaseBusyError)

    def get_session() -> Session:
        # Trả session của transaction hiện tại, không tạo session riêng.
        return uow.session

    venue_repository = VenueRepository(get_session)
    return CatalogService(uow=uow, repository=venue_repository)
