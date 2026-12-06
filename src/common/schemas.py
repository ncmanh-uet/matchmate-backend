from datetime import datetime
from typing import Annotated, Any, Generic, TypeVar

from pydantic import AfterValidator, AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field

from src.common.enums import (
    DisplayStatus,
    Gender,
    GenderPolicy,
    PlayType,
    SessionStatus,
    SkillLevel,
)
from src.common.time_utils import to_utc


def parse_iso_datetime(value):
    """Không nhận Unix timestamp; JSON phải gửi datetime ISO 8601 có timezone."""
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            raise ValueError("Thời gian phải là ISO 8601 có múi giờ") from None
    if not isinstance(value, datetime):
        raise ValueError("Thời gian phải là ISO 8601 có múi giờ")
    return value


UtcDatetime = Annotated[AwareDatetime, BeforeValidator(parse_iso_datetime), AfterValidator(to_utc)]


class ErrorPayload(BaseModel):
    code: str
    message: str
    details: dict[str, Any]
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorPayload


RATE_LIMITED_RESPONSE = {
    "model": ErrorResponse,
    "description": "RATE_LIMITED: quá nhiều yêu cầu",
    "headers": {
        "Retry-After": {
            "description": "Thời gian chờ tính bằng giây",
            "schema": {"type": "integer", "minimum": 1},
        }
    },
}


class PlayerSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    display_name: str
    skill_level: SkillLevel
    gender: Gender


T = TypeVar("T")


class SearchPageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    district_code: str | None = Field(default=None, max_length=50)
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=9223372036854775807)


class VenueView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str
    district_code: str
    is_active: bool


class SessionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    host: PlayerSummary
    venue: VenueView

    starts_at: UtcDatetime
    ends_at: UtcDatetime

    play_type: PlayType
    capacity: int

    fee_male_vnd: int
    fee_female_vnd: int

    min_level: SkillLevel
    max_level: SkillLevel

    gender_policy: GenderPolicy
    status: SessionStatus
    display_status: DisplayStatus

    accepted_count: int
    remaining_capacity: int


class PageResult(BaseModel, Generic[T]):
    model_config = ConfigDict(from_attributes=True)

    items: list[T]
    total: int
    limit: int
    offset: int
