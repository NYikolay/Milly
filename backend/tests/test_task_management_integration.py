from __future__ import annotations

from datetime import time
from zoneinfo import ZoneInfo

from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_references import TaskReferences
from backend.application.task_management.tasks import TaskFilters, TaskService
from backend.domain.entities import Task
from backend.domain.enums import Priority, RepeatEndType, RepeatPeriod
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


def make_services(
    repository: FakeTaskManagementRepository,
) -> tuple[SeriesService, TaskService]:
    """Build the real series and task services over the shared fake repository."""
    references = TaskReferences(repository, repository, repository)
    details = TaskDetails(repository, repository, repository, repository)
    series = SeriesService(
        repository,
        repository,
        repository,
        references,
        repository,
        clock=fixed_now,
    )
    tasks = TaskService(
        repository,
        repository,
        repository,
        references,
        details,
        repository,
        series_service=series,
        clock=fixed_now,
    )
    return series, tasks


async def test_integration_create_recurring_list_virtual_complete() -> None:
    """Create a recurring task, list its virtual occurrence, then complete it once."""
    repository = FakeTaskManagementRepository()
    _series_service, task_service = make_services(repository)
    repeat = RepeatRule(
        period=RepeatPeriod.DAY,
        interval=2,
        end=RepeatEnd(type=RepeatEndType.NEVER),
    )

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
        repeat=repeat,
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
    assert completed.repeat == repeat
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
        repeat=RepeatRule(
            period=RepeatPeriod.DAY,
            interval=1,
            end=RepeatEnd(type=RepeatEndType.NEVER),
        ),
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
