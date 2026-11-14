from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest

from backend.application.task_management.occurrence_catalog import OccurrenceCatalog
from backend.application.task_management.occurrence_materializer import (
    OccurrenceMaterializer,
)
from backend.application.task_management.occurrence_overrides import (
    apply_this_task_changes,
    is_overridden,
    merge_overridden_fields,
    normalize_schedule,
    reminder_slots_must_rebuild,
)
from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_mutations import TaskMutationService
from backend.application.task_management.task_occurrences import TaskOccurrenceService
from backend.application.task_management.task_references import TaskReferences
from backend.core.errors import BadRequestError, NotFoundError
from backend.domain.entities import Task, TaskSeries, TaskSeriesExclusion
from backend.domain.enums import (
    DeletionScope,
    EditScope,
    ReminderKind,
    RepeatEndType,
    RepeatPeriod,
)
from backend.domain.task_management.models import (
    ReminderInput,
    RepeatEnd,
    RepeatRule,
    TaskDetail,
    VirtualTaskDetail,
)
from backend.domain.task_management.policies import localize_wall_time
from tests.task_management_fakes import (
    FakeTaskManagementRepository,
    fixed_now,
    make_delivery,
    make_project,
    make_reminder,
    make_series,
    make_task,
)

USER_ID = 7


def make_references(repository: FakeTaskManagementRepository) -> TaskReferences:
    """Build task references over the fake repository ports."""
    return TaskReferences(repository, repository, repository)


def make_series_service(
    repository: FakeTaskManagementRepository,
    *,
    clock: Callable[[], datetime] = fixed_now,
) -> SeriesService:
    """Build the real series service over the fake repository ports."""
    return SeriesService(
        repository,
        repository,
        repository,
        make_references(repository),
        repository,
        clock=clock,
    )


def make_mutation_service(
    repository: FakeTaskManagementRepository,
    *,
    clock: Callable[[], datetime] = fixed_now,
) -> TaskMutationService:
    """Build the task mutation service with the real series service over fakes."""
    details = TaskDetails(repository, repository, repository, repository)
    return TaskMutationService(
        repository,
        repository,
        repository,
        make_references(repository),
        details,
        make_series_service(repository, clock=clock),
        repository,
        clock=clock,
    )


def make_occurrence_service(
    repository: FakeTaskManagementRepository,
    *,
    clock: Callable[[], datetime] = fixed_now,
) -> TaskOccurrenceService:
    """Build the occurrence service over the fake repository ports."""
    details = TaskDetails(repository, repository, repository, repository)
    materializer = OccurrenceMaterializer(repository, repository, repository, repository)
    catalog = OccurrenceCatalog(repository, repository, repository, details)
    return TaskOccurrenceService(
        repository,
        repository,
        materializer,
        make_mutation_service(repository, clock=clock),
        make_series_service(repository, clock=clock),
        catalog,
        details,
        clock=clock,
    )


def daily_rule(interval: int = 1) -> RepeatRule:
    """Build a non-ending daily repeat rule."""
    return RepeatRule(
        period=RepeatPeriod.DAY,
        interval=interval,
        end=RepeatEnd(RepeatEndType.NEVER),
    )


def make_occurrence(
    repository: FakeTaskManagementRepository,
    series: TaskSeries,
    occurrence_on: date,
    *,
    due_date: date | None = None,
    **overrides: Any,
) -> Task:
    """Insert one materialized occurrence for a daily fake series."""
    series_time = series.time_of_day or time(9, 0)
    zone = ZoneInfo(series.timezone)
    resolved_due_date = due_date if due_date is not None else occurrence_on
    due_at = localize_wall_time(resolved_due_date, series_time, zone)
    return cast(
        Task,
        repository.insert_task(
            make_task(
                user_id=USER_ID,
                series_id=series.id,
                original_occurrence_on=occurrence_on,
                due_date=resolved_due_date,
                due_time=series_time,
                due_at=due_at,
                all_day=False,
                timezone=series.timezone,
                title=series.title,
                description=series.description,
                priority=series.priority,
                reminders_enabled=series.reminders_enabled,
                **overrides,
            )
        ),
    )


def test_merge_overridden_fields_is_stable_and_deduped() -> None:
    """Override names keep first-seen order and never repeat."""
    assert merge_overridden_fields(
        ["title", "due_date"],
        ["due_date", "description", "title", "description"],
    ) == ["title", "due_date", "description"]


def test_normalize_schedule_rejects_all_day_with_time_and_missing_time() -> None:
    """Schedule normalization enforces the exact all-day/time contract."""
    with pytest.raises(BadRequestError) as all_day_error:
        normalize_schedule(date(2026, 11, 20), time(9, 0), True, "UTC")
    assert all_day_error.value.message == "All-day tasks must not include due_time"

    with pytest.raises(BadRequestError) as timed_error:
        normalize_schedule(date(2026, 11, 20), None, False, "UTC")
    assert timed_error.value.message == "Timed tasks require due_time"


def test_normalize_schedule_localizes_all_day_end_of_day() -> None:
    """All-day normalization returns end-of-day and clears the wall time."""
    due_date, due_time, all_day, due_at = normalize_schedule(
        date(2026, 11, 20),
        None,
        True,
        "Europe/Berlin",
    )

    assert (due_date, due_time, all_day) == (date(2026, 11, 20), None, True)
    assert due_at.astimezone(ZoneInfo("Europe/Berlin")).timetz().replace(tzinfo=None) == time(
        23, 59, 59, 999999
    )


def test_apply_this_task_changes_records_schedule_and_content_names() -> None:
    """This-task application updates due_at and reports the provided fields."""
    task = make_task(
        task_id=1,
        user_id=USER_ID,
        due_date=date(2026, 11, 20),
        due_time=time(9, 0),
        due_at=localize_wall_time(date(2026, 11, 20), time(9, 0), ZoneInfo("UTC")),
        timezone="UTC",
        overridden_fields=["title"],
    )

    recorded = apply_this_task_changes(
        task,
        {"title": " Updated ", "due_date": date(2026, 11, 21)},
        now=fixed_now(),
    )

    assert recorded == ["due_date", "title"]
    assert task.title == "Updated"
    assert task.due_date == date(2026, 11, 21)
    assert task.due_at == localize_wall_time(
        date(2026, 11, 21),
        time(9, 0),
        ZoneInfo("UTC"),
    )
    assert is_overridden(task, "title") is True
    assert reminder_slots_must_rebuild(["due_date"]) is True
    assert reminder_slots_must_rebuild(["title"]) is False


async def test_this_task_moves_occurrence_20_11_to_14_11_and_preserves_identity() -> None:
    """A moved occurrence keeps its original date and coexists with the normal one."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 14),
            time_of_day=time(9, 0),
            timezone="Europe/Berlin",
        )
    )
    normal = make_occurrence(repository, series, date(2026, 11, 14))
    moved = make_occurrence(repository, series, date(2026, 11, 20))
    service = make_mutation_service(repository)

    detail = await service.update(
        USER_ID,
        moved.id,
        scope=EditScope.THIS,
        due_date=date(2026, 11, 14),
        now=fixed_now(),
    )

    assert detail.task.due_date == date(2026, 11, 14)
    assert detail.task.original_occurrence_on == date(2026, 11, 20)
    assert "due_date" in detail.task.overridden_fields
    assert detail.task.due_at == localize_wall_time(
        date(2026, 11, 14),
        time(9, 0),
        ZoneInfo("Europe/Berlin"),
    )
    assert normal.due_date == date(2026, 11, 14)
    assert normal.deleted_at is None
    assert len(repository.tasks) == 2


async def test_this_task_move_to_occupied_due_date_is_allowed() -> None:
    """Two series occurrences may share a local due date after a move."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 14),
            time_of_day=time(9, 0),
        )
    )
    make_occurrence(repository, series, date(2026, 11, 14))
    moved = make_occurrence(repository, series, date(2026, 11, 20))
    service = make_mutation_service(repository)

    await service.update(
        USER_ID,
        moved.id,
        scope=EditScope.THIS,
        due_date=date(2026, 11, 14),
        now=fixed_now(),
    )

    on_date = await repository.list_series_tasks_by_date(
        USER_ID,
        series.id,
        date(2026, 11, 14),
    )
    assert len(on_date) == 2


async def test_this_task_on_completed_occurrence_cancels_deliveries_and_keeps_slots_empty() -> None:
    """A completed moved occurrence cancels deliveries and never rearms slots."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 14),
            time_of_day=time(9, 0),
            reminders_enabled=True,
        )
    )
    completed = make_occurrence(
        repository,
        series,
        date(2026, 11, 20),
        completed_at=fixed_now() - timedelta(days=1),
    )
    reminder = repository.insert_reminder(
        make_reminder(
            task_id=completed.id,
            next_run_at=fixed_now() + timedelta(minutes=30),
        )
    )
    delivery = repository.insert_delivery(
        make_delivery(
            reminder_id=reminder.id,
            scheduled_for=fixed_now() + timedelta(minutes=30),
        )
    )
    service = make_mutation_service(repository)

    detail = await service.update(
        USER_ID,
        completed.id,
        scope=EditScope.THIS,
        due_date=date(2026, 11, 15),
        now=fixed_now(),
    )

    assert detail.task.completed_at == fixed_now() - timedelta(days=1)
    assert reminder.next_run_at is None
    assert delivery.status == "cancelled"
    assert await repository.list_task_reminders(USER_ID, completed.id) == [reminder]


@pytest.mark.parametrize(
    ("completed_at", "reminders_enabled"),
    [
        (fixed_now() - timedelta(days=1), True),
        (None, False),
    ],
)
async def test_this_task_reminder_override_keeps_inactive_rules(
    completed_at: datetime | None,
    reminders_enabled: bool,
) -> None:
    """Completed and disabled occurrences keep overridden rules without slots."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            reminders_enabled=reminders_enabled,
        )
    )
    task = make_occurrence(
        repository,
        series,
        date(2026, 11, 20),
        completed_at=completed_at,
    )
    service = make_mutation_service(repository)

    detail = await service.update(
        USER_ID,
        task.id,
        scope=EditScope.THIS,
        reminders=(ReminderInput(ReminderKind.BEFORE_DUE, offset_minutes=15),),
        now=fixed_now(),
    )

    reminders = await repository.list_task_reminders(USER_ID, task.id)
    assert "reminders" in detail.task.overridden_fields
    assert len(reminders) == 1
    assert reminders[0].offset_minutes == 15
    assert reminders[0].next_run_at is None
    assert reminders[0].single_shot is True


async def test_delete_this_uses_original_occurrence_and_adds_exclusion() -> None:
    """A this-scope deletion hides the original grid date and keeps the template."""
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
    reminder = repository.insert_reminder(
        make_reminder(task_id=task.id, next_run_at=fixed_now() + timedelta(minutes=30))
    )
    service = make_mutation_service(repository)

    await service.delete(USER_ID, task.id, scope=DeletionScope.THIS, now=fixed_now())

    assert task.deleted_at == fixed_now()
    assert reminder.next_run_at is None
    assert series.deleted_at is None
    assert await repository.has_exclusion(USER_ID, series.id, date(2026, 11, 20)) is True


async def test_delete_this_moved_task_keeps_regular_14_11_instance() -> None:
    """Deleting a moved task uses its original date and leaves the new-date occurrence."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 14),
            time_of_day=time(9, 0),
        )
    )
    normal = make_occurrence(repository, series, date(2026, 11, 14))
    moved = make_occurrence(
        repository,
        series,
        date(2026, 11, 20),
        due_date=date(2026, 11, 14),
    )
    service = make_mutation_service(repository)

    await service.delete(USER_ID, moved.id, scope=DeletionScope.THIS, now=fixed_now())

    assert moved.deleted_at == fixed_now()
    assert normal.deleted_at is None
    assert await repository.has_exclusion(USER_ID, series.id, date(2026, 11, 20)) is True
    assert await repository.has_exclusion(USER_ID, series.id, date(2026, 11, 14)) is False


async def test_delete_this_and_following_sets_permanent_cutoff_and_soft_deletes_selected_and_later(  # noqa: E501
) -> None:
    """Truncation lowers the cutoff, hides selected/later rows, and keeps earlier history."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 10),
            time_of_day=time(9, 0),
        )
    )
    first = make_occurrence(repository, series, date(2026, 11, 10))
    selected = make_occurrence(repository, series, date(2026, 11, 11))
    later = make_occurrence(repository, series, date(2026, 11, 12))
    service = make_mutation_service(repository)

    await service.delete(
        USER_ID,
        selected.id,
        scope=DeletionScope.THIS_AND_FOLLOWING,
        now=fixed_now(),
    )

    assert series.repeat_cutoff_on == date(2026, 11, 11)
    assert first.deleted_at is None
    assert selected.deleted_at == fixed_now()
    assert later.deleted_at == fixed_now()
    assert series.repeat_count is None


async def test_delete_this_and_following_first_occurrence_equals_all() -> None:
    """Truncating at the first occurrence deletes the template and every row."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 10),
            time_of_day=time(9, 0),
        )
    )
    first = make_occurrence(repository, series, date(2026, 11, 10))
    later = make_occurrence(repository, series, date(2026, 11, 11))
    service = make_mutation_service(repository)

    await service.delete(
        USER_ID,
        first.id,
        scope=DeletionScope.THIS_AND_FOLLOWING,
        now=fixed_now(),
    )

    assert series.deleted_at == fixed_now()
    assert first.deleted_at == fixed_now()
    assert later.deleted_at == fixed_now()


async def test_delete_all_works_for_off_grid_and_excluded_dates() -> None:
    """All-scope deletion ignores grid and exclusion state."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 10),
            time_of_day=time(9, 0),
            repeat_period=RepeatPeriod.WEEK.value,
        )
    )
    off_grid = make_occurrence(repository, series, date(2026, 11, 11))
    repository.insert_exclusion(
        TaskSeriesExclusion(
            user_id=USER_ID,
            series_id=series.id,
            occurrence_on=date(2026, 11, 11),
        )
    )
    service = make_mutation_service(repository)

    await service.delete(USER_ID, off_grid.id, scope=DeletionScope.ALL, now=fixed_now())

    assert series.deleted_at == fixed_now()
    assert off_grid.deleted_at == fixed_now()


async def test_delete_this_and_following_off_grid_returns_exact_grid_error() -> None:
    """An off-grid series date cannot truncate the series."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 10),
            time_of_day=time(9, 0),
            repeat_period=RepeatPeriod.DAY.value,
            repeat_interval=2,
        )
    )
    task = make_occurrence(repository, series, date(2026, 11, 11))
    service = make_mutation_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.delete(
            USER_ID,
            task.id,
            scope=DeletionScope.THIS_AND_FOLLOWING,
            now=fixed_now(),
        )

    assert error.value.message == "Series occurrence date is not on the recurrence grid"


async def test_delete_missing_scope_returns_exact_deletion_message() -> None:
    """Deleting a series occurrence requires an explicit scope."""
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
    service = make_mutation_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.delete(USER_ID, task.id, now=fixed_now())

    assert error.value.message == "Deletion scope is required for recurring task occurrences"


async def test_get_virtual_returns_occurrence_on_original_date() -> None:
    """A virtual occurrence is keyed by its grid date, not a task due date."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            timezone="Europe/Berlin",
        )
    )
    service = make_occurrence_service(repository)

    detail = await service.get(USER_ID, series.id, date(2026, 11, 22))

    assert isinstance(detail, VirtualTaskDetail)
    assert detail.occurrence_on == date(2026, 11, 22)
    assert detail.series.id == series.id
    assert detail.is_virtual is True
    assert detail.is_exception is False
    assert detail.due_at == localize_wall_time(
        date(2026, 11, 22),
        time(9, 0),
        ZoneInfo("Europe/Berlin"),
    )
    assert repository.tasks == {}


async def test_get_virtual_with_invalid_stored_timezone_returns_not_found() -> None:
    """A corrupt series timezone resolves as a missing occurrence, not a 500."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            timezone="Mars/Olympus",
        )
    )
    service = make_occurrence_service(repository)

    with pytest.raises(NotFoundError) as error:
        await service.get(USER_ID, series.id, date(2026, 11, 20))

    assert error.value.message == "Task occurrence not found"
    assert repository.tasks == {}


async def test_complete_virtual_with_invalid_stored_timezone_returns_not_found() -> None:
    """Completion cannot materialize a series with an unresolvable timezone."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            timezone="Mars/Olympus",
        )
    )
    service = make_occurrence_service(repository)

    with pytest.raises(NotFoundError):
        await service.complete(USER_ID, series.id, date(2026, 11, 20), now=fixed_now())

    assert repository.tasks == {}


async def test_outdated_materialization_skips_invalid_stored_timezone() -> None:
    """An invalid series timezone is skipped without failing the per-series path."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 1),
            time_of_day=time(9, 0),
            timezone="Mars/Olympus",
            materialized_through=fixed_now() - timedelta(days=1),
        )
    )
    materializer = OccurrenceMaterializer(repository, repository, repository, repository)

    created = await materializer.materialize_outdated_series(
        USER_ID,
        series.id,
        fixed_now(),
    )

    assert created == 0
    assert repository.tasks == {}


async def test_get_persisted_moved_task_by_original_date() -> None:
    """Moved occurrences answer by original date; the new due date keeps its own row."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 14),
            time_of_day=time(9, 0),
        )
    )
    normal = make_occurrence(repository, series, date(2026, 11, 14))
    moved = make_occurrence(
        repository,
        series,
        date(2026, 11, 20),
        due_date=date(2026, 11, 14),
    )
    service = make_occurrence_service(repository)

    moved_detail = await service.get(USER_ID, series.id, date(2026, 11, 20))
    normal_detail = await service.get(USER_ID, series.id, date(2026, 11, 14))

    assert isinstance(moved_detail, TaskDetail)
    assert moved_detail.task.id == moved.id
    assert moved_detail.task.due_date == date(2026, 11, 14)
    assert moved_detail.task.original_occurrence_on == date(2026, 11, 20)
    assert isinstance(normal_detail, TaskDetail)
    assert normal_detail.task.id == normal.id
    assert normal_detail.task.original_occurrence_on == date(2026, 11, 14)


async def test_get_excluded_or_off_grid_or_soft_deleted_returns_not_found() -> None:
    """Excluded, off-grid, and soft-deleted dates fail with the occurrence message."""
    repository = FakeTaskManagementRepository()
    excluded_series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    off_grid_series = repository.insert_series(
        make_series(
            series_id=2,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            repeat_interval=2,
        )
    )
    deleted_series = repository.insert_series(
        make_series(
            series_id=3,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            deleted_at=fixed_now(),
        )
    )
    repository.insert_exclusion(
        TaskSeriesExclusion(
            user_id=USER_ID,
            series_id=excluded_series.id,
            occurrence_on=date(2026, 11, 21),
        )
    )
    service = make_occurrence_service(repository)

    with pytest.raises(NotFoundError) as excluded_error:
        await service.get(USER_ID, excluded_series.id, date(2026, 11, 21))
    with pytest.raises(NotFoundError) as off_grid_error:
        await service.get(USER_ID, off_grid_series.id, date(2026, 11, 21))
    with pytest.raises(NotFoundError) as deleted_error:
        await service.get(USER_ID, deleted_series.id, date(2026, 11, 21))

    assert excluded_error.value.message == "Task occurrence not found"
    assert off_grid_error.value.message == "Task occurrence not found"
    assert deleted_error.value.message == "Task occurrence not found"


async def test_complete_virtual_materializes_one_row() -> None:
    """Completing a virtual occurrence creates exactly one completed snapshot."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    detail = await service.complete(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        now=fixed_now(),
    )

    assert detail.task.id is not None
    assert detail.task.completed_at == fixed_now()
    assert detail.task.original_occurrence_on == date(2026, 11, 20)
    assert detail.task.overridden_fields == []
    assert len(repository.tasks) == 1


async def test_complete_persisted_open_row_completes_it() -> None:
    """Completing an existing open occurrence cancels slots and deliveries."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
            reminders_enabled=True,
        )
    )
    task = make_occurrence(repository, series, date(2026, 11, 20))
    reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            next_run_at=fixed_now() + timedelta(minutes=30),
        )
    )
    delivery = repository.insert_delivery(
        make_delivery(
            reminder_id=reminder.id,
            scheduled_for=fixed_now() + timedelta(minutes=30),
        )
    )
    service = make_occurrence_service(repository)

    detail = await service.complete(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        now=fixed_now(),
    )

    assert detail.task.id == task.id
    assert detail.task.completed_at == fixed_now()
    assert reminder.next_run_at is None
    assert delivery.status == "cancelled"
    assert len(repository.tasks) == 1


async def test_complete_is_idempotent() -> None:
    """A repeated completion returns the same completed row without a duplicate."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    first = await service.complete(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        now=fixed_now(),
    )
    second = await service.complete(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        now=fixed_now() + timedelta(hours=1),
    )

    assert second.task.id == first.task.id
    assert second.task.completed_at == fixed_now()
    assert len(repository.tasks) == 1


async def test_materialize_returns_one_open_row_idempotently() -> None:
    """Occurrence materialization creates one open row and then reuses it."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    first = await service.materialize(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        now=fixed_now(),
    )
    second = await service.materialize(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        now=fixed_now(),
    )

    assert second.id == first.id
    assert first.completed_at is None
    assert first.overridden_fields == []
    assert len(repository.tasks) == 1


async def test_update_scope_this_on_virtual_materializes_one_row() -> None:
    """A this-task edit materializes only the selected occurrence."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    detail = await service.update(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        scope=EditScope.THIS,
        title="Only this",
        now=fixed_now(),
    )

    assert detail.task.id is not None
    assert detail.task.title == "Only this"
    assert detail.task.overridden_fields == ["title"]
    assert len(repository.tasks) == 1
    assert {task.original_occurrence_on for task in repository.tasks.values()} == {
        date(2026, 11, 20)
    }
    assert series.title == "Daily"


async def test_update_scope_all_on_virtual_materializes_then_updates_series() -> None:
    """An all-tasks edit materializes the selected occurrence and keeps the response."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    detail = await service.update(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        scope=EditScope.ALL,
        title="All tasks",
        due_date=date(2026, 11, 25),
        now=fixed_now(),
    )

    assert detail.task.id is not None
    assert detail.task.series_id == series.id
    assert detail.task.title == "All tasks"
    assert detail.task.due_date == date(2026, 11, 20)
    assert series.title == "All tasks"
    assert series.starts_on == date(2026, 11, 25)
    assert len(repository.tasks) == 1

    persisted = await service.get(USER_ID, series.id, date(2026, 11, 20))
    assert isinstance(persisted, TaskDetail)
    assert persisted.task.id == detail.task.id


async def test_stop_repeating_on_virtual_materializes_selected_first() -> None:
    """Stopping repetition detaches the selected materialized occurrence and history."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    later = make_occurrence(repository, series, date(2026, 11, 21))
    service = make_occurrence_service(repository)

    detail = await service.update(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        scope=EditScope.ALL,
        repeat=None,
        now=fixed_now(),
    )

    assert detail.task.id is not None
    assert detail.task.series_id is None
    assert detail.task.original_occurrence_on is None
    assert detail.task.recurrence_locked is True
    assert detail.task.overridden_fields == []
    assert detail.repeat is None
    assert later.series_id is None
    assert later.recurrence_locked is True
    assert series.deleted_at == fixed_now()
    assert len(repository.tasks) == 2


async def test_update_missing_scope_returns_exact_edit_scope_message() -> None:
    """Editing a series occurrence without scope fails before materialization."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.update(
            USER_ID,
            series.id,
            date(2026, 11, 20),
            now=fixed_now(),
        )

    assert error.value.message == "Edit scope is required for recurring task occurrences"
    assert repository.tasks == {}


async def test_update_this_and_following_returns_422() -> None:
    """This-and-following is not a valid edit scope at the service boundary."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    with pytest.raises(ValueError):
        await service.update(
            USER_ID,
            series.id,
            date(2026, 11, 20),
            scope=cast(EditScope, "this_and_following"),
            now=fixed_now(),
        )


async def test_update_scope_this_rejects_repeat_project_timezone_exact_messages() -> None:
    """This-task rejects series-only fields with their exact messages."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    with pytest.raises(BadRequestError) as repeat_error:
        await service.update(
            USER_ID,
            series.id,
            date(2026, 11, 20),
            scope=EditScope.THIS,
            repeat=daily_rule(),
            now=fixed_now(),
        )
    with pytest.raises(BadRequestError) as project_error:
        await service.update(
            USER_ID,
            series.id,
            date(2026, 11, 20),
            scope=EditScope.THIS,
            project_id=1,
            now=fixed_now(),
        )
    with pytest.raises(BadRequestError) as timezone_error:
        await service.update(
            USER_ID,
            series.id,
            date(2026, 11, 20),
            scope=EditScope.THIS,
            timezone="Europe/Berlin",
            now=fixed_now(),
        )

    assert repeat_error.value.message == "Recurrence can only be changed for all tasks"
    assert project_error.value.message == "Project can only be changed for all tasks"
    assert timezone_error.value.message == "Timezone can only be changed for all tasks"


async def test_delete_scope_this_virtual_adds_exclusion_and_returns_none() -> None:
    """Deleting one virtual occurrence excludes the date without a task row."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    await service.delete(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        scope=DeletionScope.THIS,
        now=fixed_now(),
    )

    assert repository.tasks == {}
    assert await repository.has_exclusion(USER_ID, series.id, date(2026, 11, 20)) is True


async def test_delete_scope_this_persisted_uses_original_date() -> None:
    """A moved occurrence is deleted by original date and keeps the new-date row."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 14),
            time_of_day=time(9, 0),
        )
    )
    normal = make_occurrence(repository, series, date(2026, 11, 14))
    moved = make_occurrence(
        repository,
        series,
        date(2026, 11, 20),
        due_date=date(2026, 11, 14),
    )
    service = make_occurrence_service(repository)

    await service.delete(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        scope=DeletionScope.THIS,
        now=fixed_now(),
    )

    assert moved.deleted_at == fixed_now()
    assert normal.deleted_at is None
    assert await repository.has_exclusion(USER_ID, series.id, date(2026, 11, 20)) is True
    assert await repository.has_exclusion(USER_ID, series.id, date(2026, 11, 14)) is False


async def test_delete_this_and_following_first_virtual_occurrence_equals_all() -> None:
    """Truncating at the first virtual occurrence deletes the whole series."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    later = make_occurrence(repository, series, date(2026, 11, 21))
    service = make_occurrence_service(repository)

    await service.delete(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        scope=DeletionScope.THIS_AND_FOLLOWING,
        now=fixed_now(),
    )

    assert series.deleted_at == fixed_now()
    assert later.deleted_at == fixed_now()
    assert repository.tasks[later.id].deleted_at is not None


async def test_delete_this_and_following_off_grid_returns_grid_error() -> None:
    """An off-grid persisted date cannot truncate the series."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 10),
            time_of_day=time(9, 0),
            repeat_interval=2,
        )
    )
    make_occurrence(repository, series, date(2026, 11, 11))
    service = make_occurrence_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.delete(
            USER_ID,
            series.id,
            date(2026, 11, 11),
            scope=DeletionScope.THIS_AND_FOLLOWING,
            now=fixed_now(),
        )

    assert error.value.message == "Series occurrence date is not on the recurrence grid"


async def test_delete_all_works_for_any_date_including_excluded_and_off_grid() -> None:
    """All-scope deletion ignores grid membership and existing exclusions."""
    repository = FakeTaskManagementRepository()
    persisted_series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 10),
            time_of_day=time(9, 0),
            repeat_period=RepeatPeriod.WEEK.value,
        )
    )
    off_grid = make_occurrence(repository, persisted_series, date(2026, 11, 11))
    repository.insert_exclusion(
        TaskSeriesExclusion(
            user_id=USER_ID,
            series_id=persisted_series.id,
            occurrence_on=date(2026, 11, 11),
        )
    )
    virtual_series = repository.insert_series(
        make_series(
            series_id=2,
            user_id=USER_ID,
            starts_on=date(2026, 11, 10),
            time_of_day=time(9, 0),
            repeat_period=RepeatPeriod.WEEK.value,
        )
    )
    repository.insert_exclusion(
        TaskSeriesExclusion(
            user_id=USER_ID,
            series_id=virtual_series.id,
            occurrence_on=date(2026, 11, 12),
        )
    )
    service = make_occurrence_service(repository)

    await service.delete(
        USER_ID,
        persisted_series.id,
        date(2026, 11, 11),
        scope=DeletionScope.ALL,
        now=fixed_now(),
    )
    await service.delete(
        USER_ID,
        virtual_series.id,
        date(2026, 11, 12),
        scope=DeletionScope.ALL,
        now=fixed_now(),
    )

    assert persisted_series.deleted_at == fixed_now()
    assert off_grid.deleted_at == fixed_now()
    assert virtual_series.deleted_at == fixed_now()


async def test_delete_missing_scope_returns_exact_deletion_scope_message() -> None:
    """Deleting a series occurrence without scope fails before any write."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    with pytest.raises(BadRequestError) as error:
        await service.delete(
            USER_ID,
            series.id,
            date(2026, 11, 20),
            now=fixed_now(),
        )

    assert error.value.message == "Deletion scope is required for recurring task occurrences"
    assert repository.tasks == {}
    assert repository.exclusions == {}


async def test_complete_virtual_in_archived_project_returns_not_found() -> None:
    """Completing a virtual occurrence cannot bypass the project activity gate."""
    repository = FakeTaskManagementRepository()
    repository.insert_project(
        make_project(
            project_id=1,
            user_id=USER_ID,
            archived_at=fixed_now(),
        )
    )
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            project_id=1,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    with pytest.raises(NotFoundError) as error:
        await service.complete(
            USER_ID,
            series.id,
            date(2026, 11, 20),
            now=fixed_now(),
        )

    assert error.value.message == "Task occurrence not found"
    assert repository.tasks == {}


async def test_update_virtual_in_archived_project_returns_not_found() -> None:
    """Editing a virtual occurrence cannot materialize into an archived project."""
    repository = FakeTaskManagementRepository()
    repository.insert_project(
        make_project(
            project_id=1,
            user_id=USER_ID,
            archived_at=fixed_now(),
        )
    )
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            project_id=1,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)

    with pytest.raises(NotFoundError) as error:
        await service.update(
            USER_ID,
            series.id,
            date(2026, 11, 20),
            scope=EditScope.THIS,
            title="Blocked",
            now=fixed_now(),
        )

    assert error.value.message == "Task occurrence not found"
    assert repository.tasks == {}


async def test_delete_this_virtual_rechecks_row_materialized_under_lock() -> None:
    """A row appearing before the series lock is deleted instead of resurrected."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            user_id=USER_ID,
            starts_on=date(2026, 11, 20),
            time_of_day=time(9, 0),
        )
    )
    service = make_occurrence_service(repository)
    raced: dict[str, Task] = {}
    inserted = False

    def materialize_under_lock(series_id: int) -> None:
        nonlocal inserted
        if inserted:
            return
        inserted = True
        raced["task"] = make_occurrence(repository, series, date(2026, 11, 20))

    repository.on_series_lock = materialize_under_lock

    await service.delete(
        USER_ID,
        series.id,
        date(2026, 11, 20),
        scope=DeletionScope.THIS,
        now=fixed_now(),
    )

    raced_task = raced["task"]
    assert raced_task.deleted_at == fixed_now()
    assert await repository.has_exclusion(USER_ID, series.id, date(2026, 11, 20)) is True
    with pytest.raises(NotFoundError):
        await service.get(USER_ID, series.id, date(2026, 11, 20))
