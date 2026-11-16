from __future__ import annotations

import importlib
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from backend.application.task_management.occurrence_materializer import (
    OccurrenceMaterializer,
)
from backend.composition.task_management import MaterializationRuntime
from backend.core.config import Settings
from backend.domain.enums import ReminderKind
from backend.domain.task_management.policies import localize_wall_time
from backend.tasks import materialization
from backend.tasks.materialization import (
    materialize_due_occurrence_reminders,
    materialize_outdated_occurrences,
    run_due_reminder_materialization,
    run_outdated_materialization,
)
from tests.task_management_fakes import (
    FakeTaskManagementRepository,
    fixed_now,
    make_delivery,
    make_exclusion,
    make_label,
    make_project,
    make_reminder,
    make_series,
    make_task,
)

USER_ID = 7
NOW = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)
WINDOW_END = NOW + timedelta(minutes=1)
TARGET = date(2026, 11, 4)


def make_materializer(repository: FakeTaskManagementRepository) -> OccurrenceMaterializer:
    """Build the real materializer over the fake repository ports."""
    return OccurrenceMaterializer(repository, repository, repository, repository)


def make_timed_series(
    repository: FakeTaskManagementRepository,
    *,
    series_id: int = 1,
    starts_on: date = TARGET,
    due_time: time = time(10, 0),
    repeat_interval: int = 1,
    materialized_through: datetime | None = None,
    project_id: int | None = None,
    reminders_enabled: bool = False,
) -> Any:
    """Insert a daily timed series with deterministic defaults."""
    series = make_series(
        series_id=series_id,
        user_id=USER_ID,
        project_id=project_id,
        starts_on=starts_on,
        time_of_day=due_time,
        timezone="UTC",
        repeat_period="day",
        repeat_interval=repeat_interval,
        materialized_through=materialized_through,
        reminders_enabled=reminders_enabled,
    )
    return repository.insert_series(series)


def add_template_reminder(
    repository: FakeTaskManagementRepository,
    series: Any,
    *,
    kind: ReminderKind = ReminderKind.BEFORE_DUE,
    offset_minutes: int | None = 30,
    interval_days: int | None = None,
    time_of_day: time | None = None,
) -> Any:
    """Attach one enabled template reminder to a series."""
    return repository.insert_reminder(
        make_reminder(
            user_id=USER_ID,
            series_id=series.id,
            kind=kind,
            offset_minutes=offset_minutes,
            interval_days=interval_days,
            time_of_day=time_of_day,
            timezone=series.timezone,
        )
    )


async def test_outdated_materialization_creates_open_row_and_advances_watermark() -> None:
    """Outdated materialization creates one open snapshot and advances the watermark."""
    repository = FakeTaskManagementRepository()
    series = make_timed_series(
        repository,
        materialized_through=datetime(2026, 11, 4, 8, 0, tzinfo=UTC),
    )

    created = await make_materializer(repository).materialize_outdated(NOW)

    assert created == 1
    task = next(iter(repository.tasks.values()))
    assert task.completed_at is None
    assert task.series_id == series.id
    assert task.original_occurrence_on == TARGET
    assert task.due_at == localize_wall_time(TARGET, time(10, 0), ZoneInfo("UTC"))
    assert series.materialized_through == NOW


async def test_outdated_materialization_is_idempotent() -> None:
    """A second outdated run creates no duplicate occurrence rows."""
    repository = FakeTaskManagementRepository()
    series = make_timed_series(
        repository,
        materialized_through=datetime(2026, 11, 4, 8, 0, tzinfo=UTC),
    )
    materializer = make_materializer(repository)

    assert await materializer.materialize_outdated(NOW) == 1
    assert await materializer.materialize_outdated(NOW) == 0

    assert len(repository.tasks) == 1
    assert series.materialized_through == NOW


async def test_outdated_materialization_limits_100_and_resumes_next_run() -> None:
    """The per-series cap stops at 100 rows and the next run resumes after them."""
    repository = FakeTaskManagementRepository()
    starts_on = date(2026, 1, 1)
    series = make_timed_series(
        repository,
        starts_on=starts_on,
        materialized_through=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
        due_time=time(9, 0),
    )
    materializer = make_materializer(repository)
    now = datetime(2026, 5, 21, 12, 0, tzinfo=UTC)

    first = await materializer.materialize_outdated(now, limit=100)

    assert first == 100
    first_watermark = series.materialized_through
    assert datetime(2026, 1, 1, 9, 0, tzinfo=UTC) < first_watermark < now
    second = await materializer.materialize_outdated(now, limit=100)

    assert second == 40
    assert len(repository.tasks) == 140
    assert series.materialized_through == now


async def test_archived_project_advances_watermark_without_rows() -> None:
    """An archived project skips rows but still advances the watermark to now."""
    repository = FakeTaskManagementRepository()
    repository.insert_project(
        make_project(
            project_id=1,
            user_id=USER_ID,
            archived_at=datetime(2026, 11, 1, tzinfo=UTC),
        )
    )
    series = make_timed_series(
        repository,
        project_id=1,
        materialized_through=datetime(2026, 11, 1, 9, 0, tzinfo=UTC),
    )

    created = await make_materializer(repository).materialize_outdated(NOW)

    assert created == 0
    assert repository.tasks == {}
    assert series.materialized_through == NOW


async def test_complete_open_persisted_occurrence_sets_completed_at_and_cancels_deliveries() -> (
    None
):
    """Completing an open persisted occurrence stamps it and cancels deliveries."""
    repository = FakeTaskManagementRepository()
    series = make_timed_series(repository)
    task = repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            series_id=series.id,
            original_occurrence_on=TARGET,
            due_date=TARGET,
            due_time=time(10, 0),
            due_at=localize_wall_time(TARGET, time(10, 0), ZoneInfo("UTC")),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            user_id=USER_ID,
            task_id=task.id,
            next_run_at=datetime(2026, 11, 4, 9, 30, tzinfo=UTC),
        )
    )
    delivery = repository.insert_delivery(
        make_delivery(
            delivery_id=1,
            reminder_id=reminder.id,
            user_id=USER_ID,
            scheduled_for=datetime(2026, 11, 4, 9, 30, tzinfo=UTC),
        )
    )

    completed = await make_materializer(repository).materialize_occurrence(
        USER_ID,
        series.id,
        TARGET,
        completed=True,
        reminder_mode="none",
        now=NOW,
    )

    assert completed.id == task.id
    assert completed.completed_at == NOW
    assert reminder.next_run_at is None
    assert delivery.status == "cancelled"
    assert len(repository.tasks) == 1


async def test_complete_completed_occurrence_is_idempotent() -> None:
    """Completing an already completed occurrence does not duplicate or restamp it."""
    repository = FakeTaskManagementRepository()
    series = make_timed_series(repository)
    first_now = datetime(2026, 11, 4, 9, 0, tzinfo=UTC)
    materializer = make_materializer(repository)

    completed = await materializer.materialize_occurrence(
        USER_ID,
        series.id,
        TARGET,
        completed=True,
        reminder_mode="none",
        now=first_now,
    )
    again = await materializer.materialize_occurrence(
        USER_ID,
        series.id,
        TARGET,
        completed=True,
        reminder_mode="none",
        now=NOW,
    )

    assert again.id == completed.id
    assert again.completed_at == first_now
    assert len(repository.tasks) == 1


async def test_duplicate_materialization_returns_existing_row() -> None:
    """Materializing the same occurrence twice returns the first row."""
    repository = FakeTaskManagementRepository()
    series = make_timed_series(repository)
    materializer = make_materializer(repository)

    first = await materializer.materialize_occurrence(
        USER_ID,
        series.id,
        TARGET,
        completed=False,
        reminder_mode="none",
        now=NOW,
    )
    second = await materializer.materialize_occurrence(
        USER_ID,
        series.id,
        TARGET,
        completed=False,
        reminder_mode="none",
        now=NOW,
    )

    assert second.id == first.id
    assert len(repository.tasks) == 1


async def test_concurrent_insert_reuses_existing_row_without_duplicate() -> None:
    """A concurrent insert conflict reuses the winner without duplicating children."""
    repository = FakeTaskManagementRepository()
    label = repository.insert_label(make_label(label_id=1, user_id=USER_ID))
    series = make_timed_series(repository, reminders_enabled=True)
    add_template_reminder(repository, series, offset_minutes=30)
    repository.series_labels.add((series.id, label.id))

    def insert_competing_row(task: Any) -> None:
        """Insert a winning occurrence with its own child rows."""
        competitor = make_task(
            task_id=99,
            user_id=USER_ID,
            series_id=series.id,
            original_occurrence_on=TARGET,
            due_date=TARGET,
            due_time=time(10, 0),
            due_at=localize_wall_time(TARGET, time(10, 0), ZoneInfo("UTC")),
            reminders_enabled=True,
        )
        repository.insert_task(competitor)
        repository.task_labels.add((competitor.id, label.id))
        repository.insert_reminder(
            make_reminder(
                reminder_id=50,
                user_id=USER_ID,
                task_id=competitor.id,
                next_run_at=datetime(2026, 11, 4, 9, 30, tzinfo=UTC),
            )
        )

    repository.on_add_task_occurrence = insert_competing_row

    materialized = await make_materializer(repository).materialize_occurrence(
        USER_ID,
        series.id,
        TARGET,
        completed=False,
        reminder_mode="future_scheduled",
        now=NOW,
    )

    assert materialized.id == 99
    assert len(repository.tasks) == 1
    assert repository.task_label_calls == []
    assert repository.task_labels == {(99, label.id)}
    assert len(repository.reminders) == 2
    assert repository.reminders[50].task_id == 99


async def test_concurrent_claim_returns_none_without_duplicate() -> None:
    """A series locked by another worker is skipped without creating a row."""
    repository = FakeTaskManagementRepository()
    series = make_timed_series(
        repository,
        materialized_through=datetime(2026, 11, 4, 8, 0, tzinfo=UTC),
    )
    repository.blocked_series_ids.add(series.id)

    created = await make_materializer(repository).materialize_outdated_series(
        USER_ID,
        series.id,
        NOW,
    )

    assert created == 0
    assert repository.tasks == {}
    assert series.materialized_through == datetime(2026, 11, 4, 8, 0, tzinfo=UTC)


async def test_reminder_window_materializes_only_the_due_occurrence() -> None:
    """A due reminder window materializes its occurrence and no future rows."""
    repository = FakeTaskManagementRepository()
    series = make_timed_series(
        repository,
        reminders_enabled=True,
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
    )
    add_template_reminder(repository, series, offset_minutes=30)
    now = datetime(2026, 11, 4, 9, 29, 30, tzinfo=UTC)

    created = await make_materializer(repository).materialize_due_reminders(
        now,
        now + timedelta(minutes=1),
    )

    assert created == 1
    task = next(iter(repository.tasks.values()))
    assert task.original_occurrence_on == TARGET
    reminders = list(repository.reminders.values())
    assert len(reminders) == 2
    instance = next(reminder for reminder in reminders if reminder.task_id is not None)
    assert instance.next_run_at == datetime(2026, 11, 4, 9, 30, tzinfo=UTC)
    assert instance.single_shot is True
    assert len(repository.tasks) == 1


async def test_reminder_skips_excluded_cutoff_existing_and_moved_original_dates() -> None:
    """Exclusions, cutoff, existing rows, and moved originals block materialization."""
    repository = FakeTaskManagementRepository()
    excluded = make_timed_series(
        repository,
        series_id=1,
        reminders_enabled=True,
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
    )
    repository.insert_exclusion(
        make_exclusion(
            user_id=USER_ID,
            series_id=excluded.id,
            occurrence_on=TARGET,
        )
    )
    cutoff = make_timed_series(
        repository,
        series_id=2,
        reminders_enabled=True,
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
    )
    cutoff.repeat_cutoff_on = TARGET
    existing = make_timed_series(
        repository,
        series_id=3,
        reminders_enabled=True,
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
    )
    moved = repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            series_id=existing.id,
            original_occurrence_on=TARGET,
            due_date=TARGET + timedelta(days=1),
            due_time=time(10, 0),
            due_at=localize_wall_time(
                TARGET + timedelta(days=1),
                time(10, 0),
                ZoneInfo("UTC"),
            ),
        )
    )
    for series in (excluded, cutoff, existing):
        add_template_reminder(repository, series, offset_minutes=30)
    now = datetime(2026, 11, 4, 9, 29, 30, tzinfo=UTC)

    created = await make_materializer(repository).materialize_due_reminders(
        now,
        now + timedelta(minutes=1),
    )

    assert created == 0
    assert list(repository.tasks.values()) == [moved]


async def test_scheduled_reminder_on_non_occurrence_day_moves_to_next_occurrence() -> None:
    """A scheduled slot landing off the grid moves to the next occurrence date."""
    repository = FakeTaskManagementRepository()
    series = make_series(
        series_id=1,
        user_id=USER_ID,
        starts_on=date(2026, 11, 1),
        time_of_day=time(10, 0),
        timezone="UTC",
        repeat_period="day",
        repeat_interval=2,
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
        reminders_enabled=True,
    )
    repository.insert_series(series)
    add_template_reminder(
        repository,
        series,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        interval_days=1,
        time_of_day=time(8, 0),
    )

    await make_materializer(repository).materialize_occurrence(
        USER_ID,
        series.id,
        date(2026, 11, 1),
        completed=False,
        reminder_mode="future_scheduled",
        now=datetime(2026, 11, 1, 12, 0, tzinfo=UTC),
    )

    instance = next(
        reminder for reminder in repository.reminders.values() if reminder.task_id is not None
    )
    assert instance.next_run_at == datetime(2026, 11, 3, 8, 0, tzinfo=UTC)


def make_weekly_scheduled_series(
    repository: FakeTaskManagementRepository,
    *,
    repeat_cutoff_on: date | None = None,
) -> Any:
    """Insert a weekly series with a daily scheduled reminder at 09:00."""
    series = make_series(
        series_id=1,
        user_id=USER_ID,
        starts_on=date(2026, 11, 2),
        time_of_day=time(10, 0),
        timezone="UTC",
        repeat_period="week",
        repeat_interval=1,
        repeat_cutoff_on=repeat_cutoff_on,
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
        reminders_enabled=True,
    )
    repository.insert_series(series)
    add_template_reminder(
        repository,
        series,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        interval_days=1,
        time_of_day=time(9, 0),
    )
    return series


async def test_scheduled_reminder_is_not_armed_after_repeat_cutoff() -> None:
    """A scheduled slot moved beyond the cutoff is not armed on a later instance."""
    repository = FakeTaskManagementRepository()
    series = make_weekly_scheduled_series(
        repository,
        repeat_cutoff_on=date(2026, 11, 10),
    )

    await make_materializer(repository).materialize_occurrence(
        USER_ID,
        series.id,
        date(2026, 11, 9),
        completed=False,
        reminder_mode="future_scheduled",
        now=datetime(2026, 11, 9, 12, 0, tzinfo=UTC),
    )

    assert [reminder for reminder in repository.reminders.values() if reminder.task_id] == []


async def test_scheduled_reminder_is_not_armed_on_excluded_moved_date() -> None:
    """A scheduled slot moved onto an excluded date is not armed."""
    repository = FakeTaskManagementRepository()
    series = make_weekly_scheduled_series(repository)
    repository.insert_exclusion(
        make_exclusion(
            user_id=USER_ID,
            series_id=series.id,
            occurrence_on=date(2026, 11, 16),
        )
    )

    await make_materializer(repository).materialize_occurrence(
        USER_ID,
        series.id,
        date(2026, 11, 9),
        completed=False,
        reminder_mode="future_scheduled",
        now=datetime(2026, 11, 9, 12, 0, tzinfo=UTC),
    )

    assert [reminder for reminder in repository.reminders.values() if reminder.task_id] == []


async def test_moved_scheduled_slot_is_carried_onto_the_triggered_instance() -> None:
    """Due-window materialization keeps the moved slot that selected the row."""
    repository = FakeTaskManagementRepository()
    make_weekly_scheduled_series(repository)
    now = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)

    created = await make_materializer(repository).materialize_due_reminders(
        now,
        now + timedelta(minutes=1),
    )

    assert created == 1
    task = next(iter(repository.tasks.values()))
    assert task.original_occurrence_on == date(2026, 11, 9)
    instance = next(
        reminder for reminder in repository.reminders.values() if reminder.task_id == task.id
    )
    assert instance.next_run_at == datetime(2026, 11, 9, 9, 0, tzinfo=UTC)


async def test_outdated_keeps_future_scheduled_and_drops_past_before_due() -> None:
    """Outdated snapshots keep future scheduled reminders and skip past before-due ones."""
    repository = FakeTaskManagementRepository()
    series = make_timed_series(
        repository,
        starts_on=date(2026, 11, 1),
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
        due_time=time(9, 0),
        reminders_enabled=True,
    )
    add_template_reminder(repository, series, offset_minutes=30)
    add_template_reminder(
        repository,
        series,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        interval_days=1,
        time_of_day=time(18, 0),
    )
    now = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)

    created = await make_materializer(repository).materialize_outdated(now)

    assert created == 3
    instance = [reminder for reminder in repository.reminders.values() if reminder.task_id]
    assert instance
    assert all(reminder.kind == ReminderKind.SCHEDULED.value for reminder in instance)
    assert all(reminder.next_run_at is not None for reminder in instance)
    assert all(reminder.next_run_at > now for reminder in instance)


async def test_materialization_snapshots_labels_and_reminders_with_single_shot() -> None:
    """Instance snapshots copy labels and template reminders as single-shot rules."""
    repository = FakeTaskManagementRepository()
    label = repository.insert_label(make_label(label_id=1, user_id=USER_ID))
    series = make_timed_series(repository, reminders_enabled=True)
    add_template_reminder(repository, series, offset_minutes=30)
    repository.series_labels.add((series.id, label.id))
    now = datetime(2026, 11, 4, 9, 0, tzinfo=UTC)

    task = await make_materializer(repository).materialize_occurrence(
        USER_ID,
        series.id,
        TARGET,
        completed=False,
        reminder_mode="future_scheduled",
        now=now,
    )

    assert (task.id, label.id) in repository.task_labels
    instance = next(
        reminder for reminder in repository.reminders.values() if reminder.task_id == task.id
    )
    assert instance.single_shot is True
    assert instance.series_id is None


async def test_outdated_candidates_use_injected_now() -> None:
    """Outdated candidate selection is bounded by the injected run instant."""
    repository = FakeTaskManagementRepository()
    caught_up = make_timed_series(
        repository,
        series_id=1,
        materialized_through=NOW,
    )
    behind = make_timed_series(
        repository,
        series_id=2,
        materialized_through=datetime(2026, 11, 4, 11, 0, tzinfo=UTC),
        due_time=time(11, 30),
    )

    created = await make_materializer(repository).materialize_outdated(NOW)

    assert created == 1
    assert repository.materialization_candidate_calls
    assert repository.materialization_candidate_calls[0][0] == NOW
    assert caught_up.id not in {task.series_id for task in repository.tasks.values()}
    assert behind.id in {task.series_id for task in repository.tasks.values()}


async def test_jobs_use_for_update_skip_locked_and_commit_per_series() -> None:
    """The job locks each candidate series and commits after each one."""
    repository = FakeTaskManagementRepository()
    make_timed_series(
        repository,
        series_id=1,
        materialized_through=datetime(2026, 11, 4, 8, 0, tzinfo=UTC),
    )
    make_timed_series(
        repository,
        series_id=2,
        materialized_through=datetime(2026, 11, 4, 8, 0, tzinfo=UTC),
    )
    materializer = make_materializer(repository)

    created = await run_outdated_materialization(
        materializer,
        repository,
        repository,
        now=NOW,
        batch_size=10,
    )

    assert created == 2
    assert set(repository.locked_series_reads) >= {1, 2}
    assert repository.commits == 2
    assert repository.rollbacks == 0


async def test_reminder_materialization_drains_pages_without_starving_later_series() -> None:
    """Reminder pages are drained so later series are not permanently starved."""
    repository = FakeTaskManagementRepository()
    now = datetime(2026, 11, 4, 9, 29, 30, tzinfo=UTC)
    for series_id in range(1, 6):
        series = make_timed_series(
            repository,
            series_id=series_id,
            reminders_enabled=True,
            materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
        )
        add_template_reminder(repository, series, offset_minutes=30)
    materializer = make_materializer(repository)

    created = await run_due_reminder_materialization(
        materializer,
        repository,
        repository,
        now=now,
        window_end=now + timedelta(minutes=1),
        batch_size=2,
    )

    assert created == 5
    assert {task.series_id for task in repository.tasks.values()} == {1, 2, 3, 4, 5}
    assert len(repository.reminder_candidate_calls) >= 3
    assert any(call[2] is not None for call in repository.reminder_candidate_calls)


async def test_reminder_job_uses_injected_now_window() -> None:
    """The injected now/window bounds which reminder occurrences are materialized."""
    repository = FakeTaskManagementRepository()
    series = make_timed_series(
        repository,
        reminders_enabled=True,
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
    )
    add_template_reminder(repository, series, offset_minutes=30)
    materializer = make_materializer(repository)

    before_window = datetime(2026, 11, 4, 8, 0, tzinfo=UTC)
    assert (
        await run_due_reminder_materialization(
            materializer,
            repository,
            repository,
            now=before_window,
            window_end=before_window + timedelta(minutes=1),
        )
        == 0
    )
    assert repository.tasks == {}

    in_window = datetime(2026, 11, 4, 9, 29, 30, tzinfo=UTC)
    assert (
        await run_due_reminder_materialization(
            materializer,
            repository,
            repository,
            now=in_window,
            window_end=in_window + timedelta(minutes=1),
        )
        == 1
    )
    assert len(repository.tasks) == 1


async def test_reminder_job_materializes_slot_when_worker_starts_after_minute_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A minute-aligned slot is not lost when the worker starts after :00."""
    repository = FakeTaskManagementRepository()
    series = make_timed_series(
        repository,
        reminders_enabled=True,
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
    )
    add_template_reminder(repository, series, offset_minutes=30)
    runtime = MaterializationRuntime(
        materializer=make_materializer(repository),
        series_repository=repository,
        unit_of_work=repository,
    )
    late_now = datetime(2026, 11, 4, 9, 30, 0, 50_000, tzinfo=UTC)

    class FrozenDateTime(datetime):
        """Datetime double pinning the job start to a late minute instant."""

        @classmethod
        def now(cls, tz: Any = None) -> FrozenDateTime:
            """Return the pinned instant."""
            return cast(FrozenDateTime, late_now)

    monkeypatch.setattr(materialization, "datetime", FrozenDateTime)
    monkeypatch.setattr(
        materialization,
        "build_materialization_runtime",
        lambda _session: runtime,
    )

    await materialize_due_occurrence_reminders(session=cast(AsyncSession, object()))

    assert len(repository.tasks) == 1
    instance = next(
        reminder for reminder in repository.reminders.values() if reminder.task_id is not None
    )
    assert instance.next_run_at == datetime(2026, 11, 4, 9, 30, tzinfo=UTC)


async def test_reminder_window_materializes_first_scheduled_occurrence_before_due() -> None:
    """A scheduled reminder fires on the first occurrence date even before its due time."""
    repository = FakeTaskManagementRepository()
    series = make_series(
        series_id=1,
        user_id=USER_ID,
        starts_on=date(2026, 11, 9),
        time_of_day=time(18, 0),
        timezone="UTC",
        repeat_period="week",
        repeat_interval=1,
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
        reminders_enabled=True,
    )
    repository.insert_series(series)
    add_template_reminder(
        repository,
        series,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        interval_days=1,
        time_of_day=time(14, 0),
    )

    now = datetime(2026, 11, 9, 14, 0, 0, 50_000, tzinfo=UTC)
    created = await make_materializer(repository).materialize_due_reminders(
        now.replace(second=0, microsecond=0) - timedelta(minutes=1),
        now.replace(second=0, microsecond=0) + timedelta(minutes=1),
    )

    assert created == 1
    task = next(iter(repository.tasks.values()))
    assert task.original_occurrence_on == date(2026, 11, 9)
    instance = next(
        reminder for reminder in repository.reminders.values() if reminder.task_id == task.id
    )
    assert instance.next_run_at == datetime(2026, 11, 9, 14, 0, tzinfo=UTC)


async def test_outdated_materialization_keeps_scheduled_slot_in_the_current_minute() -> None:
    """A scheduled slot equal to the current minute survives outdated materialization."""
    repository = FakeTaskManagementRepository()
    series = make_timed_series(
        repository,
        due_time=time(10, 0),
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
        reminders_enabled=True,
    )
    add_template_reminder(
        repository,
        series,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        interval_days=1,
        time_of_day=time(10, 0),
    )
    now = datetime(2026, 11, 4, 10, 0, 0, 50_000, tzinfo=UTC)

    created = await make_materializer(repository).materialize_outdated_series(
        USER_ID,
        series.id,
        now,
    )

    assert created >= 1
    task = next(iter(repository.tasks.values()))
    instance = next(
        reminder for reminder in repository.reminders.values() if reminder.task_id == task.id
    )
    assert instance.next_run_at == datetime(2026, 11, 4, 10, 0, tzinfo=UTC)


def test_job_cron_every_minute() -> None:
    """Both materialization jobs are scheduled every minute."""
    assert materialize_outdated_occurrences.labels["schedule"][0]["cron"] == "* * * * *"
    assert materialize_due_occurrence_reminders.labels["schedule"][0]["cron"] == "* * * * *"
    assert (
        materialize_outdated_occurrences.labels["schedule"][0]["schedule_id"]
        == "task-outdated-materialization"
    )
    assert (
        materialize_due_occurrence_reminders.labels["schedule"][0]["schedule_id"]
        == "task-reminder-materialization"
    )


def test_materializer_does_not_use_legacy_series_materializer() -> None:
    """The new materializer module imports no legacy generation service."""
    source = __import__(
        "backend.application.task_management.occurrence_materializer",
        fromlist=["__file__"],
    )
    assert source.__file__ is not None
    text = Path(source.__file__).read_text(encoding="utf-8")

    assert "SeriesMaterializer" not in text
    assert "series_generation" not in text


def test_worker_registers_materialization_jobs(monkeypatch: Any) -> None:
    """The worker entrypoint imports and registers both materialization jobs."""
    settings = Settings(_env_file=None, app_env="staging")
    monkeypatch.setattr("backend.core.config.get_settings", lambda: settings)
    worker = importlib.import_module("backend.tasks.worker")

    assert worker.materialize_outdated_occurrences is materialize_outdated_occurrences
    assert worker.materialize_due_occurrence_reminders is materialize_due_occurrence_reminders
    assert worker.broker.find_task("materialize_outdated_occurrences") is not None
    assert worker.broker.find_task("materialize_due_occurrence_reminders") is not None


def test_worker_command_includes_materialization_module() -> None:
    """The compose worker command loads the materialization task module."""
    worker_section = Path("compose.yml").read_text(encoding="utf-8").split("  worker:", 1)[1]
    worker_command = worker_section.split("  scheduler:", 1)[0]

    assert "backend.tasks.materialization" in worker_command
    assert "backend.tasks.generation" not in worker_command


def test_scheduler_command_includes_materialization_module() -> None:
    """The compose scheduler command loads materialization instead of generation."""
    scheduler_section = Path("compose.yml").read_text(encoding="utf-8").split("  scheduler:", 1)[1]

    assert "backend.tasks.materialization" in scheduler_section
    assert "backend.tasks.generation" not in scheduler_section


def test_fixed_now_is_stable() -> None:
    """The shared fake clock remains the documented test instant."""
    assert fixed_now() == datetime(2026, 11, 4, 12, 0, tzinfo=UTC)
