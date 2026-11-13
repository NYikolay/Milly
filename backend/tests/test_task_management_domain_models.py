"""Tests for task-management DTOs that describe persisted and virtual occurrences."""

from datetime import UTC, date, datetime, time
from typing import Any, cast

import pytest

from backend.domain.enums import RepeatPeriod
from backend.domain.task_management.models import (
    RepeatRule,
    TaskDetail,
    TaskFilters,
    TaskListCursor,
    VirtualTaskDetail,
)
from tests.task_management_fakes import make_series, make_task


def test_virtual_detail_has_no_task_id_and_original_date() -> None:
    """Virtual occurrences carry a grid date and never expose a task id."""
    occurrence_on = date(2026, 11, 5)
    detail = VirtualTaskDetail(
        series=make_series(series_id=7),
        labels=(),
        reminders=(),
        project=None,
        occurrence_on=occurrence_on,
        due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
        repeat=RepeatRule(RepeatPeriod.DAY),
    )
    assert detail.is_virtual is True
    assert detail.is_exception is False
    assert detail.occurrence_on == occurrence_on
    assert not hasattr(detail, "task_id")


def test_persisted_detail_flags_overrides() -> None:
    """A persisted occurrence becomes an exception when overrides are present."""
    task = make_task(
        task_id=11,
        series_id=7,
        due_at=datetime(2026, 11, 10, 9, 0, tzinfo=UTC),
        due_date=date(2026, 11, 10),
        original_occurrence_on=date(2026, 11, 4),
        overridden_fields=["title"],
    )
    detail = TaskDetail(
        task=task,
        labels=(),
        reminders=(),
        project=None,
        series=make_series(series_id=7),
        repeat=RepeatRule(RepeatPeriod.DAY),
    )
    assert detail.is_exception is True
    assert detail.is_virtual is False


def test_cursor_carries_virtual_source_and_due_time() -> None:
    """Cursor rows distinguish persisted tasks from virtual series occurrences."""
    cursor = TaskListCursor(
        due_date=date(2026, 11, 5),
        all_day=False,
        due_time=time(9, 0),
        source="series",
        task_id=None,
        series_id=7,
    )
    assert cursor.source == "series"
    assert cursor.task_id is None
    assert cursor.series_id == 7
    assert cursor.due_time == time(9, 0)


def test_task_filters_use_new_recurrence_literals() -> None:
    """Filters accept the new recurrence literals and reject legacy modes."""
    assert TaskFilters(recurrence="one_off").recurrence == "one_off"
    assert TaskFilters(recurrence="recurring").recurrence == "recurring"
    for legacy in ("regular", "periodic"):
        with pytest.raises(ValueError):
            TaskFilters(recurrence=cast(Any, legacy))

    filters = TaskFilters(recurrence="recurring", repeat_period=RepeatPeriod.WEEK)
    assert filters.repeat_period is RepeatPeriod.WEEK
