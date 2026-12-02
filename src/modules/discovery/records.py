from dataclasses import dataclass
from datetime import datetime

from src.common.enums import Gender, PlayType


@dataclass(frozen=True)
class SessionFilter:
    now: datetime

    district_code: str | None = None
    venue_id: int | None = None
    play_type: PlayType | None = None

    available_from: datetime | None = None
    available_to: datetime | None = None

    skill_level: int | None = None
    gender: Gender | None = None

    max_fee_vnd: int | None = None

    only_available: bool = True
    host_me: bool = False
    host_user_id: int | None = None
    only_listable: bool = True

    limit: int = 20
    offset: int = 0
