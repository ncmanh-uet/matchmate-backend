from pydantic import ConfigDict, Field, model_validator

from src.common.enums import Gender, PlayType, SkillLevel
from src.common.schemas import SearchPageQuery, UtcDatetime


class SessionQuery(SearchPageQuery):
    model_config = ConfigDict(extra="forbid")

    venue_id: int | None = Field(None, gt=0, le=9223372036854775807)
    play_type: PlayType | None = None

    available_from: UtcDatetime | None = None
    available_to: UtcDatetime | None = None

    skill_level: SkillLevel | None = None
    gender: Gender | None = None
    max_fee_vnd: int | None = Field(None, ge=0, le=9223372036854775807)

    only_available: bool = True
    host_me: bool = False  # thiếu JWT -> 401

    @model_validator(mode="after")
    def _check_window(self):
        if (self.available_from is None) != (self.available_to is None):
            raise ValueError("available_from và available_to phải cùng có hoặc cùng không có")
        if self.available_from is not None and not self.available_from < self.available_to:
            raise ValueError("available_from phải nhỏ hơn available_to")
        return self
