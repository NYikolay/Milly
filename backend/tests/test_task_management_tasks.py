from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_references import TaskReferences
from backend.application.task_management.tasks import (
    TaskFilters,
    TaskListCursor,
    TaskService,
)
from backend.core.errors import BadRequestError, ErrorCode
from backend.domain.entities import TaskSeriesExclusion
from backend.domain.enums import Priority, ReminderKind, RepeatEndType, RepeatPeriod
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
) -> SeriesService:
    """Build the real series service over the fake repository ports."""
    references = make_references(repository)
    return SeriesService(
        repository,
        repository,
        repository,
        references,
        repository,
        clock=fixed_now,
    )


def make_service(
    repository: FakeTaskManagementRepository,
    *,
    clock: Callable[[], datetime] = fixed_now,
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
        clock=clock,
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
