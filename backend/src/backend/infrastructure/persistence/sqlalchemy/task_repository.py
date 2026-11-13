"""SQLAlchemy implementation of the task persistence port."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    and_,
    delete,
    false,
    literal_column,
    or_,
    select,
    update,
)
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.entities import Label, Task, TaskLabel, TaskReminder
from backend.domain.task_management.models import TaskFilters, TaskListCursor
from backend.infrastructure.persistence.sqlalchemy.mappers import (
    apply_task,
    label_to_entity,
    reminder_to_entity,
    task_to_entity,
)
from backend.models.label import Label as LabelRow
from backend.models.project import Project as ProjectRow
from backend.models.task import Task as TaskRow
from backend.models.task_label import TaskLabel as TaskLabelRow
from backend.models.task_reminder import TaskReminder as TaskReminderRow
from backend.models.task_series import TaskSeries as TaskSeriesRow

_SERIES_CONTENT_FIELDS = frozenset({"title", "description", "priority", "reminders_enabled"})


class SqlAlchemyTaskRepository:
    """SQLAlchemy implementation of the task persistence contract."""

    def __init__(self, session: AsyncSession) -> None:
        """
        Initialize the task adapter with a request-scoped session.

        Purpose:
            Bind task reads and writes to the caller's unit of work.

        Args:
            session: Async SQLAlchemy session owned by the caller.

        Notes:
            - The adapter never closes the session or commits; the caller
              controls the transaction boundary.
        """
        self._session = session

    async def list_tasks(
        self,
        user_id: int,
        *,
        date_start: datetime | None,
        date_end: datetime | None,
        project_ids: Sequence[int],
        priorities: Sequence[str],
        status: str,
        recurrence: str,
        query: str | None,
        include_archived_projects: bool,
        now: datetime,
        limit: int,
        after_due_at: datetime | None,
        after_task_id: int | None,
    ) -> Sequence[Task]:
        """
        List non-deleted tasks using the service-level filters.

        Purpose:
            Power the task list with date, project, priority, status,
            recurrence, text, and archive filters, returning at most one page.

        Args:
            user_id: Owner identifier.
            date_start: Inclusive lower bound for ``due_at``.
            date_end: Exclusive upper bound for ``due_at``.
            project_ids: Restrict to these project identifiers when non-empty.
            priorities: Restrict to these priority values when non-empty.
            status: One of ``all``, ``open``, ``completed``, or ``overdue``.
            recurrence: One of ``all``, ``one_off``, or ``recurring``.
            query: Case-insensitive title/description substring.
            include_archived_projects: Whether tasks in archived projects are
                included.
            now: Current instant used to evaluate the overdue status.
            limit: Maximum number of tasks to return.
            after_due_at: Legacy cursor due time of the last task on the
                previous page.
            after_task_id: Legacy cursor identifier of the last task on the
                previous page.

        Returns:
            Sequence[Task]: Matching domain tasks ordered by
                ``(due_date, all_day, due_time, id)``.

        Notes:
            - The legacy due-time cursor predicate is applied only when both
              cursor values are provided.
            - Soft-deleted series still determine the recurrence of their
              generated tasks.
            - Performs no writes and does not commit.
        """
        statement = select(TaskRow).where(
            TaskRow.user_id == user_id,
            TaskRow.deleted_at.is_(None),
        )
        if date_start is not None:
            statement = statement.where(TaskRow.due_at >= date_start)
        if date_end is not None:
            statement = statement.where(TaskRow.due_at < date_end)
        if project_ids:
            statement = statement.where(TaskRow.project_id.in_(project_ids))
        if priorities:
            statement = statement.where(TaskRow.priority.in_(priorities))
        if status == "open":
            statement = statement.where(TaskRow.completed_at.is_(None))
        elif status == "completed":
            statement = statement.where(TaskRow.completed_at.is_not(None))
        elif status == "overdue":
            statement = statement.where(
                TaskRow.completed_at.is_(None),
                TaskRow.due_at < now,
            )
        if recurrence == "one_off":
            statement = statement.where(TaskRow.series_id.is_(None))
        elif recurrence == "recurring":
            statement = statement.where(TaskRow.series_id.is_not(None))
        if query:
            pattern = f"%{query}%"
            statement = statement.where(
                or_(
                    TaskRow.title.ilike(pattern),
                    TaskRow.description.ilike(pattern),
                )
            )
        if not include_archived_projects:
            active_project_ids = select(ProjectRow.id).where(
                ProjectRow.user_id == user_id,
                ProjectRow.deleted_at.is_(None),
                ProjectRow.archived_at.is_(None),
            )
            statement = statement.where(
                or_(
                    TaskRow.project_id.is_(None),
                    TaskRow.project_id.in_(active_project_ids),
                )
            )
        if after_due_at is not None and after_task_id is not None:
            statement = statement.where(
                or_(
                    TaskRow.due_at > after_due_at,
                    and_(
                        TaskRow.due_at == after_due_at,
                        TaskRow.id > after_task_id,
                    ),
                )
            )
        result = await self._session.execute(
            statement.order_by(
                TaskRow.due_date,
                TaskRow.all_day,
                TaskRow.due_time,
                TaskRow.id,
            ).limit(limit)
        )
        return [task_to_entity(row) for row in result.scalars().all()]

    async def get_task_by_series_occurrence(
        self,
        user_id: int,
        series_id: int,
        original_occurrence_on: date,
        *,
        for_update: bool = False,
        include_deleted: bool = False,
    ) -> Task | None:
        """
        Load a series task by its stable original occurrence date.

        Purpose:
            Resolve a persisted occurrence after it has been moved to another
            due date, while preserving tenant isolation and optional locking.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            original_occurrence_on: Stable occurrence date on the series grid.
            for_update: Whether to lock the matching row until the transaction
                ends.
            include_deleted: Whether a soft-deleted row may be returned.

        Returns:
            Task | None: The matching domain task, or ``None``.

        Notes:
            - Filters by ``user_id``, ``series_id``, and
              ``original_occurrence_on``; never by the moved ``due_date``.
            - Excludes soft-deleted rows unless ``include_deleted`` is set.
            - Performs no writes and does not commit.
        """
        statement = select(TaskRow).where(
            TaskRow.user_id == user_id,
            TaskRow.series_id == series_id,
            TaskRow.original_occurrence_on == original_occurrence_on,
        )
        if not include_deleted:
            statement = statement.where(TaskRow.deleted_at.is_(None))
        if for_update:
            statement = statement.with_for_update()
        result = await self._session.execute(statement)
        row = result.scalar_one_or_none()
        return task_to_entity(row) if row is not None else None

    async def list_tasks_in_due_date_range(
        self,
        user_id: int,
        start_on: date,
        end_on: date,
        *,
        after: TaskListCursor | None,
        limit: int,
        filters: TaskFilters,
    ) -> Sequence[Task]:
        """
        List persisted tasks in an inclusive local due-date range.

        Purpose:
            Feed the merged persisted/virtual task list using local calendar
            dates instead of UTC ``due_at`` day bounds.

        Args:
            user_id: Owner identifier.
            start_on: Inclusive lower local due date.
            end_on: Inclusive upper local due date.
            after: Ordering key of the last merged item on the previous page.
            limit: Maximum number of tasks to return.
            filters: Project, priority, status, recurrence, text, and archive
                filters.

        Returns:
            Sequence[Task]: Matching domain tasks ordered by
                ``(due_date, all_day, due_time, id)``.

        Notes:
            - A cursor from a persisted task excludes that task and earlier
              identifiers at the same ordering key.
            - A cursor from a virtual series occurrence includes persisted
              tasks that share its ordering key because tasks sort after
              series entries.
            - Performs no writes and does not commit.
        """
        statement = select(TaskRow).where(
            TaskRow.user_id == user_id,
            TaskRow.deleted_at.is_(None),
            TaskRow.due_date.between(start_on, end_on),
        )
        if filters.project_ids:
            statement = statement.where(TaskRow.project_id.in_(filters.project_ids))
        if filters.priorities:
            statement = statement.where(
                TaskRow.priority.in_(tuple(priority.value for priority in filters.priorities))
            )
        if filters.status == "open":
            statement = statement.where(TaskRow.completed_at.is_(None))
        elif filters.status == "completed":
            statement = statement.where(TaskRow.completed_at.is_not(None))
        elif filters.status == "overdue":
            statement = statement.where(
                TaskRow.completed_at.is_(None),
                TaskRow.due_at < datetime.now(UTC),
            )
        if filters.recurrence == "one_off":
            statement = statement.where(TaskRow.series_id.is_(None))
        elif filters.recurrence == "recurring":
            statement = statement.where(TaskRow.series_id.is_not(None))
        if filters.repeat_period is not None:
            statement = statement.join(
                TaskSeriesRow,
                and_(
                    TaskSeriesRow.id == TaskRow.series_id,
                    TaskSeriesRow.user_id == user_id,
                ),
            ).where(TaskSeriesRow.repeat_period == filters.repeat_period.value)
        if filters.query:
            pattern = f"%{filters.query}%"
            statement = statement.where(
                or_(
                    TaskRow.title.ilike(pattern),
                    TaskRow.description.ilike(pattern),
                )
            )
        if not filters.include_archived_projects:
            active_project_ids = select(ProjectRow.id).where(
                ProjectRow.user_id == user_id,
                ProjectRow.deleted_at.is_(None),
                ProjectRow.archived_at.is_(None),
            )
            statement = statement.where(
                or_(
                    TaskRow.project_id.is_(None),
                    TaskRow.project_id.in_(active_project_ids),
                )
            )
        if after is not None:
            statement = statement.where(_task_cursor_after(after))
        result = await self._session.execute(
            statement.order_by(
                TaskRow.due_date,
                TaskRow.all_day,
                TaskRow.due_time,
                TaskRow.id,
            ).limit(limit)
        )
        return [task_to_entity(row) for row in result.scalars().all()]

    async def list_series_tasks_by_date(
        self,
        user_id: int,
        series_id: int,
        due_date: date,
    ) -> Sequence[Task]:
        """
        List non-deleted tasks of a series on one local due date.

        Purpose:
            Detect persisted occurrences that share a due date, including moved
            instances whose original occurrence differs.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            due_date: Local due date to match.

        Returns:
            Sequence[Task]: Matching tasks ordered by
                ``(all_day, due_time, id)``.

        Notes:
            - Multiple tasks may share a due date by design.
            - Performs no writes and does not commit.
        """
        result = await self._session.execute(
            select(TaskRow)
            .where(
                TaskRow.user_id == user_id,
                TaskRow.series_id == series_id,
                TaskRow.due_date == due_date,
                TaskRow.deleted_at.is_(None),
            )
            .order_by(TaskRow.all_day, TaskRow.due_time, TaskRow.id)
        )
        return [task_to_entity(row) for row in result.scalars().all()]

    async def list_series_due_dates(
        self,
        user_id: int,
        series_id: int,
        start_on: date,
        end_on: date,
    ) -> set[date]:
        """
        List distinct original occurrence dates materialized for a series.

        Purpose:
            Suppress virtual occurrences for dates that already have a
            non-deleted persisted row, including moved rows.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            start_on: Inclusive lower occurrence date.
            end_on: Inclusive upper occurrence date.

        Returns:
            set[date]: Distinct non-deleted ``original_occurrence_on`` values.

        Notes:
            - Tasks that share a ``due_date`` still contribute their own
              distinct original occurrence dates.
            - Performs no writes and does not commit.
        """
        result = await self._session.execute(
            select(TaskRow.original_occurrence_on)
            .where(
                TaskRow.user_id == user_id,
                TaskRow.series_id == series_id,
                TaskRow.deleted_at.is_(None),
                TaskRow.original_occurrence_on.is_not(None),
                TaskRow.original_occurrence_on.between(start_on, end_on),
            )
            .distinct()
        )
        return {
            occurrence_on for occurrence_on in result.scalars().all() if occurrence_on is not None
        }

    async def list_series_tasks_after_occurrence(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
    ) -> Sequence[Task]:
        """
        List non-deleted series tasks after an original occurrence date.

        Purpose:
            Collect materialized occurrences that follow a selected grid date.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            occurrence_on: Exclusive lower bound on ``original_occurrence_on``.

        Returns:
            Sequence[Task]: Matching tasks ordered by
                ``(original_occurrence_on, id)``.

        Notes:
            - Uses the original occurrence date, not the moved due date.
            - Performs no writes and does not commit.
        """
        result = await self._session.execute(
            select(TaskRow)
            .where(
                TaskRow.user_id == user_id,
                TaskRow.series_id == series_id,
                TaskRow.deleted_at.is_(None),
                TaskRow.original_occurrence_on > occurrence_on,
            )
            .order_by(TaskRow.original_occurrence_on, TaskRow.id)
        )
        return [task_to_entity(row) for row in result.scalars().all()]

    async def add_task_occurrence(self, task: Task) -> Task:
        """
        Persist a materialized series occurrence idempotently.

        Purpose:
            Let completion, reminder, and outdated jobs race safely on the
            partial unique key ``(series_id, original_occurrence_on)``.

        Args:
            task: Occurrence task to insert.

        Returns:
            Task: The inserted task or the existing non-deleted occurrence.

        Raises:
            IntegrityError: If the insert conflicts but no non-deleted
                occurrence can be re-selected.
            ValueError: If the task has no series occurrence identity.

        Notes:
            - The insert runs in a savepoint; a unique conflict rolls back only
              that insert and re-selects the existing non-deleted row.
            - No user-facing conflict is raised for a duplicate occurrence.
            - Flushes but does not commit.
        """
        if task.series_id is None or task.original_occurrence_on is None:
            raise ValueError("Task occurrence requires a series identity")
        row = _new_task_row(task)
        try:
            async with self._session.begin_nested():
                self._session.add(row)
                await self._session.flush()
        except IntegrityError:
            existing = await self.get_task_by_series_occurrence(
                task.user_id,
                task.series_id,
                task.original_occurrence_on,
            )
            if existing is None:
                raise
            return existing
        return task_to_entity(row)

    async def update_series_tasks_content_skipping_overrides(
        self,
        user_id: int,
        series_id: int,
        *,
        values: Mapping[str, object],
    ) -> int:
        """
        Propagate series content to non-deleted tasks with per-field overrides.

        Purpose:
            Apply an ``All tasks`` content edit without overwriting fields that
            were customized through ``This task``.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            values: Content column values keyed by field name. Supported keys
                are ``title``, ``description``, ``priority``, and
                ``reminders_enabled``.

        Returns:
            int: Total number of row updates performed across content columns.

        Raises:
            ValueError: If ``values`` contains a non-content column.

        Notes:
            - Issues one ``UPDATE`` per content column.
            - Each update carries a JSONB containment guard such as
              ``NOT (overridden_fields @> '["title"]'::jsonb)``.
            - Sets ``updated_at`` explicitly.
            - Empty ``values`` is a no-op and does not flush.
            - Flushes but does not commit.
        """
        unsupported = set(values) - _SERIES_CONTENT_FIELDS
        if unsupported:
            fields = ", ".join(sorted(unsupported))
            raise ValueError(f"Unsupported series content fields: {fields}")
        if not values:
            return 0
        now = datetime.now(UTC)
        updated = 0
        for field, value in values.items():
            guard: ColumnElement[bool] = literal_column(
                f"NOT (tasks.overridden_fields @> '{json.dumps([field])}'::jsonb)"
            )
            result = await self._session.execute(
                update(TaskRow)
                .where(
                    TaskRow.user_id == user_id,
                    TaskRow.series_id == series_id,
                    TaskRow.deleted_at.is_(None),
                    guard,
                )
                .values({field: value, "updated_at": now})
                .execution_options(synchronize_session=False)
            )
            updated += cast(CursorResult[Any], result).rowcount or 0
        await self._session.flush()
        return updated

    async def set_series_tasks_project(
        self,
        user_id: int,
        series_id: int,
        project_id: int | None,
    ) -> int:
        """
        Move every non-deleted task of a series to a project.

        Purpose:
            Apply an ``All tasks`` project edit to materialized history.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            project_id: New project identifier, or ``None`` to clear it.

        Returns:
            int: Number of updated task rows.

        Notes:
            - Does not consult ``overridden_fields``; project is a series-level
              field and is never stored as an override.
            - Sets ``updated_at`` explicitly.
            - Flushes but does not commit.
        """
        result = await self._session.execute(
            update(TaskRow)
            .where(
                TaskRow.user_id == user_id,
                TaskRow.series_id == series_id,
                TaskRow.deleted_at.is_(None),
            )
            .values(project_id=project_id, updated_at=datetime.now(UTC))
            .execution_options(synchronize_session=False)
        )
        await self._session.flush()
        return cast(CursorResult[Any], result).rowcount or 0

    async def soft_delete_series_tasks_from_occurrence(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
        now: datetime,
    ) -> int:
        """
        Soft-delete materialized occurrences at or after an original date.

        Purpose:
            Implement ``this_and_following`` deletion/truncation without
            touching earlier history.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            occurrence_on: Inclusive lower bound on ``original_occurrence_on``.
            now: Deletion timestamp.

        Returns:
            int: Number of soft-deleted task rows.

        Notes:
            - Selects by ``original_occurrence_on`` so moved due dates do not
              affect the result.
            - Only non-deleted rows are updated.
            - Flushes but does not commit.
        """
        result = await self._session.execute(
            update(TaskRow)
            .where(
                TaskRow.user_id == user_id,
                TaskRow.series_id == series_id,
                TaskRow.deleted_at.is_(None),
                TaskRow.original_occurrence_on >= occurrence_on,
            )
            .values(deleted_at=now)
            .execution_options(synchronize_session=False)
        )
        await self._session.flush()
        return cast(CursorResult[Any], result).rowcount or 0

    async def soft_delete_all_series_tasks(
        self,
        user_id: int,
        series_id: int,
        now: datetime,
    ) -> int:
        """
        Soft-delete every non-deleted task of a series.

        Purpose:
            Hide all materialized history when a series is deleted.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            now: Deletion timestamp.

        Returns:
            int: Number of soft-deleted task rows.

        Notes:
            - Includes completed and overdue rows.
            - Flushes but does not commit.
        """
        result = await self._session.execute(
            update(TaskRow)
            .where(
                TaskRow.user_id == user_id,
                TaskRow.series_id == series_id,
                TaskRow.deleted_at.is_(None),
            )
            .values(deleted_at=now)
            .execution_options(synchronize_session=False)
        )
        await self._session.flush()
        return cast(CursorResult[Any], result).rowcount or 0

    async def get_task(
        self,
        user_id: int,
        task_id: int,
        *,
        for_update: bool = False,
    ) -> Task | None:
        """
        Load a non-deleted task owned by a user.

        Purpose:
            Resolve a task for reads and serialize mutations when requested.

        Args:
            user_id: Owner identifier.
            task_id: Task identifier.
            for_update: Whether to lock the row until the transaction ends.

        Returns:
            Task | None: The matching domain task, or ``None`` including when
                it belongs to another user or is soft-deleted.

        Notes:
            - Performs no writes and does not commit.
        """
        statement = select(TaskRow).where(
            TaskRow.id == task_id,
            TaskRow.user_id == user_id,
            TaskRow.deleted_at.is_(None),
        )
        if for_update:
            statement = statement.with_for_update()
        result = await self._session.execute(statement)
        row = result.scalar_one_or_none()
        return task_to_entity(row) if row is not None else None

    async def add_task(self, task: Task) -> Task:
        """
        Persist a new task.

        Purpose:
            Store a validated one-off task or generated series instance.

        Args:
            task: Domain task to insert.

        Returns:
            Task: The flushed task mapped back from its ORM row with the
                generated identifier.

        Notes:
            - Inserts a fresh ORM row and never copies the transient domain
              identifier, so the database identity generates the key.
            - Does not write the generated identifier back onto the passed
              domain entity; callers must use the returned task.
            - Flushes but does not commit.
        """
        row = _new_task_row(task)
        self._session.add(row)
        await self._session.flush()
        return task_to_entity(row)

    async def add_tasks(self, tasks: Sequence[Task]) -> Sequence[Task]:
        """
        Persist multiple new tasks in one batch.

        Purpose:
            Materialize generated series instances without one flush per task.

        Args:
            tasks: Domain tasks to insert.

        Returns:
            Sequence[Task]: The inserted tasks mapped back from their ORM rows
                with generated identifiers.

        Notes:
            - Empty input is a no-op and does not flush.
            - Inserts fresh ORM rows and never copies transient domain
              identifiers.
            - Flushes once but does not commit.
        """
        if not tasks:
            return tasks
        rows = [_new_task_row(task) for task in tasks]
        self._session.add_all(rows)
        await self._session.flush()
        return [task_to_entity(row) for row in rows]

    async def save_task(self, task: Task) -> None:
        """
        Persist changes to an existing task.

        Purpose:
            Make service-level mutations of a loaded domain task durable in the
            current unit of work.

        Args:
            task: Task whose persisted fields changed.

        Returns:
            None: The change stays in the current unit of work.

        Raises:
            LookupError: If the task row is not present in the session.

        Notes:
            - A task without an identifier is inserted through ``add_task``.
            - Resolves the tracked row by primary key; the caller is
              responsible for loading the entity through a tenant-scoped read.
            - Flushes but does not commit.
        """
        if not task.id:
            await self.add_task(task)
            return
        row = await self._session.get(TaskRow, task.id)
        if row is None:
            raise LookupError(f"Task {task.id} is not present in the session")
        apply_task(task, row)
        await self._session.flush()

    async def soft_delete_task(
        self,
        task: Task,
        deleted_at: datetime,
        batch_id: UUID | None = None,
    ) -> None:
        """
        Soft-delete a task.

        Purpose:
            Hide a task from reads while preserving its history.

        Args:
            task: Domain task to delete.
            deleted_at: Deletion timestamp.
            batch_id: Optional deletion batch shared with related rows.

        Returns:
            None: The change stays in the current unit of work.

        Notes:
            - Updates the task row by primary key, matching the previous
              ORM-flush behavior for an already tenant-scoped entity.
            - Flushes but does not commit.
        """
        task.deleted_at = deleted_at
        task.deletion_batch_id = batch_id
        await self._session.execute(
            update(TaskRow)
            .where(TaskRow.id == task.id)
            .values(deleted_at=deleted_at, deletion_batch_id=batch_id)
            .execution_options(synchronize_session=False)
        )
        await self._session.flush()

    async def hard_delete_tasks(self, task_ids: Sequence[int], user_id: int) -> None:
        """
        Physically delete owned tasks and their dependent rows.

        Purpose:
            Remove generated instances that no longer belong to a series edit
            or a deleted series while relying on foreign-key cascades for
            labels, reminders, and deliveries.

        Args:
            task_ids: Task identifiers to delete.
            user_id: Owner identifier; tasks of other users are unaffected.

        Returns:
            None: The rows are removed from the current unit of work.

        Notes:
            - Empty input is a no-op and does not flush.
            - Deletes tasks physically, unlike ``soft_delete_task``.
            - Dependent task labels, reminders, and deliveries are removed by
              database cascades.
            - Flushes but does not commit.
        """
        if not task_ids:
            return
        await self._session.execute(
            delete(TaskRow).where(
                TaskRow.id.in_(task_ids),
                TaskRow.user_id == user_id,
            )
        )
        await self._session.flush()

    async def list_task_labels_for_tasks(
        self,
        user_id: int,
        task_ids: Sequence[int],
    ) -> dict[int, Sequence[Label]]:
        """
        List non-deleted labels grouped by task.

        Purpose:
            Enrich a page of task details without one label query per task.

        Args:
            user_id: Owner identifier.
            task_ids: Task identifiers to enrich.

        Returns:
            dict[int, Sequence[Label]]: Assigned domain labels keyed by task
                identifier; tasks without labels are absent.

        Notes:
            - Returns an empty mapping without a query for an empty input.
            - Performs no writes and does not commit.
        """
        if not task_ids:
            return {}
        result = await self._session.execute(
            select(LabelRow, TaskLabelRow.task_id)
            .join(TaskLabelRow, TaskLabelRow.label_id == LabelRow.id)
            .where(
                TaskLabelRow.user_id == user_id,
                TaskLabelRow.task_id.in_(task_ids),
                LabelRow.user_id == user_id,
                LabelRow.deleted_at.is_(None),
            )
            .order_by(TaskLabelRow.task_id, LabelRow.id)
        )
        grouped: dict[int, Sequence[Label]] = {}
        for label_row, task_id in result.all():
            grouped[task_id] = (*grouped.get(task_id, ()), label_to_entity(label_row))
        return grouped

    async def list_task_reminders_for_tasks(
        self,
        user_id: int,
        task_ids: Sequence[int],
    ) -> dict[int, Sequence[TaskReminder]]:
        """
        List reminders grouped by task.

        Purpose:
            Enrich a page of task details without one reminder query per task.

        Args:
            user_id: Owner identifier.
            task_ids: Task identifiers to enrich.

        Returns:
            dict[int, Sequence[TaskReminder]]: Domain reminders keyed by task
                identifier; tasks without reminders are absent.

        Notes:
            - Returns an empty mapping without a query for an empty input.
            - Performs no writes and does not commit.
        """
        if not task_ids:
            return {}
        result = await self._session.execute(
            select(TaskReminderRow)
            .where(
                TaskReminderRow.user_id == user_id,
                TaskReminderRow.task_id.in_(task_ids),
            )
            .order_by(TaskReminderRow.task_id, TaskReminderRow.id)
        )
        grouped: dict[int, Sequence[TaskReminder]] = {}
        for reminder_row in result.scalars().all():
            if reminder_row.task_id is None:
                continue
            grouped[reminder_row.task_id] = (
                *grouped.get(reminder_row.task_id, ()),
                reminder_to_entity(reminder_row),
            )
        return grouped

    async def add_task_labels(
        self,
        task_id: int,
        user_id: int,
        label_ids: Sequence[int],
    ) -> None:
        """
        Assign labels to a task.

        Purpose:
            Copy a validated label selection into ``task_labels``.

        Args:
            task_id: Task identifier.
            user_id: Owner identifier.
            label_ids: Label identifiers to assign.

        Returns:
            None: The changes stay in the current unit of work.

        Notes:
            - Flushes but does not commit, including for an empty selection.
        """
        self._session.add_all(
            TaskLabelRow(task_id=task_id, label_id=label_id, user_id=user_id)
            for label_id in label_ids
        )
        await self._session.flush()

    async def add_task_label_rows(self, rows: Sequence[TaskLabel]) -> None:
        """
        Persist multiple task-label assignments in one batch.

        Purpose:
            Copy the series label set onto every generated instance.

        Args:
            rows: Domain task-label assignment rows to insert.

        Returns:
            None: The changes stay in the current unit of work.

        Notes:
            - Empty input is a no-op and does not flush.
            - Flushes once but does not commit.
        """
        if not rows:
            return
        self._session.add_all([_new_task_label_row(row) for row in rows])
        await self._session.flush()

    async def replace_task_labels(
        self,
        task_id: int,
        user_id: int,
        label_ids: Sequence[int],
    ) -> None:
        """
        Replace all labels assigned to a task.

        Purpose:
            Apply an updated label selection to an existing task.

        Args:
            task_id: Task identifier.
            user_id: Owner identifier.
            label_ids: Complete new label selection.

        Returns:
            None: The changes stay in the current unit of work.

        Notes:
            - Deletes owned assignments first, then inserts the new selection
              through ``add_task_labels``.
            - Flushes but does not commit.
        """
        await self._session.execute(
            delete(TaskLabelRow).where(
                TaskLabelRow.task_id == task_id,
                TaskLabelRow.user_id == user_id,
            )
        )
        await self.add_task_labels(task_id, user_id, label_ids)

    async def list_task_labels(self, user_id: int, task_id: int) -> Sequence[Label]:
        """
        List non-deleted labels assigned to a task.

        Purpose:
            Build the label part of a task detail.

        Args:
            user_id: Owner identifier.
            task_id: Task identifier.

        Returns:
            Sequence[Label]: Assigned non-deleted domain labels ordered by
                identifier.

        Notes:
            - Performs no writes and does not commit.
        """
        result = await self._session.execute(
            select(LabelRow)
            .join(TaskLabelRow, TaskLabelRow.label_id == LabelRow.id)
            .where(
                TaskLabelRow.task_id == task_id,
                TaskLabelRow.user_id == user_id,
                LabelRow.user_id == user_id,
                LabelRow.deleted_at.is_(None),
            )
            .order_by(LabelRow.id)
        )
        return [label_to_entity(row) for row in result.scalars().all()]

    async def list_future_series_tasks(
        self,
        series_id: int,
        user_id: int,
        now: datetime,
    ) -> Sequence[Task]:
        """
        List future, incomplete, non-deleted instances of a series.

        Purpose:
            Select exactly the instances affected by series edits and deletes.

        Args:
            series_id: Series identifier.
            user_id: Owner identifier.
            now: Current instant used as the lower bound.

        Returns:
            Sequence[Task]: Matching domain tasks ordered by due time.

        Notes:
            - Performs no writes and does not commit.
        """
        result = await self._session.execute(
            select(TaskRow)
            .where(
                TaskRow.series_id == series_id,
                TaskRow.user_id == user_id,
                TaskRow.deleted_at.is_(None),
                TaskRow.completed_at.is_(None),
                TaskRow.due_at > now,
            )
            .order_by(TaskRow.due_at, TaskRow.id)
        )
        return [task_to_entity(row) for row in result.scalars().all()]


def _task_cursor_after(cursor: TaskListCursor) -> ColumnElement[bool]:
    """
    Build the lexicographic predicate that follows a merged-list cursor.

    Purpose:
        Page persisted tasks by the stable ordering key
        ``(due_date, all_day, due_time, id)`` while cooperating with virtual
        series occurrences in the merged list.

    Args:
        cursor: Ordering key of the last item on the previous page.

    Returns:
        ColumnElement[bool]: Predicate selecting rows that sort after the
            cursor.

    Notes:
        - A persisted-task cursor excludes the cursor task and earlier ids at
          the same key.
        - A series cursor includes persisted tasks sharing its key because
          ``series:<id>`` sorts before ``task:<id>`` at equal keys.
    """
    same_date = TaskRow.due_date == cursor.due_date
    same_all_day = TaskRow.all_day == cursor.all_day
    later_date = TaskRow.due_date > cursor.due_date
    later_all_day: ColumnElement[bool] = (
        false() if cursor.all_day else and_(same_date, TaskRow.all_day.is_(True))
    )

    if cursor.source == "series":
        same_key_time: ColumnElement[bool]
        if cursor.all_day:
            same_key_time = TaskRow.due_time.is_(None)
        elif cursor.due_time is None:
            same_key_time = TaskRow.due_time.is_not(None)
        else:
            same_key_time = TaskRow.due_time >= cursor.due_time
        return or_(
            later_date,
            later_all_day,
            and_(same_date, same_all_day, same_key_time),
        )

    if cursor.task_id is None:
        return or_(later_date, later_all_day)

    if cursor.all_day:
        later_time = and_(same_date, same_all_day, TaskRow.due_time.is_(None))
        same_time = later_time
    elif cursor.due_time is None:
        later_time = and_(same_date, same_all_day, TaskRow.due_time.is_not(None))
        same_time = and_(
            same_date,
            same_all_day,
            TaskRow.due_time.is_(None),
        )
    else:
        later_time = and_(
            same_date,
            same_all_day,
            TaskRow.due_time > cursor.due_time,
        )
        same_time = and_(
            same_date,
            same_all_day,
            TaskRow.due_time == cursor.due_time,
        )
    return or_(
        later_date,
        later_all_day,
        later_time,
        and_(same_time, TaskRow.id > cursor.task_id),
    )


def _new_task_row(task: Task) -> TaskRow:
    """
    Build a fresh ORM task row from a domain task.

    Purpose:
        Insert new tasks without copying the transient domain identifier, so
        PostgreSQL can generate the primary key.

    Args:
        task: Domain task to insert.

    Returns:
        TaskRow: A transient ORM row populated with persisted fields.

    Notes:
        - The returned row is not added to a session and has no identifier.
    """
    return TaskRow(
        user_id=task.user_id,
        series_id=task.series_id,
        project_id=task.project_id,
        title=task.title,
        description=task.description,
        priority=task.priority,
        due_at=task.due_at,
        due_date=task.due_date,
        due_time=task.due_time,
        all_day=task.all_day,
        timezone=task.timezone,
        deadline_at=task.deadline_at,
        recurrence_locked=task.recurrence_locked,
        original_occurrence_on=task.original_occurrence_on,
        overridden_fields=list(task.overridden_fields),
        completed_at=task.completed_at,
        reminders_enabled=task.reminders_enabled,
        deleted_at=task.deleted_at,
        deletion_batch_id=task.deletion_batch_id,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _new_task_label_row(row: TaskLabel) -> TaskLabelRow:
    """
    Build an ORM task-label row from a domain assignment.

    Purpose:
        Insert generated-instance label assignments from domain entities.

    Args:
        row: Domain task-label assignment to insert.

    Returns:
        TaskLabelRow: A transient ORM row populated with persisted fields.

    Notes:
        - The returned row is not added to a session.
    """
    return TaskLabelRow(
        task_id=row.task_id,
        label_id=row.label_id,
        user_id=row.user_id,
        created_at=row.created_at,
    )
