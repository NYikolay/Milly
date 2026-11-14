from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, time
from uuid import uuid4
from zoneinfo import ZoneInfo

from backend.application.ports.collaborators import SeriesOperations
from backend.application.ports.task_management import (
    ReminderRepository,
    SeriesRepository,
    TaskRepository,
)
from backend.application.ports.unit_of_work import UnitOfWork
from backend.application.task_management.error_descriptions import (
    DEADLINE_BEFORE_DUE_DESCRIPTION,
    DELETION_SCOPE_REQUIRED_DESCRIPTION,
    EDIT_SCOPE_REQUIRED_DESCRIPTION,
    PROJECT_ALL_ONLY_DESCRIPTION,
    RECURRENCE_ALL_ONLY_DESCRIPTION,
    RECURRENCE_LOCKED_DESCRIPTION,
    RECURRING_WITH_DEADLINE_DESCRIPTION,
    TIMED_WITHOUT_TIME_DESCRIPTION,
    TIMEZONE_ALL_ONLY_DESCRIPTION,
)
from backend.application.task_management.occurrence_overrides import (
    apply_this_task_changes,
    merge_overridden_fields,
    reminder_slots_must_rebuild,
)
from backend.application.task_management.reminders import (
    build_rebuilt_task_reminder,
    rebuild_task_reminder_slot,
)
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_references import TaskReferences
from backend.core.errors import AppError, BadRequestError, ErrorCode, NotFoundError
from backend.domain.entities import Task, TaskReminder, TaskSeries
from backend.domain.enums import DeletionScope, EditScope, Priority, ReminderKind
from backend.domain.task_management.errors import ReminderConfigurationError
from backend.domain.task_management.models import (
    UNSET,
    ReminderInput,
    RepeatRule,
    TaskDetail,
    UnsetType,
)
from backend.domain.task_management.policies import (
    localize_wall_time,
    require_supported_datetime,
    validate_reminder_inputs,
)

_TASK_NOT_FOUND = "Task not found"
_PAST_DUE_DATE = "Task due date is in the past"
_PAST_DUE_DATE_DESCRIPTION = (
    "Нельзя вернуть в работу задачу с прошедшей датой. Сначала измените дату задачи."
)
_RECURRING_WITH_DEADLINE = "Recurring tasks do not accept a deadline"
_DEADLINE_BEFORE_DUE = "Deadline must not be before the task due time"
_EDIT_SCOPE_REQUIRED = "Edit scope is required for recurring task occurrences"
_DELETION_SCOPE_REQUIRED = "Deletion scope is required for recurring task occurrences"
_RECURRENCE_ALL_ONLY = "Recurrence can only be changed for all tasks"
_PROJECT_ALL_ONLY = "Project can only be changed for all tasks"
_TIMEZONE_ALL_ONLY = "Timezone can only be changed for all tasks"
_RECURRENCE_LOCKED = "This task cannot be made recurring again"
_TIMED_WITHOUT_TIME = "Timed tasks require due_time"

__all__ = ["TaskMutationService"]


class TaskMutationService:
    """Applies task edits, occurrences overrides, deletion scopes, and reopenings."""

    def __init__(
        self,
        task_repository: TaskRepository,
        series_repository: SeriesRepository,
        reminder_repository: ReminderRepository,
        references: TaskReferences,
        details: TaskDetails,
        series_operations: SeriesOperations,
        unit_of_work: UnitOfWork,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """
        Initialize the service with persistence, collaborators, and time ports.

        Purpose:
            Keep task mutation rules independent of request handling and make
            timestamps deterministic through an injectable clock.

        Args:
            task_repository: Persistence operations for tasks and task-label rows.
            series_repository: Persistence reads and locks for owning series.
            reminder_repository: Persistence operations for task reminders.
            references: Project, label, and timezone reference validation.
            details: Shared task-detail assembly.
            series_operations: Series edit, truncate, detach, and delete rules.
            unit_of_work: Transaction boundary owned by the caller.
            clock: Current-time provider. Defaults to the current UTC time.

        Notes:
            - The service never commits; the request unit of work owns the
              transaction boundary.
        """
        self._repository = task_repository
        self._series_repository = series_repository
        self._reminder_repository = reminder_repository
        self._references = references
        self._details = details
        self._series_operations = series_operations
        self._unit_of_work = unit_of_work
        self._clock = clock if clock is not None else lambda: datetime.now(UTC)

    async def update(
        self,
        user_id: int,
        task_id: int,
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
        Update a one-off task, a series occurrence, or the whole series.

        Purpose:
            Apply ``This task`` and ``All tasks`` rules, including per-field
            override skips, schedule normalization, reminder rebuilding, and
            one-off/recurring conversions.

        Args:
            user_id: Owner identifier.
            task_id: Task identifier.
            scope: ``this`` or ``all`` for a series occurrence; ``None`` for a
                one-off task.
            title: New title; ``None`` keeps the current title.
            description: New description; omit to keep and pass ``None`` to
                clear it.
            priority: New priority; ``None`` keeps the current priority.
            due_date: New local due date; ``None`` keeps the current date.
            due_time: New naive wall-clock time; omit to keep and pass ``None``
                for all-day tasks.
            all_day: New all-day flag; ``None`` keeps the current flag.
            timezone: New series timezone; only accepted for ``All tasks``.
            deadline_at: New one-off deadline; forbidden on series tasks.
            project_id: New project; accepted for one-off tasks and
                ``All tasks``, rejected for ``This task``.
            label_ids: Complete new label selection.
            reminders_enabled: New reminder master toggle.
            reminders: Complete new reminder rules.
            repeat: Non-null rule converts a one-off or changes the series
                rule; ``None`` stops repeating an active series; omit to keep
                the current recurrence mode.
            now: Current instant. Defaults to the service clock.

        Returns:
            TaskDetail: The updated representative task detail.

        Raises:
            NotFoundError: If the task, project, label, or series does not
                exist for this user.
            BadRequestError: If a scope, override, schedule, deadline, project,
                timezone, reminder, or recurrence rule is invalid.
            AppError: With ``ErrorCode.VALIDATION_ERROR`` when a repeat until
                end precedes the effective schedule anchor.

        Notes:
            - A series occurrence requires ``scope``; a one-off ignores it.
            - ``This task`` writes only the selected row and records each
              provided field as an override, including explicit nulls.
            - ``This task`` rebuilds open reminder slots only for schedule or
              reminder changes; completed rows only lose active deliveries.
            - ``All tasks`` content skips each overridden field independently;
              schedule and timezone changes affect future virtual occurrences
              only; project changes move every task.
            - ``repeat=None`` applies content first and then detaches history.
            - A non-null ``repeat`` on a one-off creates a template and attaches
              the task as its first occurrence, preserving completion.
            - Locks the series row before the task row and does not commit.
        """
        resolved_now = now if now is not None else self._clock()
        task, series = await self._lock_update_target(user_id, task_id)
        if series is None:
            return await self._update_one_off(
                user_id,
                task,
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
        if scope is None:
            raise BadRequestError(
                _EDIT_SCOPE_REQUIRED,
                description=EDIT_SCOPE_REQUIRED_DESCRIPTION,
            )
        resolved_scope = EditScope(scope)
        if resolved_scope is EditScope.THIS:
            return await self._update_this_series_task(
                user_id,
                task,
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
        return await self._update_all_series_tasks(
            user_id,
            task,
            series,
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

    async def _update_one_off(
        self,
        user_id: int,
        task: Task,
        *,
        title: str | None,
        description: str | None | UnsetType,
        priority: Priority | None,
        due_date: date | None,
        due_time: time | None | UnsetType,
        all_day: bool | None,
        timezone: str | None,
        deadline_at: datetime | None | UnsetType,
        project_id: int | None | UnsetType,
        label_ids: Sequence[int] | None,
        reminders_enabled: bool | None,
        reminders: Sequence[ReminderInput] | None,
        repeat: RepeatRule | None | UnsetType,
        now: datetime,
    ) -> TaskDetail:
        """
        Update a one-off task or convert it into a recurring series.

        Purpose:
            Apply content, schedule, deadline, label, and reminder changes and
            attach the task as the first occurrence when a repeat rule arrives.

        Args:
            user_id: Owner identifier.
            task: One-off or historical task to update.
            title: New title, or ``None`` when unchanged.
            description: New description sentinel or value.
            priority: New priority, or ``None`` when unchanged.
            due_date: New local due date, or ``None`` when unchanged.
            due_time: New wall time sentinel or value.
            all_day: New all-day flag, or ``None`` when unchanged.
            timezone: New timezone; not accepted for one-off tasks.
            deadline_at: New deadline sentinel or value.
            project_id: New project sentinel or value.
            label_ids: New label selection, or ``None`` when unchanged.
            reminders_enabled: New master toggle, or ``None`` when unchanged.
            reminders: New reminder rules, or ``None`` when unchanged.
            repeat: Repeat rule sentinel/value; ``None`` keeps one-off mode.
            now: Current instant.

        Returns:
            TaskDetail: The updated task detail.

        Raises:
            BadRequestError: If the timezone, schedule, deadline, reminder, or
                recurrence conversion is invalid.
            NotFoundError: If the project or a label does not exist for this
                user.
        """
        if timezone is not None:
            raise BadRequestError(
                _TIMEZONE_ALL_ONLY,
                description=TIMEZONE_ALL_ONLY_DESCRIPTION,
            )
        if repeat is not UNSET and repeat is not None and task.recurrence_locked:
            raise BadRequestError(
                _RECURRENCE_LOCKED,
                description=RECURRENCE_LOCKED_DESCRIPTION,
            )
        self._require_repeat_until_anchor(
            repeat,
            due_date if due_date is not None else task.due_date,
        )

        changes = self._this_changes(
            title=title,
            description=description,
            priority=priority,
            due_date=due_date,
            due_time=due_time,
            all_day=all_day,
            label_ids=label_ids,
            reminders_enabled=reminders_enabled,
            reminders=reminders,
        )
        recorded = apply_this_task_changes(task, changes, now=now)
        if not isinstance(deadline_at, UnsetType):
            task.deadline_at = deadline_at
        if not isinstance(project_id, UnsetType):
            await self._references.validate_project(user_id, project_id)
            task.project_id = project_id
        if label_ids is not None:
            owned_label_ids = await self._references.validate_labels(user_id, label_ids)
            await self._repository.replace_task_labels(
                task.id,
                user_id,
                owned_label_ids,
            )
        self._validate_deadline(
            task.deadline_at,
            task.due_date,
            task.due_at,
            task.timezone,
            all_day=task.all_day,
        )

        if isinstance(repeat, RepeatRule):
            if task.deadline_at is not None:
                raise BadRequestError(
                    _RECURRING_WITH_DEADLINE,
                    description=RECURRING_WITH_DEADLINE_DESCRIPTION,
                )
            await self._rebuild_task_reminders(
                user_id,
                task,
                reminders=reminders,
                now=now,
                single_shot=True,
            )
            await self._repository.save_task(task)
            await self._series_operations.create_from_task(
                user_id,
                task,
                repeat=repeat,
                now=now,
            )
            await self._unit_of_work.flush()
            return await self._details.detail(user_id, task)

        if reminder_slots_must_rebuild(recorded):
            await self._rebuild_task_reminders(
                user_id,
                task,
                reminders=reminders,
                now=now,
            )
        await self._repository.save_task(task)
        await self._unit_of_work.flush()
        return await self._details.detail(user_id, task)

    async def _update_this_series_task(
        self,
        user_id: int,
        task: Task,
        *,
        title: str | None,
        description: str | None | UnsetType,
        priority: Priority | None,
        due_date: date | None,
        due_time: time | None | UnsetType,
        all_day: bool | None,
        timezone: str | None,
        deadline_at: datetime | None | UnsetType,
        project_id: int | None | UnsetType,
        label_ids: Sequence[int] | None,
        reminders_enabled: bool | None,
        reminders: Sequence[ReminderInput] | None,
        repeat: RepeatRule | None | UnsetType,
        now: datetime,
    ) -> TaskDetail:
        """
        Apply a local ``This task`` edit to one materialized occurrence.

        Purpose:
            Change only the selected row, record per-field overrides, and
            rebuild open reminder slots when the schedule or reminders change.

        Args:
            user_id: Owner identifier.
            task: Materialized series occurrence.
            title: New title, or ``None`` when unchanged.
            description: New description sentinel or value.
            priority: New priority, or ``None`` when unchanged.
            due_date: New local due date, or ``None`` when unchanged.
            due_time: New wall time sentinel or value.
            all_day: New all-day flag, or ``None`` when unchanged.
            timezone: Rejected for this scope.
            deadline_at: Rejected on recurring tasks.
            project_id: Rejected for this scope.
            label_ids: New label selection, or ``None`` when unchanged.
            reminders_enabled: New master toggle, or ``None`` when unchanged.
            reminders: New reminder rules, or ``None`` when unchanged.
            repeat: Rejected for this scope.
            now: Current instant.

        Returns:
            TaskDetail: The updated occurrence detail.

        Raises:
            BadRequestError: If a series-only field is supplied, the schedule
                is invalid, or a reminder rule is invalid.
            NotFoundError: If a label does not exist for this user.
        """
        if repeat is not UNSET:
            raise BadRequestError(
                _RECURRENCE_ALL_ONLY,
                description=RECURRENCE_ALL_ONLY_DESCRIPTION,
            )
        if not isinstance(project_id, UnsetType):
            raise BadRequestError(
                _PROJECT_ALL_ONLY,
                description=PROJECT_ALL_ONLY_DESCRIPTION,
            )
        if timezone is not None:
            raise BadRequestError(
                _TIMEZONE_ALL_ONLY,
                description=TIMEZONE_ALL_ONLY_DESCRIPTION,
            )
        if not isinstance(deadline_at, UnsetType):
            raise BadRequestError(
                _RECURRING_WITH_DEADLINE,
                description=RECURRING_WITH_DEADLINE_DESCRIPTION,
            )

        changes = self._this_changes(
            title=title,
            description=description,
            priority=priority,
            due_date=due_date,
            due_time=due_time,
            all_day=all_day,
            label_ids=label_ids,
            reminders_enabled=reminders_enabled,
            reminders=reminders,
        )
        recorded = apply_this_task_changes(task, changes, now=now)
        if recorded:
            task.overridden_fields = merge_overridden_fields(
                task.overridden_fields,
                recorded,
            )
        if label_ids is not None:
            owned_label_ids = await self._references.validate_labels(user_id, label_ids)
            await self._repository.replace_task_labels(
                task.id,
                user_id,
                owned_label_ids,
            )
        if task.completed_at is not None:
            if reminders is not None or reminders_enabled is not None:
                await self._rebuild_task_reminders(
                    user_id,
                    task,
                    reminders=reminders,
                    now=now,
                )
            elif recorded:
                await self._reminder_repository.cancel_task_reminders(user_id, task.id)
        elif reminder_slots_must_rebuild(recorded):
            await self._rebuild_task_reminders(
                user_id,
                task,
                reminders=reminders,
                now=now,
            )
        await self._repository.save_task(task)
        await self._unit_of_work.flush()
        return await self._details.detail(user_id, task)

    async def _update_all_series_tasks(
        self,
        user_id: int,
        task: Task,
        series: TaskSeries,
        *,
        title: str | None,
        description: str | None | UnsetType,
        priority: Priority | None,
        due_date: date | None,
        due_time: time | None | UnsetType,
        all_day: bool | None,
        timezone: str | None,
        deadline_at: datetime | None | UnsetType,
        project_id: int | None | UnsetType,
        label_ids: Sequence[int] | None,
        reminders_enabled: bool | None,
        reminders: Sequence[ReminderInput] | None,
        repeat: RepeatRule | None | UnsetType,
        now: datetime,
    ) -> TaskDetail:
        """
        Apply an ``All tasks`` edit to the template and its materialized history.

        Purpose:
            Update content with per-field override skips, move the template
            schedule for future virtual occurrences, propagate projects, and
            stop repeating when ``repeat=None``.

        Args:
            user_id: Owner identifier.
            task: Selected occurrence returned in the response.
            series: Locked active series template.
            title: New title, or ``None`` when unchanged.
            description: New description sentinel or value.
            priority: New priority, or ``None`` when unchanged.
            due_date: New template anchor, or ``None`` when unchanged.
            due_time: New template wall time sentinel or value.
            all_day: New template all-day flag, or ``None`` when unchanged.
            timezone: New template timezone, or ``None`` when unchanged.
            deadline_at: Rejected on recurring tasks.
            project_id: New project sentinel or value.
            label_ids: New template label selection, or ``None`` when unchanged.
            reminders_enabled: New template master toggle, or ``None``.
            reminders: New template reminder rules, or ``None``.
            repeat: Repeat rule sentinel/value; ``None`` stops repeating.
            now: Current instant used to reset the watermark.

        Returns:
            TaskDetail: The selected occurrence after the series edit.

        Raises:
            BadRequestError: If the deadline, schedule, project, or reminder
                configuration is invalid.
            NotFoundError: If the project, label, or series does not exist for
                this user.
        """
        if not isinstance(deadline_at, UnsetType):
            raise BadRequestError(
                _RECURRING_WITH_DEADLINE,
                description=RECURRING_WITH_DEADLINE_DESCRIPTION,
            )
        self._require_repeat_until_anchor(
            repeat,
            due_date if due_date is not None else series.starts_on,
        )
        if (
            isinstance(due_time, time)
            and due_time.tzinfo is not None
            and due_time.utcoffset() is not None
        ):
            raise BadRequestError("Time of day must be timezone-naive")
        resolved_all_day = all_day if all_day is not None else series.all_day
        if due_time is None and not resolved_all_day:
            raise BadRequestError(
                _TIMED_WITHOUT_TIME,
                description=TIMED_WITHOUT_TIME_DESCRIPTION,
            )
        await self._series_operations.update(
            user_id,
            series.id,
            title=title,
            description=description,
            priority=priority,
            starts_on=due_date,
            time_of_day=due_time if isinstance(due_time, time) else None,
            all_day=all_day,
            timezone=timezone,
            repeat=repeat if isinstance(repeat, RepeatRule) else None,
            project_id=project_id,
            label_ids=label_ids,
            reminders_enabled=reminders_enabled,
            reminders=reminders,
            now=now,
        )
        if repeat is None:
            await self._series_operations.detach_all(user_id, series.id, now)
        refreshed = await self._repository.get_task(user_id, task.id)
        if refreshed is None:
            refreshed = task
        await self._unit_of_work.flush()
        return await self._details.detail(user_id, refreshed)

    async def uncomplete(
        self,
        user_id: int,
        task_id: int,
        now: datetime | None = None,
    ) -> TaskDetail:
        """
        Reopen a task and rebuild its reminder slots from the current state.

        Purpose:
            Clear completion and restore delivery without recreating a
            soft-deleted series or reviving a detached locked task.

        Args:
            user_id: Owner identifier.
            task_id: Task identifier.
            now: Current instant. Defaults to the service clock.

        Returns:
            TaskDetail: The reopened task detail.

        Raises:
            BadRequestError: If the task was completed and its ``due_at`` is at
                or before the current instant.
            NotFoundError: If the task does not exist for this user.

        Notes:
            - A completed task of a soft-deleted series stays historical; no
              replacement template is created.
            - Missed slots are not backfilled.
            - All-day before-due and scheduled rules rebuild from local
              start-of-day, not the end-of-day ``due_at``.
            - Disabled rules stay stored unarmed, and a delivered single-shot
              reminder stays unarmed.
            - Locks the task row and does not commit.
        """
        resolved_now = now if now is not None else self._clock()
        task, _series = await self._lock_update_target(user_id, task_id)
        was_completed = task.completed_at is not None
        if was_completed and task.due_at <= resolved_now:
            raise BadRequestError(
                _PAST_DUE_DATE,
                description=_PAST_DUE_DATE_DESCRIPTION,
            )
        task.completed_at = None
        for reminder in await self._reminder_repository.list_task_reminders(user_id, task.id):
            next_run_at: datetime | None = None
            if reminder.enabled and not (
                reminder.single_shot
                and await self._reminder_repository.has_sent_delivery(user_id, reminder.id)
            ):
                try:
                    next_run_at = rebuild_task_reminder_slot(
                        reminder,
                        due_at=task.due_at,
                        timezone=task.timezone,
                        all_day=task.all_day,
                        now=resolved_now,
                    )
                except ReminderConfigurationError as error:
                    raise BadRequestError(str(error)) from error
            await self._reminder_repository.update_reminder_next_run_at(
                reminder,
                next_run_at,
            )
        await self._repository.save_task(task)
        await self._unit_of_work.flush()
        return await self._details.detail(user_id, task)

    async def delete(
        self,
        user_id: int,
        task_id: int,
        *,
        scope: DeletionScope | None = None,
        now: datetime | None = None,
    ) -> None:
        """
        Delete a task according to its recurrence and deletion scope.

        Purpose:
            Remove a one-off row, hide one series occurrence, truncate a series
            permanently, or delete all materialized history.

        Args:
            user_id: Owner identifier.
            task_id: Task identifier.
            scope: ``this``, ``this_and_following``, or ``all`` for a series
                occurrence; ``None`` for a one-off.
            now: Current instant. Defaults to the service clock.

        Returns:
            None: The deletion stays in the current unit of work.

        Raises:
            NotFoundError: If the task or its series does not exist for this
                user.
            BadRequestError: If a series occurrence lacks a scope, or a
                truncation date is off the recurrence grid and not retained
                history after a repeat-end narrowing.
            AppError: With ``ErrorCode.VALIDATION_ERROR`` when a one-off task
                is deleted with ``this_and_following`` or ``all``.

        Notes:
            - ``this`` uses ``original_occurrence_on`` and adds an exclusion so
              the virtual occurrence never returns.
            - Deleting a moved occurrence never hides the normal occurrence on
              its new due date.
            - ``this_and_following`` delegates to series truncation; the first
              occurrence is equivalent to ``all``.
            - ``all`` ignores grid and exclusion state.
            - Cancels reminder slots and deliveries for affected rows.
            - Locks the series row before the task row and does not commit.
        """
        resolved_now = now if now is not None else self._clock()
        task, series = await self._lock_update_target(user_id, task_id)
        if series is None:
            if scope is not None and DeletionScope(scope) is not DeletionScope.THIS:
                raise AppError(ErrorCode.VALIDATION_ERROR)
            await self._reminder_repository.cancel_task_reminders(user_id, task.id)
            await self._repository.soft_delete_task(task, resolved_now, uuid4())
            await self._unit_of_work.flush()
            return
        if scope is None:
            raise BadRequestError(
                _DELETION_SCOPE_REQUIRED,
                description=DELETION_SCOPE_REQUIRED_DESCRIPTION,
            )
        resolved_scope = DeletionScope(scope)
        occurrence_on = task.original_occurrence_on or task.due_date
        if resolved_scope is DeletionScope.THIS:
            await self._reminder_repository.cancel_task_reminders(user_id, task.id)
            await self._repository.soft_delete_task(task, resolved_now, uuid4())
            await self._series_repository.add_exclusion(
                user_id,
                series.id,
                occurrence_on,
            )
            await self._unit_of_work.flush()
            return
        if resolved_scope is DeletionScope.THIS_AND_FOLLOWING:
            await self._series_operations.truncate(
                user_id,
                series.id,
                occurrence_on,
                resolved_now,
            )
            return
        await self._series_operations.delete(user_id, series.id, resolved_now)

    async def _lock_update_target(
        self,
        user_id: int,
        task_id: int,
    ) -> tuple[Task, TaskSeries | None]:
        """
        Lock the update targets in the canonical series-before-task order.

        Purpose:
            Avoid a deadlock between series-wide updates that lock the series
            row before its instances and instance edits, deletes, or reopenings
            that would otherwise lock the task row first.

        Args:
            user_id: Owner identifier.
            task_id: Task identifier.

        Returns:
            tuple[Task, TaskSeries | None]: The locked task and its locked
                active series, or ``None`` when the task is one-off or its
                series is soft-deleted.

        Raises:
            NotFoundError: If the task or a referenced series does not exist
                for this user.

        Notes:
            - Reads the task without a lock to discover its series, locks the
              series row even when soft-deleted, then locks the task row.
            - A soft-deleted series is returned as ``None`` so history behaves
              like a one-off task.
            - Does not commit.
        """
        initial = await self._repository.get_task(user_id, task_id)
        if initial is None:
            raise NotFoundError(_TASK_NOT_FOUND)
        series: TaskSeries | None = None
        if initial.series_id is not None:
            series = await self._series_repository.get_series(
                user_id,
                initial.series_id,
                for_update=True,
                include_deleted=True,
            )
            if series is None:
                raise NotFoundError("Series not found")
            if series.deleted_at is not None:
                series = None
        task = await self._repository.get_task(user_id, task_id, for_update=True)
        if task is None:
            raise NotFoundError(_TASK_NOT_FOUND)
        return task, series

    def _this_changes(
        self,
        *,
        title: str | None,
        description: str | None | UnsetType,
        priority: Priority | None,
        due_date: date | None,
        due_time: time | None | UnsetType,
        all_day: bool | None,
        label_ids: Sequence[int] | None,
        reminders_enabled: bool | None,
        reminders: Sequence[ReminderInput] | None,
    ) -> dict[str, object]:
        """
        Build the present-field mapping for ``This task``.

        Purpose:
            Preserve the distinction between omitted fields and explicit null
            values before override application.

        Args:
            title: New title, or ``None`` when omitted.
            description: Description sentinel or value.
            priority: New priority, or ``None`` when omitted.
            due_date: New local due date, or ``None`` when omitted.
            due_time: Wall time sentinel or value.
            all_day: New all-day flag, or ``None`` when omitted.
            label_ids: New label selection, or ``None`` when omitted.
            reminders_enabled: New master toggle, or ``None`` when omitted.
            reminders: New reminder rules, or ``None`` when omitted.

        Returns:
            dict[str, object]: Present fields in caller order.

        Notes:
            - ``label_ids`` and ``reminders`` are recorded for override
              bookkeeping but persisted by dedicated repository calls.
        """
        changes: dict[str, object] = {}
        if title is not None:
            changes["title"] = title
        if not isinstance(description, UnsetType):
            changes["description"] = description
        if priority is not None:
            changes["priority"] = priority
        if due_date is not None:
            changes["due_date"] = due_date
        if not isinstance(due_time, UnsetType):
            changes["due_time"] = due_time
        if all_day is not None:
            changes["all_day"] = all_day
        if label_ids is not None:
            changes["label_ids"] = tuple(label_ids)
        if reminders_enabled is not None:
            changes["reminders_enabled"] = reminders_enabled
        if reminders is not None:
            changes["reminders"] = tuple(reminders)
        return changes

    def _require_repeat_until_anchor(
        self,
        repeat: RepeatRule | None | UnsetType,
        anchor: date,
    ) -> None:
        """
        Reject a repeat end before the effective schedule anchor.

        Purpose:
            Classify an update ``repeat.end.until`` before the stored due date
            as a validation error even when the request omits ``due_date`` and
            the anchor comes from the persisted task or template.

        Args:
            repeat: Supplied repeat rule, explicit ``None``, or ``UNSET``.
            anchor: Effective local anchor: the new due date when supplied,
                otherwise the stored task or series anchor.

        Returns:
            None: The rule is absent or its inclusive end is not before the
                anchor.

        Raises:
            AppError: With ``ErrorCode.VALIDATION_ERROR`` when the until date
                precedes ``anchor``.

        Notes:
            - Performs no writes and does not commit.
            - Other repeat rule checks remain owned by the series service.
        """
        if not isinstance(repeat, RepeatRule):
            return
        until = repeat.end.until
        if until is not None and until < anchor:
            raise AppError(ErrorCode.VALIDATION_ERROR)

    def _validate_deadline(
        self,
        deadline_at: datetime | None,
        due_date: date,
        due_at: datetime,
        timezone: str,
        *,
        all_day: bool,
    ) -> None:
        """
        Validate an optional one-off deadline against the final schedule.

        Purpose:
            Reject deadlines earlier than the task due moment after all
            schedule fields have been normalized.

        Args:
            deadline_at: Optional aware deadline.
            due_date: Final local due date.
            due_at: Final aware due instant; end-of-day for all-day tasks.
            timezone: Task IANA timezone.
            all_day: Whether the task spans the whole local day.

        Returns:
            None: The deadline is valid or absent.

        Raises:
            BadRequestError: If the deadline is naive, out of range, or earlier
                than the due anchor.

        Notes:
            - The anchor is ``due_at`` for timed tasks and the start of the
              local day for all-day tasks.
            - Performs no writes.
        """
        if deadline_at is None:
            return
        try:
            require_supported_datetime(deadline_at)
        except ValueError as error:
            raise BadRequestError(str(error)) from error
        anchor = (
            due_at if not all_day else localize_wall_time(due_date, time.min, ZoneInfo(timezone))
        )
        if deadline_at < anchor:
            raise BadRequestError(
                _DEADLINE_BEFORE_DUE,
                description=DEADLINE_BEFORE_DUE_DESCRIPTION,
            )

    async def _rebuild_task_reminders(
        self,
        user_id: int,
        task: Task,
        *,
        reminders: Sequence[ReminderInput] | None,
        now: datetime,
        single_shot: bool | None = None,
    ) -> None:
        """
        Rebuild task reminder rows and slots from the current state.

        Purpose:
            Apply due-time and reminder-configuration changes using the task's
            own timezone without losing overridden rules on completed or
            disabled tasks.

        Args:
            user_id: Owner identifier.
            task: Task whose reminders change.
            reminders: New reminder rules, or ``None`` to reuse persisted
                configurations.
            now: Current instant used as the slot lower bound.
            single_shot: Explicit single-shot marker for rows created before a
                conversion attaches the task to a series. Defaults to whether
                the task currently belongs to a series.

        Returns:
            None: The changes stay in the current unit of work.

        Raises:
            BadRequestError: If a reminder rule is invalid.

        Notes:
            - Completed tasks and disabled reminder toggles keep every rule
              with ``next_run_at=None`` instead of dropping the rows.
            - ``reminders=None`` rebuilds existing rows in place so delivered
              single-shot reminders keep their identity and stay unarmed.
            - Explicit new rules replace the row set; delivered protection is
              not inherited by a deliberately replaced rule.
            - All-day rules anchor at local start-of-day through the shared
              rebuild helpers.
            - Active deliveries are cancelled before rows are updated or
              replaced.
            - Series-instance reminders are single-shot; conversion passes an
              explicit marker because ``series_id`` is still unset.
            - Does not commit.
        """
        resolved_single_shot = (
            single_shot if single_shot is not None else task.series_id is not None
        )
        existing = await self._reminder_repository.list_task_reminders(user_id, task.id)
        if reminders is not None:
            try:
                configs = validate_reminder_inputs(reminders)
            except ReminderConfigurationError as error:
                raise BadRequestError(str(error)) from error
        await self._reminder_repository.cancel_task_reminders(user_id, task.id)
        inactive = task.completed_at is not None or not task.reminders_enabled
        if reminders is None:
            for reminder in existing:
                next_run_at: datetime | None = None
                if (
                    not inactive
                    and reminder.enabled
                    and not (
                        reminder.single_shot
                        and await self._reminder_repository.has_sent_delivery(
                            user_id,
                            reminder.id,
                        )
                    )
                ):
                    try:
                        next_run_at = rebuild_task_reminder_slot(
                            reminder,
                            due_at=task.due_at,
                            timezone=task.timezone,
                            all_day=task.all_day,
                            now=now,
                        )
                    except ReminderConfigurationError as error:
                        raise BadRequestError(str(error)) from error
                if reminder.single_shot == resolved_single_shot:
                    await self._reminder_repository.update_reminder_next_run_at(
                        reminder,
                        next_run_at,
                    )
                    continue
                reminder.single_shot = resolved_single_shot
                reminder.next_run_at = next_run_at
                await self._reminder_repository.save_reminder(reminder)
            return
        await self._reminder_repository.delete_task_reminders(user_id, task.id)
        for config in configs:
            if inactive or not config.enabled:
                await self._reminder_repository.add_reminder(
                    self._inactive_reminder(
                        config,
                        task,
                        single_shot=resolved_single_shot,
                    )
                )
                continue
            try:
                row = build_rebuilt_task_reminder(
                    config,
                    user_id=user_id,
                    task_id=task.id,
                    due_at=task.due_at,
                    timezone=task.timezone,
                    all_day=task.all_day,
                    now=now,
                )
            except ReminderConfigurationError as error:
                raise BadRequestError(str(error)) from error
            if row is None:
                continue
            row.single_shot = resolved_single_shot
            await self._reminder_repository.add_reminder(row)

    def _inactive_reminder(
        self,
        config: ReminderInput,
        task: Task,
        *,
        single_shot: bool,
    ) -> TaskReminder:
        """
        Build one inactive reminder row from a validated rule.

        Purpose:
            Preserve ``This task`` reminder overrides on completed or disabled
            tasks as rules with no pending delivery slot.

        Args:
            config: Validated reminder rule.
            task: Task that owns the reminder.
            single_shot: Whether the row belongs to a series occurrence.

        Returns:
            TaskReminder: Rule row with ``next_run_at=None``.

        Notes:
            - Before-due rules keep their offset; scheduled rules keep their
              interval, wall time, and the task timezone.
            - Performs no persistence.
        """
        if config.kind is ReminderKind.BEFORE_DUE:
            return TaskReminder(
                user_id=task.user_id,
                task_id=task.id,
                kind=config.kind.value,
                enabled=config.enabled,
                single_shot=single_shot,
                offset_minutes=config.offset_minutes,
                interval_days=None,
                time_of_day=None,
                timezone=None,
                next_run_at=None,
            )
        return TaskReminder(
            user_id=task.user_id,
            task_id=task.id,
            kind=config.kind.value,
            enabled=config.enabled,
            single_shot=single_shot,
            offset_minutes=None,
            interval_days=config.interval_days,
            time_of_day=config.time_of_day,
            timezone=task.timezone,
            next_run_at=None,
        )
