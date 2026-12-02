from src.common.ports import UnitOfWork
from src.common.records import Page, VenueSummary
from src.modules.catalog.records import VenueFilter
from src.modules.catalog.repositories.venues import VenueRepository


class CatalogService:
    def __init__(self, uow: UnitOfWork, repository: VenueRepository) -> None:
        self._uow = uow
        self._repository = repository

    def search_venues(self, filters: VenueFilter) -> Page[VenueSummary]:
        with self._uow.read():
            return self._repository.find_venues(filters)
