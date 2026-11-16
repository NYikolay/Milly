from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

import pytest

from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_references import TaskReferences
from backend.core.errors import BadRequestError
from backend.domain.entities import TaskSeries
from backend.domain.enums import (
    DeliveryStatus,
    Priority,
    ReminderKind,
    RepeatEndType,
    RepeatPeriod,
)
from backend.domain.task_management.models import ReminderInput, RepeatEnd, RepeatRule
from tests.task_management_fakes import (
    FakeTaskManagementRepository,
    fixed_now,
    make_delivery,
    make_label,
    make_project,
    make_reminder,
    make_task,
)

USER_ID = 7


def make_service(repository: FakeTaskManagementRepository) -> SeriesService:
    """Build a real series service over the fake repository ports."""
    references = TaskReferences(repository, repository, repository)
    return SeriesService(
        repository,
        repository,
        repository,
        references,
        repository,
        clock=fixed_now,
    )


def daily_rule(
    interval: int = 1,
    *,
    count: int | None = None,
    until: date | None = None,
) -> RepeatRule:
    """Build a repeat rule with an optional after-count or until end."""
    if count is not None:
        end = RepeatEnd(RepeatEndType.AFTER_COUNT, count=count)
    elif until is not None:
        end = RepeatEnd(RepeatEndType.UNTIL, until=until)
    else:
        end = RepeatEnd(RepeatEndType.NEVER)
    return RepeatRule(RepeatPeriod.DAY, interval, end)


async def create_series(
    service: SeriesService,
    *,
    repository: FakeTaskManagementRepository,
    starts_on: date = date(2026, 11, 1),
    repeat: RepeatRule | None = None,
    project_id: int | None = None,
    label_ids: tuple[int, ...] = (),
    reminders: tuple[ReminderInput, ...] = (),
    reminders_enabled: bool = False,
    timezone: str = "UTC",
    now: datetime | None = None,
) -> TaskSeries:
    """Create a template through the real service with default test values."""
    return await service.create(
        USER_ID,
        title="Daily",
        description="Template",
        priority=Priority.NEITHER,
        due_date=starts_on,
        due_time=time(9, 0),
        all_day=False,
        timezone=timezone,
        repeat=repeat or daily_rule(),
        project_id=project_id,
        label_ids=label_ids,
        reminders_enabled=reminders_enabled,
        reminders=reminders,
        now=now or fixed_now(),
    )


async def test_create_template_writes_no_task_rows() -> None:
    """Creating a series stores a template and no materialized task rows."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)

    series = await create_series(
        service,
        repository=repository,
        starts_on=date(2026, 11, 5),
        repeat=daily_rule(interval=3),
        reminders_enabled=True,
    )

    assert repository.tasks == {}
    assert list(repository.series.values()) == [series]
    assert series.starts_on == date(2026, 11, 5)
    assert series.repeat_period == RepeatPeriod.DAY.value
    assert series.repeat_interval == 3
    assert series.materialized_through == fixed_now()


async def test_create_stores_labels_and_template_reminders() -> None:
    """Template labels and reminders are persisted without instance rows."""
    repository = FakeTaskManagementRepository()
    repository.insert_label(make_label(label_id=3))
    service = make_service(repository)

    series = await create_series(
        service,
        repository=repository,
        label_ids=(3,),
        reminders=(ReminderInput(ReminderKind.BEFORE_DUE, offset_minutes=30),),
        reminders_enabled=True,
    )

    assert repository.series_labels == {(series.id, 3)}
    assert [
        (reminder.series_id, reminder.task_id) for reminder in repository.reminders.values()
    ] == [(series.id, None)]


async def test_create_from_task_attaches_first_occurrence() -> None:
    """One-off conversion keeps the task as the first materialized occurrence."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    task = repository.insert_task(
        make_task(
            task_id=1,
            due_date=date(2026, 11, 10),
            due_time=time(9, 0),
            due_at=datetime(2026, 11, 10, 9, 0, tzinfo=UTC),
            timezone="UTC",
            title="Existing",
        )
    )

    series = await service.create_from_task(
        USER_ID,
        task,
        repeat=daily_rule(),
        now=fixed_now(),
    )

    assert list(repository.series.values()) == [series]
    assert list(repository.tasks.values()) == [task]
    assert task.series_id == series.id
    assert task.original_occurrence_on == date(2026, 11, 10)
    assert task.overridden_fields == []
    assert series.materialized_through == fixed_now()
    assert series.starts_on == date(2026, 11, 10)


async def test_schedule_update_resets_watermark_without_moving_materialized_dates() -> None:
    """A schedule edit resets the watermark and leaves materialized rows intact."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    previous = fixed_now() - timedelta(days=5)
    series = await create_series(service, repository=repository, now=previous)
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 5),
            due_date=date(2026, 11, 5),
            due_time=time(9, 0),
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            timezone="UTC",
        )
    )

    updated = await service.update(
        USER_ID,
        series.id,
        starts_on=date(2026, 11, 20),
        time_of_day=time(7, 30),
        now=fixed_now(),
    )

    assert updated.materialized_through == fixed_now()
    assert updated.starts_on == date(2026, 11, 20)
    assert updated.time_of_day == time(7, 30)
    assert updated.updated_at == fixed_now()
    assert task.due_date == date(2026, 11, 5)
    assert task.due_time == time(9, 0)
    assert task.due_at == datetime(2026, 11, 5, 9, 0, tzinfo=UTC)
    assert task.timezone == "UTC"


async def test_timezone_update_affects_template_and_future_virtual_only() -> None:
    """Timezone changes do not retarget materialized rows or their slots."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(
        service,
        repository=repository,
        reminders=(
            ReminderInput(
                ReminderKind.SCHEDULED,
                interval_days=1,
                time_of_day=time(9, 0),
            ),
        ),
        reminders_enabled=True,
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 5),
            due_date=date(2026, 11, 5),
            due_time=time(9, 0),
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            timezone="UTC",
        )
    )
    slot = fixed_now() + timedelta(hours=2)
    reminder = repository.insert_reminder(
        make_reminder(
            reminder_id=10,
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=slot,
        )
    )

    updated = await service.update(
        USER_ID,
        series.id,
        timezone="Europe/Moscow",
        now=fixed_now(),
    )

    assert updated.timezone == "Europe/Moscow"
    assert task.timezone == "UTC"
    assert reminder.next_run_at == slot
    template = next(item for item in repository.reminders.values() if item.series_id == series.id)
    assert template.timezone == "Europe/Moscow"


async def test_combined_timezone_and_toggle_retargets_template_reminder() -> None:
    """Retarget template reminder timezones even when the toggle also changes."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(
        service,
        repository=repository,
        reminders=(
            ReminderInput(
                ReminderKind.SCHEDULED,
                interval_days=1,
                time_of_day=time(9, 0),
            ),
        ),
        reminders_enabled=False,
    )
    due_at = datetime(2026, 11, 5, 9, 0, tzinfo=UTC)
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 5),
            due_date=date(2026, 11, 5),
            due_time=time(9, 0),
            due_at=due_at,
            timezone="UTC",
            reminders_enabled=False,
        )
    )
    repository.insert_reminder(
        make_reminder(
            reminder_id=10,
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=due_at,
        )
    )

    updated = await service.update(
        USER_ID,
        series.id,
        timezone="Europe/Moscow",
        reminders_enabled=True,
        now=fixed_now(),
    )

    assert updated.timezone == "Europe/Moscow"
    template = next(item for item in repository.reminders.values() if item.series_id == series.id)
    assert template.timezone == "Europe/Moscow"
    assert task.timezone == "UTC"
    instance_reminders = [item for item in repository.reminders.values() if item.task_id == task.id]
    assert [(item.timezone, item.next_run_at) for item in instance_reminders] == [("UTC", due_at)]


async def test_project_update_propagates_to_all_series_tasks() -> None:
    """A project edit moves the template and every materialized task."""
    repository = FakeTaskManagementRepository()
    repository.insert_project(make_project(project_id=1))
    repository.insert_project(make_project(project_id=2, name="Personal"))
    service = make_service(repository)
    series = await create_series(service, repository=repository, project_id=1)
    first = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=series.starts_on,
            due_date=series.starts_on,
            project_id=1,
        )
    )
    second = repository.insert_task(
        make_task(
            task_id=2,
            series_id=series.id,
            original_occurrence_on=series.starts_on + timedelta(days=1),
            due_date=series.starts_on + timedelta(days=1),
            project_id=1,
        )
    )

    updated = await service.update(
        USER_ID,
        series.id,
        project_id=2,
        now=fixed_now(),
    )

    assert updated.project_id == 2
    assert first.project_id == second.project_id == 2


async def test_series_content_update_skips_overridden_fields() -> None:
    """All-tasks content updates leave per-field overridden values intact."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(service, repository=repository)
    overridden = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=series.starts_on,
            due_date=series.starts_on,
            title="Custom",
            overridden_fields=["title"],
        )
    )
    regular = repository.insert_task(
        make_task(
            task_id=2,
            series_id=series.id,
            original_occurrence_on=series.starts_on + timedelta(days=1),
            due_date=series.starts_on + timedelta(days=1),
            title="Daily",
        )
    )

    updated = await service.update(
        USER_ID,
        series.id,
        title="Updated",
        description="New description",
        now=fixed_now(),
    )

    assert updated.title == "Updated"
    assert updated.updated_at == fixed_now()
    assert regular.title == "Updated"
    assert regular.description == "New description"
    assert regular.updated_at == fixed_now()
    assert overridden.title == "Custom"
    assert overridden.updated_at == fixed_now()


async def test_truncate_sets_cutoff_not_repeat_count() -> None:
    """Truncation records a cutoff and never rewrites the repeat count."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(
        service,
        repository=repository,
        repeat=daily_rule(count=5),
    )

    await service.truncate(
        USER_ID,
        series.id,
        date(2026, 11, 3),
        fixed_now(),
    )

    assert series.repeat_count == 5
    assert series.repeat_cutoff_on == date(2026, 11, 3)
    assert series.deleted_at is None


async def test_truncate_cutoff_is_permanent_beyond_99_occurrences() -> None:
    """Cutoff is an absolute date and does not derive from occurrence indexes."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(service, repository=repository)
    cutoff = date(2027, 3, 15)

    await service.truncate(USER_ID, series.id, cutoff, fixed_now())

    assert series.repeat_cutoff_on == cutoff


async def test_truncate_survives_repeat_expansion() -> None:
    """Changing the repeat rule later does not clear or widen the cutoff."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(service, repository=repository)
    cutoff = date(2026, 11, 10)
    await service.truncate(USER_ID, series.id, cutoff, fixed_now())

    updated = await service.update(
        USER_ID,
        series.id,
        repeat=RepeatRule(RepeatPeriod.YEAR, 1),
        now=fixed_now(),
    )

    assert updated.repeat_period == RepeatPeriod.YEAR.value
    assert updated.repeat_cutoff_on == cutoff


async def test_truncate_accepts_persisted_occurrence_after_repeat_until_narrowing() -> None:
    """Retained history after a repeat narrowing can still truncate the series."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(
        service,
        repository=repository,
        repeat=daily_rule(until=date(2026, 11, 20)),
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 10),
            due_date=date(2026, 11, 10),
            due_time=time(9, 0),
            due_at=datetime(2026, 11, 10, 9, 0, tzinfo=UTC),
        )
    )
    await service.update(
        USER_ID,
        series.id,
        repeat=daily_rule(until=date(2026, 11, 5)),
        now=fixed_now(),
    )
    assert series.repeat_until == date(2026, 11, 5)
    assert task.deleted_at is None

    await service.truncate(
        USER_ID,
        series.id,
        date(2026, 11, 10),
        fixed_now(),
    )

    assert series.repeat_cutoff_on == date(2026, 11, 10)
    assert task.deleted_at == fixed_now()


async def test_truncate_first_occurrence_equals_delete_all() -> None:
    """Truncating at the anchor deletes history and the template like scope all."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(
        service,
        repository=repository,
        reminders=(ReminderInput(ReminderKind.BEFORE_DUE, offset_minutes=30),),
        reminders_enabled=True,
    )
    historical = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=series.starts_on,
            due_date=series.starts_on,
            completed_at=fixed_now() - timedelta(days=1),
        )
    )
    future = repository.insert_task(
        make_task(
            task_id=2,
            series_id=series.id,
            original_occurrence_on=series.starts_on + timedelta(days=3),
            due_date=series.starts_on + timedelta(days=3),
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(reminder_id=10, task_id=future.id, next_run_at=fixed_now())
    )
    delivery = repository.insert_delivery(
        make_delivery(
            delivery_id=1,
            reminder_id=reminder.id,
            scheduled_for=fixed_now(),
            status=DeliveryStatus.PENDING.value,
        )
    )

    await service.truncate(
        USER_ID,
        series.id,
        series.starts_on,
        fixed_now(),
    )

    assert series.deleted_at == fixed_now()
    assert historical.deleted_at == fixed_now()
    assert future.deleted_at == fixed_now()
    assert reminder.next_run_at is None
    assert delivery.status == DeliveryStatus.CANCELLED.value


async def test_truncate_rejects_off_grid_occurrence() -> None:
    """A date outside the current recurrence grid cannot truncate the series."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(
        service,
        repository=repository,
        repeat=daily_rule(interval=2),
    )

    with pytest.raises(BadRequestError, match="recurrence grid"):
        await service.truncate(USER_ID, series.id, date(2026, 11, 2), fixed_now())


async def test_cutoff_clamped_to_new_starts_on() -> None:
    """Moving the anchor to or beyond the cutoff clamps the cutoff to it."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(service, repository=repository)
    await service.truncate(USER_ID, series.id, date(2026, 11, 10), fixed_now())

    updated = await service.update(
        USER_ID,
        series.id,
        starts_on=date(2026, 11, 15),
        now=fixed_now(),
    )

    assert updated.starts_on == date(2026, 11, 15)
    assert updated.repeat_cutoff_on == date(2026, 11, 15)


async def test_detach_all_locks_tasks_and_soft_deletes_template() -> None:
    """Stop repeating detaches every non-deleted task and hides the template."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(service, repository=repository)
    open_task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=series.starts_on,
            due_date=series.starts_on,
            overridden_fields=["title"],
            reminders_enabled=True,
        )
    )
    completed = repository.insert_task(
        make_task(
            task_id=2,
            series_id=series.id,
            original_occurrence_on=series.starts_on + timedelta(days=1),
            due_date=series.starts_on + timedelta(days=1),
            completed_at=fixed_now() - timedelta(days=1),
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(reminder_id=10, task_id=open_task.id, next_run_at=fixed_now())
    )
    delivery = repository.insert_delivery(
        make_delivery(
            delivery_id=1,
            reminder_id=reminder.id,
            scheduled_for=fixed_now(),
            status=DeliveryStatus.PENDING.value,
        )
    )

    await service.detach_all(USER_ID, series.id, fixed_now())

    for task in (open_task, completed):
        assert task.series_id is None
        assert task.original_occurrence_on is None
        assert task.overridden_fields == []
        assert task.recurrence_locked is True
    assert series.deleted_at == fixed_now()
    assert reminder.next_run_at is None
    assert delivery.status == DeliveryStatus.CANCELLED.value


async def test_delete_all_soft_deletes_history_and_template() -> None:
    """Deleting a series hides all materialized history and the template."""
    repository = FakeTaskManagementRepository()
    service = make_service(repository)
    series = await create_series(
        service,
        repository=repository,
        reminders=(ReminderInput(ReminderKind.BEFORE_DUE, offset_minutes=30),),
        reminders_enabled=True,
    )
    open_task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=series.starts_on,
            due_date=series.starts_on,
        )
    )
    completed = repository.insert_task(
        make_task(
            task_id=2,
            series_id=series.id,
            original_occurrence_on=series.starts_on + timedelta(days=1),
            due_date=series.starts_on + timedelta(days=1),
            completed_at=fixed_now() - timedelta(days=1),
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(reminder_id=10, task_id=open_task.id, next_run_at=fixed_now())
    )
    delivery = repository.insert_delivery(
        make_delivery(
            delivery_id=1,
            reminder_id=reminder.id,
            scheduled_for=fixed_now(),
            status=DeliveryStatus.PENDING.value,
        )
    )

    await service.delete(USER_ID, series.id, fixed_now())

    assert open_task.deleted_at == fixed_now()
    assert completed.deleted_at == fixed_now()
    assert series.deleted_at == fixed_now()
    assert reminder.next_run_at is None
    assert delivery.status == DeliveryStatus.CANCELLED.value
    template = next(item for item in repository.reminders.values() if item.series_id == series.id)
    assert template.next_run_at is None
