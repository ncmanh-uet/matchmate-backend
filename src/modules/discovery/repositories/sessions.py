from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.orm import aliased

from src.common.enums import (
    Gender,
    GenderPolicy,
    PlayType,
    SessionStatus,
)
from src.common.records import (
    Page,
    PlayerSummary,
    SessionRecord,
    VenueSummary,
    compute_display_status,
)
from src.common.unit_of_work import SqlAlchemyUnitOfWork
from src.modules.auth.models import UserModel
from src.modules.catalog.models import VenueModel
from src.modules.discovery.records import SessionFilter
from src.modules.sessions.models import ParticipationModel, SessionModel

CAPACITY = {PlayType.SINGLES: 2, PlayType.DOUBLES: 4}


def to_venue_record(venue_model: VenueModel) -> VenueSummary:
    return VenueSummary(
        id=venue_model.id,
        name=venue_model.name,
        address=venue_model.address,
        district_code=venue_model.district_code,
        is_active=venue_model.is_active,
    )


def to_session_record(
    session_model: SessionModel,
    venue_model: VenueModel,
    host: PlayerSummary,
    accepted_count: int,
    now: datetime,
) -> SessionRecord:
    capacity = CAPACITY[PlayType(session_model.play_type)]
    remaining_capacity = capacity - accepted_count
    venue = to_venue_record(venue_model)
    status = SessionStatus(session_model.status)
    display_status = compute_display_status(
        status,
        session_model.starts_at,
        session_model.ends_at,
        accepted_count=accepted_count,
        capacity=capacity,
        now=now,
    )

    gender_policy = GenderPolicy(session_model.gender_policy)
    return SessionRecord(
        id=session_model.id,
        host=host,
        venue=venue,
        title=session_model.title,
        notes=session_model.notes,
        starts_at=session_model.starts_at,
        ends_at=session_model.ends_at,
        play_type=session_model.play_type,
        fee_male_vnd=session_model.fee_male_vnd,
        fee_female_vnd=session_model.fee_female_vnd,
        min_level=session_model.min_level,
        max_level=session_model.max_level,
        gender_policy=gender_policy,
        status=status,
        capacity=capacity,
        accepted_count=accepted_count,
        remaining_capacity=remaining_capacity,
        display_status=display_status,
    )


class SessionSearchRepository:
    """Đọc danh sách kèo và dữ liệu công khai của sân, chủ kèo trong UoW bên gọi."""

    def __init__(self, uow: SqlAlchemyUnitOfWork) -> None:
        self._uow = uow

    def find_sessions(self, filters: SessionFilter) -> Page[SessionRecord]:
        session = self._uow.session

        if filters.host_me and filters.host_user_id is None:
            return Page(
                items=[],
                total=0,
                limit=filters.limit,
                offset=filters.offset,
            )

        host = aliased(UserModel)
        # Biểu thức SQL đếm người đã được duyệt cho từng kèo, không query trong vòng lặp.
        accepted_count = (
            select(func.count())
            .where(
                ParticipationModel.session_id == SessionModel.id,
                ParticipationModel.status == "ACCEPTED",
            )
            .correlate(SessionModel)
            .scalar_subquery()
        )

        capacity = case(
            (SessionModel.play_type == PlayType.SINGLES.value, CAPACITY[PlayType.SINGLES]),
            else_=CAPACITY[PlayType.DOUBLES],
        )
        base_query = (
            select(
                SessionModel,
                VenueModel,
                host.id,
                host.display_name,
                host.skill_level,
                host.gender,
                accepted_count.label("accepted_count"),
            )
            .join(
                VenueModel,
                VenueModel.id == SessionModel.venue_id,
            )
            .join(
                host,
                host.id == SessionModel.host_user_id,
            )
        )

        conditions = []

        if filters.only_listable:
            conditions.extend(
                [
                    SessionModel.status == "OPEN",
                    SessionModel.starts_at > filters.now,
                    VenueModel.is_active.is_(True),
                ]
            )

        if filters.host_user_id is not None:
            conditions.append(SessionModel.host_user_id == filters.host_user_id)

        if filters.district_code:
            conditions.append(VenueModel.district_code == filters.district_code)

        if filters.venue_id is not None:
            conditions.append(SessionModel.venue_id == filters.venue_id)

        if filters.play_type is not None:
            conditions.append(SessionModel.play_type == filters.play_type.value)

        if filters.available_from is not None:
            conditions.append(SessionModel.starts_at >= filters.available_from)

        if filters.available_to is not None:
            conditions.append(SessionModel.ends_at <= filters.available_to)

        if filters.skill_level is not None:
            conditions.extend(
                [
                    SessionModel.min_level <= filters.skill_level,
                    SessionModel.max_level >= filters.skill_level,
                ]
            )

        # Lọc theo giới tính
        if filters.gender is not None:
            if filters.gender == Gender.MALE:
                conditions.append(SessionModel.gender_policy.in_(["ANY", "MALE_ONLY"]))
            elif filters.gender == Gender.FEMALE:
                conditions.append(SessionModel.gender_policy.in_(["ANY", "FEMALE_ONLY"]))
            elif filters.gender == Gender.UNSPECIFIED:
                conditions.append(SessionModel.gender_policy == "ANY")

        # Lọc theo mức phí tối đa
        if filters.max_fee_vnd is not None:
            if filters.gender == Gender.MALE:
                conditions.append(SessionModel.fee_male_vnd <= filters.max_fee_vnd)
            elif filters.gender == Gender.FEMALE:
                conditions.append(SessionModel.fee_female_vnd <= filters.max_fee_vnd)
            else:
                conditions.extend(
                    [
                        SessionModel.fee_male_vnd <= filters.max_fee_vnd,
                        SessionModel.fee_female_vnd <= filters.max_fee_vnd,
                    ]
                )

        # Chỉ lấy kèo còn chỗ
        if filters.only_available:
            conditions.append(accepted_count < capacity)

        # Count và trang dùng cùng điều kiện; tổng số được tính trước limit/offset.
        filtered_query = base_query.where(*conditions).subquery()
        count_query = select(func.count()).select_from(filtered_query)
        total = session.scalar(count_query) or 0

        page_query = (
            base_query.where(*conditions)
            .order_by(
                SessionModel.starts_at,
                SessionModel.id,
            )
            .limit(filters.limit)
            .offset(filters.offset)
        )
        result = session.execute(page_query)
        rows = result.all()

        items = []
        for (
            session_model,
            venue_model,
            host_id,
            host_name,
            host_rank,
            host_gender,
            accepted_player_count,
        ) in rows:
            host_profile = PlayerSummary(
                id=host_id,
                display_name=host_name,
                skill_level=host_rank,
                gender=Gender(host_gender),
            )
            record = to_session_record(
                session_model=session_model,
                venue_model=venue_model,
                host=host_profile,
                accepted_count=accepted_player_count,
                now=filters.now,
            )
            items.append(record)

        return Page(
            items=items,
            total=total,
            limit=filters.limit,
            offset=filters.offset,
        )
