from collections.abc import Callable
from time import perf_counter

from src.common.enums import CloseReason, Gender, skill_to_rank
from src.common.errors import DomainError
from src.common.ports import Clock, UnitOfWork
from src.common.records import PlayerSummary
from src.common.telemetry import record_matching_selection
from src.common.time_utils import is_valid_time_window
from src.modules.auth.records import PlayerProfile, PlayerProfileReader, PlayerProfilesReader
from src.modules.catalog.records import VenueStatusReader
from src.modules.matching import rules
from src.modules.matching.records import (
    CreateMatchingInput,
    MatchingCandidate,
    MatchingFilter,
    MatchingResult,
)
from src.modules.matching.repositories.requests import MatchingRepository


def to_player(profile: PlayerProfile) -> PlayerSummary:
    return PlayerSummary(
        id=profile.id,
        display_name=profile.display_name,
        skill_level=skill_to_rank(profile.skill_level),
        gender=profile.gender,
    )


class MatchingService:
    def __init__(
        self,
        uow: UnitOfWork,
        clock: Clock,
        matching_repo: MatchingRepository,
        profile_reader: PlayerProfileReader,
        profiles_reader: PlayerProfilesReader,
        venues: VenueStatusReader,
        *,
        lock_user: Callable[[int], bool],
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._matching = matching_repo
        self._profile = profile_reader
        self._profiles = profiles_reader
        self._venues = venues
        self._lock_user = lock_user

    def cancel_matching_request(self, actor_user_id: int, request_id: int) -> None:
        with self._uow.write():
            if not self._lock_user(actor_user_id):
                raise DomainError("UNAUTHORIZED", "Tài khoản không tồn tại")
            request = self._matching.get_by_id(request_id)
            if request is None:
                raise DomainError("MATCHING_REQUEST_NOT_FOUND", "Không tìm thấy nhu cầu Matching")
            if request.user_id != actor_user_id:
                raise DomainError("FORBIDDEN", "Chỉ được hủy nhu cầu Matching của mình")
            # Giữ nguyên lý do và thời điểm của các nhu cầu đã đóng.
            self._matching.cancel(request_id, actor_user_id, self._clock.now())
            self._uow.commit()

    def create_matching_request(
        self, actor_user_id: int, data: CreateMatchingInput
    ) -> MatchingResult:
        with self._uow.write():
            if not self._lock_user(actor_user_id):
                raise DomainError("UNAUTHORIZED", "Tài khoản không tồn tại")
            now = self._clock.now()
            profile = self._profile.get_by_id(actor_user_id)
            if profile is None:
                raise DomainError("UNAUTHORIZED", "Tài khoản không tồn tại")
            if profile.gender not in (Gender.MALE, Gender.FEMALE):
                raise DomainError("PROFILE_INCOMPLETE", "Hồ sơ chưa có giới tính")
            caller = to_player(profile)
            active = self._venues.is_active(data.venue_id)
            if active is None:
                raise DomainError("VENUE_NOT_FOUND", "Không tìm thấy sân")
            if not active:
                raise DomainError("VENUE_INACTIVE", "Sân không hoạt động")
            try:
                valid_time = is_valid_time_window(data.starts_at, data.ends_at, now)
            except ValueError:
                valid_time = False
            if not valid_time:
                raise DomainError("INVALID_TIME_WINDOW", "Thời gian không hợp lệ")
            if not rules.policy_allows(data.gender_policy, caller.gender):
                raise DomainError("ELIGIBILITY_MISMATCH", "Hồ sơ không đáp ứng policy giới tính")
            caller_fee = rules.fee_for(
                gender=caller.gender,
                fee_male_vnd=data.proposed_fee_male_vnd,
                fee_female_vnd=data.proposed_fee_female_vnd,
            )
            if caller_fee > data.budget_max_vnd:
                raise DomainError("VALIDATION_ERROR", "Phí đề xuất vượt ngân sách của bạn")
            if self._matching.has_accepted_overlap(actor_user_id, data.starts_at, data.ends_at):
                raise DomainError("TIME_CONFLICT", "Đã có lịch ACCEPTED chồng giờ")
            self._matching.close_active_for_user(
                user_id=actor_user_id,
                reason=CloseReason.REPLACED,
                closed_at=now,
            )
            created = self._matching.create(data=data, user_id=actor_user_id, created_at=now)
            requests = self._matching.candidates(
                MatchingFilter(
                    venue_id=data.venue_id,
                    play_type=data.play_type,
                    starts_at=data.starts_at,
                    ends_at=data.ends_at,
                    exclude_user_id=actor_user_id,
                    now=now,
                )
            )
            user_ids = [request.user_id for request in requests]
            profiles = self._profiles.get_by_ids(user_ids)
            candidates = []
            for request in requests:
                candidate_profile = profiles.get(request.user_id)
                if candidate_profile is None:
                    continue
                if candidate_profile.gender not in (Gender.MALE, Gender.FEMALE):
                    continue

                player = to_player(candidate_profile)
                candidates.append(MatchingCandidate(request=request, player=player))
            outcome = "error"
            started_at = perf_counter()
            try:
                suggestion = rules.find_group(caller, created, candidates)
                outcome = "suggested" if suggestion is not None else "no_suggestion"
            finally:
                record_matching_selection(len(candidates), perf_counter() - started_at, outcome)
            self._uow.commit()
            return MatchingResult(request=created, suggestion=suggestion)
