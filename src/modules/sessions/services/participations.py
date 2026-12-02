"""Luật xin, duyệt và rút lượt; mọi quyết định ghi nằm trong một UoW."""

from collections.abc import Callable
from datetime import datetime
from typing import Literal

from src.common.enums import Gender, ParticipationStatus
from src.common.errors import DomainError
from src.common.ports import Clock, MatchingRequestWriter, UnitOfWork
from src.common.records import Participation, Session
from src.modules.auth.records import PlayerProfile, PlayerProfileReader
from src.modules.sessions.records import (
    CreateParticipationInput,
    ParticipationDetail,
)
from src.modules.sessions.repositories.participations import SqlAlchemyParticipationRepository
from src.modules.sessions.rules import (
    require_decision_allowed,
    require_open_session,
    require_player_eligibility,
    should_withdraw,
)


class ParticipationService:
    def __init__(
        self,
        repository: SqlAlchemyParticipationRepository,
        uow: UnitOfWork,
        matching_writer: MatchingRequestWriter,
        clock: Clock,
        profiles: PlayerProfileReader,
        *,
        lock_session: Callable[[int], bool],
        lock_user: Callable[[int], bool],
    ) -> None:
        self.repository = repository
        self.uow = uow
        self.matching_writer = matching_writer
        self.clock = clock
        self.profiles = profiles
        self.lock_session = lock_session
        self.lock_user = lock_user

    def join(self, actor_user_id: int, session_id: int) -> ParticipationDetail:
        with self.uow.write():
            self._lock_session(session_id)
            self._lock_user(actor_user_id)
            now = self.clock.now()
            game = self._session(session_id)
            require_open_session(game, now)
            self._require_capacity(game)
            user = self._eligible_user(actor_user_id, game)
            if self.repository.has_active(actor_user_id, session_id):
                raise DomainError(
                    "PARTICIPATION_ALREADY_EXISTS", "Đã có lượt tham gia đang hoạt động"
                )
            if self.repository.has_overlap(actor_user_id, game.starts_at, game.ends_at):
                raise DomainError("TIME_CONFLICT", "Đã có lịch chơi được xác nhận chồng giờ")

            fee = game.fee_male_vnd if user.gender == Gender.MALE else game.fee_female_vnd
            part = self.repository.create(
                CreateParticipationInput(
                    user_id=actor_user_id,
                    session_id=session_id,
                    gender_at_join=user.gender,
                    quoted_fee_vnd=fee,
                ),
                now,
            )
            return self._finish(part.id, actor_user_id, now)

    def decide(
        self, actor_user_id: int, participation_id: int, decision: Literal["APPROVE", "REJECT"]
    ) -> ParticipationDetail:
        if decision not in ("APPROVE", "REJECT"):
            raise DomainError("VALIDATION_ERROR", "Quyết định phải là APPROVE hoặc REJECT")
        with self.uow.write():
            part = self._lock_participation(participation_id)
            now = self.clock.now()
            game = self._session(part.session_id)
            require_decision_allowed(game, part, actor_user_id, now)

            if decision == "APPROVE":
                # Kiểm lại hồ sơ hiện tại; snapshot lúc xin tham gia vẫn giữ nguyên.
                self._eligible_user(part.user_id, game)
                self._require_capacity(game)
                if self.repository.has_overlap(part.user_id, game.starts_at, game.ends_at):
                    raise DomainError("TIME_CONFLICT", "Người chơi đã có lịch chồng giờ")
                target = ParticipationStatus.ACCEPTED
            else:
                # Từ chối không phụ thuộc chỗ còn lại hay điều kiện tuyển người.
                target = ParticipationStatus.REJECTED

            self.repository.set_status(part.id, target, now)
            if target == ParticipationStatus.ACCEPTED:
                self.matching_writer.close_overlapping(
                    part.user_id,
                    game.starts_at,
                    game.ends_at,
                    now,
                )
            return self._finish(part.id, actor_user_id, now)

    def withdraw(self, actor_user_id: int, participation_id: int) -> ParticipationDetail:
        with self.uow.write():
            part = self._lock_participation(participation_id)
            now = self.clock.now()
            game = self._session(part.session_id)
            if should_withdraw(game, part, actor_user_id, now):
                self.repository.set_status(part.id, ParticipationStatus.CANCELLED, now)
            # Matching đã đóng không mở lại khi người chơi rút lượt.
            return self._finish(part.id, actor_user_id, now)

    def _lock_participation(self, participation_id: int) -> Participation:
        # Chỉ lấy ID trước khi khóa để đọc trạng thái lượt mới nhất sau khi chờ.
        ids = self.repository.get_session_and_user_ids(participation_id)
        if ids is None:
            raise DomainError("PARTICIPATION_NOT_FOUND", "Không tìm thấy lượt tham gia")
        session_id, user_id = ids
        self._lock_session(session_id)
        self._lock_user(user_id)
        part = self.repository.get_by_id(participation_id)
        if part is None:
            raise DomainError("PARTICIPATION_NOT_FOUND", "Không tìm thấy lượt tham gia")
        return part

    def _lock_session(self, session_id: int) -> None:
        if not self.lock_session(session_id):
            raise DomainError("SESSION_NOT_FOUND", "Không tìm thấy kèo")

    def _lock_user(self, user_id: int) -> None:
        if not self.lock_user(user_id):
            raise DomainError("UNAUTHORIZED", "Tài khoản không tồn tại")

    def _session(self, session_id: int) -> Session:
        game = self.repository.get_session(session_id)
        if game is None:
            raise DomainError("SESSION_NOT_FOUND", "Không tìm thấy kèo")
        return game

    def _require_capacity(self, game: Session) -> None:
        if self.repository.count_accepted(game.id) >= game.capacity:
            raise DomainError("SESSION_FULL", "Kèo không còn chỗ để xác nhận")

    def _eligible_user(self, user_id: int, game: Session) -> PlayerProfile:
        user = self.profiles.get_by_id(user_id)
        if user is None:
            raise DomainError("UNAUTHORIZED", "Tài khoản không tồn tại")
        require_player_eligibility(user, game)
        return user

    def _finish(
        self, participation_id: int, actor_user_id: int, now: datetime
    ) -> ParticipationDetail:
        # Đọc response trên cùng snapshot, sau flush và trước commit.
        detail = self.repository.detail(participation_id, actor_user_id, now)
        self.uow.commit()
        return detail
