"""Mapper and cursor tests for task-management API responses."""

from __future__ import annotations

import ast
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Literal

import pytest

from backend.api.mappers.task_management import (
    color_response,
    label_response,
    project_response,
    reminder_response,
    series_response,
    task_list_response,
    task_response,
)
from backend.api.mappers.topics import topic_response
from backend.api.pagination import MAX_DB_ID, encode_cursor, filter_fingerprint
from backend.api.queries.projects import (
    encode_project_cursor,
    parse_project_cursor,
    project_filter_fingerprint,
)
from backend.api.queries.tasks import (
    encode_task_cursor,
    parse_task_cursor,
    task_filter_fingerprint,
)
from backend.api.task_schemas import AfterCountRepeatEnd, TaskFiltersQuery
from backend.core.errors import BadRequestError
from backend.domain.entities import (
    ColorPalette,
    Label,
    Project,
    Task,
    TaskReminder,
    TaskSeries,
    UserTopic,
)
from backend.domain.enums import (
    Priority,
    ReminderKind,
    RepeatEndType,
    RepeatPeriod,
    TopicIconColor,
    TopicName,
)
from backend.domain.task_management.models import (
    ProjectListCursor,
    ProjectPage,
    ProjectProgress,
    ProjectSummary,
    RepeatEnd,
    RepeatRule,
    SeriesDetail,
    TaskDetail,
    TaskListCursor,
    TaskPage,
    VirtualTaskDetail,
)

NOW = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)
DUE_DATE = date(2026, 11, 4)
DUE_TIME = time(15, 0)
DUE_AT = datetime(2026, 11, 4, 15, 0, tzinfo=UTC)
NEXT_RUN_AT = datetime(2026, 11, 4, 14, 30, tzinfo=UTC)


def test_topic_response_maps_enum_and_timestamp_fields() -> None:
    """Map a domain topic to the public response with enum values."""
    topic = UserTopic(
        id=1,
        user_id=7,
        telegram_profile_id=11,
        name="reminder",
        chat_id=-1001234567890,
        message_thread_id=42,
        icon_color=7322096,
        icon_custom_emoji_id="5368324170671202286",
        created_at=NOW,
        updated_at=NOW,
    )

    response = topic_response(topic)

    assert response.id == 1
    assert response.name is TopicName.REMINDER
    assert response.chat_id == -1001234567890
    assert response.message_thread_id == 42
    assert response.icon_color is TopicIconColor.BLUE
    assert response.icon_custom_emoji_id == "5368324170671202286"
    assert response.created_at == NOW


def _color(color_id: int = 1) -> ColorPalette:
    """Build a domain palette color."""
    return ColorPalette(
        id=color_id,
        slug="blue",
        name="Blue",
        hex="#0000FF",
        sort_order=1,
        is_active=True,
        created_at=NOW,
        updated_at=NOW,
    )


def _reminder(*, task_id: int | None = 1) -> TaskReminder:
    """Build a domain task or series reminder."""
    return TaskReminder(
        id=4,
        user_id=1,
        task_id=task_id,
        series_id=None if task_id is not None else 1,
        kind=ReminderKind.BEFORE_DUE.value,
        enabled=True,
        offset_minutes=30,
        interval_days=None,
        time_of_day=None,
        timezone="Europe/Moscow",
        next_run_at=NEXT_RUN_AT,
        created_at=NOW,
        updated_at=NOW,
    )


def _label() -> Label:
    """Build one deterministic embedded label."""
    return Label(
        id=3,
        user_id=1,
        name="Home",
        color_id=1,
        created_at=NOW,
        updated_at=NOW,
    )


def _repeat_rule() -> RepeatRule:
    """Build a deterministic repeat rule for mapper assertions."""
    return RepeatRule(
        period=RepeatPeriod.WEEK,
        interval=2,
        end=RepeatEnd(RepeatEndType.AFTER_COUNT, count=5),
    )


def _series(*, deleted_at: datetime | None = None) -> TaskSeries:
    """Build a lazy recurring-series template with repeat metadata."""
    return TaskSeries(
        id=5,
        user_id=1,
        project_id=2,
        title="Daily",
        description="Every day",
        priority=Priority.IMPORTANT_NOT_URGENT.value,
        time_of_day=time(9, 0),
        timezone="Europe/Moscow",
        starts_on=DUE_DATE,
        materialized_through=NOW,
        all_day=False,
        repeat_period=RepeatPeriod.WEEK.value,
        repeat_interval=2,
        repeat_end_type=RepeatEndType.AFTER_COUNT.value,
        repeat_count=5,
        repeat_cutoff_on=date(2026, 12, 4),
        reminders_enabled=True,
        deleted_at=deleted_at,
        created_at=NOW,
        updated_at=NOW,
    )


def _task_detail() -> TaskDetail:
    """Build a one-off task detail with one label and one reminder."""
    task = Task(
        id=1,
        user_id=1,
        series_id=None,
        project_id=2,
        title="Write report",
        description="Description",
        priority=Priority.URGENT_IMPORTANT.value,
        due_at=DUE_AT,
        due_date=DUE_DATE,
        due_time=DUE_TIME,
        all_day=False,
        timezone="Europe/Moscow",
        deadline_at=datetime(2026, 11, 5, 15, 0, tzinfo=UTC),
        recurrence_locked=True,
        completed_at=None,
        reminders_enabled=True,
        created_at=NOW,
        updated_at=NOW,
    )
    return TaskDetail(
        task=task,
        labels=[_label()],
        reminders=[_reminder()],
        project=None,
    )


def _series_task_detail(*, soft_deleted_template: bool = False) -> TaskDetail:
    """Build a persisted series occurrence with an overridden title."""
    series = _series(deleted_at=NOW if soft_deleted_template else None)
    task = Task(
        id=6,
        user_id=1,
        series_id=series.id,
        project_id=2,
        title="Moved report",
        description="Description",
        priority=Priority.URGENT_IMPORTANT.value,
        due_at=DUE_AT,
        due_date=date(2026, 11, 2),
        due_time=time(9, 0),
        all_day=False,
        timezone="Europe/Moscow",
        original_occurrence_on=DUE_DATE,
        overridden_fields=["title"],
        reminders_enabled=True,
        created_at=NOW,
        updated_at=NOW,
    )
    return TaskDetail(
        task=task,
        labels=[_label()],
        reminders=[],
        project=None,
        series=series,
        repeat=_repeat_rule(),
    )


def _virtual_detail() -> VirtualTaskDetail:
    """Build a computed series occurrence with template metadata."""
    series = _series()
    return VirtualTaskDetail(
        series=series,
        labels=[_label()],
        reminders=[],
        project=None,
        occurrence_on=date(2026, 11, 6),
        due_at=datetime(2026, 11, 6, 6, 0, tzinfo=UTC),
        repeat=_repeat_rule(),
    )


def _series_detail() -> SeriesDetail:
    """Build a series detail with one label and one template reminder."""
    return SeriesDetail(
        series=_series(),
        labels=[_label()],
        reminders=[_reminder(task_id=None)],
    )


def _project_summary() -> ProjectSummary:
    """Build a domain project summary with progress and color."""
    project = Project(
        id=2,
        user_id=1,
        name="Work",
        description="Plan",
        color_id=1,
        icon="briefcase",
        archived_at=None,
        created_at=NOW,
        updated_at=NOW,
    )
    return ProjectSummary(
        project=project,
        progress=ProjectProgress(total=4, completed=1, remaining=3),
        color=_color(),
    )


def _task_cursor(
    *,
    source: Literal["task", "series"] = "task",
    all_day: bool = False,
    due_time: time | None = DUE_TIME,
) -> TaskListCursor:
    """Build a task or series cursor for codec round-trip assertions."""
    return TaskListCursor(
        due_date=DUE_DATE,
        all_day=all_day,
        due_time=due_time,
        source=source,
        task_id=42 if source == "task" else None,
        series_id=None if source == "task" else 5,
    )


def _task_fingerprint() -> str:
    """Return the default task-list filter fingerprint."""
    return task_filter_fingerprint(TaskFiltersQuery())


def _raw_task_cursor(order_key: list[object]) -> str:
    """Encode a task cursor with the default fingerprint but a raw key."""
    return encode_cursor(
        user_id=7,
        filter_fingerprint=_task_fingerprint(),
        order_key=order_key,
    )


def test_task_response_maps_domain_detail() -> None:
    """Task response mapping does not depend on ORM rows."""
    detail = _task_detail()

    response = task_response(detail)

    assert response.id == detail.task.id
    assert response.series_id == detail.task.series_id
    assert response.occurrence_on is None
    assert response.is_virtual is False
    assert response.is_exception is False
    assert response.project_id == detail.task.project_id
    assert response.title == detail.task.title
    assert response.description == detail.task.description
    assert response.priority is Priority.URGENT_IMPORTANT
    assert response.due_date == detail.task.due_date
    assert response.due_time == detail.task.due_time
    assert response.all_day is False
    assert response.timezone == detail.task.timezone
    assert response.due_at == detail.task.due_at
    assert response.deadline_at == detail.task.deadline_at
    assert response.completed_at is None
    assert response.reminders_enabled is True
    assert response.recurrence_locked is True
    assert response.repeat is None
    assert response.labels[0].id == 3
    assert response.labels[0].name == "Home"
    assert response.reminders[0].kind == "before_due"
    assert response.reminders[0].offset_minutes == 30
    assert response.reminders[0].next_run_at == NEXT_RUN_AT
    assert response.created_at == NOW
    assert response.updated_at == NOW


def test_task_response_maps_series_occurrence_identity_and_overrides() -> None:
    """Persisted occurrences report the original grid date and exception state."""
    detail = _series_task_detail(soft_deleted_template=True)

    response = task_response(detail)

    assert response.id == detail.task.id
    assert response.series_id == detail.task.series_id
    assert response.due_date == date(2026, 11, 2)
    assert response.occurrence_on == DUE_DATE
    assert response.is_virtual is False
    assert response.is_exception is True
    assert response.repeat is not None
    assert response.repeat.period is RepeatPeriod.WEEK
    assert response.repeat.interval == 2
    assert isinstance(response.repeat.end, AfterCountRepeatEnd)
    assert response.repeat.end.count == 5


def test_task_response_maps_virtual_occurrence_from_template() -> None:
    """Virtual occurrences hide row identity and use template timestamps."""
    detail = _virtual_detail()

    response = task_response(detail)

    assert response.id is None
    assert response.series_id == detail.series.id
    assert response.occurrence_on == detail.occurrence_on
    assert response.is_virtual is True
    assert response.is_exception is False
    assert response.due_date == detail.occurrence_on
    assert response.due_time == detail.series.time_of_day
    assert response.all_day == detail.series.all_day
    assert response.timezone == detail.series.timezone
    assert response.due_at == detail.due_at
    assert response.deadline_at is None
    assert response.completed_at is None
    assert response.recurrence_locked is False
    assert response.repeat is not None
    assert response.repeat.period is RepeatPeriod.WEEK
    assert response.created_at == detail.series.created_at
    assert response.updated_at == detail.series.updated_at


def test_task_list_response_maps_page_and_encoded_cursor() -> None:
    """Task-list mapping serializes every detail and carries the cursor token."""
    detail = _task_detail()
    page = TaskPage(
        items=[detail],
        next_cursor=TaskListCursor(
            due_date=detail.task.due_date,
            all_day=detail.task.all_day,
            due_time=detail.task.due_time,
            source="task",
            task_id=detail.task.id,
            series_id=None,
        ),
    )

    response = task_list_response(page, next_cursor="next-token")

    assert [item.id for item in response.items] == [1]
    assert response.next_cursor == "next-token"


def test_task_list_response_rejects_dropped_cursor() -> None:
    """Task-list mapping refuses to drop a domain next-page cursor."""
    detail = _task_detail()
    page = TaskPage(
        items=[detail],
        next_cursor=TaskListCursor(
            due_date=detail.task.due_date,
            all_day=detail.task.all_day,
            due_time=detail.task.due_time,
            source="task",
            task_id=detail.task.id,
            series_id=None,
        ),
    )

    with pytest.raises(AssertionError, match="next_cursor"):
        task_list_response(page)


def test_series_response_maps_domain_detail() -> None:
    """Series response mapping exposes the lazy repeat contract only."""
    detail = _series_detail()

    response = series_response(detail)

    assert response.id == detail.series.id
    assert response.project_id == detail.series.project_id
    assert response.title == detail.series.title
    assert response.description == detail.series.description
    assert response.priority is Priority.IMPORTANT_NOT_URGENT
    assert response.due_date == detail.series.starts_on
    assert response.due_time == detail.series.time_of_day
    assert response.all_day is False
    assert response.timezone == "Europe/Moscow"
    assert response.repeat.period is RepeatPeriod.WEEK
    assert response.repeat.interval == 2
    assert isinstance(response.repeat.end, AfterCountRepeatEnd)
    assert response.repeat.end.count == 5
    assert response.truncated_before == date(2026, 12, 4)
    assert response.reminders_enabled is True
    assert response.labels[0].id == 3
    assert response.reminders[0].kind == "before_due"
    assert response.created_at == NOW
    assert response.updated_at == NOW
    assert "frequency" not in response.model_dump()
    assert "generated_through" not in response.model_dump()


def test_project_response_maps_domain_summary() -> None:
    """Project response mapping uses the domain summary and palette color."""
    summary = _project_summary()

    response = project_response(summary)

    assert response.id == summary.project.id
    assert response.name == summary.project.name
    assert response.description == summary.project.description
    assert response.icon == summary.project.icon
    assert response.color.id == summary.color.id
    assert response.color.slug == summary.color.slug
    assert response.color.name == summary.color.name
    assert response.color.hex == summary.color.hex
    assert response.progress.total == 4
    assert response.progress.completed == 1
    assert response.progress.remaining == 3
    assert response.archived_at is None
    assert response.created_at == NOW
    assert response.updated_at == NOW


def test_color_response_maps_domain_palette() -> None:
    """Color response mapping exposes only the public palette fields."""
    color = _color(color_id=7)

    response = color_response(color)

    assert response.id == 7
    assert response.slug == "blue"
    assert response.name == "Blue"
    assert response.hex == "#0000FF"


def test_label_response_maps_domain_label_and_color() -> None:
    """Label response mapping embeds the resolved palette color."""
    label = Label(
        id=3,
        user_id=1,
        name="Home",
        color_id=7,
        created_at=NOW,
        updated_at=NOW,
    )

    response = label_response(label, _color(color_id=7))

    assert response.id == 3
    assert response.name == "Home"
    assert response.color.id == 7
    assert response.color.hex == "#0000FF"
    assert response.created_at == NOW
    assert response.updated_at == NOW


def test_reminder_response_maps_domain_reminder() -> None:
    """Reminder response mapping preserves configuration and next run."""
    reminder = _reminder()

    response = reminder_response(reminder)

    assert response.id == 4
    assert response.kind == "before_due"
    assert response.enabled is True
    assert response.offset_minutes == 30
    assert response.interval_days is None
    assert response.time_of_day is None
    assert response.timezone == "Europe/Moscow"
    assert response.next_run_at == NEXT_RUN_AT


def test_task_cursor_round_trip_preserves_format() -> None:
    """Task cursors keep the merged ordering key and filter fingerprint."""
    fingerprint = _task_fingerprint()
    expected_fingerprint = filter_fingerprint(
        {
            "date": None,
            "include_archived_projects": False,
            "priorities": [],
            "project_ids": [],
            "q": None,
            "recurrence": "all",
            "repeat_period": None,
            "status": "all",
        }
    )
    cursor = _task_cursor()

    token = encode_task_cursor(cursor, user_id=7, filter_fingerprint=fingerprint)

    assert fingerprint == expected_fingerprint
    assert token == encode_cursor(
        user_id=7,
        filter_fingerprint=expected_fingerprint,
        order_key=[DUE_DATE.isoformat(), False, DUE_TIME.isoformat(), "task", 42],
    )
    assert parse_task_cursor(token, user_id=7, filter_fingerprint=fingerprint) == cursor


def test_series_cursor_round_trip_preserves_format() -> None:
    """Series cursors encode the all-day flag, null time, and series id."""
    fingerprint = _task_fingerprint()
    cursor = _task_cursor(source="series", all_day=True, due_time=None)

    token = encode_task_cursor(cursor, user_id=7, filter_fingerprint=fingerprint)

    assert token == encode_cursor(
        user_id=7,
        filter_fingerprint=fingerprint,
        order_key=[DUE_DATE.isoformat(), True, None, "series", 5],
    )
    assert parse_task_cursor(token, user_id=7, filter_fingerprint=fingerprint) == cursor


def test_project_cursor_round_trip_preserves_format() -> None:
    """Project cursors keep the existing token format and filter fingerprint."""
    fingerprint = project_filter_fingerprint(include_archived=True)
    expected_fingerprint = filter_fingerprint({"include_archived": True})
    cursor = ProjectListCursor(is_archived=True, name_key="work", project_id=42)

    token = encode_project_cursor(cursor, user_id=7, filter_fingerprint=fingerprint)

    assert fingerprint == expected_fingerprint
    assert token == encode_cursor(
        user_id=7,
        filter_fingerprint=expected_fingerprint,
        order_key=[1, "work", 42],
    )
    assert parse_project_cursor(token, user_id=7, filter_fingerprint=fingerprint) == cursor


@pytest.mark.parametrize("user_id,fingerprint", [(8, "mismatch"), (7, "mismatch")])
def test_cursor_parse_rejects_foreign_binding(user_id: int, fingerprint: str) -> None:
    """Reject cursors issued for another user or another filter set."""
    token = encode_task_cursor(
        _task_cursor(),
        user_id=7,
        filter_fingerprint=_task_fingerprint(),
    )

    with pytest.raises(BadRequestError):
        parse_task_cursor(token, user_id=user_id, filter_fingerprint=fingerprint)


def test_task_cursor_rejects_filter_fingerprint_mismatch() -> None:
    """Reject a cursor replayed with different lazy recurrence filters."""
    token = encode_task_cursor(
        _task_cursor(),
        user_id=7,
        filter_fingerprint=_task_fingerprint(),
    )
    changed_fingerprint = task_filter_fingerprint(
        TaskFiltersQuery(recurrence="recurring", repeat_period="week")
    )

    with pytest.raises(BadRequestError) as error:
        parse_task_cursor(
            token,
            user_id=7,
            filter_fingerprint=changed_fingerprint,
        )

    assert error.value.message == "Invalid pagination cursor"


@pytest.mark.parametrize(
    "order_key",
    [
        [DUE_DATE.isoformat(), False, DUE_TIME.isoformat(), "task"],
        [DUE_DATE.isoformat(), False, DUE_TIME.isoformat(), "task", 42, "extra"],
    ],
)
def test_task_cursor_rejects_wrong_key_length(order_key: list[object]) -> None:
    """Reject ordering keys that do not contain exactly five components."""
    token = _raw_task_cursor(order_key)

    with pytest.raises(BadRequestError):
        parse_task_cursor(token, user_id=7, filter_fingerprint=_task_fingerprint())


@pytest.mark.parametrize("all_day", [1, "false", None])
def test_task_cursor_rejects_non_boolean_all_day(all_day: object) -> None:
    """Reject an all-day component that is not a JSON boolean."""
    token = _raw_task_cursor([DUE_DATE.isoformat(), all_day, DUE_TIME.isoformat(), "task", 42])

    with pytest.raises(BadRequestError):
        parse_task_cursor(token, user_id=7, filter_fingerprint=_task_fingerprint())


@pytest.mark.parametrize("source", ["occurrence", "", 1, None])
def test_task_cursor_rejects_unknown_source(source: object) -> None:
    """Reject a source that is neither a persisted task nor a series."""
    token = _raw_task_cursor([DUE_DATE.isoformat(), False, DUE_TIME.isoformat(), source, 42])

    with pytest.raises(BadRequestError):
        parse_task_cursor(token, user_id=7, filter_fingerprint=_task_fingerprint())


@pytest.mark.parametrize("due_date", ["2024-12-31", "2101-01-01", "not-a-date", 20261104])
def test_task_cursor_rejects_unsupported_due_date(due_date: object) -> None:
    """Reject a due date outside the supported range or not serialized as text."""
    token = _raw_task_cursor([due_date, False, DUE_TIME.isoformat(), "task", 42])

    with pytest.raises(BadRequestError):
        parse_task_cursor(token, user_id=7, filter_fingerprint=_task_fingerprint())


@pytest.mark.parametrize(
    "due_time",
    ["18:00:00+03:00", "not-a-time", 1800, ["18:00:00"]],
)
def test_task_cursor_rejects_invalid_due_time(due_time: object) -> None:
    """Reject aware, malformed, or non-string wall-clock cursor times."""
    token = _raw_task_cursor([DUE_DATE.isoformat(), False, due_time, "task", 42])

    with pytest.raises(BadRequestError):
        parse_task_cursor(token, user_id=7, filter_fingerprint=_task_fingerprint())


@pytest.mark.parametrize("identifier", [0, MAX_DB_ID + 1, True, None, "42"])
def test_task_cursor_rejects_out_of_range_identifier(identifier: object) -> None:
    """Reject identifiers outside the bigint range or not serialized as ints."""
    token = _raw_task_cursor(
        [DUE_DATE.isoformat(), False, DUE_TIME.isoformat(), "task", identifier]
    )

    with pytest.raises(BadRequestError):
        parse_task_cursor(token, user_id=7, filter_fingerprint=_task_fingerprint())


def test_api_mapper_modules_do_not_import_orm() -> None:
    """API schemas, mappers, queries, and thin routes never import backend.models."""
    sources = [
        Path("src/backend/api/task_schemas.py"),
        Path("src/backend/api/mappers/task_management.py"),
        Path("src/backend/api/queries/tasks.py"),
        Path("src/backend/api/queries/projects.py"),
        Path("src/backend/api/routes/tasks.py"),
        Path("src/backend/api/routes/projects.py"),
        Path("src/backend/api/routes/task_series.py"),
        Path("src/backend/api/routes/color_palette.py"),
    ]
    for path in sources:
        tree = ast.parse(path.read_text())
        imported = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        } | {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        assert not any(name.startswith("backend.models") for name in imported), path


def test_project_page_mapper_inputs_do_not_require_orm() -> None:
    """Project pages are composed from domain summaries only."""
    page = ProjectPage(items=[_project_summary()], next_cursor=None)

    assert [project_response(item).id for item in page.items] == [2]
