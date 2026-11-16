from __future__ import annotations

from typing import Any, cast

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Identity,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB

import backend.models  # noqa: F401
from backend.db.base import Base


def test_task_management_tables_are_registered() -> None:
    assert {
        "color_palette",
        "projects",
        "labels",
        "task_series",
        "task_series_exclusions",
        "tasks",
        "task_labels",
        "series_labels",
        "task_reminders",
        "reminder_deliveries",
    } <= set(Base.metadata.tables)


def test_user_timezone_defaults_to_utc() -> None:
    table = Base.metadata.tables["users"]
    assert isinstance(table.c.timezone.type, String)
    assert table.c.timezone.type.length == 64
    assert table.c.timezone.nullable is False
    assert table.c.timezone.server_default is not None


def test_task_management_primary_keys_use_identity() -> None:
    for table_name in (
        "color_palette",
        "projects",
        "labels",
        "task_series",
        "task_series_exclusions",
        "tasks",
        "task_reminders",
        "reminder_deliveries",
    ):
        column = Base.metadata.tables[table_name].c.id
        assert isinstance(column.type, BigInteger)
        assert isinstance(column.identity, Identity)


def test_color_palette_columns_and_indexes() -> None:
    table = Base.metadata.tables["color_palette"]
    assert isinstance(table.c.hex.type, String)
    assert table.c.hex.type.length == 7
    assert table.c.slug.unique is True
    index_names = {index.name for index in table.indexes}
    assert "ix_color_palette_is_active_sort_order_id" in index_names


def test_tasks_have_timestamptz_due_and_completion() -> None:
    table = Base.metadata.tables["tasks"]
    assert isinstance(table.c.due_at.type, DateTime)
    assert table.c.due_at.type.timezone is True
    assert isinstance(table.c.completed_at.type, DateTime)
    assert table.c.completed_at.type.timezone is True


def test_composite_foreign_keys_include_user_id() -> None:
    tasks = Base.metadata.tables["tasks"]
    targets = {
        tuple(column.name for column in constraint.columns): constraint.elements[0].target_fullname
        for constraint in tasks.foreign_key_constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }
    assert targets[("project_id", "user_id")] == "projects.id"
    assert targets[("series_id", "user_id")] == "task_series.id"

    exclusions = Base.metadata.tables["task_series_exclusions"]
    exclusion_targets = {
        tuple(column.name for column in constraint.columns): constraint.elements[0].target_fullname
        for constraint in exclusions.foreign_key_constraints
        if isinstance(constraint, ForeignKeyConstraint)
    }
    assert exclusion_targets[("series_id", "user_id")] == "task_series.id"
    assert exclusion_targets[("user_id",)] == "users.id"


def test_delivery_has_idempotency_key() -> None:
    table = Base.metadata.tables["reminder_deliveries"]
    unique_columns = {
        tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert ("reminder_id", "scheduled_for") in unique_columns


def test_task_series_matches_lazy_schema() -> None:
    table = Base.metadata.tables["task_series"]

    assert isinstance(table.c.repeat_period.type, String)
    assert table.c.repeat_period.type.length == 8
    assert table.c.repeat_period.nullable is False

    assert isinstance(table.c.repeat_interval.type, SmallInteger)
    assert table.c.repeat_interval.nullable is False
    assert getattr(table.c.repeat_interval.default, "arg", None) == 1
    assert str(getattr(table.c.repeat_interval.server_default, "arg", "")) == "1"

    assert isinstance(table.c.repeat_end_type.type, String)
    assert table.c.repeat_end_type.type.length == 16
    assert table.c.repeat_end_type.nullable is False
    assert str(getattr(table.c.repeat_end_type.server_default, "arg", "")) == "'never'"

    assert isinstance(table.c.repeat_count.type, SmallInteger)
    assert table.c.repeat_count.nullable is True
    assert isinstance(table.c.repeat_until.type, Date)
    assert table.c.repeat_until.nullable is True
    assert isinstance(table.c.repeat_cutoff_on.type, Date)
    assert table.c.repeat_cutoff_on.nullable is True

    assert isinstance(table.c.all_day.type, Boolean)
    assert table.c.all_day.nullable is False
    assert table.c.all_day.server_default is not None
    assert table.c.time_of_day.nullable is True
    assert isinstance(table.c.time_of_day.type, Time)

    assert isinstance(table.c.materialized_through.type, DateTime)
    assert table.c.materialized_through.type.timezone is True
    assert table.c.materialized_through.nullable is False

    assert {
        "frequency",
        "interval_days",
        "ends_on",
        "generated_through",
    }.isdisjoint(table.c)

    checks = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert checks["ck_task_series_repeat_period"] == (
        "repeat_period IN ('day', 'week', 'month', 'year')"
    )
    assert checks["ck_task_series_repeat_interval"] == ("repeat_interval BETWEEN 1 AND 99")
    assert checks["ck_task_series_repeat_end_type"] == (
        "repeat_end_type IN ('never', 'after_count', 'until')"
    )
    assert checks["ck_task_series_repeat_end_count"] == (
        "(repeat_end_type = 'after_count' AND repeat_count BETWEEN 1 AND 99)"
        " OR (repeat_end_type <> 'after_count' AND repeat_count IS NULL)"
    )
    assert checks["ck_task_series_repeat_end_until"] == (
        "(repeat_end_type = 'until' AND repeat_until IS NOT NULL)"
        " OR (repeat_end_type <> 'until' AND repeat_until IS NULL)"
    )
    assert checks["ck_task_series_repeat_until_after_starts_on"] == (
        "repeat_until IS NULL OR repeat_until >= starts_on"
    )
    assert checks["ck_task_series_repeat_cutoff_after_starts_on"] == (
        "repeat_cutoff_on IS NULL OR repeat_cutoff_on >= starts_on"
    )
    assert checks["ck_task_series_all_day_time_of_day"] == (
        "(all_day = true AND time_of_day IS NULL) OR (all_day = false AND time_of_day IS NOT NULL)"
    )
    assert checks["ck_task_series_priority"] == (
        "priority IN ('urgent_important', 'important_not_urgent',"
        " 'urgent_not_important', 'neither')"
    )

    index_names = {index.name for index in table.indexes}
    assert "ix_task_series_user_id_materialized_through_active" in index_names
    assert "ix_task_series_materialized_through_active" in index_names
    assert "ix_task_series_user_id_generated_through_active" not in index_names
    assert "ix_task_series_generated_through_active" not in index_names


def test_tasks_have_occurrence_identity_and_override_columns() -> None:
    table = Base.metadata.tables["tasks"]

    assert isinstance(table.c.due_date.type, Date)
    assert table.c.due_date.nullable is False
    assert isinstance(table.c.due_time.type, Time)
    assert table.c.due_time.nullable is True
    assert isinstance(table.c.all_day.type, Boolean)
    assert table.c.all_day.nullable is False
    assert table.c.all_day.server_default is not None
    assert isinstance(table.c.timezone.type, String)
    assert table.c.timezone.type.length == 64
    assert table.c.timezone.nullable is False
    assert isinstance(table.c.deadline_at.type, DateTime)
    assert table.c.deadline_at.type.timezone is True
    assert table.c.deadline_at.nullable is True
    assert isinstance(table.c.recurrence_locked.type, Boolean)
    assert table.c.recurrence_locked.nullable is False
    assert isinstance(table.c.original_occurrence_on.type, Date)
    assert table.c.original_occurrence_on.nullable is True

    overridden = table.c.overridden_fields
    assert isinstance(overridden.type, JSONB)
    assert overridden.nullable is False
    assert "[]" in str(cast(Any, overridden.server_default).arg)

    checks = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert checks["ck_tasks_all_day_due_time"] == (
        "(all_day = true AND due_time IS NULL) OR (all_day = false AND due_time IS NOT NULL)"
    )
    assert checks["ck_tasks_deadline_one_off"] == "deadline_at IS NULL OR series_id IS NULL"
    assert checks["ck_tasks_series_occurrence"] == (
        "(series_id IS NULL AND original_occurrence_on IS NULL)"
        " OR (series_id IS NOT NULL AND original_occurrence_on IS NOT NULL)"
    )
    assert checks["ck_tasks_overridden_fields_array"] == (
        "jsonb_typeof(overridden_fields) = 'array'"
    )


def test_no_unique_series_due_date_but_unique_series_occurrence() -> None:
    tasks = Base.metadata.tables["tasks"]
    indexes = cast(dict[str, Any], {index.name: index for index in tasks.indexes})
    assert "uq_tasks_series_id_due_at" not in indexes

    occurrence = indexes["uq_tasks_series_id_original_occurrence_on"]
    assert occurrence.unique is True
    assert [column.name for column in occurrence.columns] == [
        "series_id",
        "original_occurrence_on",
    ]
    assert occurrence.dialect_options["postgresql"]["where"] is not None

    due_day = indexes["ix_tasks_user_id_due_date_due_time_id"]
    assert due_day.unique is False
    assert [column.name for column in due_day.columns] == [
        "user_id",
        "due_date",
        "all_day",
        "due_time",
        "id",
    ]
    assert due_day.dialect_options["postgresql"]["where"] is not None

    series_lookup = indexes["ix_tasks_user_id_series_id_original_occurrence_on"]
    assert [column.name for column in series_lookup.columns] == [
        "user_id",
        "series_id",
        "original_occurrence_on",
    ]
    assert series_lookup.dialect_options["postgresql"]["where"] is not None

    for name in (
        "ix_tasks_user_id_due_at_id",
        "ix_tasks_user_id_completed_at",
        "ix_tasks_user_id_project_id_due_at",
        "ix_tasks_user_id_priority_due_at",
        "ix_tasks_user_id_series_id",
        "ix_tasks_project_id_completed_at",
    ):
        assert name in indexes


def test_multiple_series_tasks_may_share_due_date() -> None:
    # The DB partial unique key is (series_id, original_occurrence_on), not
    # (series_id, due_date): moved occurrences may collide on due_date.
    tasks = Base.metadata.tables["tasks"]
    unique_task_indexes = [index for index in tasks.indexes if index.unique]
    unique_columns = {
        tuple(column.name for column in index.columns) for index in unique_task_indexes
    }
    assert ("series_id", "original_occurrence_on") in unique_columns
    assert all("due_date" not in columns for columns in unique_columns)
    assert not any(
        isinstance(constraint, UniqueConstraint)
        and "due_date" in {column.name for column in constraint.columns}
        for constraint in tasks.constraints
    )


def test_exclusions_table_registered_with_composite_fk() -> None:
    table = Base.metadata.tables["task_series_exclusions"]
    assert isinstance(table.c.id.type, BigInteger)
    assert isinstance(table.c.id.identity, Identity)
    assert isinstance(table.c.user_id.type, BigInteger)
    assert table.c.user_id.nullable is False
    assert isinstance(table.c.series_id.type, BigInteger)
    assert table.c.series_id.nullable is False
    assert isinstance(table.c.occurrence_on.type, Date)
    assert table.c.occurrence_on.nullable is False
    assert isinstance(table.c.created_at.type, DateTime)
    assert table.c.created_at.type.timezone is True
    assert table.c.created_at.server_default is not None

    unique_columns = {
        tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert ("series_id", "occurrence_on") in unique_columns

    indexes = cast(dict[str, Any], {index.name: index for index in table.indexes})
    lookup = indexes["ix_task_series_exclusions_user_id_series_id"]
    assert [column.name for column in lookup.columns] == ["user_id", "series_id"]


def test_task_reminders_have_single_shot_default_false() -> None:
    table = Base.metadata.tables["task_reminders"]
    column = table.c.single_shot
    assert isinstance(column.type, Boolean)
    assert column.nullable is False
    assert column.server_default is not None
    assert str(cast(Any, column.server_default).arg).lower() == "false"
    assert getattr(column.default, "arg", None) is False
