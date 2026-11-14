"""Schema, mapper, and cursor tests for the lazy recurrence task API."""

from __future__ import annotations

from datetime import UTC, date, datetime, time

import pytest
from pydantic import ValidationError

from backend.api.mappers.task_management import series_response, task_response
from backend.api.queries.tasks import (
    encode_task_cursor,
    parse_task_cursor,
    task_filter_fingerprint,
)
from backend.api.task_schemas import (
    AfterCountRepeatEnd,
    NeverRepeatEnd,
    RepeatResponse,
    RepeatSchema,
    SeriesResponse,
    TaskCreate,
    TaskFiltersQuery,
    TaskUpdate,
    UntilRepeatEnd,
)
from backend.core.errors import BadRequestError
from backend.domain.entities import Label, Task, TaskSeries
from backend.domain.enums import Priority, RepeatEndType, RepeatPeriod
from backend.domain.task_management.models import (
    RepeatEnd,
    RepeatRule,
    SeriesDetail,
    TaskDetail,
    TaskListCursor,
    VirtualTaskDetail,
)

NOW = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)
DUE_DATE = date(2026, 11, 15)


def _repeat_rule(
    *,
    period: RepeatPeriod = RepeatPeriod.WEEK,
    interval: int = 2,
    end: RepeatEnd | None = None,
) -> RepeatRule:
    """Build a deterministic repeat rule anchored to the shared due date."""
    return RepeatRule(
        period=period,
        interval=interval,
        end=end or RepeatEnd(RepeatEndType.AFTER_COUNT, count=5),
    )


def _series(
    *,
    series_id: int = 7,
    deleted_at: datetime | None = None,
    all_day: bool = False,
    repeat_cutoff_on: date | None = None,
) -> TaskSeries:
    """Build a recurring-series template with lazy repeat fields."""
    return TaskSeries(
        id=series_id,
        user_id=1,
        project_id=12,
        title="Series title",
        description="Repeats",
        priority=Priority.URGENT_IMPORTANT.value,
        time_of_day=None if all_day else time(9, 0),
        timezone="Europe/Moscow",
        starts_on=DUE_DATE,
        materialized_through=NOW,
        all_day=all_day,
        repeat_period=RepeatPeriod.WEEK.value,
        repeat_interval=2,
        repeat_end_type=RepeatEndType.AFTER_COUNT.value,
        repeat_count=5,
        repeat_cutoff_on=repeat_cutoff_on,
        reminders_enabled=True,
        deleted_at=deleted_at,
        created_at=NOW,
        updated_at=NOW,
    )


def _task(
    *,
    task_id: int = 1,
    series_id: int | None = None,
    due_date: date = date(2026, 11, 14),
    due_time: time | None = time(18, 0),
    all_day: bool = False,
    original_occurrence_on: date | None = None,
    overridden_fields: list[str] | None = None,
    deadline_at: datetime | None = None,
    recurrence_locked: bool = False,
    completed_at: datetime | None = None,
) -> Task:
    """Build a persisted task with deterministic schedule metadata."""
    due_at = (
        datetime(due_date.year, due_date.month, due_date.day, 23, 59, 59, 999999, tzinfo=UTC)
        if all_day
        else datetime(
            due_date.year,
            due_date.month,
            due_date.day,
            15,
            0,
            tzinfo=UTC,
        )
    )
    return Task(
        id=task_id,
        user_id=1,
        series_id=series_id,
        project_id=12,
        title="Task title",
        description="Description",
        priority=Priority.URGENT_IMPORTANT.value,
        due_at=due_at,
        due_date=due_date,
        due_time=due_time,
        all_day=all_day,
        timezone="Europe/Moscow",
        deadline_at=deadline_at,
        recurrence_locked=recurrence_locked,
        original_occurrence_on=original_occurrence_on,
        overridden_fields=list(overridden_fields or []),
        completed_at=completed_at,
        reminders_enabled=True,
        created_at=NOW,
        updated_at=NOW,
    )


def _labels() -> list[Label]:
    """Build one deterministic embedded label."""
    return [Label(id=3, user_id=1, name="Home", color_id=1)]


def _detail(
    *,
    task: Task | None = None,
    series: TaskSeries | None = None,
    repeat: RepeatRule | None = None,
) -> TaskDetail:
    """Build a persisted task detail with one label and no reminders."""
    return TaskDetail(
        task=task or _task(),
        labels=_labels(),
        reminders=[],
        project=None,
        series=series,
        repeat=repeat,
    )


def _pending_cursors() -> list[TaskListCursor]:
    """Build one persisted and one virtual cursor source."""
    return [
        TaskListCursor(
            due_date=date(2026, 11, 14),
            all_day=False,
            due_time=time(18, 0),
            source="task",
            task_id=42,
            series_id=None,
        ),
        TaskListCursor(
            due_date=date(2026, 11, 15),
            all_day=True,
            due_time=None,
            source="series",
            task_id=None,
            series_id=7,
        ),
    ]


def test_task_create_schema_preserves_all_day_with_due_time_for_service_400() -> None:
    """Accept all-day plus due time so the service can raise the exact 400."""
    payload = TaskCreate.model_validate(
        {
            "title": "All day",
            "due_date": "2026-11-15",
            "all_day": True,
            "due_time": "18:00:00",
        }
    )

    assert payload.all_day is True
    assert payload.due_time == time(18, 0)


def test_task_create_schema_preserves_timed_without_due_time_for_service_400() -> None:
    """Accept a timed task without due time so the service can raise the exact 400."""
    payload = TaskCreate.model_validate({"title": "Timed", "due_date": "2026-11-15"})

    assert payload.all_day is False
    assert payload.due_time is None


def test_task_create_schema_preserves_recurring_deadline_for_service_400() -> None:
    """Accept repeat plus deadline so the service can raise the exact 400."""
    payload = TaskCreate.model_validate(
        {
            "title": "Recurring",
            "due_date": "2026-11-15",
            "due_time": "18:00:00",
            "deadline_at": "2026-11-16T18:00:00+03:00",
            "repeat": {"period": "day", "interval": 1, "end": {"type": "never"}},
        }
    )

    assert payload.repeat is not None
    assert payload.deadline_at is not None


def test_task_create_schema_preserves_deadline_before_due_for_service_400() -> None:
    """Accept a deadline before the due moment so the service can reject it."""
    payload = TaskCreate.model_validate(
        {
            "title": "Early deadline",
            "due_date": "2026-11-15",
            "due_time": "18:00:00",
            "deadline_at": "2026-11-14T09:00:00Z",
        }
    )

    assert payload.deadline_at is not None


def test_repeat_interval_and_count_bounds() -> None:
    """Accept repeat bounds 1 and 99 and reject 0 and 100."""
    for value in (1, 99):
        payload = TaskCreate.model_validate(
            {
                "title": "Bounded",
                "due_date": "2026-11-15",
                "repeat": {
                    "period": "day",
                    "interval": value,
                    "end": {"type": "after_count", "count": value},
                },
            }
        )
        assert payload.repeat is not None
        assert payload.repeat.interval == value
        end = payload.repeat.end
        assert isinstance(end, AfterCountRepeatEnd)
        assert end.count == value

    for value in (0, 100):
        with pytest.raises(ValidationError):
            TaskCreate.model_validate(
                {
                    "title": "Out of bounds",
                    "due_date": "2026-11-15",
                    "repeat": {
                        "period": "day",
                        "interval": value,
                        "end": {"type": "never"},
                    },
                }
            )
        with pytest.raises(ValidationError):
            TaskCreate.model_validate(
                {
                    "title": "Out of bounds",
                    "due_date": "2026-11-15",
                    "repeat": {
                        "period": "day",
                        "interval": 1,
                        "end": {"type": "after_count", "count": value},
                    },
                }
            )


def test_repeat_defaults_to_never_end_and_interval_one() -> None:
    """Fill an omitted end with never and an omitted interval with one."""
    payload = TaskCreate.model_validate(
        {
            "title": "Defaults",
            "due_date": "2026-11-15",
            "repeat": {"period": "month"},
        }
    )

    assert payload.repeat is not None
    assert payload.repeat.interval == 1
    assert isinstance(payload.repeat.end, NeverRepeatEnd)


def test_until_before_due_date_is_rejected() -> None:
    """Reject an until end date before the task due date."""
    with pytest.raises(ValidationError):
        TaskCreate.model_validate(
            {
                "title": "Until",
                "due_date": "2026-11-15",
                "repeat": {
                    "period": "day",
                    "interval": 1,
                    "end": {"type": "until", "date": "2026-11-14"},
                },
            }
        )

    payload = TaskCreate.model_validate(
        {
            "title": "Until",
            "due_date": "2026-11-15",
            "repeat": {
                "period": "day",
                "interval": 1,
                "end": {"type": "until", "date": "2026-11-15"},
            },
        }
    )
    assert payload.repeat is not None
    end = payload.repeat.end
    assert isinstance(end, UntilRepeatEnd)
    assert end.date == DUE_DATE


def test_missing_due_date_is_422() -> None:
    """Require due date on task creation."""
    with pytest.raises(ValidationError) as error:
        TaskCreate.model_validate({"title": "No date", "due_time": "18:00:00"})

    assert any(item["loc"] == ("due_date",) for item in error.value.errors())


def test_task_update_schema_supports_explicit_null_repeat() -> None:
    """Keep an explicit repeat null distinguishable from an omitted repeat."""
    payload = TaskUpdate.model_validate({"repeat": None})

    assert "repeat" in payload.model_fields_set
    assert payload.repeat is None


def test_task_update_schema_has_no_scope_field() -> None:
    """Keep the edit scope out of the update request body."""
    assert "scope" not in TaskUpdate.model_fields


def test_virtual_task_response_has_null_id_occurrence_on_and_is_virtual() -> None:
    """Map a virtual occurrence with no row identifier or exception state."""
    series = _series()
    rule = _repeat_rule()
    response = task_response(
        VirtualTaskDetail(
            series=series,
            labels=_labels(),
            reminders=[],
            project=None,
            occurrence_on=date(2026, 11, 16),
            due_at=datetime(2026, 11, 16, 6, 0, tzinfo=UTC),
            repeat=rule,
        )
    )

    assert response.id is None
    assert response.series_id == series.id
    assert response.occurrence_on == date(2026, 11, 16)
    assert response.is_virtual is True
    assert response.is_exception is False
    assert response.due_date == date(2026, 11, 16)
    assert response.due_time == time(9, 0)
    assert response.all_day is False
    assert response.timezone == "Europe/Moscow"
    assert response.due_at == datetime(2026, 11, 16, 6, 0, tzinfo=UTC)
    assert response.created_at == series.created_at
    assert response.updated_at == series.updated_at
    assert response.labels[0].id == 3
    assert response.repeat is not None
    assert response.repeat.period is RepeatPeriod.WEEK
    assert response.repeat.interval == 2


def test_persisted_moved_task_response_uses_original_occurrence_on() -> None:
    """Report the original grid date even when the task due date moved."""
    task = _task(
        series_id=7,
        due_date=date(2026, 11, 14),
        original_occurrence_on=date(2026, 11, 20),
    )
    response = task_response(_detail(task=task, series=_series(), repeat=_repeat_rule()))

    assert response.id == task.id
    assert response.due_date == date(2026, 11, 14)
    assert response.occurrence_on == date(2026, 11, 20)
    assert response.is_virtual is False
    assert response.is_exception is False


def test_series_task_response_reads_repeat_from_soft_deleted_template() -> None:
    """Keep the repeat rule for history after the template is soft-deleted."""
    series = _series(deleted_at=NOW)
    task = _task(series_id=series.id, original_occurrence_on=DUE_DATE)
    response = task_response(_detail(task=task, series=series, repeat=_repeat_rule()))

    assert response.series_id == series.id
    assert response.repeat is not None
    assert response.repeat.period is RepeatPeriod.WEEK
    assert response.repeat.interval == 2


def test_is_exception_true_when_overridden_fields_non_empty() -> None:
    """Derive exception state from the persisted override list."""
    task = _task(
        series_id=7,
        original_occurrence_on=DUE_DATE,
        overridden_fields=["title"],
    )
    response = task_response(_detail(task=task, series=_series(), repeat=_repeat_rule()))

    assert response.is_exception is True


def test_task_response_all_day_end_of_day_due_at_and_none_due_time() -> None:
    """Map an all-day task end-of-day due instant without inventing a time."""
    task = _task(all_day=True, due_time=None)
    response = task_response(_detail(task=task))

    assert response.all_day is True
    assert response.due_time is None
    assert response.due_at == task.due_at


def test_one_off_deadline_and_recurrence_locked_mapping() -> None:
    """Map one-off deadline and locked recurrence fields directly."""
    deadline_at = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)
    task = _task(deadline_at=deadline_at, recurrence_locked=True)
    response = task_response(_detail(task=task))

    assert response.series_id is None
    assert response.occurrence_on is None
    assert response.repeat is None
    assert response.deadline_at == deadline_at
    assert response.recurrence_locked is True


def test_series_response_exposes_repeat_and_truncated_before() -> None:
    """Map the template repeat rule and truncation date to the response."""
    cutoff = date(2026, 11, 20)
    series = _series(repeat_cutoff_on=cutoff)
    response = series_response(SeriesDetail(series=series, labels=_labels(), reminders=[]))

    assert response.id == series.id
    assert response.project_id == 12
    assert response.due_date == series.starts_on
    assert response.due_time == series.time_of_day
    assert response.all_day is False
    assert response.timezone == "Europe/Moscow"
    assert response.truncated_before == cutoff
    assert response.repeat.period is RepeatPeriod.WEEK
    assert response.repeat.interval == 2
    end = response.repeat.end
    assert isinstance(end, AfterCountRepeatEnd)
    assert end.count == 5


def test_series_response_has_no_frequency_or_generated_through() -> None:
    """Expose only the lazy repeat response fields, not legacy generation fields."""
    assert "frequency" not in SeriesResponse.model_fields
    assert "generated_through" not in SeriesResponse.model_fields
    assert "repeat" in SeriesResponse.model_fields
    assert "truncated_before" in SeriesResponse.model_fields


def test_cursor_round_trips_task_and_series_sources() -> None:
    """Encode and decode both persisted and virtual ordering keys."""
    fingerprint = task_filter_fingerprint(TaskFiltersQuery())

    for cursor in _pending_cursors():
        token = encode_task_cursor(cursor, user_id=1, filter_fingerprint=fingerprint)
        assert parse_task_cursor(token, user_id=1, filter_fingerprint=fingerprint) == cursor


def test_cursor_rejects_filter_fingerprint_mismatch() -> None:
    """Reject a cursor issued for a different filter set."""
    cursor = _pending_cursors()[0]
    token = encode_task_cursor(
        cursor,
        user_id=1,
        filter_fingerprint=task_filter_fingerprint(TaskFiltersQuery()),
    )

    with pytest.raises(BadRequestError) as error:
        parse_task_cursor(
            token,
            user_id=1,
            filter_fingerprint=task_filter_fingerprint(TaskFiltersQuery(recurrence="recurring")),
        )

    assert error.value.message == "Invalid pagination cursor"


def test_task_filters_query_accepts_recurrence_and_repeat_period() -> None:
    """Translate lazy recurrence filters into service filters."""
    query = TaskFiltersQuery(recurrence="recurring", repeat_period="week")
    filters = query.to_filters()

    assert filters.recurrence == "recurring"
    assert filters.repeat_period is RepeatPeriod.WEEK


def test_repeat_schema_to_input_maps_discriminated_ends() -> None:
    """Convert request repeat schemas into domain repeat rules."""
    schema = RepeatSchema.model_validate(
        {
            "period": "month",
            "interval": 3,
            "end": {"type": "until", "date": "2026-12-31"},
        }
    )

    rule = schema.to_input()

    assert rule.period is RepeatPeriod.MONTH
    assert rule.interval == 3
    assert rule.end.type is RepeatEndType.UNTIL
    assert rule.end.until == date(2026, 12, 31)


def test_repeat_response_and_schema_share_the_wire_shape() -> None:
    """Keep request and response repeat models aligned."""
    schema = RepeatSchema.model_validate(
        {"period": "year", "interval": 4, "end": {"type": "never"}}
    )
    response = RepeatResponse(
        period=schema.period,
        interval=schema.interval,
        end=schema.end,
    )

    assert response.model_dump(mode="json") == {
        "period": "year",
        "interval": 4,
        "end": {"type": "never"},
    }
