from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Identity,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.common.database import Base
from src.common.db_types import WIDE_INTEGER


class VenueModel(Base):
    """Địa điểm chơi cầu lông, tra cứu theo quận."""

    __tablename__ = "venues"

    __table_args__ = (
        CheckConstraint(
            "is_active IN (0, 1)",
            name="ck_venues_is_active",
        ).ddl_if(dialect="sqlite"),
    )

    id: Mapped[int] = mapped_column(WIDE_INTEGER, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    address: Mapped[str] = mapped_column(String, nullable=False)

    # Dùng mã quận thống nhất giữa seed và bộ lọc tìm kiếm.
    district_code: Mapped[str] = mapped_column(String, nullable=False)

    # SQLite lưu Boolean bằng 0/1.
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
