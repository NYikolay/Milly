"""Taskiq jobs that materialize lazy recurring-task occurrences."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy.ext.asyncio import AsyncSession
from taskiq import TaskiqDepends

from backend.application.ports.task_management import SeriesRepository
from backend.application.ports.unit_of_work import UnitOfWork
from backend.application.task_management.occurrence_materializer import (
    OccurrenceMaterializer,
)
from backend.composition.task_management import (
    MaterializationRuntime,
    build_materialization_runtime,
)
from backend.tasks.broker import broker
from backend.tasks.deps import get_task_session

logger = structlog.get_logger(__name__)

_DEFAULT_BATCH_SIZE = 100

__all__ = [
    "MaterializationRuntime",
    "build_materialization_runtime",
    "materialize_due_occurrence_reminders",
    "materialize_outdated_occurrences",
    "reminder_materialization_window",
    "run_due_reminder_materialization",
    "run_outdated_materialization",
]


def reminder_materialization_window(now: datetime) -> tuple[datetime, datetime]:
    """
    Resolve the reminder materialization window around a job start instant.

    Purpose:
        Keep minute-aligned reminder slots inside the window even when the
        scheduler or worker starts a few milliseconds after the minute
        boundary.

    Args:
        now: Instant when the materialization job started.

    Returns:
        tuple[datetime, datetime]: Inclusive window start one minute before the
            current minute and exclusive window end one minute after it.

    Notes:
        - Slots are minute-aligned, so a run at ``09:30:00.050`` must still
          consider the ``09:30:00`` slot.
        - Overlapping runs are safe because occurrence materialization is
          idempotent and existing rows are skipped.
    """
    minute_start = now.replace(second=0, microsecond=0)
    return minute_start - timedelta(minutes=1), minute_start + timedelta(minutes=1)


async def run_outdated_materialization(
    materializer: OccurrenceMaterializer,
    series_repository: SeriesRepository,
    unit_of_work: UnitOfWork,
    *,
    now: datetime,
    batch_size: int = _DEFAULT_BATCH_SIZE,
) -> int:
    """
    Drain keyset pages of outdated series and commit after each series.

    Purpose:
        Materialize every eligible series in one run while keeping per-series
        failures isolated.

    Args:
        materializer: Occurrence materializer.
        series_repository: Candidate reader with ``FOR UPDATE SKIP LOCKED``.
        unit_of_work: Transaction boundary committed after each series.
        now: Current instant closing the outdated interval.
        batch_size: Maximum candidate series per page.

    Returns:
        int: Number of newly created occurrence rows.

    Notes:
        - Keyset pagination prevents a deterministic ``LIMIT`` from starving
          series that sort after the first page.
        - Unexpected per-series errors roll back only that series and are
          logged with a traceback; the cursor still advances.
        - Commits after each series; a failed series is retried on the next run
          because its watermark did not advance.
    """
    created = 0
    cursor: tuple[int, int] | None = None
    while True:
        candidates = await series_repository.list_materialization_candidates(
            now,
            batch_size,
            after=cursor,
        )
        if not candidates:
            break
        for user_id, series_id in candidates:
            cursor = (user_id, series_id)
            try:
                created += await materializer.materialize_outdated_series(
                    user_id,
                    series_id,
                    now,
                    limit=batch_size,
                )
                await unit_of_work.commit()
            except Exception as error:
                await unit_of_work.rollback()
                logger.warning(
                    "task.outdated_materialization_failed",
                    user_id=user_id,
                    series_id=series_id,
                    error_type=type(error).__name__,
                    exc_info=True,
                )
    return created


async def run_due_reminder_materialization(
    materializer: OccurrenceMaterializer,
    series_repository: SeriesRepository,
    unit_of_work: UnitOfWork,
    *,
    now: datetime,
    window_end: datetime,
    batch_size: int = _DEFAULT_BATCH_SIZE,
) -> int:
    """
    Drain keyset pages of reminder-window series and commit after each series.

    Purpose:
        Materialize every occurrence whose reminder fires in the dispatch
        window without starving later series behind the candidate limit.

    Args:
        materializer: Occurrence materializer.
        series_repository: Reminder candidate reader with
            ``FOR UPDATE SKIP LOCKED``.
        unit_of_work: Transaction boundary committed after each series.
        now: Inclusive start of the dispatch window.
        window_end: Exclusive end of the dispatch window.
        batch_size: Maximum candidate series per page.

    Returns:
        int: Number of newly created occurrence rows.

    Notes:
        - Candidate eligibility is nearly permanent, so draining every keyset
          page is what guarantees rotation through all reminder-enabled series.
        - Unexpected per-series errors roll back only that series and are
          logged with a traceback; the cursor still advances.
        - Commits after each series.
    """
    created = 0
    cursor: tuple[int, int] | None = None
    while True:
        candidates = await series_repository.list_reminder_materialization_candidates(
            now,
            window_end,
            batch_size,
            after=cursor,
        )
        if not candidates:
            break
        for user_id, series_id in candidates:
            cursor = (user_id, series_id)
            try:
                created += await materializer.materialize_reminder_series(
                    user_id,
                    series_id,
                    now,
                    window_end,
                )
                await unit_of_work.commit()
            except Exception as error:
                await unit_of_work.rollback()
                logger.warning(
                    "task.reminder_materialization_failed",
                    user_id=user_id,
                    series_id=series_id,
                    error_type=type(error).__name__,
                    exc_info=True,
                )
    return created


@broker.task(
    task_name="materialize_outdated_occurrences",
    schedule=[{"cron": "* * * * *", "schedule_id": "task-outdated-materialization"}],
)
async def materialize_outdated_occurrences(
    session: AsyncSession = TaskiqDepends(get_task_session),  # noqa: B008
) -> None:
    """
    Materialize overdue occurrences for every eligible series.

    Purpose:
        Run the lazy replacement for eager series generation once per minute.

    Args:
        session: Task-scoped database session provided by taskiq.

    Returns:
        None: Counts are logged; per-series transactions are committed inside.

    Notes:
        - The label schedule runs the job every minute.
        - Candidate rows are locked with ``FOR UPDATE SKIP LOCKED``.
        - Each series owns its commit, so one failure does not roll back the
          rest of the run.
    """
    runtime = build_materialization_runtime(session)
    created = await run_outdated_materialization(
        runtime.materializer,
        runtime.series_repository,
        runtime.unit_of_work,
        now=datetime.now(UTC),
    )
    logger.info("task.outdated_occurrences_materialized", count=created)


@broker.task(
    task_name="materialize_due_occurrence_reminders",
    schedule=[{"cron": "* * * * *", "schedule_id": "task-reminder-materialization"}],
)
async def materialize_due_occurrence_reminders(
    session: AsyncSession = TaskiqDepends(get_task_session),  # noqa: B008
) -> None:
    """
    Materialize occurrences with a reminder slot in the current minute.

    Purpose:
        Create the task row and instance reminders just before delivery.

    Args:
        session: Task-scoped database session provided by taskiq.

    Returns:
        None: Counts are logged; per-series transactions are committed inside.

    Notes:
        - The label schedule runs the job every minute.
        - The dispatch window covers the previous and current minute so a
          minute-aligned slot is not lost when the worker starts after ``:00``.
        - Candidate pages are drained by keyset so later series are not
          starved by a deterministic page boundary.
    """
    window_start, window_end = reminder_materialization_window(datetime.now(UTC))
    runtime = build_materialization_runtime(session)
    created = await run_due_reminder_materialization(
        runtime.materializer,
        runtime.series_repository,
        runtime.unit_of_work,
        now=window_start,
        window_end=window_end,
    )
    logger.info("task.due_occurrence_reminders_materialized", count=created)
