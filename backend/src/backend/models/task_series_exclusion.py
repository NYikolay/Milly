from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.db.base import Base


class TaskSeriesExclusion(Base):
    """Occurrence date excluded from a recurring series' virtual grid."""

    __tablename__ = "task_series_exclusions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["series_id", "user_id"],
            ["task_series.id", "task_series.user_id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "series_id",
            "occurrence_on",
            name="uq_task_series_exclusions_series_id_occurrence_on",
        ),
        Index(
            "ix_task_series_exclusions_user_id_series_id",
            "user_id",
            "series_id",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    series_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    occurrence_on: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
