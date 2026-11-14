from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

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
from backend.application.task_management.task_references import TaskReferences
from backend.core.errors import BadRequestError
from backend.domain.entities import Task, TaskSeries, TaskSeriesExclusion
from backend.domain.enums import (
    DeletionScope,
    EditScope,
    ReminderKind,
    RepeatEndType,
    RepeatPeriod,
)
from backend.domain.task_management.models import ReminderInput, RepeatEnd, RepeatRule
from backend.domain.task_management.policies import localize_wall_time
from tests.task_management_fakes import (
    FakeTaskManagementRepository,
    fixed_now,
    make_delivery,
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
    **overrides: object,
) -> Task:
    """Insert one materialized occurrence for a daily fake series."""
    series_time = series.time_of_day or time(9, 0)
    zone = ZoneInfo(series.timezone)
    resolved_due_date = due_date if due_date is not None else occurrence_on
    due_at = localize_wall_time(resolved_due_date, series_time, zone)
    return repository.insert_task(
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
