"""lazy recurring tasks

Revision ID: 0007_lazy_recurring_tasks
Revises: 0006_telegram_bot_api_version
Create Date: 2026-11-13
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_lazy_recurring_tasks"
down_revision: str | None = "0006_telegram_bot_api_version"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """
    Convert the schema to lazy recurring tasks with occurrence identity.

    Purpose:
        Replace eager series generation fields with a calendar repeat rule,
        add local date/time and override state to tasks, add occurrence
        exclusions, and mark instance reminders as single-shot.

    Notes:
        - Future open eager task rows are deleted physically; they will be
          recreated lazily as virtual occurrences.
        - Legacy periodic intervals above 99 are clamped to 99.
        - Existing reminder timezones are preserved; only ``single_shot`` is
          backfilled.
        - Lossy legacy normalization: duplicate non-deleted series rows sharing
          one local ``due_date`` are soft-deleted, keeping the lowest ``id``
          (oldest history) with a fixed deletion batch UUID.
        - Check constraint names omit the ``ck_`` prefix so the configured
          naming convention renders the final identifiers.
    """
    op.add_column(
        "task_series",
        sa.Column("repeat_period", sa.String(length=8), nullable=True),
    )
    op.add_column(
        "task_series",
        sa.Column("repeat_interval", sa.SmallInteger(), nullable=True),
    )
    op.add_column(
        "task_series",
        sa.Column("repeat_end_type", sa.String(length=16), nullable=True),
    )
    op.add_column(
        "task_series",
        sa.Column("repeat_count", sa.SmallInteger(), nullable=True),
    )
    op.add_column(
        "task_series",
        sa.Column("repeat_until", sa.Date(), nullable=True),
    )
    op.add_column(
        "task_series",
        sa.Column("repeat_cutoff_on", sa.Date(), nullable=True),
    )
    op.add_column(
        "task_series",
        sa.Column("all_day", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "task_series",
        sa.Column("materialized_through", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "tasks",
        sa.Column("due_date", sa.Date(), nullable=True),
    )
    op.add_column(
        "tasks",
        sa.Column("due_time", sa.Time(), nullable=True),
    )
    op.add_column(
        "tasks",
        sa.Column("all_day", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "tasks",
        sa.Column("timezone", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "tasks",
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "tasks",
        sa.Column("recurrence_locked", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "tasks",
        sa.Column("original_occurrence_on", sa.Date(), nullable=True),
    )
    op.add_column(
        "tasks",
        sa.Column("overridden_fields", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "task_reminders",
        sa.Column(
            "single_shot",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )

    op.execute(
        "UPDATE task_series"
        " SET repeat_period = 'day',"
        " repeat_interval = CASE"
        " WHEN frequency = 'periodic' THEN LEAST(interval_days, 99)"
        " ELSE 1 END,"
        " repeat_end_type = CASE WHEN ends_on IS NULL THEN 'never' ELSE 'until' END,"
        " repeat_until = ends_on,"
        " repeat_cutoff_on = NULL,"
        " all_day = false,"
        " materialized_through = now()"
    )
    op.execute(
        "UPDATE tasks"
        " SET timezone = COALESCE("
        "  (SELECT ts.timezone FROM task_series ts"
        "   WHERE ts.id = tasks.series_id AND ts.user_id = tasks.user_id),"
        "  (SELECT u.timezone FROM users u WHERE u.id = tasks.user_id)"
        " )"
    )
    op.execute(
        "UPDATE tasks"
        " SET due_date = (due_at AT TIME ZONE timezone)::date,"
        " due_time = (due_at AT TIME ZONE timezone)::time,"
        " all_day = false,"
        " deadline_at = NULL,"
        " recurrence_locked = false,"
        " original_occurrence_on = CASE WHEN series_id IS NOT NULL"
        " THEN (due_at AT TIME ZONE timezone)::date ELSE NULL END,"
        " overridden_fields = '[]'::jsonb"
    )
    op.execute(
        "UPDATE task_reminders AS reminder"
        " SET single_shot = true"
        " WHERE reminder.task_id IS NOT NULL"
        " AND EXISTS ("
        "  SELECT 1 FROM tasks t"
        "  WHERE t.id = reminder.task_id"
        "    AND t.user_id = reminder.user_id"
        "    AND t.series_id IS NOT NULL"
        " )"
    )
    op.execute(
        "DELETE FROM tasks"
        " WHERE series_id IS NOT NULL"
        " AND completed_at IS NULL"
        " AND due_at > now()"
        " AND deleted_at IS NULL"
    )
    # Documented lossy legacy normalization: old generation could leave several
    # non-deleted rows for one series/local date after a time change. Soft-delete
    # every duplicate except the lowest id, which is the oldest history row.
    op.execute(
        "UPDATE tasks AS duplicate"
        " SET deleted_at = now(),"
        " deletion_batch_id = '00000000-0000-0000-0000-000000000007'::uuid"
        " WHERE duplicate.series_id IS NOT NULL"
        " AND duplicate.deleted_at IS NULL"
        " AND EXISTS ("
        "  SELECT 1 FROM tasks keeper"
        "  WHERE keeper.series_id = duplicate.series_id"
        "    AND keeper.due_date = duplicate.due_date"
        "    AND keeper.deleted_at IS NULL"
        "    AND keeper.id < duplicate.id"
        " )"
    )

    op.alter_column("task_series", "repeat_period", nullable=False)
    op.alter_column(
        "task_series",
        "repeat_interval",
        nullable=False,
        server_default=sa.text("1"),
    )
    op.alter_column(
        "task_series",
        "repeat_end_type",
        nullable=False,
        server_default=sa.text("'never'"),
    )
    op.alter_column(
        "task_series",
        "all_day",
        nullable=False,
        server_default=sa.false(),
    )
    op.alter_column("task_series", "materialized_through", nullable=False)
    op.alter_column("task_series", "time_of_day", nullable=True)
    op.alter_column("tasks", "due_date", nullable=False)
    op.alter_column(
        "tasks",
        "all_day",
        nullable=False,
        server_default=sa.false(),
    )
    op.alter_column("tasks", "timezone", nullable=False)
    op.alter_column(
        "tasks",
        "recurrence_locked",
        nullable=False,
        server_default=sa.false(),
    )
    op.alter_column(
        "tasks",
        "overridden_fields",
        nullable=False,
        server_default=sa.text("'[]'::jsonb"),
    )

    op.create_check_constraint(
        "repeat_period",
        "task_series",
        "repeat_period IN ('day', 'week', 'month', 'year')",
    )
    op.create_check_constraint(
        "repeat_interval",
        "task_series",
        "repeat_interval BETWEEN 1 AND 99",
    )
    op.create_check_constraint(
        "repeat_end_type",
        "task_series",
        "repeat_end_type IN ('never', 'after_count', 'until')",
    )
    op.create_check_constraint(
        "repeat_end_count",
        "task_series",
        "(repeat_end_type = 'after_count' AND repeat_count BETWEEN 1 AND 99)"
        " OR (repeat_end_type <> 'after_count' AND repeat_count IS NULL)",
    )
    op.create_check_constraint(
        "repeat_end_until",
        "task_series",
        "(repeat_end_type = 'until' AND repeat_until IS NOT NULL)"
        " OR (repeat_end_type <> 'until' AND repeat_until IS NULL)",
    )
    op.create_check_constraint(
        "repeat_until_after_starts_on",
        "task_series",
        "repeat_until IS NULL OR repeat_until >= starts_on",
    )
    op.create_check_constraint(
        "repeat_cutoff_after_starts_on",
        "task_series",
        "repeat_cutoff_on IS NULL OR repeat_cutoff_on >= starts_on",
    )
    op.create_check_constraint(
        "all_day_time_of_day",
        "task_series",
        "(all_day = true AND time_of_day IS NULL) OR (all_day = false AND time_of_day IS NOT NULL)",
    )
    op.create_check_constraint(
        "all_day_due_time",
        "tasks",
        "(all_day = true AND due_time IS NULL) OR (all_day = false AND due_time IS NOT NULL)",
    )
    op.create_check_constraint(
        "deadline_one_off",
        "tasks",
        "deadline_at IS NULL OR series_id IS NULL",
    )
    op.create_check_constraint(
        "series_occurrence",
        "tasks",
        "(series_id IS NULL AND original_occurrence_on IS NULL)"
        " OR (series_id IS NOT NULL AND original_occurrence_on IS NOT NULL)",
    )
    op.create_check_constraint(
        "overridden_fields_array",
        "tasks",
        "jsonb_typeof(overridden_fields) = 'array'",
    )

    op.drop_constraint("frequency", "task_series", type_="check")
    op.drop_constraint("interval_days_positive", "task_series", type_="check")
    op.drop_constraint("frequency_interval", "task_series", type_="check")
    op.drop_constraint("ends_on_after_starts_on", "task_series", type_="check")
    op.drop_index(
        "ix_task_series_user_id_generated_through_active",
        table_name="task_series",
    )
    op.drop_index("ix_task_series_generated_through_active", table_name="task_series")
    op.drop_column("task_series", "frequency")
    op.drop_column("task_series", "interval_days")
    op.drop_column("task_series", "ends_on")
    op.drop_column("task_series", "generated_through")

    op.drop_index("uq_tasks_series_id_due_at", table_name="tasks")
    op.create_index(
        "uq_tasks_series_id_original_occurrence_on",
        "tasks",
        ["series_id", "original_occurrence_on"],
        unique=True,
        postgresql_where=sa.text("series_id IS NOT NULL AND deleted_at IS NULL"),
    )
    op.create_index(
        "ix_tasks_user_id_due_date_due_time_id",
        "tasks",
        ["user_id", "due_date", "all_day", "due_time", "id"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_tasks_user_id_series_id_original_occurrence_on",
        "tasks",
        ["user_id", "series_id", "original_occurrence_on"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_task_series_user_id_materialized_through_active",
        "task_series",
        ["user_id", "materialized_through"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_task_series_materialized_through_active",
        "task_series",
        ["materialized_through"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "task_series_exclusions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("series_id", sa.BigInteger(), nullable=False),
        sa.Column("occurrence_on", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_task_series_exclusions_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["series_id", "user_id"],
            ["task_series.id", "task_series.user_id"],
            name="fk_task_series_exclusions_series_id_task_series",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_task_series_exclusions"),
        sa.UniqueConstraint(
            "series_id",
            "occurrence_on",
            name="uq_task_series_exclusions_series_id_occurrence_on",
        ),
    )
    op.create_index(
        "ix_task_series_exclusions_user_id_series_id",
        "task_series_exclusions",
        ["user_id", "series_id"],
    )


def downgrade() -> None:
    """
    Revert to eager daily/periodic series fields with an explicitly lossy mapping.

    Purpose:
        Restore the revision 0006 schema so older application code can run,
        accepting that calendar repeat rules and task-local fields cannot be
        represented exactly.

    Notes:
        - Lossy: day/interval-1 maps back to ``daily``; every other period maps
          to ``periodic`` with an approximate day interval (week 7, month 30,
          year 365), losing week/month/year semantics and repeat cutoffs.
        - Lossy: task local dates/times, deadlines, recurrence locks, and
          overrides are dropped.
        - Lossy: all-day series lose their all-day flag and get ``00:00`` as
          the legacy wall time.
        - Lossy: duplicate non-deleted series tasks sharing one absolute
          ``due_at`` are soft-deleted before the legacy unique index returns,
          keeping the lowest ``id`` (oldest history) with a fixed deletion
          batch UUID. The new model legitimately allows several occurrences on
          one local date, so this normalization hides history permanently.
        - Future virtual occurrences are not materialized again.
        - Constraint names omit the ``ck_`` prefix so the configured naming
          convention renders the final identifiers.
    """
    op.drop_index(
        "ix_task_series_exclusions_user_id_series_id",
        table_name="task_series_exclusions",
    )
    op.drop_table("task_series_exclusions")
    op.drop_index(
        "ix_task_series_materialized_through_active",
        table_name="task_series",
    )
    op.drop_index(
        "ix_task_series_user_id_materialized_through_active",
        table_name="task_series",
    )
    op.drop_index(
        "ix_tasks_user_id_series_id_original_occurrence_on",
        table_name="tasks",
    )
    op.drop_index("ix_tasks_user_id_due_date_due_time_id", table_name="tasks")
    op.drop_index(
        "uq_tasks_series_id_original_occurrence_on",
        table_name="tasks",
    )
    op.drop_constraint("overridden_fields_array", "tasks", type_="check")
    op.drop_constraint("series_occurrence", "tasks", type_="check")
    op.drop_constraint("deadline_one_off", "tasks", type_="check")
    op.drop_constraint("all_day_due_time", "tasks", type_="check")
    op.drop_constraint("all_day_time_of_day", "task_series", type_="check")
    op.drop_constraint("repeat_cutoff_after_starts_on", "task_series", type_="check")
    op.drop_constraint("repeat_until_after_starts_on", "task_series", type_="check")
    op.drop_constraint("repeat_end_until", "task_series", type_="check")
    op.drop_constraint("repeat_end_count", "task_series", type_="check")
    op.drop_constraint("repeat_end_type", "task_series", type_="check")
    op.drop_constraint("repeat_interval", "task_series", type_="check")
    op.drop_constraint("repeat_period", "task_series", type_="check")

    op.add_column(
        "task_series",
        sa.Column(
            "frequency",
            sa.String(length=16),
            server_default=sa.text("'daily'"),
            nullable=False,
        ),
    )
    op.add_column(
        "task_series",
        sa.Column(
            "interval_days",
            sa.SmallInteger(),
            server_default=sa.text("1"),
            nullable=False,
        ),
    )
    op.add_column(
        "task_series",
        sa.Column("ends_on", sa.Date(), nullable=True),
    )
    op.add_column(
        "task_series",
        sa.Column("generated_through", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        "UPDATE task_series"
        " SET frequency = CASE WHEN repeat_period = 'day' AND repeat_interval = 1"
        " THEN 'daily' ELSE 'periodic' END,"
        " interval_days = CASE"
        "  WHEN repeat_period = 'day' AND repeat_interval = 1 THEN 1"
        "  WHEN repeat_period = 'day' THEN repeat_interval"
        "  WHEN repeat_period = 'week' THEN repeat_interval * 7"
        "  WHEN repeat_period = 'month' THEN repeat_interval * 30"
        "  ELSE LEAST(repeat_interval * 365, 32767)"
        " END,"
        " ends_on = repeat_until,"
        " generated_through = materialized_through"
    )
    op.create_check_constraint(
        "frequency",
        "task_series",
        "frequency IN ('daily', 'periodic')",
    )
    op.create_check_constraint(
        "interval_days_positive",
        "task_series",
        "interval_days >= 1",
    )
    op.create_check_constraint(
        "frequency_interval",
        "task_series",
        "(frequency = 'daily' AND interval_days = 1)"
        " OR (frequency = 'periodic' AND interval_days >= 2)",
    )
    op.create_check_constraint(
        "ends_on_after_starts_on",
        "task_series",
        "ends_on IS NULL OR ends_on >= starts_on",
    )
    op.create_index(
        "ix_task_series_user_id_generated_through_active",
        "task_series",
        ["user_id", "generated_through"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_task_series_generated_through_active",
        "task_series",
        ["generated_through"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.execute("UPDATE task_series SET time_of_day = TIME '00:00' WHERE time_of_day IS NULL")
    op.alter_column("task_series", "time_of_day", nullable=False)

    op.drop_column("task_series", "repeat_period")
    op.drop_column("task_series", "repeat_interval")
    op.drop_column("task_series", "repeat_end_type")
    op.drop_column("task_series", "repeat_count")
    op.drop_column("task_series", "repeat_until")
    op.drop_column("task_series", "repeat_cutoff_on")
    op.drop_column("task_series", "all_day")
    op.drop_column("task_series", "materialized_through")

    op.drop_column("tasks", "overridden_fields")
    op.drop_column("tasks", "original_occurrence_on")
    op.drop_column("tasks", "recurrence_locked")
    op.drop_column("tasks", "deadline_at")
    op.drop_column("tasks", "timezone")
    op.drop_column("tasks", "all_day")
    op.drop_column("tasks", "due_time")
    op.drop_column("tasks", "due_date")
    # Documented lossy normalization: lazy occurrences allow duplicate local
    # due dates, and all-day or moved instances can share one end-of-day
    # due_at. Soft-delete every duplicate except the lowest id before restoring
    # the legacy unique key.
    op.execute(
        "UPDATE tasks AS duplicate"
        " SET deleted_at = now(),"
        " deletion_batch_id = '00000000-0000-0000-0000-000000000007'::uuid"
        " WHERE duplicate.series_id IS NOT NULL"
        " AND duplicate.deleted_at IS NULL"
        " AND EXISTS ("
        "  SELECT 1 FROM tasks keeper"
        "  WHERE keeper.series_id = duplicate.series_id"
        "    AND keeper.due_at = duplicate.due_at"
        "    AND keeper.deleted_at IS NULL"
        "    AND keeper.id < duplicate.id"
        " )"
    )
    op.create_index(
        "uq_tasks_series_id_due_at",
        "tasks",
        ["series_id", "due_at"],
        unique=True,
        postgresql_where=sa.text("series_id IS NOT NULL AND deleted_at IS NULL"),
    )

    op.drop_column("task_reminders", "single_shot")
