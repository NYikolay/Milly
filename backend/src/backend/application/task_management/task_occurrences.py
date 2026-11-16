"""Resolves and mutates lazy recurring-task occurrences by original date."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, time

from backend.application.ports.collaborators import SeriesOperations
from backend.application.ports.task_management import SeriesRepository, TaskRepository
from backend.application.task_management.error_descriptions import (
    DELETION_SCOPE_REQUIRED_DESCRIPTION,
    EDIT_SCOPE_REQUIRED_DESCRIPTION,
    OCCURRENCE_NOT_FOUND_DESCRIPTION,
)
from backend.application.task_management.occurrence_catalog import OccurrenceCatalog
from backend.application.task_management.occurrence_materializer import (
    OccurrenceMaterializer,
)
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_mutations import TaskMutationService
from backend.core.errors import BadRequestError, NotFoundError
from backend.domain.entities import Task
from backend.domain.enums import DeletionScope, EditScope, Priority
from backend.domain.task_management.models import (
    UNSET,
    ReminderInput,
    RepeatRule,
    TaskDetail,
    UnsetType,
    VirtualTaskDetail,
)

_OCCURRENCE_NOT_FOUND = "Task occurrence not found"
_EDIT_SCOPE_REQUIRED = "Edit scope is required for recurring task occurrences"
_DELETION_SCOPE_REQUIRED = "Deletion scope is required for recurring task occurrences"

OccurrenceDetail = TaskDetail | VirtualTaskDetail

__all__ = ["OccurrenceDetail", "TaskOccurrenceService"]


class TaskOccurrenceService:
    """Resolves, completes, edits, and deletes series occurrences by original date."""

    def __init__(
        self,
        task_repository: TaskRepository,
        series_repository: SeriesRepository,
        materializer: OccurrenceMaterializer,
        mutations: TaskMutationService,
        series_operations: SeriesOperations,
        catalog: OccurrenceCatalog,
        details: TaskDetails,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """
        Initialize the service with occurrence resolution and mutation ports.

        Purpose:
            Resolve persisted-by-original-date rows first, project virtual
            occurrences second, and delegate all mutation semantics to the
            shared task and series workflows.

        Args:
            task_repository: Persisted occurrence identity reads.
            series_repository: Series template reads and exclusion writes.
            materializer: Idempotent occurrence snapshot creation.
            mutations: ``This task``/``All tasks`` edit and delete rules.
            series_operations: Series truncation and whole-series deletion.
            catalog: Virtual occurrence validation and projection.
            details: Persisted and virtual detail assembly.
            clock: Current-time provider. Defaults to the current UTC time.

        Notes:
            - The service never commits; the request unit of work owns the
              transaction boundary.
        """
        self._tasks = task_repository
        self._series = series_repository
        self._materializer = materializer
        self._mutations = mutations
        self._series_operations = series_operations
        self._catalog = catalog
        self._details = details
        self._clock = clock if clock is not None else lambda: datetime.now(UTC)

    async def get(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
    ) -> OccurrenceDetail:
        """
        Resolve one occurrence by its original grid date.

        Purpose:
            Return a persisted occurrence first, including rows moved to a
            different ``due_date``, and otherwise project a valid virtual
            occurrence from the active template.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            occurrence_on: Original occurrence date on the recurrence grid.

        Returns:
            OccurrenceDetail: The persisted or virtual occurrence detail.

        Raises:
            NotFoundError: If no non-deleted row exists and the date is
                excluded, off-grid, cut off, past the repeat end, or the
                template is soft-deleted.

        Notes:
            - The lookup never uses ``due_date``; moved occurrences remain
              addressable by their original date.
            - Performs no writes and does not commit.
        """
        persisted = await self._tasks.get_task_by_series_occurrence(
            user_id,
            series_id,
            occurrence_on,
        )
        if persisted is not None:
            return await self._details.detail(user_id, persisted)
        series = await self._series.get_series(
            user_id,
            series_id,
            include_deleted=True,
        )
        if series is None or series.deleted_at is not None:
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            )
        virtual = await self._catalog.get_virtual(
            user_id,
            series,
            occurrence_on,
            self._clock(),
        )
        if virtual is None:
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            )
        return virtual

    async def complete(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
        now: datetime | None = None,
    ) -> TaskDetail:
        """
        Complete a virtual or persisted occurrence idempotently.

        Purpose:
            Materialize one completed snapshot when needed, or complete an
            existing open row in place while cancelling its deliveries.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            occurrence_on: Original occurrence date on the recurrence grid.
            now: Current instant. Defaults to the service clock.

        Returns:
            TaskDetail: The completed persisted occurrence detail.

        Raises:
            NotFoundError: If the series is missing or soft-deleted, its
                project is archived or deleted, or the date cannot be
                materialized and no persisted row exists.

        Notes:
            - New rows are not created for archived or deleted projects;
              existing persisted occurrences remain completable.
            - Repeating the call returns the existing completed row without a
              duplicate.
            - Instance reminders are stored without active slots.
            - Locks the series row and does not commit.
        """
        resolved_now = now if now is not None else self._clock()
        task = await self._materializer.materialize_occurrence(
            user_id,
            series_id,
            occurrence_on,
            completed=True,
            reminder_mode="none",
            now=resolved_now,
        )
        return await self._details.detail(user_id, task)

    async def materialize(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
        *,
        now: datetime | None = None,
    ) -> Task:
        """
        Materialize one open occurrence snapshot by original date.

        Purpose:
            Back ``This task`` and ``scope=all`` edits with exactly one open
            row, reusing an existing row when materialization already happened.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            occurrence_on: Original occurrence date on the recurrence grid.
            now: Current instant used for reminder slots. Defaults to the
                service clock.

        Returns:
            Task: The existing or newly created open occurrence row.

        Raises:
            NotFoundError: If the series is missing or soft-deleted, its
                project is archived or deleted, or the date is not a valid
                materializable occurrence.

        Notes:
            - New rows are not created for archived or deleted projects.
            - New rows snapshot template labels and future scheduled reminder
              rules.
            - Locks the series row and does not commit.
        """
        resolved_now = now if now is not None else self._clock()
        return await self._materializer.materialize_occurrence(
            user_id,
            series_id,
            occurrence_on,
            completed=False,
            reminder_mode="future_scheduled",
            now=resolved_now,
        )

    async def update(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
        *,
        scope: EditScope | None = None,
        title: str | None = None,
        description: str | None | UnsetType = UNSET,
        priority: Priority | None = None,
        due_date: date | None = None,
        due_time: time | None | UnsetType = UNSET,
        all_day: bool | None = None,
        timezone: str | None = None,
        deadline_at: datetime | None | UnsetType = UNSET,
        project_id: int | None | UnsetType = UNSET,
        label_ids: Sequence[int] | None = None,
        reminders_enabled: bool | None = None,
        reminders: Sequence[ReminderInput] | None = None,
        repeat: RepeatRule | None | UnsetType = UNSET,
        now: datetime | None = None,
    ) -> TaskDetail:
        """
        Update one occurrence with ``This task`` or ``All tasks`` semantics.

        Purpose:
            Materialize a virtual occurrence before delegating so the shared
            mutation service owns override, reminder, schedule, and
            stop-repeating rules.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            occurrence_on: Original occurrence date on the recurrence grid.
            scope: ``this`` or ``all``. Required for every series occurrence.
            title: New title; ``None`` keeps the current title.
            description: New description; omit to keep and pass ``None`` to
                clear it.
            priority: New priority; ``None`` keeps the current priority.
            due_date: New local due date; ``None`` keeps the current date.
            due_time: New naive wall-clock time; omit to keep and pass ``None``
                for all-day tasks.
            all_day: New all-day flag; ``None`` keeps the current flag.
            timezone: New series timezone; only accepted for ``All tasks``.
            deadline_at: New deadline; forbidden on series occurrences.
            project_id: New project; accepted for ``All tasks`` only.
            label_ids: Complete new label selection.
            reminders_enabled: New reminder master toggle.
            reminders: Complete new reminder rules.
            repeat: Non-null rule changes the series rule; ``None`` stops
                repeating; omit to keep the current mode.
            now: Current instant. Defaults to the service clock.

        Returns:
            TaskDetail: The selected persisted occurrence after the edit.

        Raises:
            NotFoundError: If the occurrence or its series does not exist, the
                series project is archived or deleted, or a virtual date is
                not materializable.
            BadRequestError: If the scope is missing or a series-only field is
                supplied for ``This task``.
            ValueError: If ``scope`` is not a valid ``EditScope``.

        Notes:
            - Persisted rows are resolved by original date first, including
              moved rows.
            - ``scope=all`` on a virtual occurrence materializes it before the
              series edit and always returns that row.
            - Virtual materialization is blocked for archived or deleted
              projects.
            - Locks the series before the task row and does not commit.
        """
        resolved_scope = self._resolve_edit_scope(scope)
        resolved_now = now if now is not None else self._clock()
        persisted = await self._tasks.get_task_by_series_occurrence(
            user_id,
            series_id,
            occurrence_on,
        )
        task = persisted
        if task is None:
            task = await self.materialize(
                user_id,
                series_id,
                occurrence_on,
                now=resolved_now,
            )
        return await self._mutations.update(
            user_id,
            task.id,
            scope=resolved_scope,
            title=title,
            description=description,
            priority=priority,
            due_date=due_date,
            due_time=due_time,
            all_day=all_day,
            timezone=timezone,
            deadline_at=deadline_at,
            project_id=project_id,
            label_ids=label_ids,
            reminders_enabled=reminders_enabled,
            reminders=reminders,
            repeat=repeat,
            now=resolved_now,
        )

    async def delete(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
        *,
        scope: DeletionScope | None = None,
        now: datetime | None = None,
    ) -> None:
        """
        Delete one occurrence, its remainder, or the whole series.

        Purpose:
            Use persisted identity and original-date rules for existing rows,
            and virtual-date validation or active-template checks otherwise.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            occurrence_on: Original occurrence date on the recurrence grid.
            scope: ``this``, ``this_and_following``, or ``all``. Required for
                every series occurrence.
            now: Current instant. Defaults to the service clock.

        Returns:
            None: The deletion stays in the current unit of work.

        Raises:
            NotFoundError: If the occurrence or its series does not exist.
            BadRequestError: If the scope is missing, a virtual date is
                invalid, or a truncation date is off the recurrence grid.
            ValueError: If ``scope`` is not a valid ``DeletionScope``.

        Notes:
            - ``this`` on a virtual occurrence locks the series, re-checks for
              a concurrently materialized row, and adds an exclusion only when
              no row exists.
            - ``this_and_following`` at the first occurrence equals ``all``.
            - ``all`` ignores grid and exclusion state but requires an active
              template.
            - Persisted rows are deleted by ``original_occurrence_on``, never
              by their current ``due_date``.
            - Locks the series before the task row and does not commit.
        """
        resolved_scope = self._resolve_deletion_scope(scope)
        resolved_now = now if now is not None else self._clock()
        persisted = await self._tasks.get_task_by_series_occurrence(
            user_id,
            series_id,
            occurrence_on,
        )
        if persisted is not None:
            await self._mutations.delete(
                user_id,
                persisted.id,
                scope=resolved_scope,
                now=resolved_now,
            )
            return
        if resolved_scope is DeletionScope.ALL:
            series = await self._series.get_series(user_id, series_id)
            if series is None:
                raise NotFoundError(
                    _OCCURRENCE_NOT_FOUND,
                    description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
                )
            await self._series_operations.delete(user_id, series.id, resolved_now)
            return
        series = await self._series.get_series(
            user_id,
            series_id,
            for_update=True,
            include_deleted=True,
        )
        if series is None or series.deleted_at is not None:
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            )
        persisted = await self._tasks.get_task_by_series_occurrence(
            user_id,
            series_id,
            occurrence_on,
        )
        if persisted is not None:
            await self._mutations.delete(
                user_id,
                persisted.id,
                scope=resolved_scope,
                now=resolved_now,
            )
            return
        virtual = await self._catalog.get_virtual(
            user_id,
            series,
            occurrence_on,
            resolved_now,
        )
        if virtual is None:
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            )
        if resolved_scope is DeletionScope.THIS:
            await self._series.add_exclusion(user_id, series.id, occurrence_on)
            return
        await self._series_operations.truncate(
            user_id,
            series.id,
            occurrence_on,
            resolved_now,
        )

    def _resolve_edit_scope(self, scope: EditScope | None) -> EditScope:
        """
        Require and validate a recurring-task edit scope.

        Purpose:
            Reject missing and unsupported scope values before any occurrence
            row is materialized.

        Args:
            scope: Caller-supplied edit scope.

        Returns:
            EditScope: The validated ``this`` or ``all`` scope.

        Raises:
            BadRequestError: If ``scope`` is missing.
            ValueError: If ``scope`` is not a valid ``EditScope``.

        Notes:
            - Performs no writes.
        """
        if scope is None:
            raise BadRequestError(
                _EDIT_SCOPE_REQUIRED,
                description=EDIT_SCOPE_REQUIRED_DESCRIPTION,
            )
        return scope if isinstance(scope, EditScope) else EditScope(scope)

    def _resolve_deletion_scope(self, scope: DeletionScope | None) -> DeletionScope:
        """
        Require and validate a recurring-task deletion scope.

        Purpose:
            Reject missing and unsupported scope values before any occurrence
            row or exclusion is written.

        Args:
            scope: Caller-supplied deletion scope.

        Returns:
            DeletionScope: The validated ``this``, ``this_and_following``, or
                ``all`` scope.

        Raises:
            BadRequestError: If ``scope`` is missing.
            ValueError: If ``scope`` is not a valid ``DeletionScope``.

        Notes:
            - Performs no writes.
        """
        if scope is None:
            raise BadRequestError(
                _DELETION_SCOPE_REQUIRED,
                description=DELETION_SCOPE_REQUIRED_DESCRIPTION,
            )
        return scope if isinstance(scope, DeletionScope) else DeletionScope(scope)
