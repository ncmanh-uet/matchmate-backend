from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.common.dependencies import provide_optional_user_id
from src.common.enums import rank_to_skill, skill_to_rank
from src.common.records import SessionRecord
from src.common.schemas import ErrorResponse, PageResult, PlayerSummary, SessionSummary, VenueView
from src.modules.discovery.dependencies import provide_discovery_service
from src.modules.discovery.records import SessionSearchInput
from src.modules.discovery.schemas import SessionQuery
from src.modules.discovery.services.sessions import DiscoveryService


def to_session_search_input(query: SessionQuery) -> SessionSearchInput:
    return SessionSearchInput(
        district_code=query.district_code,
        venue_id=query.venue_id,
        play_type=query.play_type,
        available_from=query.available_from,
        available_to=query.available_to,
        skill_level=(skill_to_rank(query.skill_level) if query.skill_level is not None else None),
        gender=query.gender,
        max_fee_vnd=query.max_fee_vnd,
        only_available=query.only_available,
        host_me=query.host_me,
        limit=query.limit,
        offset=query.offset,
    )


def to_session_response(record: SessionRecord) -> SessionSummary:
    # Repository dùng rank số; API trả mã trình giống schema trong KTPM.
    host_response = PlayerSummary(
        id=record.host.id,
        display_name=record.host.display_name,
        skill_level=rank_to_skill(record.host.skill_level),
        gender=record.host.gender,
    )
    venue_response = VenueView.model_validate(record.venue)
    return SessionSummary(
        id=record.id,
        title=record.title,
        host=host_response,
        venue=venue_response,
        starts_at=record.starts_at,
        ends_at=record.ends_at,
        play_type=record.play_type,
        capacity=record.capacity,
        fee_male_vnd=record.fee_male_vnd,
        fee_female_vnd=record.fee_female_vnd,
        min_level=rank_to_skill(record.min_level),
        max_level=rank_to_skill(record.max_level),
        gender_policy=record.gender_policy,
        status=record.status,
        display_status=record.display_status,
        accepted_count=record.accepted_count,
        remaining_capacity=record.remaining_capacity,
    )


router = APIRouter(tags=["Discovery"])


@router.get(
    "/sessions",
    response_model=PageResult[SessionSummary],
    summary="Tìm kèo (host_me=true cần JWT)",
    responses={
        401: {"model": ErrorResponse, "description": "UNAUTHORIZED: thiếu hoặc sai token"},
        422: {
            "model": ErrorResponse,
            "description": "VALIDATION_ERROR hoặc INVALID_TIME_WINDOW",
        },
        503: {"model": ErrorResponse, "description": "DATABASE_BUSY"},
    },
    openapi_extra={"security": [{}, {"HTTPBearer": []}]},
)
def list_sessions(
    query: Annotated[SessionQuery, Query()],
    viewer_id: int | None = Depends(provide_optional_user_id),
    service: DiscoveryService = Depends(provide_discovery_service),
) -> PageResult[SessionSummary]:
    # host_me thiếu token: middleware trả 401 trước, service kiểm lại.
    search_input = to_session_search_input(query)
    page = service.search_sessions(search_input, viewer_id)
    return PageResult[SessionSummary](
        items=[to_session_response(item) for item in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )
