from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.common.database import Base
from src.common.db_types import WIDE_INTEGER, UTCDateTimeText


class MatchingRequestModel(Base):
    """Nhu cầu tìm nhóm tại một sân và lịch cố định."""

    __tablename__ = "matching_requests"

    __table_args__ = (
        CheckConstraint(
            "starts_at < ends_at",
            name="ck_matching_requests_time",
        ),
        CheckConstraint(
            "play_type IN ('SINGLES', 'DOUBLES')",
            name="ck_matching_requests_play_type",
        ),
        CheckConstraint(
            "proposed_fee_male_vnd >= 0 AND proposed_fee_female_vnd >= 0 AND budget_max_vnd >= 0",
            name="ck_matching_requests_fees",
        ),
        CheckConstraint(
            "gender_policy IN ('ANY', 'MALE_ONLY', 'FEMALE_ONLY')",
            name="ck_matching_requests_gender_policy",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'CLOSED')",
            name="ck_matching_requests_status",
        ),
        CheckConstraint(
            "(status = 'ACTIVE' "
            "AND closed_at IS NULL AND closed_reason IS NULL) "
            "OR (status = 'CLOSED' AND closed_at IS NOT NULL "
            "AND closed_reason IS NOT NULL "
            "AND closed_reason IN ('REPLACED', 'CONFIRMED', 'CANCELLED'))",
            name="ck_matching_requests_closure",
        ),
        # Mỗi user có tối đa một nhu cầu ACTIVE, kể cả bản đã quá giờ.
        Index(
            "uq_matching_requests_active_user",
            "user_id",
            unique=True,
            sqlite_where=text("status = 'ACTIVE'"),
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        Index(
            "ix_matching_requests_candidates",
            "play_type",
            "venue_id",
            "starts_at",
            "ends_at",
            "status",
        ),
    )

    id: Mapped[int] = mapped_column(WIDE_INTEGER, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    venue_id: Mapped[int] = mapped_column(ForeignKey("venues.id"), nullable=False)

    starts_at: Mapped[datetime] = mapped_column(UTCDateTimeText(), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(UTCDateTimeText(), nullable=False)
    play_type: Mapped[str] = mapped_column(String, nullable=False)

    proposed_fee_male_vnd: Mapped[int] = mapped_column(WIDE_INTEGER, nullable=False)
    proposed_fee_female_vnd: Mapped[int] = mapped_column(WIDE_INTEGER, nullable=False)
    budget_max_vnd: Mapped[int] = mapped_column(WIDE_INTEGER, nullable=False)
    gender_policy: Mapped[str] = mapped_column(String, nullable=False, default="ANY")

    status: Mapped[str] = mapped_column(String, nullable=False, default="ACTIVE")
    closed_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTimeText(), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(UTCDateTimeText(), nullable=True)
