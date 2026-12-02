from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, AwareDatetime, BaseModel, BeforeValidator, ConfigDict

from src.common.enums import Gender, SkillLevel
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


class PlayerSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    display_name: str
    skill_level: SkillLevel
    gender: Gender
