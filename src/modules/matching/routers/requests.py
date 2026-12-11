from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status
from fastapi.security import HTTPBearer

from src.common.dependencies import provide_current_user_id
from src.common.enums import EffectiveStatus, rank_to_skill
from src.common.schemas import RATE_LIMITED_RESPONSE, ErrorResponse
from src.modules.matching import records as matching_records
from src.modules.matching import schemas as matching_schemas
from src.modules.matching.dependencies import provide_matching_service
from src.modules.matching.services.requests import MatchingService

_UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "UNAUTHORIZED: thiếu hoặc sai token"}}
_VALIDATION = {
    422: {"model": ErrorResponse, "description": "VALIDATION_ERROR hoặc INVALID_TIME_WINDOW"}
}
_BUSY = {503: {"model": ErrorResponse, "description": "DATABASE_BUSY"}}
_bearer = HTTPBearer(auto_error=False)


def to_matching_input(
    body: matching_schemas.CreateMatchingRequest,
) -> matching_records.CreateMatchingInput:
    return matching_records.CreateMatchingInput(
        venue_id=body.venue_id,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        play_type=body.play_type,
        proposed_fee_male_vnd=body.proposed_fee_male_vnd,
        proposed_fee_female_vnd=body.proposed_fee_female_vnd,
        budget_max_vnd=body.budget_max_vnd,
        gender_policy=body.gender_policy,
    )


def to_matching_response(
    result: matching_records.MatchingResult,
) -> matching_schemas.MatchingResult:
    """Dựng phản hồi POST cho nhu cầu vừa được tạo ACTIVE trong transaction."""
    new_request = result.request
    request_response = matching_schemas.MatchingRequestSelf(
        id=new_request.id,
        venue_id=new_request.venue_id,
        starts_at=new_request.starts_at,
        ends_at=new_request.ends_at,
        play_type=new_request.play_type,
        proposed_fee_male_vnd=new_request.proposed_fee_male_vnd,
        proposed_fee_female_vnd=new_request.proposed_fee_female_vnd,
        budget_max_vnd=new_request.budget_max_vnd,
        gender_policy=new_request.gender_policy,
        status=new_request.status,
        closed_reason=new_request.closed_reason,
        effective_status=EffectiveStatus.ACTIVE,
        created_at=new_request.created_at,
        closed_at=new_request.closed_at,
    )
    suggestion_response = None
    if result.suggestion is not None:
        suggestion = result.suggestion
        member_responses = []
        for member in suggestion.members:
            member_response = matching_schemas.SuggestedMember(
                id=member.id,
                display_name=member.display_name,
                skill_level=rank_to_skill(member.skill_level),
                gender=member.gender,
                estimated_fee_vnd=member.estimated_fee_vnd,
            )
            member_responses.append(member_response)

        suggestion_response = matching_schemas.MatchingSuggestion(
            venue_id=suggestion.venue_id,
            play_type=suggestion.play_type,
            capacity=suggestion.capacity,
            starts_at=suggestion.starts_at,
            ends_at=suggestion.ends_at,
            proposed_fee_male_vnd=suggestion.proposed_fee_male_vnd,
            proposed_fee_female_vnd=suggestion.proposed_fee_female_vnd,
            members=member_responses,
            requires_confirmation=suggestion.requires_confirmation,
        )
    return matching_schemas.MatchingResult(request=request_response, suggestion=suggestion_response)


router = APIRouter(tags=["Discovery"])


@router.delete(
    "/matching/requests/{request_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(_bearer)],
    summary="Hủy nhu cầu Matching của mình",
    description="Đóng nhu cầu ACTIVE với lý do CANCELLED. Gọi lại với nhu cầu đã đóng trả 204.",
    responses={
        **_UNAUTHORIZED,
        403: {"model": ErrorResponse, "description": "FORBIDDEN"},
        404: {"model": ErrorResponse, "description": "MATCHING_REQUEST_NOT_FOUND"},
        **_VALIDATION,
        429: RATE_LIMITED_RESPONSE,
        **_BUSY,
    },
)
def cancel_matching_request(
    request_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    actor_user_id: int = Depends(provide_current_user_id),
    service: MatchingService = Depends(provide_matching_service),
) -> Response:
    service.cancel_matching_request(actor_user_id=actor_user_id, request_id=request_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/matching/requests",
    response_model=matching_schemas.MatchingResult,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_bearer)],
    summary="Đăng nhu cầu và nhận gợi ý nhóm",
    responses={
        **_UNAUTHORIZED,
        404: {"description": "VENUE_NOT_FOUND"},
        409: {
            "description": "VENUE_INACTIVE, TIME_CONFLICT, ELIGIBILITY_MISMATCH, PROFILE_INCOMPLETE"
        },
        **_VALIDATION,
        429: RATE_LIMITED_RESPONSE,
        **_BUSY,
    },
)
def create_matching_request(
    payload: matching_schemas.CreateMatchingRequest,
    actor_user_id: int = Depends(provide_current_user_id),
    service: MatchingService = Depends(provide_matching_service),
) -> matching_schemas.MatchingResult:
    data = to_matching_input(payload)
    result = service.create_matching_request(actor_user_id=actor_user_id, data=data)
    return to_matching_response(result)
