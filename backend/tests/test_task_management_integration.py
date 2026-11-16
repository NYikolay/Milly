from __future__ import annotations

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from backend.application.task_management.occurrence_catalog import OccurrenceCatalog
from backend.application.task_management.occurrence_materializer import (
    OccurrenceMaterializer,
)
from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_mutations import TaskMutationService
from backend.application.task_management.task_occurrences import TaskOccurrenceService
from backend.application.task_management.task_references import TaskReferences
from backend.application.task_management.tasks import TaskFilters, TaskService
from backend.domain.entities import Task
from backend.domain.enums import (
    DeletionScope,
    EditScope,
    Priority,
    RepeatEndType,
    RepeatPeriod,
)
from backend.domain.task_management.models import (
    RepeatEnd,
    RepeatRule,
    TaskDetail,
    VirtualTaskDetail,
)
from backend.domain.task_management.policies import localize_wall_time
from tests.task_management_fakes import FakeTaskManagementRepository, fixed_now

USER_ID = 7
TODAY = fixed_now().date()
START = date(2026, 11, 4)
LATER_NOW = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)


def daily_rule(interval: int = 1) -> RepeatRule:
    """Build a never-ending daily repeat rule."""
    return RepeatRule(
        period=RepeatPeriod.DAY,
        interval=interval,
        end=RepeatEnd(type=RepeatEndType.NEVER),
    )


def make_series_service(repository: FakeTaskManagementRepository) -> SeriesService:
    """Build the real series service over the shared fake repository."""
    references = TaskReferences(repository, repository, repository)
    return SeriesService(
        repository,
        repository,
        repository,
        references,
        repository,
        clock=fixed_now,
    )


def make_services(
    repository: FakeTaskManagementRepository,
) -> tuple[SeriesService, TaskService]:
    """Build the real series and task services over the shared fake repository."""
    references = TaskReferences(repository, repository, repository)
    details = TaskDetails(repository, repository, repository, repository)
    series = make_series_service(repository)
    tasks = TaskService(
        repository,
        repository,
        repository,
        references,
        details,
        repository,
        series_repository=repository,
        series_service=series,
        clock=fixed_now,
    )
    return series, tasks


def make_lazy_services(
    repository: FakeTaskManagementRepository,
) -> tuple[SeriesService, TaskService, TaskOccurrenceService, OccurrenceMaterializer]:
    """Build the complete lazy service graph over the shared fake repository."""
    references = TaskReferences(repository, repository, repository)
    details = TaskDetails(repository, repository, repository, repository)
    materializer = OccurrenceMaterializer(repository, repository, repository, repository)
    catalog = OccurrenceCatalog(repository, repository, repository, details)
    series = make_series_service(repository)
    tasks = TaskService(
        repository,
        repository,
        repository,
        references,
        details,
        repository,
        series_repository=repository,
        series_service=series,
        occurrence_materializer=materializer,
        occurrence_catalog=catalog,
        clock=fixed_now,
    )
    mutations = TaskMutationService(
        repository,
        repository,
        repository,
        references,
        details,
        series,
        repository,
        clock=fixed_now,
    )
    occurrences = TaskOccurrenceService(
        repository,
        repository,
        materializer,
        mutations,
        series,
        catalog,
        details,
        clock=fixed_now,
    )
    return series, tasks, occurrences, materializer


async def test_integration_create_recurring_list_virtual_complete() -> None:
    """Create a recurring task, list its virtual occurrence, then complete it once."""
    repository = FakeTaskManagementRepository()
    _series_service, task_service = make_services(repository)

    created = await task_service.create(
        USER_ID,
        title="Water plants",
        description=None,
        priority=Priority.NEITHER,
        due_date=TODAY,
        due_time=time(9, 0),
        all_day=False,
        timezone="UTC",
        deadline_at=None,
        project_id=None,
        label_ids=(),
        reminders_enabled=False,
        reminders=(),
        repeat=daily_rule(2),
    )

    assert isinstance(created, VirtualTaskDetail)
    listed = await task_service.list(USER_ID, TaskFilters(date=TODAY), limit=50)
    assert len(listed.items) == 1
    virtual = listed.items[0]
    assert isinstance(virtual, VirtualTaskDetail)
    assert virtual.occurrence_on == TODAY
    assert repository.tasks == {}

    materialized, _inserted = await repository.add_task_occurrence(
        Task(
            user_id=USER_ID,
            series_id=virtual.series.id,
            title=virtual.series.title,
            description=virtual.series.description,
            priority=virtual.series.priority,
            due_at=virtual.due_at,
            due_date=virtual.occurrence_on,
            due_time=virtual.series.time_of_day,
            all_day=virtual.series.all_day,
            timezone=virtual.series.timezone,
            original_occurrence_on=virtual.occurrence_on,
            reminders_enabled=virtual.series.reminders_enabled,
        )
    )
    completed = await task_service.complete(USER_ID, materialized.id)

    assert isinstance(completed, TaskDetail)
    assert completed.task.completed_at == fixed_now()
    assert completed.repeat == daily_rule(2)
    again = await task_service.list(USER_ID, TaskFilters(date=TODAY), limit=50)
    assert len(again.items) == 1
    assert isinstance(again.items[0], TaskDetail)
    assert again.items[0].task.original_occurrence_on == TODAY


async def test_integration_today_progress_counts_open_virtual_occurrence() -> None:
    """Today progress includes an open virtual occurrence but no closed virtuals."""
    repository = FakeTaskManagementRepository()
    _series_service, task_service = make_services(repository)
    await task_service.create(
        USER_ID,
        title="Stretch",
        description=None,
        priority=Priority.NEITHER,
        due_date=TODAY,
        due_time=time(9, 0),
        all_day=False,
        timezone="UTC",
        deadline_at=None,
        project_id=None,
        label_ids=(),
        reminders_enabled=False,
        reminders=(),
        repeat=daily_rule(),
    )
    repository.insert_task(
        Task(
            user_id=USER_ID,
            title="Persisted",
            due_at=localize_wall_time(TODAY, time(10, 0), ZoneInfo("UTC")),
            due_date=TODAY,
            due_time=time(10, 0),
            completed_at=fixed_now(),
        )
    )

    assert await task_service.today_progress(USER_ID) == (2, 1)


async def test_end_to_end_lazy_lifecycle() -> None:
    """Exercise create, virtual list, overrides, completion, jobs, and stop repeating."""
    repository = FakeTaskManagementRepository()
    series_service, task_service, occurrences, materializer = make_lazy_services(repository)

    created = await task_service.create(
        USER_ID,
        title="Report",
        description=None,
        priority=Priority.NEITHER,
        due_date=START,
        due_time=time(9, 0),
        all_day=False,
        timezone="UTC",
        deadline_at=None,
        project_id=None,
        label_ids=(),
        reminders_enabled=False,
        reminders=(),
        repeat=daily_rule(2),
    )
    assert isinstance(created, VirtualTaskDetail)
    series = created.series

    listed = await task_service.list(USER_ID, TaskFilters(date=START), limit=50)
    assert [item.occurrence_on for item in listed.items if isinstance(item, VirtualTaskDetail)] == [
        START
    ]
    assert repository.tasks == {}

    moved = await occurrences.update(
        USER_ID,
        series.id,
        START,
        scope=EditScope.THIS,
        title="Moved report",
        due_date=date(2026, 11, 6),
    )
    assert moved.task.original_occurrence_on == START
    assert moved.task.due_date == date(2026, 11, 6)
    assert moved.task.title == "Moved report"
    assert {"title", "due_date"} <= set(moved.task.overridden_fields)

    duplicate_date = await task_service.list(
        USER_ID,
        TaskFilters(date=date(2026, 11, 6)),
        limit=50,
    )
    assert len(duplicate_date.items) == 2
    assert any(
        isinstance(item, TaskDetail) and item.task.original_occurrence_on == START
        for item in duplicate_date.items
    )
    assert any(
        isinstance(item, VirtualTaskDetail) and item.occurrence_on == date(2026, 11, 6)
        for item in duplicate_date.items
    )

    await occurrences.materialize(USER_ID, series.id, date(2026, 11, 8))
    all_tasks = await occurrences.update(
        USER_ID,
        series.id,
        date(2026, 11, 8),
        scope=EditScope.ALL,
        title="Team report",
    )
    assert all_tasks.task.title == "Team report"
    moved_after_all = await repository.get_task_by_series_occurrence(USER_ID, series.id, START)
    assert moved_after_all is not None
    assert moved_after_all.title == "Moved report"

    completed = await occurrences.complete(USER_ID, series.id, date(2026, 11, 8))
    assert completed.task.completed_at is not None

    series.materialized_through = datetime(2026, 11, 1, tzinfo=UTC)
    created_by_job = await materializer.materialize_outdated_series(
        USER_ID,
        series.id,
        LATER_NOW,
    )
    assert created_by_job >= 1
    overdue = await repository.get_task_by_series_occurrence(
        USER_ID,
        series.id,
        date(2026, 11, 10),
    )
    assert overdue is not None
    assert overdue.completed_at is None

    await occurrences.delete(
        USER_ID,
        series.id,
        date(2026, 11, 10),
        scope=DeletionScope.THIS,
    )
    assert (
        await repository.get_task_by_series_occurrence(USER_ID, series.id, date(2026, 11, 10))
        is None
    )
    assert await repository.has_exclusion(USER_ID, series.id, date(2026, 11, 10))

    await occurrences.delete(
        USER_ID,
        series.id,
        date(2026, 11, 14),
        scope=DeletionScope.THIS_AND_FOLLOWING,
    )
    assert series.repeat_cutoff_on == date(2026, 11, 14)
    after_cutoff = await task_service.list(
        USER_ID,
        TaskFilters(date=date(2026, 11, 14)),
        limit=50,
    )
    assert after_cutoff.items == []

    stopped = await occurrences.update(
        USER_ID,
        series.id,
        date(2026, 11, 12),
        scope=EditScope.ALL,
        repeat=None,
    )
    assert stopped.task.series_id is None
    assert stopped.task.original_occurrence_on is None
    assert stopped.task.recurrence_locked is True
    stopped_series = await repository.get_series(USER_ID, series.id)
    assert stopped_series is None or stopped_series.deleted_at is not None
    remaining = await task_service.list(USER_ID, TaskFilters(), limit=50)
    assert all(
        not isinstance(item, VirtualTaskDetail) or item.series.id != series.id
        for item in remaining.items
    )


async def test_integration_moved_20_11_to_14_11_scenario() -> None:
    """Moving 20.11 onto 14.11 preserves both identities and delete scope."""
    repository = FakeTaskManagementRepository()
    start = date(2026, 11, 1)
    _series_service, task_service, occurrences, _materializer = make_lazy_services(repository)
    created = await task_service.create(
        USER_ID,
        title="Daily",
        description=None,
        priority=Priority.NEITHER,
        due_date=start,
        due_time=time(9, 0),
        all_day=False,
        timezone="UTC",
        deadline_at=None,
        project_id=None,
        label_ids=(),
        reminders_enabled=False,
        reminders=(),
        repeat=daily_rule(),
    )
    assert isinstance(created, VirtualTaskDetail)
    series = created.series

    moved = await occurrences.update(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        scope=EditScope.THIS,
        due_date=date(2026, 11, 14),
    )
    assert moved.task.original_occurrence_on == date(2026, 11, 20)
    assert moved.task.due_date == date(2026, 11, 14)

    on_14_11 = await task_service.list(
        USER_ID,
        TaskFilters(date=date(2026, 11, 14)),
        limit=50,
    )
    assert len(on_14_11.items) == 2
    persisted = next(item for item in on_14_11.items if isinstance(item, TaskDetail))
    virtual = next(item for item in on_14_11.items if isinstance(item, VirtualTaskDetail))
    assert persisted.task.original_occurrence_on == date(2026, 11, 20)
    assert virtual.occurrence_on == date(2026, 11, 14)

    await occurrences.delete(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        scope=DeletionScope.THIS,
    )
    normal_14_11 = await task_service.list(
        USER_ID,
        TaskFilters(date=date(2026, 11, 14)),
        limit=50,
    )
    assert len(normal_14_11.items) == 1
    assert isinstance(normal_14_11.items[0], VirtualTaskDetail)
    assert normal_14_11.items[0].occurrence_on == date(2026, 11, 14)
