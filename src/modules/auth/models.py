from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Identity,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.common.database import Base
from src.common.db_types import WIDE_INTEGER, UTCDateTimeText


class UserModel(Base):
    """Tài khoản và hồ sơ dùng để kiểm điều kiện tham gia."""

    __tablename__ = "users"

    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        CheckConstraint(
            "skill_level BETWEEN 1 AND 19",
            name="ck_users_skill_level",
        ),
        CheckConstraint(
            "gender IN ('MALE', 'FEMALE', 'UNSPECIFIED')",
            name="ck_users_gender",
        ),
    )

    id: Mapped[int] = mapped_column(WIDE_INTEGER, Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(String, nullable=False)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)
    display_name: Mapped[str] = mapped_column(String, nullable=False)

    # DB lưu rank 1..19; mapper chuyển qua enum chung của domain.
    skill_level: Mapped[int] = mapped_column(Integer, nullable=False)

    # UNSPECIFIED nhận diện hồ sơ thiếu; API đăng ký chỉ nhận MALE/FEMALE.
    gender: Mapped[str] = mapped_column(String, nullable=False)

    # Service truyền thời gian vào để toàn bộ thao tác dùng cùng mốc now.
    created_at: Mapped[datetime] = mapped_column(UTCDateTimeText(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTimeText(), nullable=False)
