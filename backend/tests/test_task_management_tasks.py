from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest

from backend.application.task_management.occurrence_materializer import (
    OccurrenceMaterializer,
)
from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_mutations import TaskMutationService
from backend.application.task_management.task_references import TaskReferences
from backend.application.task_management.tasks import (
    TaskFilters,
    TaskListCursor,
    TaskService,
)
from backend.core.errors import BadRequestError, ErrorCode, NotFoundError
from backend.domain.entities import Task, TaskSeries, TaskSeriesExclusion
from backend.domain.enums import (
    EditScope,
    Priority,
    ReminderKind,
    RepeatEndType,
    RepeatPeriod,
)
from backend.domain.task_management.models import (
    ReminderInput,
    RepeatEnd,
    RepeatRule,
    TaskDetail,
    TaskItem,
    VirtualTaskDetail,
)
from backend.domain.task_management.policies import localize_wall_time
from tests.task_management_fakes import (
    FakeTaskManagementRepository,
    fixed_now,
    make_delivery,
    make_label,
    make_project,
    make_reminder,
    make_series,
    make_task,
)

USER_ID = 7
TODAY = fixed_now().date()
TARGET = date(2026, 11, 4)


def make_references(repository: FakeTaskManagementRepository) -> TaskReferences:
    """Build task references over the fake repository ports."""
    return TaskReferences(repository, repository, repository)


def make_series_service(
    repository: FakeTaskManagementRepository,
    *,
    clock: Callable[[], datetime] = fixed_now,
) -> SeriesService:
    """Build the real series service over the fake repository ports."""
    references = make_references(repository)
    return SeriesService(
        repository,
        repository,
        repository,
        references,
        repository,
        clock=clock,
    )


def make_service(
    repository: FakeTaskManagementRepository,
    *,
    clock: Callable[[], datetime] = fixed_now,
    materializer: OccurrenceMaterializer | None = None,
) -> TaskService:
    """Build the task service with the real series service over fake ports."""
    references = make_references(repository)
    details = TaskDetails(repository, repository, repository, repository)
    return TaskService(
        repository,
        repository,
        repository,
        references,
        details,
        repository,
        series_service=make_series_service(repository),
        occurrence_materializer=materializer,
        clock=clock,
    )


def make_mutation_service(
    repository: FakeTaskManagementRepository,
    *,
    clock: Callable[[], datetime] = fixed_now,
) -> TaskMutationService:
    """Build the task mutation service with the real series service over fakes."""
    references = make_references(repository)
    details = TaskDetails(repository, repository, repository, repository)
    return TaskMutationService(
        repository,
        repository,
        repository,
        references,
        details,
        make_series_service(repository, clock=clock),
        repository,
        clock=clock,
    )


def make_occurrence(
    repository: FakeTaskManagementRepository,
    series: TaskSeries,
    occurrence_on: date,
    *,
    due_date: date | None = None,
    **overrides: Any,
) -> Task:
    """Insert one materialized occurrence for a daily-ish fake series."""
    series_time = series.time_of_day or time(9, 0)
    zone = ZoneInfo(series.timezone)
    resolved_due_date = due_date if due_date is not None else occurrence_on
    if series.all_day:
        due_at = localize_wall_time(
            resolved_due_date,
            time(23, 59, 59, 999999),
            zone,
        )
        due_time = None
    else:
        due_at = localize_wall_time(resolved_due_date, series_time, zone)
        due_time = series_time
    return cast(
        Task,
        repository.insert_task(
            make_task(
                user_id=USER_ID,
                series_id=series.id,
                original_occurrence_on=occurrence_on,
                due_date=resolved_due_date,
                due_time=due_time,
                due_at=due_at,
                all_day=series.all_day,
                timezone=series.timezone,
                title=series.title,
                description=series.description,
                priority=series.priority,
                reminders_enabled=series.reminders_enabled,
                **overrides,
            )
        ),
    )


def daily_repeat(interval: int = 1) -> RepeatRule:
    """Build a non-ending daily repeat rule."""
    return RepeatRule(
        period=RepeatPeriod.DAY,
        interval=interval,
        end=RepeatEnd(RepeatEndType.NEVER),
    )


def virtual_items(items: Sequence[TaskItem]) -> list[VirtualTaskDetail]:
    """Filter one task page down to virtual series occurrences."""
    return [item for item in items if isinstance(item, VirtualTaskDetail)]


async def test_create_recurring_task_persists_only_template_and_returns_virtual() -> None:
    """Recurring creation stores a template and returns its first virtual occurrence."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    repeat = daily_repeat(interval=2)

    detail = await service.create(
        USER_ID,
        title="  Review  ",
        description="Weekly review",
        priority=Priority.IMPORTANT_NOT_URGENT,
        due_date=TARGET,
        due_time=time(9, 0),
        all_day=False,
        timezone="Europe/Berlin",
        deadline_at=None,
        project_id=None,
        label_ids=(),
        reminders_enabled=False,
        reminders=(),
        repeat=repeat,
    )

    assert isinstance(detail, VirtualTaskDetail)
    assert detail.series.id in repository.series
    assert detail.series.title == "Review"
    assert detail.occurrence_on == TARGET
    assert detail.is_virtual is True
    assert detail.is_exception is False
    assert detail.repeat == repeat
    assert detail.due_at == localize_wall_time(TARGET, time(9, 0), ZoneInfo("Europe/Berlin"))
    assert repository.tasks == {}
    assert len(repository.series) == 1


async def test_create_one_off_timed_all_day_and_deadline() -> None:
    """One-off creation stores the localized due instant and all-day deadline."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    zone = ZoneInfo("Europe/Berlin")
    deadline = datetime(2026, 11, 6, 8, 0, tzinfo=UTC)

    timed = await service.create(
        USER_ID,
        title="Timed",
        description=None,
        priority=Priority.NEITHER,
        due_date=date(2026, 11, 5),
        due_time=time(9, 30),
        all_day=False,
        timezone="Europe/Berlin",
        deadline_at=deadline,
        project_id=None,
        label_ids=(),
        reminders_enabled=False,
        reminders=(),
        repeat=None,
    )

    assert isinstance(timed, TaskDetail)
    assert timed.task.due_at == localize_wall_time(date(2026, 11, 5), time(9, 30), zone)
    assert timed.task.due_time == time(9, 30)
    assert timed.task.all_day is False
    assert timed.task.deadline_at == deadline
    assert timed.task.timezone == "Europe/Berlin"
    assert timed.task.recurrence_locked is False
    assert timed.task.original_occurrence_on is None

    all_day = await service.create(
        USER_ID,
        title="All day",
        description=None,
        priority=Priority.NEITHER,
        due_date=date(2026, 11, 5),
        due_time=None,
        all_day=True,
        timezone="Europe/Berlin",
        deadline_at=deadline,
        project_id=None,
        label_ids=(),
        reminders_enabled=False,
        reminders=(),
        repeat=None,
    )

    assert isinstance(all_day, TaskDetail)
    assert all_day.task.due_time is None
    assert all_day.task.all_day is True
    assert all_day.task.due_at == localize_wall_time(
        date(2026, 11, 5),
        time(23, 59, 59, 999999),
        zone,
    )
    assert all_day.task.deadline_at == deadline


async def test_create_uses_request_timezone_and_user_timezone_fallback() -> None:
    """The request timezone wins; otherwise the stored user timezone is used."""
    repository = FakeTaskManagementRepository()
    repository.user_timezones[USER_ID] = "Europe/Berlin"
    service = make_service(repository)

    fallback = await service.create(
        USER_ID,
        title="Fallback",
        description=None,
        priority=Priority.NEITHER,
        due_date=date(2026, 11, 5),
        due_time=time(9, 0),
        all_day=False,
        timezone=None,
        deadline_at=None,
        project_id=None,
        label_ids=(),
        reminders_enabled=False,
        reminders=(),
        repeat=None,
    )

    assert isinstance(fallback, TaskDetail)
    assert fallback.task.timezone == "Europe/Berlin"
    assert fallback.task.due_at == datetime(2026, 11, 5, 8, 0, tzinfo=UTC)


async def test_create_one_off_task_inserts_labels_and_before_due_reminder() -> None:
    """One-off creation persists the snapshot, labels, and reminder slots."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project())
    label = repository.insert_label(make_label())
    service = make_service(repository)
    due_date = date(2026, 11, 5)
    due_time = time(18, 0)
    due_at = localize_wall_time(due_date, due_time, ZoneInfo("UTC"))

    detail = await service.create(
        USER_ID,
        title="  Buy milk  ",
        description="From the corner shop",
        priority=Priority.IMPORTANT_NOT_URGENT,
        due_date=due_date,
        due_time=due_time,
        all_day=False,
        timezone="UTC",
        deadline_at=due_at + timedelta(days=1),
        project_id=project.id,
        label_ids=(label.id,),
        reminders_enabled=True,
        reminders=(ReminderInput(kind=ReminderKind.BEFORE_DUE, offset_minutes=30),),
        repeat=None,
    )

    assert isinstance(detail, TaskDetail)
    assert detail.task.title == "Buy milk"
    assert detail.task.series_id is None
    assert detail.task.project_id == project.id
    assert detail.project is project
    assert detail.labels == [label]
    assert len(detail.reminders) == 1
    assert detail.reminders[0].next_run_at == due_at - timedelta(minutes=30)
    assert repository.tasks[detail.task.id] is detail.task


async def test_create_all_day_with_time_returns_400_exact_message() -> None:
    """An all-day task must not carry a wall-clock time."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.create(
            USER_ID,
            title="Task",
            description=None,
            priority=Priority.NEITHER,
            due_date=TARGET,
            due_time=time(9, 0),
            all_day=True,
            timezone="UTC",
            deadline_at=None,
            project_id=None,
            label_ids=(),
            reminders_enabled=False,
            reminders=(),
            repeat=None,
        )

    assert error.value.code is ErrorCode.BAD_REQUEST
    assert str(error.value) == "All-day tasks must not include due_time"
    assert repository.tasks == {}


async def test_create_timed_without_time_returns_400_exact_message() -> None:
    """A timed task requires a wall-clock time."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.create(
            USER_ID,
            title="Task",
            description=None,
            priority=Priority.NEITHER,
            due_date=TARGET,
            due_time=None,
            all_day=False,
            timezone="UTC",
            deadline_at=None,
            project_id=None,
            label_ids=(),
            reminders_enabled=False,
            reminders=(),
            repeat=None,
        )

    assert error.value.code is ErrorCode.BAD_REQUEST
    assert str(error.value) == "Timed tasks require due_time"
    assert repository.tasks == {}


async def test_create_recurring_with_deadline_returns_400_exact_message() -> None:
    """Recurring tasks cannot carry a deadline."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.create(
            USER_ID,
            title="Task",
            description=None,
            priority=Priority.NEITHER,
            due_date=TARGET,
            due_time=time(9, 0),
            all_day=False,
            timezone="UTC",
            deadline_at=fixed_now() + timedelta(days=2),
            project_id=None,
            label_ids=(),
            reminders_enabled=False,
            reminders=(),
            repeat=daily_repeat(),
        )

    assert error.value.code is ErrorCode.BAD_REQUEST
    assert str(error.value) == "Recurring tasks do not accept a deadline"
    assert repository.series == {}
    assert repository.tasks == {}


async def test_deadline_before_due_returns_400_exact_message() -> None:
    """A deadline earlier than the due moment is rejected."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    due_at = localize_wall_time(TARGET, time(10, 0), ZoneInfo("UTC"))

    with pytest.raises(BadRequestError) as error:
        await service.create(
            USER_ID,
            title="Task",
            description=None,
            priority=Priority.NEITHER,
            due_date=TARGET,
            due_time=time(10, 0),
            all_day=False,
            timezone="UTC",
            deadline_at=due_at - timedelta(seconds=1),
            project_id=None,
            label_ids=(),
            reminders_enabled=False,
            reminders=(),
            repeat=None,
        )

    assert error.value.code is ErrorCode.BAD_REQUEST
    assert str(error.value) == "Deadline must not be before the task due time"
    assert repository.tasks == {}

    with pytest.raises(BadRequestError) as all_day_error:
        await service.create(
            USER_ID,
            title="All day",
            description=None,
            priority=Priority.NEITHER,
            due_date=TARGET,
            due_time=None,
            all_day=True,
            timezone="UTC",
            deadline_at=datetime(2026, 11, 3, 23, 59, 59, 999999, tzinfo=UTC),
            project_id=None,
            label_ids=(),
            reminders_enabled=False,
            reminders=(),
            repeat=None,
        )

    assert str(all_day_error.value) == "Deadline must not be before the task due time"


async def test_list_merges_persisted_and_virtual_without_duplicates() -> None:
    """A persisted occurrence on the original date suppresses its virtual twin."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=TARGET,
            time_of_day=time(9, 0),
        )
    )
    persisted = repository.insert_task(
        make_task(
            task_id=1,
            series_id=1,
            original_occurrence_on=TARGET,
            due_date=TARGET,
            due_time=time(9, 0),
            due_at=localize_wall_time(TARGET, time(9, 0), ZoneInfo("UTC")),
            completed_at=fixed_now(),
        )
    )
    service = make_service(repository)

    page = await service.list(USER_ID, TaskFilters(date=TARGET), limit=50)

    assert len(page.items) == 1
    item = page.items[0]
    assert isinstance(item, TaskDetail)
    assert item.task is persisted


async def test_list_date_includes_moved_persisted_task_and_normal_occurrence() -> None:
    """A moved persisted task and the normal occurrence share the target date."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 14),
            time_of_day=time(9, 0),
        )
    )
    moved = repository.insert_task(
        make_task(
            task_id=1,
            series_id=1,
            original_occurrence_on=date(2026, 11, 20),
            due_date=date(2026, 11, 14),
            due_time=time(10, 0),
            due_at=localize_wall_time(date(2026, 11, 14), time(10, 0), ZoneInfo("UTC")),
        )
    )
    service = make_service(repository)

    page = await service.list(USER_ID, TaskFilters(date=date(2026, 11, 14)), limit=50)

    assert len(page.items) == 2
    virtual = page.items[0]
    persisted = page.items[1]
    assert isinstance(virtual, VirtualTaskDetail)
    assert virtual.occurrence_on == date(2026, 11, 14)
    assert isinstance(persisted, TaskDetail)
    assert persisted.task is moved
    assert persisted.task.original_occurrence_on == date(2026, 11, 20)


async def test_list_orders_all_day_before_timed_on_the_same_date() -> None:
    """All-day items sort before timed items on the same date."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=TARGET,
            all_day=True,
            time_of_day=None,
        )
    )
    timed = repository.insert_task(
        make_task(
            task_id=1,
            due_date=TARGET,
            due_time=time(9, 0),
            due_at=localize_wall_time(TARGET, time(9, 0), ZoneInfo("UTC")),
        )
    )
    service = make_service(repository)

    page = await service.list(USER_ID, TaskFilters(date=TARGET), limit=50)

    assert len(page.items) == 2
    assert isinstance(page.items[0], VirtualTaskDetail)
    assert isinstance(page.items[1], TaskDetail)
    assert page.items[1].task is timed


async def test_list_skips_exclusions_cutoff_repeat_end_and_archived_projects() -> None:
    """Virtual projection honors exclusions, cutoff, repeat end, and project state."""
    repository = FakeTaskManagementRepository()
    archived = repository.insert_project(make_project(project_id=1, archived_at=fixed_now()))
    deleted = repository.insert_project(make_project(project_id=2, deleted_at=fixed_now()))
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=TARGET,
            time_of_day=time(9, 0),
            repeat_end_type="until",
            repeat_until=date(2026, 11, 9),
            repeat_cutoff_on=date(2026, 11, 7),
        )
    )
    repository.insert_exclusion(
        replace_exclusion(USER_ID, 1, date(2026, 11, 5)),
    )
    repository.insert_series(
        make_series(
            series_id=2,
            project_id=archived.id,
            starts_on=TARGET,
            time_of_day=time(9, 0),
        )
    )
    repository.insert_series(
        make_series(
            series_id=3,
            project_id=deleted.id,
            starts_on=TARGET,
            time_of_day=time(9, 0),
        )
    )
    service = make_service(repository)

    page = await service.list(USER_ID, TaskFilters(), limit=50)
    inclusive = await service.list(
        USER_ID,
        TaskFilters(include_archived_projects=True),
        limit=50,
    )

    assert [item.occurrence_on for item in virtual_items(page.items)] == [
        date(2026, 11, 4),
        date(2026, 11, 6),
    ]
    assert [item.occurrence_on for item in virtual_items(inclusive.items)] == [
        date(2026, 11, 4),
        date(2026, 11, 6),
    ]


async def test_list_overdue_includes_persisted_and_unmaterialized_virtual() -> None:
    """Only virtual overdue occurrences without a persisted original date are added."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 1),
            time_of_day=time(9, 0),
        )
    )
    moved = repository.insert_task(
        make_task(
            task_id=1,
            series_id=1,
            original_occurrence_on=date(2026, 11, 3),
            due_date=date(2026, 11, 2),
            due_time=time(10, 0),
            due_at=localize_wall_time(date(2026, 11, 2), time(10, 0), ZoneInfo("UTC")),
        )
    )
    service = make_service(repository)

    page = await service.list(
        USER_ID,
        TaskFilters(date=date(2026, 11, 2), status="overdue"),
        limit=50,
    )

    assert len(page.items) == 2
    virtual = page.items[0]
    persisted = page.items[1]
    assert isinstance(virtual, VirtualTaskDetail)
    assert virtual.occurrence_on == date(2026, 11, 2)
    assert isinstance(persisted, TaskDetail)
    assert persisted.task is moved


async def test_list_recurrence_filters_include_locked_one_off_and_series() -> None:
    """One-off includes detached locked tasks; recurring includes series tasks and virtuals."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(make_series(series_id=1, starts_on=TARGET, time_of_day=time(9, 0)))
    locked = repository.insert_task(
        make_task(
            task_id=1,
            due_date=TARGET,
            due_time=time(11, 0),
            due_at=localize_wall_time(TARGET, time(11, 0), ZoneInfo("UTC")),
            recurrence_locked=True,
        )
    )
    moved = repository.insert_task(
        make_task(
            task_id=2,
            series_id=1,
            original_occurrence_on=date(2026, 11, 5),
            due_date=TARGET,
            due_time=time(10, 0),
            due_at=localize_wall_time(TARGET, time(10, 0), ZoneInfo("UTC")),
        )
    )
    service = make_service(repository)

    one_off = await service.list(
        USER_ID,
        TaskFilters(date=TARGET, recurrence="one_off"),
        limit=50,
    )
    recurring = await service.list(
        USER_ID,
        TaskFilters(date=TARGET, recurrence="recurring"),
        limit=50,
    )

    assert len(one_off.items) == 1
    assert isinstance(one_off.items[0], TaskDetail)
    assert one_off.items[0].task is locked
    assert len(recurring.items) == 2
    assert isinstance(recurring.items[0], VirtualTaskDetail)
    assert isinstance(recurring.items[1], TaskDetail)
    assert recurring.items[1].task is moved


async def test_repeat_period_filter_matches_templates_only() -> None:
    """The repeat-period filter selects virtual occurrences by template period."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=TARGET,
            time_of_day=time(9, 0),
            repeat_period="day",
        )
    )
    repository.insert_series(
        make_series(
            series_id=2,
            starts_on=TARGET,
            time_of_day=time(10, 0),
            repeat_period="week",
        )
    )
    service = make_service(repository)

    page = await service.list(
        USER_ID,
        TaskFilters(date=TARGET, repeat_period=RepeatPeriod.WEEK),
        limit=50,
    )

    virtuals = virtual_items(page.items)
    assert len(virtuals) == 1
    assert virtuals[0].series.id == 2


async def test_list_date_filter_generates_virtual_outside_read_horizon() -> None:
    """An explicit date projects virtuals even outside the 90-day read horizon."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2025, 6, 1),
            time_of_day=time(9, 0),
        )
    )
    service = make_service(repository)

    past = await service.list(USER_ID, TaskFilters(date=date(2025, 6, 2)), limit=50)
    future = await service.list(USER_ID, TaskFilters(date=date(2027, 6, 1)), limit=50)

    past_virtuals = virtual_items(past.items)
    future_virtuals = virtual_items(future.items)
    assert [item.occurrence_on for item in past_virtuals] == [date(2025, 6, 2)]
    assert [item.occurrence_on for item in future_virtuals] == [date(2027, 6, 1)]


async def test_list_without_date_uses_90_day_horizon() -> None:
    """No date projects from today through today plus 90 days without writing rows."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=TODAY,
            time_of_day=time(9, 0),
        )
    )
    service = make_service(repository)

    page = await service.list(USER_ID, TaskFilters(), limit=500)

    virtuals = virtual_items(page.items)
    assert virtuals[0].occurrence_on == TODAY
    assert virtuals[-1].occurrence_on == TODAY + timedelta(days=90)
    assert len(virtuals) == 91
    assert repository.tasks == {}


async def test_list_pages_virtual_occurrences_with_cursor() -> None:
    """Cursor paging walks virtual occurrences without duplicates."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=TODAY,
            time_of_day=time(9, 0),
        )
    )
    service = make_service(repository)

    first = await service.list(USER_ID, TaskFilters(), limit=2)
    second = await service.list(
        USER_ID,
        TaskFilters(),
        limit=2,
        after=first.next_cursor,
    )

    assert first.next_cursor == TaskListCursor(
        due_date=TODAY + timedelta(days=1),
        all_day=False,
        due_time=time(9, 0),
        source="series",
        task_id=None,
        series_id=1,
    )
    assert [item.occurrence_on for item in virtual_items(first.items)] == [
        TODAY,
        TODAY + timedelta(days=1),
    ]
    assert [item.occurrence_on for item in virtual_items(second.items)] == [
        TODAY + timedelta(days=2),
        TODAY + timedelta(days=3),
    ]


async def test_today_progress_counts_virtual_and_persisted() -> None:
    """Today progress adds open virtuals to persisted totals and completions."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(make_series(series_id=1, starts_on=TODAY, time_of_day=time(9, 0)))
    repository.insert_task(
        make_task(
            task_id=1,
            due_date=TODAY,
            due_time=time(10, 0),
            due_at=localize_wall_time(TODAY, time(10, 0), ZoneInfo("UTC")),
            completed_at=fixed_now(),
        )
    )
    repository.insert_task(
        make_task(
            task_id=2,
            due_date=TODAY,
            due_time=time(11, 0),
            due_at=localize_wall_time(TODAY, time(11, 0), ZoneInfo("UTC")),
        )
    )
    repository.insert_task(
        make_task(
            task_id=3,
            series_id=1,
            original_occurrence_on=TODAY - timedelta(days=1),
            due_date=TODAY,
            due_time=time(12, 0),
            due_at=localize_wall_time(TODAY, time(12, 0), ZoneInfo("UTC")),
        )
    )
    service = make_service(repository)

    assert await service.today_progress(USER_ID) == (4, 1)


async def test_repeat_after_count_one_has_no_future_virtuals() -> None:
    """An after-count of one yields only the first occurrence."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=TODAY,
            time_of_day=time(9, 0),
            repeat_end_type="after_count",
            repeat_count=1,
        )
    )
    service = make_service(repository)

    first = await service.list(USER_ID, TaskFilters(date=TODAY), limit=50)
    future = await service.list(
        USER_ID,
        TaskFilters(date=TODAY + timedelta(days=1)),
        limit=50,
    )

    assert [item.occurrence_on for item in virtual_items(first.items)] == [TODAY]
    assert future.items == []


async def test_detail_loads_soft_deleted_template_repeat_for_persisted_task() -> None:
    """Persisted history keeps its repeat rule after the template is soft-deleted."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 1),
            time_of_day=time(9, 0),
            repeat_period="week",
            repeat_interval=2,
            deleted_at=fixed_now(),
        )
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=1,
            original_occurrence_on=date(2026, 11, 1),
            due_date=date(2026, 11, 1),
            due_time=time(9, 0),
            due_at=localize_wall_time(date(2026, 11, 1), time(9, 0), ZoneInfo("UTC")),
            recurrence_locked=True,
        )
    )
    service = make_service(repository)

    detail = await service.get(USER_ID, task.id)

    assert detail.series is not None
    assert detail.repeat == RepeatRule(
        period=RepeatPeriod.WEEK,
        interval=2,
        end=RepeatEnd(RepeatEndType.NEVER),
    )
    assert detail.task.recurrence_locked is True


async def test_detail_virtual_exposes_template_labels_and_reminders() -> None:
    """A virtual detail carries template labels, reminders, and project data."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project(project_id=1))
    label = repository.insert_label(make_label(label_id=1))
    series = repository.insert_series(
        make_series(
            series_id=1,
            project_id=project.id,
            starts_on=TARGET,
            time_of_day=time(9, 0),
        )
    )
    repository.series_labels.add((series.id, label.id))
    reminder = repository.insert_reminder(make_reminder(reminder_id=1, series_id=series.id))
    details = TaskDetails(repository, repository, repository, repository)

    detail = await details.detail_virtual(USER_ID, series, TARGET)

    assert detail.series is series
    assert list(detail.labels) == [label]
    assert list(detail.reminders) == [reminder]
    assert detail.project is project
    assert detail.occurrence_on == TARGET
    assert detail.repeat.period is RepeatPeriod.DAY


async def test_create_skips_before_due_reminder_in_the_past() -> None:
    """A before-due moment that has already passed creates no reminder row."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)

    detail = await service.create(
        USER_ID,
        title="Task",
        description=None,
        priority=Priority.NEITHER,
        due_date=TARGET,
        due_time=time(12, 10),
        all_day=False,
        timezone="UTC",
        deadline_at=None,
        project_id=None,
        label_ids=(),
        reminders_enabled=True,
        reminders=(ReminderInput(kind=ReminderKind.BEFORE_DUE, offset_minutes=30),),
        repeat=None,
    )

    assert isinstance(detail, TaskDetail)
    assert detail.reminders == []
    assert repository.reminders == {}


async def test_create_scheduled_reminder_starts_from_due_date_and_skips_past_slots() -> None:
    """A scheduled reminder takes the first future wall-clock slot."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)

    detail = await service.create(
        USER_ID,
        title="Task",
        description=None,
        priority=Priority.NEITHER,
        due_date=TARGET - timedelta(days=1),
        due_time=time(9, 0),
        all_day=False,
        timezone="UTC",
        deadline_at=None,
        project_id=None,
        label_ids=(),
        reminders_enabled=True,
        reminders=(
            ReminderInput(
                kind=ReminderKind.SCHEDULED,
                interval_days=1,
                time_of_day=time(9, 0),
            ),
        ),
        repeat=None,
    )

    assert isinstance(detail, TaskDetail)
    reminder = detail.reminders[0]
    assert reminder.kind == ReminderKind.SCHEDULED.value
    assert reminder.interval_days == 1
    assert reminder.time_of_day == time(9, 0)
    assert reminder.timezone == "UTC"
    assert reminder.next_run_at == datetime(2026, 11, 5, 9, 0, tzinfo=UTC)


async def test_create_scheduled_reminder_starts_at_next_wall_time_after_now() -> None:
    """A scheduled reminder starts from the next wall-clock slot, not from the due moment."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)

    detail = await service.create(
        USER_ID,
        title="Task",
        description=None,
        priority=Priority.NEITHER,
        due_date=TARGET + timedelta(days=2),
        due_time=time(18, 0),
        all_day=False,
        timezone="UTC",
        deadline_at=None,
        project_id=None,
        label_ids=(),
        reminders_enabled=True,
        reminders=(
            ReminderInput(
                kind=ReminderKind.SCHEDULED,
                interval_days=1,
                time_of_day=time(14, 0),
            ),
        ),
        repeat=None,
    )

    assert isinstance(detail, TaskDetail)
    reminder = detail.reminders[0]
    assert reminder.next_run_at == datetime(2026, 11, 4, 14, 0, tzinfo=UTC)


async def test_create_rejects_invalid_reminder_configuration() -> None:
    """A scheduled reminder without an interval is rejected before writing."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.create(
            USER_ID,
            title="Task",
            description=None,
            priority=Priority.NEITHER,
            due_date=TARGET,
            due_time=time(13, 0),
            all_day=False,
            timezone="UTC",
            deadline_at=None,
            project_id=None,
            label_ids=(),
            reminders_enabled=True,
            reminders=(
                ReminderInput(
                    kind=ReminderKind.SCHEDULED,
                    time_of_day=time(9, 0),
                ),
            ),
            repeat=None,
        )

    assert error.value.code is ErrorCode.BAD_REQUEST
    assert repository.tasks == {}


async def test_create_rejects_aware_reminder_time() -> None:
    """A scheduled reminder wall-clock time must be timezone-naive."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)

    with pytest.raises(BadRequestError):
        await service.create(
            USER_ID,
            title="Task",
            description=None,
            priority=Priority.NEITHER,
            due_date=TARGET,
            due_time=time(13, 0),
            all_day=False,
            timezone="UTC",
            deadline_at=None,
            project_id=None,
            label_ids=(),
            reminders_enabled=True,
            reminders=(
                ReminderInput(
                    kind=ReminderKind.SCHEDULED,
                    interval_days=1,
                    time_of_day=time(9, 0, tzinfo=UTC),
                ),
            ),
            repeat=None,
        )

    assert repository.tasks == {}


async def test_create_task_rejects_archived_project() -> None:
    """A one-off task cannot be created inside an archived project."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project(project_id=1, archived_at=fixed_now()))
    service = make_service(repository)

    with pytest.raises(BadRequestError):
        await service.create(
            USER_ID,
            title="Task",
            description=None,
            priority=Priority.NEITHER,
            due_date=TARGET,
            due_time=time(13, 0),
            all_day=False,
            timezone="UTC",
            deadline_at=None,
            project_id=project.id,
            label_ids=(),
            reminders_enabled=False,
            reminders=(),
            repeat=None,
        )

    assert repository.tasks == {}


@pytest.mark.parametrize(
    "due_date",
    [date(2024, 12, 31), date(2101, 1, 1)],
)
async def test_create_task_rejects_due_date_outside_supported_range(due_date: date) -> None:
    """A direct service create rejects dates outside the shared range."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)

    with pytest.raises(BadRequestError):
        await service.create(
            USER_ID,
            title="Task",
            description=None,
            priority=Priority.NEITHER,
            due_date=due_date,
            due_time=time(9, 0),
            all_day=False,
            timezone="UTC",
            deadline_at=None,
            project_id=None,
            label_ids=(),
            reminders_enabled=False,
            reminders=(),
            repeat=None,
        )

    assert repository.tasks == {}


async def test_get_cross_user_task_raises_not_found() -> None:
    """Another user's task is indistinguishable from a missing task."""
    repository = FakeTaskManagementRepository()
    task = repository.insert_task(make_task(task_id=1, user_id=USER_ID + 1))
    service = make_service(repository)

    with pytest.raises(NotFoundError) as error:
        await service.get(USER_ID, task.id)

    assert error.value.code is ErrorCode.NOT_FOUND

    with pytest.raises(NotFoundError):
        await service.get(USER_ID, 999)


async def test_list_applies_filters_and_archived_project_visibility() -> None:
    """Task listing honors archived project visibility and exact dates."""
    repository = FakeTaskManagementRepository()
    active = repository.insert_project(make_project(project_id=1))
    archived = repository.insert_project(
        make_project(project_id=2, name="Old", archived_at=fixed_now())
    )
    repository.insert_task(
        make_task(
            task_id=1,
            project_id=active.id,
            title="Today",
            due_date=TARGET,
            due_at=localize_wall_time(TARGET, time(13, 0), ZoneInfo("UTC")),
        )
    )
    repository.insert_task(
        make_task(
            task_id=2,
            project_id=archived.id,
            title="Hidden",
            due_date=TARGET,
            due_at=localize_wall_time(TARGET, time(14, 0), ZoneInfo("UTC")),
        )
    )
    service = make_service(repository)

    visible = await service.list(USER_ID, TaskFilters(date=TARGET), limit=50)
    all_projects = await service.list(
        USER_ID,
        TaskFilters(date=TARGET, include_archived_projects=True),
        limit=50,
    )

    assert [cast(TaskDetail, detail).task.title for detail in visible.items] == ["Today"]
    assert [cast(TaskDetail, detail).task.title for detail in all_projects.items] == [
        "Today",
        "Hidden",
    ]


async def test_list_returns_persisted_page_and_cursor() -> None:
    """Return the requested page size and a cursor built from the last kept task."""
    repository = FakeTaskManagementRepository()
    for task_id in (1, 2, 3):
        repository.insert_task(
            make_task(
                task_id=task_id,
                due_date=TARGET,
                due_time=time(12, task_id),
                due_at=localize_wall_time(TARGET, time(12, task_id), ZoneInfo("UTC")),
            )
        )
    service = make_service(repository)

    page = await service.list(USER_ID, TaskFilters(date=TARGET), limit=2)
    last_page = await service.list(
        USER_ID,
        TaskFilters(date=TARGET),
        limit=2,
        after=page.next_cursor,
    )

    assert [cast(TaskDetail, detail).task.id for detail in page.items] == [1, 2]
    assert page.next_cursor == TaskListCursor(
        due_date=TARGET,
        all_day=False,
        due_time=time(12, 2),
        source="task",
        task_id=2,
        series_id=None,
    )
    assert [cast(TaskDetail, detail).task.id for detail in last_page.items] == [3]
    assert last_page.next_cursor is None


async def test_list_uses_batch_related_queries_for_persisted_page() -> None:
    """Enrich a persisted page through one batch query per related collection."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project(project_id=1))
    label = repository.insert_label(make_label(label_id=1))
    for task_id in (1, 2, 3):
        repository.insert_task(
            make_task(
                task_id=task_id,
                project_id=project.id,
                due_date=TARGET,
                due_time=time(12, task_id),
                due_at=localize_wall_time(TARGET, time(12, task_id), ZoneInfo("UTC")),
            )
        )
        repository.task_labels.add((task_id, label.id))
        repository.insert_reminder(make_reminder(task_id=task_id))
    service = make_service(repository)

    page = await service.list(USER_ID, TaskFilters(date=TARGET), limit=50)

    assert [detail.project for detail in page.items] == [project, project, project]
    assert [detail.labels for detail in page.items] == [[label], [label], [label]]
    assert all(len(detail.reminders) == 1 for detail in page.items)
    assert [name for name, _ in repository.batch_calls] == [
        "list_task_labels_for_tasks",
        "list_task_reminders_for_tasks",
        "get_projects_by_ids",
    ]
    assert repository.batch_calls[0][1] == (1, 2, 3)
    assert repository.batch_calls[1][1] == (1, 2, 3)
    assert repository.batch_calls[2][1] == (1,)


async def test_list_empty_page_skips_related_batch_queries() -> None:
    """An empty page skips every related-data batch query."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)

    page = await service.list(USER_ID, TaskFilters(date=TARGET), limit=50)

    assert page.items == []
    assert repository.batch_calls == []
    assert repository.series_batch_calls == []


async def test_complete_sets_timestamp_and_cancels_deliveries() -> None:
    """Completing a task cancels pending deliveries and clears reminder slots."""
    repository = FakeTaskManagementRepository()
    task = repository.insert_task(
        make_task(
            task_id=1,
            title="Task",
            due_date=TARGET,
            due_time=time(13, 0),
            due_at=localize_wall_time(TARGET, time(13, 0), ZoneInfo("UTC")),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            next_run_at=fixed_now() + timedelta(minutes=30),
        )
    )
    delivery = repository.insert_delivery(
        make_delivery(
            delivery_id=1,
            reminder_id=reminder.id,
            scheduled_for=fixed_now() + timedelta(minutes=30),
        )
    )
    service = make_service(repository)

    detail = await service.complete(USER_ID, task.id)

    assert detail.task.completed_at == fixed_now()
    assert detail.task.updated_at == fixed_now()
    assert reminder.next_run_at is None
    assert delivery.status == "cancelled"
    assert delivery.locked_at is None
    assert task.id in repository.saved_tasks


async def test_today_progress_uses_local_day_bounds_and_completed_state() -> None:
    """Today progress uses the user's local day and completion timestamps."""
    repository = FakeTaskManagementRepository()
    repository.user_timezones[USER_ID] = "Europe/Berlin"
    repository.insert_task(
        make_task(
            task_id=1,
            due_at=datetime(2026, 11, 3, 23, 0, tzinfo=UTC),
            due_date=date(2026, 11, 4),
            completed_at=datetime(2026, 11, 3, 12, 0, tzinfo=UTC),
        )
    )
    repository.insert_task(
        make_task(
            task_id=2,
            due_at=datetime(2026, 11, 4, 22, 59, tzinfo=UTC),
            due_date=date(2026, 11, 4),
        )
    )
    repository.insert_task(
        make_task(
            task_id=3,
            due_at=datetime(2026, 11, 4, 23, 0, tzinfo=UTC),
            due_date=date(2026, 11, 5),
        )
    )
    repository.insert_task(
        make_task(
            task_id=4,
            due_at=datetime(2026, 11, 4, 12, 0, tzinfo=UTC),
            due_date=date(2026, 11, 4),
            deleted_at=datetime(2026, 11, 4, 13, 0, tzinfo=UTC),
        )
    )
    service = make_service(repository)

    assert await service.today_progress(USER_ID) == (2, 1)


async def test_today_progress_defaults_to_utc_when_timezone_unset() -> None:
    """An unset user timezone falls back to UTC day bounds."""
    repository = FakeTaskManagementRepository()
    repository.insert_task(
        make_task(
            task_id=1,
            due_at=datetime(2026, 11, 4, 0, 0, tzinfo=UTC),
            due_date=date(2026, 11, 4),
            completed_at=datetime(2026, 11, 4, 8, 0, tzinfo=UTC),
        )
    )
    repository.insert_task(
        make_task(
            task_id=2,
            due_at=datetime(2026, 11, 4, 23, 59, tzinfo=UTC),
            due_date=date(2026, 11, 4),
        )
    )
    repository.insert_task(
        make_task(
            task_id=3,
            due_at=datetime(2026, 11, 5, 0, 0, tzinfo=UTC),
            due_date=date(2026, 11, 5),
        )
    )
    service = make_service(repository)

    assert await service.today_progress(USER_ID) == (2, 1)


async def test_today_progress_rejects_invalid_user_timezone() -> None:
    """An invalid stored timezone is a bad request."""
    repository = FakeTaskManagementRepository()
    repository.user_timezones[USER_ID] = "Invalid/Zone"
    service = make_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.today_progress(USER_ID)

    assert error.value.code is ErrorCode.BAD_REQUEST


@pytest.mark.parametrize(
    ("timezone_name", "clock", "due_at", "due_date"),
    [
        (
            "Europe/Berlin",
            datetime(2026, 11, 5, 23, 30, tzinfo=UTC),
            datetime(2026, 11, 5, 23, 30, tzinfo=UTC),
            date(2026, 11, 6),
        ),
        (
            "America/New_York",
            datetime(2026, 11, 5, 3, 0, tzinfo=UTC),
            datetime(2026, 11, 4, 23, 0, tzinfo=UTC),
            date(2026, 11, 4),
        ),
    ],
)
async def test_today_progress_uses_local_date_near_utc_midnight(
    timezone_name: str,
    clock: datetime,
    due_at: datetime,
    due_date: date,
) -> None:
    """The user's local date, not the UTC date, selects today's tasks."""
    repository = FakeTaskManagementRepository()
    repository.user_timezones[USER_ID] = timezone_name
    repository.insert_task(make_task(task_id=1, due_at=due_at, due_date=due_date))
    service = make_service(repository, clock=lambda: clock)

    assert await service.today_progress(USER_ID) == (1, 0)


async def test_list_overdue_uses_service_clock_not_wall_clock() -> None:
    """Overdue filtering uses the injected clock for persisted and virtual items."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(series_id=1, starts_on=date(2026, 11, 5), time_of_day=time(9, 0))
    )
    repository.insert_task(
        make_task(
            task_id=1,
            due_date=date(2026, 11, 5),
            due_time=time(10, 0),
            due_at=localize_wall_time(date(2026, 11, 5), time(10, 0), ZoneInfo("UTC")),
        )
    )
    service = make_service(repository)

    page = await service.list(
        USER_ID,
        TaskFilters(date=date(2026, 11, 5), status="overdue"),
        limit=50,
    )

    assert page.items == []


async def test_list_virtual_projection_reads_template_related_data_once() -> None:
    """Virtual projection does not query labels, reminders, or project per date."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project(project_id=1))
    label = repository.insert_label(make_label(label_id=1))
    series = repository.insert_series(
        make_series(
            series_id=1,
            project_id=project.id,
            starts_on=TODAY,
            time_of_day=time(9, 0),
        )
    )
    repository.series_labels.add((series.id, label.id))
    repository.insert_reminder(make_reminder(reminder_id=1, series_id=series.id))
    service = make_service(repository)

    page = await service.list(USER_ID, TaskFilters(), limit=1)

    assert len(page.items) == 1
    assert isinstance(page.items[0], VirtualTaskDetail)
    assert repository.series_label_reads == [series.id]
    assert repository.series_reminder_reads == [series.id]
    assert len(repository.project_read_ids) <= 2


async def test_list_skips_series_with_invalid_stored_timezone() -> None:
    """A corrupt stored series timezone hides that series instead of failing the list."""
    repository = FakeTaskManagementRepository()
    repository.insert_series(
        make_series(
            series_id=1,
            starts_on=TARGET,
            time_of_day=time(9, 0),
            timezone="Mars/Olympus",
        )
    )
    service = make_service(repository)

    page = await service.list(USER_ID, TaskFilters(date=TARGET), limit=50)

    assert page.items == []


def replace_exclusion(
    user_id: int,
    series_id: int,
    occurrence_on: date,
) -> TaskSeriesExclusion:
    """Build one exclusion row for the fake repository."""
    return TaskSeriesExclusion(
        user_id=user_id,
        series_id=series_id,
        occurrence_on=occurrence_on,
    )


async def test_complete_materialized_series_occurrence_cancels_deliveries() -> None:
    """Completing a materialized occurrence stamps it and cancels its deliveries."""
    from backend.application.task_management.occurrence_materializer import (
        OccurrenceMaterializer,
    )

    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=TARGET,
            time_of_day=time(13, 0),
            timezone="UTC",
            materialized_through=fixed_now(),
            reminders_enabled=True,
        )
    )
    materializer = OccurrenceMaterializer(repository, repository, repository, repository)
    occurrence = await materializer.materialize_occurrence(
        USER_ID,
        series.id,
        TARGET,
        completed=False,
        reminder_mode="none",
        now=fixed_now(),
    )
    reminder = repository.insert_reminder(
        make_reminder(
            reminder_id=99,
            task_id=occurrence.id,
            next_run_at=fixed_now() + timedelta(minutes=30),
        )
    )
    delivery = repository.insert_delivery(
        make_delivery(
            delivery_id=99,
            reminder_id=reminder.id,
            scheduled_for=fixed_now() + timedelta(minutes=30),
        )
    )
    service = make_service(repository)

    detail = await service.complete(USER_ID, occurrence.id)

    assert detail.task.completed_at == fixed_now()
    assert occurrence.original_occurrence_on == TARGET
    assert reminder.next_run_at is None
    assert delivery.status == "cancelled"
    assert len(repository.tasks) == 1


class RecordingMaterializer:
    """Occurrence materializer double that records delegated completion calls."""

    def __init__(self, inner: OccurrenceMaterializer) -> None:
        """Wrap a real materializer and keep call arguments for assertions."""
        self._inner = inner
        self.calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    async def materialize_occurrence(self, *args: object, **kwargs: object) -> object:
        """Record the delegation and forward to the real materializer."""
        self.calls.append((args, kwargs))
        return await self._inner.materialize_occurrence(*args, **kwargs)  # type: ignore[arg-type]


async def test_this_task_content_updates_only_selected_task_and_records_overrides() -> None:
    """A this-task content edit leaves the template and siblings untouched."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            description="Template",
        )
    )
    selected = make_occurrence(repository, series, date(2026, 11, 20))
    sibling = make_occurrence(repository, series, date(2026, 11, 21))
    service = make_mutation_service(repository)

    detail = await service.update(
        USER_ID,
        selected.id,
        scope=EditScope.THIS,
        title="Custom",
        description="Local only",
        now=fixed_now(),
    )

    assert detail.task.title == "Custom"
    assert detail.task.description == "Local only"
    assert selected.updated_at == fixed_now()
    assert selected.overridden_fields == ["title", "description"]
    assert sibling.title == series.title
    assert sibling.description == series.description
    assert series.title == "Daily"
    assert series.description == "Template"


async def test_this_task_null_override_survives_all_tasks() -> None:
    """An explicitly cleared description stays local after an all-task edit."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    selected = make_occurrence(repository, series, date(2026, 11, 20))
    sibling = make_occurrence(repository, series, date(2026, 11, 21))
    service = make_mutation_service(repository)

    await service.update(
        USER_ID,
        selected.id,
        scope=EditScope.THIS,
        description=None,
        now=fixed_now(),
    )
    await service.update(
        USER_ID,
        selected.id,
        scope=EditScope.ALL,
        description="All description",
        now=fixed_now(),
    )

    assert selected.description is None
    assert "description" in selected.overridden_fields
    assert sibling.description == "All description"
    assert series.description == "All description"


@pytest.mark.parametrize(
    "field",
    ["title", "description", "priority", "label_ids", "reminders_enabled", "reminders"],
)
async def test_all_tasks_skips_each_overridden_content_field(field: str) -> None:
    """Every content field obeys its own per-task override skip."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            reminders_enabled=False,
        )
    )
    selected = make_occurrence(
        repository,
        series,
        date(2026, 11, 20),
        overridden_fields=[field],
    )
    sibling = make_occurrence(repository, series, date(2026, 11, 21))
    service = make_mutation_service(repository)
    changes: dict[str, Any] = {}

    if field == "title":
        selected.title = "Local title"
        changes["title"] = "All title"
        expected_selected: object = "Local title"
        expected_sibling: object = "All title"
    elif field == "description":
        selected.description = "Local description"
        changes["description"] = "All description"
        expected_selected = "Local description"
        expected_sibling = "All description"
    elif field == "priority":
        selected.priority = Priority.URGENT_IMPORTANT.value
        changes["priority"] = Priority.NEITHER
        expected_selected = Priority.URGENT_IMPORTANT.value
        expected_sibling = Priority.NEITHER.value
    elif field == "label_ids":
        local_label = repository.insert_label(make_label(label_id=1, name="Local"))
        all_label = repository.insert_label(make_label(label_id=2, name="All"))
        repository.series_labels.add((series.id, local_label.id))
        repository.task_labels.add((selected.id, local_label.id))
        repository.task_labels.add((sibling.id, local_label.id))
        changes["label_ids"] = (all_label.id,)
        expected_selected = [local_label]
        expected_sibling = [all_label]
    elif field == "reminders_enabled":
        selected.reminders_enabled = False
        changes["reminders_enabled"] = True
        expected_selected = False
        expected_sibling = True
    else:
        series.reminders_enabled = True
        selected.reminders_enabled = True
        sibling.reminders_enabled = True
        repository.insert_reminder(make_reminder(series_id=series.id, offset_minutes=30))
        local_reminder = repository.insert_reminder(
            make_reminder(task_id=selected.id, offset_minutes=5)
        )
        repository.insert_reminder(make_reminder(task_id=sibling.id, offset_minutes=5))
        changes["reminders"] = (ReminderInput(ReminderKind.BEFORE_DUE, offset_minutes=45),)
        expected_selected = [local_reminder]
        expected_sibling = 45

    await service.update(
        USER_ID,
        selected.id,
        scope=EditScope.ALL,
        now=fixed_now(),
        **changes,
    )

    if field == "label_ids":
        assert await repository.list_task_labels(USER_ID, selected.id) == expected_selected
        assert await repository.list_task_labels(USER_ID, sibling.id) == expected_sibling
        assert await repository.list_series_labels(USER_ID, series.id) == expected_sibling
    elif field == "reminders":
        selected_reminders = await repository.list_task_reminders(USER_ID, selected.id)
        sibling_reminders = await repository.list_task_reminders(USER_ID, sibling.id)
        template_reminders = await repository.list_series_reminders(USER_ID, series.id)
        assert [reminder.offset_minutes for reminder in selected_reminders] == [5]
        assert [reminder.offset_minutes for reminder in sibling_reminders] == [45]
        assert [reminder.offset_minutes for reminder in template_reminders] == [45]
    else:
        attribute = field
        assert getattr(selected, attribute) == expected_selected
        assert getattr(sibling, attribute) == expected_sibling
        assert getattr(series, attribute) == expected_sibling
    assert selected.overridden_fields == [field]


async def test_all_tasks_updates_completed_and_overdue_content_but_preserves_dates() -> None:
    """All-task content reaches completed and overdue rows without moving them."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 1),
            time_of_day=time(9, 0),
            timezone="Europe/Berlin",
        )
    )
    completed = make_occurrence(
        repository,
        series,
        date(2026, 11, 1),
        completed_at=fixed_now() - timedelta(days=2),
    )
    overdue = make_occurrence(repository, series, date(2026, 11, 2))
    completed_before = (
        completed.completed_at,
        completed.due_date,
        completed.due_time,
        completed.due_at,
        completed.timezone,
    )
    overdue_before = (overdue.due_date, overdue.due_time, overdue.due_at, overdue.timezone)
    service = make_mutation_service(repository)

    await service.update(
        USER_ID,
        overdue.id,
        scope=EditScope.ALL,
        title="Renamed",
        now=fixed_now(),
    )

    assert completed.title == "Renamed"
    assert overdue.title == "Renamed"
    assert series.title == "Renamed"
    assert (
        completed.completed_at,
        completed.due_date,
        completed.due_time,
        completed.due_at,
        completed.timezone,
    ) == completed_before
    assert (overdue.due_date, overdue.due_time, overdue.due_at, overdue.timezone) == overdue_before


async def test_this_task_rejects_repeat_project_and_timezone() -> None:
    """A this-task edit refuses series-only fields with exact messages."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    selected = make_occurrence(repository, series, date(2026, 11, 20))
    service = make_mutation_service(repository)

    for kwargs, message in (
        ({"repeat": daily_repeat()}, "Recurrence can only be changed for all tasks"),
        ({"project_id": None}, "Project can only be changed for all tasks"),
        ({"timezone": "UTC"}, "Timezone can only be changed for all tasks"),
    ):
        with pytest.raises(BadRequestError) as error:
            await service.update(
                USER_ID,
                selected.id,
                scope=EditScope.THIS,
                now=fixed_now(),
                **kwargs,
            )
        assert error.value.message == message


async def test_this_task_rejects_deadline_on_recurring() -> None:
    """A recurring occurrence cannot carry a deadline."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    selected = make_occurrence(repository, series, date(2026, 11, 20))
    service = make_mutation_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.update(
            USER_ID,
            selected.id,
            scope=EditScope.THIS,
            deadline_at=fixed_now() + timedelta(days=1),
            now=fixed_now(),
        )

    assert error.value.message == "Recurring tasks do not accept a deadline"


async def test_all_tasks_schedule_changes_future_virtuals_only() -> None:
    """All-task schedule edits move the template and reset the watermark only."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 1),
            time_of_day=time(9, 0),
            timezone="UTC",
            materialized_through=fixed_now() - timedelta(days=3),
        )
    )
    task = make_occurrence(repository, series, date(2026, 11, 1))
    original_due = (task.due_date, task.due_time, task.due_at, task.timezone)
    service = make_mutation_service(repository)

    await service.update(
        USER_ID,
        task.id,
        scope=EditScope.ALL,
        due_date=date(2026, 11, 20),
        due_time=time(10, 30),
        timezone="Europe/Berlin",
        now=fixed_now(),
    )

    assert series.starts_on == date(2026, 11, 20)
    assert series.time_of_day == time(10, 30)
    assert series.timezone == "Europe/Berlin"
    assert series.materialized_through == fixed_now()
    assert (task.due_date, task.due_time, task.due_at, task.timezone) == original_due


async def test_all_tasks_project_changes_all_tasks_and_template() -> None:
    """An all-task project edit moves the template and every instance."""
    repository = FakeTaskManagementRepository()
    first = repository.insert_project(make_project(project_id=1, name="First"))
    second = repository.insert_project(make_project(project_id=2, name="Second"))
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            project_id=first.id,
        )
    )
    task = make_occurrence(repository, series, date(2026, 11, 20))
    service = make_mutation_service(repository)

    await service.update(
        USER_ID,
        task.id,
        scope=EditScope.ALL,
        project_id=second.id,
        now=fixed_now(),
    )

    assert series.project_id == second.id
    assert task.project_id == second.id


async def test_all_tasks_project_response_uses_fresh_selected_task() -> None:
    """An all-task project edit returns the new project even when the identity map is stale."""
    repository = FakeTaskManagementRepository()
    repository.simulate_stale_project_response = True
    first = repository.insert_project(make_project(project_id=1, name="First"))
    second = repository.insert_project(make_project(project_id=2, name="Second"))
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            project_id=first.id,
        )
    )
    task = make_occurrence(repository, series, date(2026, 11, 20))
    service = make_mutation_service(repository)

    detail = await service.update(
        USER_ID,
        task.id,
        scope=EditScope.ALL,
        project_id=second.id,
        now=fixed_now(),
    )

    assert detail.task.project_id == second.id
    assert repository.tasks[task.id].project_id == second.id


async def test_stop_repeating_detaches_all_and_locks() -> None:
    """An all-task repeat=null detaches history, locks it, and deletes the template."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    open_task = make_occurrence(repository, series, date(2026, 11, 20))
    completed_task = make_occurrence(
        repository,
        series,
        date(2026, 11, 21),
        completed_at=fixed_now() - timedelta(days=1),
    )
    service = make_mutation_service(repository)

    detail = await service.update(
        USER_ID,
        open_task.id,
        scope=EditScope.ALL,
        repeat=None,
        title="Stopped",
        now=fixed_now(),
    )

    for task in (open_task, completed_task):
        assert task.series_id is None
        assert task.original_occurrence_on is None
        assert task.overridden_fields == []
        assert task.recurrence_locked is True
    assert open_task.title == "Stopped"
    assert series.deleted_at == fixed_now()
    assert detail.task.series_id is None
    assert detail.repeat is None


async def test_one_off_to_recurring_attaches_first_occurrence() -> None:
    """A repeat rule converts a one-off into a series without losing completion."""
    repository = FakeTaskManagementRepository()
    completed_at = fixed_now() - timedelta(days=1)
    task = repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            due_date=date(2026, 11, 20),
            due_time=time(9, 0),
            due_at=localize_wall_time(
                date(2026, 11, 20),
                time(9, 0),
                ZoneInfo("UTC"),
            ),
            completed_at=completed_at,
        )
    )
    service = make_mutation_service(repository)

    detail = await service.update(
        USER_ID,
        task.id,
        repeat=daily_repeat(),
        now=fixed_now(),
    )

    series = repository.series[task.series_id]
    assert len(repository.series) == 1
    assert task.series_id is not None
    assert task.original_occurrence_on == date(2026, 11, 20)
    assert task.overridden_fields == []
    assert task.completed_at == completed_at
    assert series.materialized_through == fixed_now()
    assert detail.repeat == daily_repeat()
    assert detail.task.completed_at == completed_at


async def test_one_off_to_recurring_marks_instance_reminders_single_shot() -> None:
    """Converted occurrence reminders are single-shot before the series attaches."""
    repository = FakeTaskManagementRepository()
    task = repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            due_date=date(2026, 11, 20),
            due_time=time(9, 0),
            due_at=localize_wall_time(
                date(2026, 11, 20),
                time(9, 0),
                ZoneInfo("UTC"),
            ),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            next_run_at=fixed_now() + timedelta(minutes=30),
        )
    )
    service = make_mutation_service(repository)

    await service.update(USER_ID, task.id, repeat=daily_repeat(), now=fixed_now())

    reminders = await repository.list_task_reminders(USER_ID, task.id)
    assert len(reminders) == 1
    assert reminders[0].offset_minutes == reminder.offset_minutes
    assert reminders[0].single_shot is True
    assert task.series_id is not None


async def test_locked_task_cannot_become_recurring() -> None:
    """A detached locked task rejects a new repeat rule with the exact message."""
    repository = FakeTaskManagementRepository()
    task = repository.insert_task(make_task(task_id=1, user_id=USER_ID, recurrence_locked=True))
    service = make_mutation_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.update(USER_ID, task.id, repeat=daily_repeat(), now=fixed_now())

    assert error.value.message == "This task cannot be made recurring again"


async def test_one_off_to_recurring_rejects_remaining_deadline() -> None:
    """A one-off with a deadline cannot become recurring until it is cleared."""
    repository = FakeTaskManagementRepository()
    task = repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            deadline_at=fixed_now() + timedelta(days=2),
        )
    )
    service = make_mutation_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.update(USER_ID, task.id, repeat=daily_repeat(), now=fixed_now())

    assert error.value.message == "Recurring tasks do not accept a deadline"


async def test_uncomplete_does_not_recreate_soft_deleted_series() -> None:
    """Reopening a historical series task never creates a replacement template."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            deleted_at=fixed_now() - timedelta(days=1),
        )
    )
    task = make_occurrence(
        repository,
        series,
        date(2026, 11, 20),
        completed_at=fixed_now() - timedelta(days=1),
    )
    service = make_mutation_service(repository)

    detail = await service.uncomplete(USER_ID, task.id, now=fixed_now())

    assert detail.task.completed_at is None
    assert detail.task.updated_at == fixed_now()
    assert len(repository.series) == 1
    assert repository.series[series.id].deleted_at is not None


async def test_locked_task_stays_one_off_after_uncomplete() -> None:
    """A detached locked task reopens without reviving recurrence."""
    repository = FakeTaskManagementRepository()
    task = repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            due_date=date(2026, 11, 20),
            due_time=time(9, 0),
            due_at=localize_wall_time(
                date(2026, 11, 20),
                time(9, 0),
                ZoneInfo("UTC"),
            ),
            recurrence_locked=True,
            completed_at=fixed_now() - timedelta(days=1),
        )
    )
    service = make_mutation_service(repository)

    detail = await service.uncomplete(USER_ID, task.id, now=fixed_now())

    assert detail.task.series_id is None
    assert detail.task.recurrence_locked is True
    assert repository.series == {}


async def test_complete_open_persisted_row_sets_completed_at() -> None:
    """Completion delegates an open series row to the materializer and is idempotent."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    task = make_occurrence(repository, series, date(2026, 11, 20))
    recording = RecordingMaterializer(
        OccurrenceMaterializer(repository, repository, repository, repository)
    )
    times = iter([fixed_now(), fixed_now() + timedelta(hours=2)])
    service = make_service(
        repository,
        clock=lambda: next(times),
        materializer=cast(OccurrenceMaterializer, recording),
    )

    first = await service.complete(USER_ID, task.id)
    second = await service.complete(USER_ID, task.id)

    assert first.task.completed_at == fixed_now()
    assert second.task.completed_at == fixed_now()
    assert len(recording.calls) == 2
    assert recording.calls[0][1]["completed"] is True
