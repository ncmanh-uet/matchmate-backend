from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, status
from fastapi.security import HTTPBearer

from src.common.schemas import RATE_LIMITED_RESPONSE, ErrorResponse
from src.modules.sessions.dependencies import (
    provide_session_detail_service,
    provide_session_service,
)
from src.modules.sessions.schemas import CreateSessionRequest, SessionDetail
from src.modules.sessions.services.details import SessionDetailService
from src.modules.sessions.services.sessions import SessionService

router = APIRouter(tags=["Sessions"])
_bearer = HTTPBearer(auto_error=False)


@router.post(
    "/sessions",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_bearer)],
    responses={
        401: {"model": ErrorResponse, "description": "UNAUTHORIZED"},
        404: {"model": ErrorResponse, "description": "VENUE_NOT_FOUND"},
        409: {"model": ErrorResponse, "description": "Xung đột nghiệp vụ"},
        422: {"model": ErrorResponse, "description": "Dữ liệu không hợp lệ"},
        429: RATE_LIMITED_RESPONSE,
        503: {"model": ErrorResponse, "description": "DATABASE_BUSY"},
    },
)
def create_session(
    payload: CreateSessionRequest,
    request: Request,
    service: SessionService = Depends(provide_session_service),
) -> SessionDetail:
    detail = service.create(
        data=payload.to_input(),
        host_id=request.state.principal.id,
    )
    return SessionDetail.model_validate(detail)


@router.get(
    "/sessions/{session_id}",
    response_model=SessionDetail,
    dependencies=[Depends(_bearer)],
    responses={
        401: {"model": ErrorResponse, "description": "UNAUTHORIZED"},
        404: {"model": ErrorResponse, "description": "SESSION_NOT_FOUND"},
        422: {"model": ErrorResponse, "description": "VALIDATION_ERROR"},
        503: {"model": ErrorResponse, "description": "DATABASE_BUSY"},
    },
)
def get_session_detail(
    session_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    request: Request,
    service: SessionDetailService = Depends(provide_session_detail_service),
) -> SessionDetail:
    return SessionDetail.model_validate(service.get_detail(session_id, request.state.principal.id))


@router.delete(
    "/sessions/{session_id}",
    response_model=SessionDetail,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(_bearer)],
    responses={
        401: {"model": ErrorResponse, "description": "UNAUTHORIZED"},
        403: {"model": ErrorResponse, "description": "FORBIDDEN"},
        404: {"model": ErrorResponse, "description": "SESSION_NOT_FOUND"},
        409: {"model": ErrorResponse, "description": "SESSION_ALREADY_STARTED"},
        422: {"model": ErrorResponse, "description": "VALIDATION_ERROR"},
        429: RATE_LIMITED_RESPONSE,
        503: {"model": ErrorResponse, "description": "DATABASE_BUSY"},
    },
)
def cancel_session(
    session_id: Annotated[int, Path(gt=0, le=9223372036854775807)],
    request: Request,
    service: SessionService = Depends(provide_session_service),
) -> SessionDetail:
    return SessionDetail.model_validate(service.cancel(session_id, request.state.principal.id))
