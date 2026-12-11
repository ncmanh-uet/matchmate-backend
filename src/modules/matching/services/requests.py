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
    MatchingRequestRecord,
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


def build_candidates(
    candidate_requests: list[MatchingRequestRecord],
    candidate_profiles: dict[int, PlayerProfile],
) -> list[MatchingCandidate]:
    """Ghép request với hồ sơ đã đọc theo lô, giữ nguyên thứ tự request."""
    candidates = []
    for candidate_request in candidate_requests:
        profile = candidate_profiles.get(candidate_request.user_id)
        if profile is None:
            continue
        if profile.gender not in (Gender.MALE, Gender.FEMALE):
            continue

        player = to_player(profile)
        candidates.append(MatchingCandidate(request=candidate_request, player=player))
    return candidates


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
        self._matching_repository = matching_repo
        self._profile_reader = profile_reader
        self._profiles_reader = profiles_reader
        self._venue_reader = venues
        self._lock_user = lock_user

    def cancel_matching_request(self, actor_user_id: int, request_id: int) -> None:
        with self._uow.write():
            if not self._lock_user(actor_user_id):
                raise DomainError("UNAUTHORIZED", "Tài khoản không tồn tại")
            request = self._matching_repository.get_by_id(request_id)
            if request is None:
                raise DomainError("MATCHING_REQUEST_NOT_FOUND", "Không tìm thấy nhu cầu Matching")
            if request.user_id != actor_user_id:
                raise DomainError("FORBIDDEN", "Chỉ được hủy nhu cầu Matching của mình")
            # Giữ nguyên lý do và thời điểm của các nhu cầu đã đóng.
            self._matching_repository.cancel(request_id, actor_user_id, self._clock.now())
            self._uow.commit()

    def create_matching_request(
        self, actor_user_id: int, data: CreateMatchingInput
    ) -> MatchingResult:
        with self._uow.write():
            # 1. Khóa trước khi đọc thời gian và hồ sơ để kiểm tra trạng thái sau khóa.
            if not self._lock_user(actor_user_id):
                raise DomainError("UNAUTHORIZED", "Tài khoản không tồn tại")
            now = self._clock.now()
            profile = self._profile_reader.get_by_id(actor_user_id)
            if profile is None:
                raise DomainError("UNAUTHORIZED", "Tài khoản không tồn tại")
            if profile.gender not in (Gender.MALE, Gender.FEMALE):
                raise DomainError("PROFILE_INCOMPLETE", "Hồ sơ chưa có giới tính")
            caller = to_player(profile)

            # 2. Kiểm điều kiện tạo nhu cầu; lỗi tại đây chưa thay request cũ.
            venue_is_active = self._venue_reader.is_active(data.venue_id)
            if venue_is_active is None:
                raise DomainError("VENUE_NOT_FOUND", "Không tìm thấy sân")
            if not venue_is_active:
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
            if self._matching_repository.has_accepted_overlap(
                actor_user_id, data.starts_at, data.ends_at
            ):
                raise DomainError("TIME_CONFLICT", "Đã có lịch ACCEPTED chồng giờ")

            # 3. Đóng request cũ và tạo request mới trong cùng transaction.
            self._matching_repository.close_active_for_user(
                user_id=actor_user_id,
                reason=CloseReason.REPLACED,
                closed_at=now,
            )
            new_request = self._matching_repository.create(
                data=data, user_id=actor_user_id, created_at=now
            )

            # 4. Lọc request bằng SQL, rồi đọc hồ sơ theo lô để tránh query từng người.
            candidate_requests = self._matching_repository.candidates(
                MatchingFilter(
                    venue_id=data.venue_id,
                    play_type=data.play_type,
                    starts_at=data.starts_at,
                    ends_at=data.ends_at,
                    exclude_user_id=actor_user_id,
                    now=now,
                )
            )
            user_ids = [request.user_id for request in candidate_requests]
            candidate_profiles = self._profiles_reader.get_by_ids(user_ids)
            candidates = build_candidates(candidate_requests, candidate_profiles)

            # 5. Chọn nhóm trước commit; lỗi chọn nhóm vẫn rollback cả việc thay request.
            outcome = "error"
            started_at = perf_counter()
            try:
                suggestion = rules.find_group(caller, new_request, candidates)
                outcome = "suggested" if suggestion is not None else "no_suggestion"
            finally:
                record_matching_selection(len(candidates), perf_counter() - started_at, outcome)

            self._uow.commit()
            return MatchingResult(request=new_request, suggestion=suggestion)
