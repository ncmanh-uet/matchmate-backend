from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from app.features.discovery.contracts import PlayerSummary, SessionRecord
from src.common.enums import Gender, ParticipationStatus, SkillLevel
from src.common.records import Participation


@dataclass(frozen=True)
class CreateSessionInput:
    venue_id: int
    title: str
    starts_at: datetime
    ends_at: datetime
    play_type: Literal["SINGLES", "DOUBLES"]
    fee_male_vnd: int
    fee_female_vnd: int
    min_level: SkillLevel
    max_level: SkillLevel
    notes: str = ""
    gender_policy: Literal["ANY", "MALE_ONLY", "FEMALE_ONLY"] = "ANY"


class SessionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class CreateParticipationInput:
    user_id: int
    session_id: int
    gender_at_join: Gender
    quoted_fee_vnd: int
    status: ParticipationStatus = ParticipationStatus.PENDING


@dataclass(frozen=True)
class ParticipationRecord(Participation):
    player: PlayerSummary
    can_cancel: bool
    can_decide: bool


@dataclass(frozen=True)
class ParticipationDetail(ParticipationRecord):
    # Dùng DTO thuần đã có của discovery, tránh tạo bộ host/venue/rank thứ hai.
    session: SessionRecord
