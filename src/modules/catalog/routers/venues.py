from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.common.schemas import ErrorResponse, PageResult, VenueView
from src.modules.catalog.dependencies import provide_catalog_service
from src.modules.catalog.records import VenueFilter
from src.modules.catalog.schemas import VenueQuery
from src.modules.catalog.services.venues import CatalogService

router = APIRouter(tags=["Discovery"])


@router.get(
    "/venues",
    response_model=PageResult[VenueView],
    summary="Tìm sân",
    responses={
        422: {
            "model": ErrorResponse,
            "description": "VALIDATION_ERROR hoặc INVALID_TIME_WINDOW",
        },
        503: {"model": ErrorResponse, "description": "DATABASE_BUSY"},
    },
)
def list_venues(
    query: Annotated[VenueQuery, Query()],
    service: CatalogService = Depends(provide_catalog_service),
) -> PageResult[VenueView]:
    venue_filter = VenueFilter(
        district_code=query.district_code,
        limit=query.limit,
        offset=query.offset,
    )
    page = service.search_venues(venue_filter)
    return PageResult[VenueView].model_validate(page)
