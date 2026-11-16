from __future__ import annotations

from datetime import UTC, date, datetime, time
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.db.base import Base
from backend.domain.enums import Priority

_PRIORITY_CHECK = f"priority IN ({', '.join(repr(item.value) for item in Priority)})"


class TaskSeries(Base):
    """Recurring task template driven by a lazy calendar repeat rule."""

    __tablename__ = "task_series"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_task_series_id_user_id"),
        CheckConstraint(
            "repeat_period IN ('day', 'week', 'month', 'year')",
            name="repeat_period",
        ),
        CheckConstraint(
            "repeat_interval BETWEEN 1 AND 99",
            name="repeat_interval",
        ),
        CheckConstraint(
            "repeat_end_type IN ('never', 'after_count', 'until')",
            name="repeat_end_type",
        ),
        CheckConstraint(
            "(repeat_end_type = 'after_count' AND repeat_count BETWEEN 1 AND 99)"
            " OR (repeat_end_type <> 'after_count' AND repeat_count IS NULL)",
            name="repeat_end_count",
        ),
        CheckConstraint(
            "(repeat_end_type = 'until' AND repeat_until IS NOT NULL)"
            " OR (repeat_end_type <> 'until' AND repeat_until IS NULL)",
            name="repeat_end_until",
        ),
        CheckConstraint(
            "repeat_until IS NULL OR repeat_until >= starts_on",
            name="repeat_until_after_starts_on",
        ),
        CheckConstraint(
            "repeat_cutoff_on IS NULL OR repeat_cutoff_on >= starts_on",
            name="repeat_cutoff_after_starts_on",
        ),
        CheckConstraint(
            "(all_day = true AND time_of_day IS NULL)"
            " OR (all_day = false AND time_of_day IS NOT NULL)",
            name="all_day_time_of_day",
        ),
        CheckConstraint(_PRIORITY_CHECK, name="priority"),
        ForeignKeyConstraint(
            ["project_id", "user_id"],
            ["projects.id", "projects.user_id"],
            ondelete="RESTRICT",
        ),
        Index(
            "ix_task_series_user_id_materialized_through_active",
            "user_id",
            "materialized_through",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_task_series_materialized_through_active",
            "materialized_through",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(
        String(32),
        server_default=text("'neither'"),
        nullable=False,
    )
    repeat_period: Mapped[str] = mapped_column(String(8), nullable=False)
    repeat_interval: Mapped[int] = mapped_column(
        SmallInteger,
        server_default=text("1"),
        default=1,
        nullable=False,
    )
    repeat_end_type: Mapped[str] = mapped_column(
        String(16),
        server_default=text("'never'"),
        default="never",
        nullable=False,
    )
    repeat_count: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    repeat_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    repeat_cutoff_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    all_day: Mapped[bool] = mapped_column(
        Boolean,
        server_default=false(),
        default=False,
        nullable=False,
    )
    time_of_day: Mapped[time | None] = mapped_column(Time, nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    materialized_through: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    reminders_enabled: Mapped[bool] = mapped_column(
        Boolean,
        server_default=false(),
        default=False,
        nullable=False,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    deletion_batch_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )
