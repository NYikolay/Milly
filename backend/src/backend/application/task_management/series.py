from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, time
from uuid import uuid4
from zoneinfo import ZoneInfo

from backend.application.ports.task_management import (
    ReminderRepository,
    SeriesRepository,
    TaskRepository,
)
from backend.application.ports.unit_of_work import UnitOfWork
from backend.application.task_management.error_descriptions import (
    ALL_DAY_WITH_TIME_DESCRIPTION,
    GRID_ERROR_DESCRIPTION,
    TIMED_WITHOUT_TIME_DESCRIPTION,
)
from backend.application.task_management.occurrence_overrides import (
    apply_all_tasks_content,
    is_overridden,
)
from backend.application.task_management.reminders import (
    build_rebuilt_task_reminder,
    rebuild_task_reminder_slot,
)
from backend.application.task_management.repeat_validation import (
    require_repeat_until_anchor,
)
from backend.application.task_management.task_references import TaskReferences
from backend.core.errors import BadRequestError, NotFoundError
from backend.domain.entities import Task, TaskReminder, TaskSeries
from backend.domain.enums import Priority, ReminderKind, RepeatEndType, RepeatPeriod
from backend.domain.task_management.errors import ReminderConfigurationError
from backend.domain.task_management.models import (
    UNSET,
    ReminderInput,
    RepeatEnd,
    RepeatRule,
    SeriesDetail,
    UnsetType,
)
from backend.domain.task_management.policies import (
    build_series_reminder,
    reminder_input_from_row,
    require_supported_date,
    validate_reminder_inputs,
)
from backend.domain.task_management.recurrence import (
    is_occurrence,
    validate_repeat_rule,
)

_SERIES_NOT_FOUND = "Series not found"
_TITLE_REQUIRED = "Series title is required"
_INVALID_RANGE = "Series end date must not be before the start date"
_TIME_OF_DAY_AWARE = "Time of day must be timezone-naive"
_ALL_DAY_WITH_TIME = "All-day tasks must not include due_time"
_TIMED_WITHOUT_TIME = "Timed tasks require due_time"
_GRID_ERROR = "Series occurrence date is not on the recurrence grid"

__all__ = ["SeriesDetail", "SeriesService", "UNSET", "UnsetType"]


class SeriesService:
    """Coordinates lazy recurring-series templates, edits, truncation, and deletion."""

    def __init__(
        self,
        repository: SeriesRepository,
        task_repository: TaskRepository,
        reminder_repository: ReminderRepository,
        references: TaskReferences,
        unit_of_work: UnitOfWork,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """
        Initialize the service with persistence, validation, and time ports.

        Purpose:
            Keep series template rules independent of request handling and make
            timestamps deterministic through an injectable clock.

        Args:
            repository: Persistence operations for series templates.
            task_repository: Persistence operations for materialized tasks.
            reminder_repository: Persistence operations for template and
                instance reminders.
            references: Project, label, and timezone reference validation.
            unit_of_work: Unit of work used for request-scoped flushes during
                series mutations.
            clock: Current-time provider. Defaults to the current UTC time.

        Notes:
            - Request-scoped methods never commit.
            - The service never materializes occurrences; rows are created by
              the occurrence materializer and completion paths.
        """
        self._repository = repository
        self._task_repository = task_repository
        self._reminder_repository = reminder_repository
        self._references = references
        self._unit_of_work = unit_of_work
        self._clock = clock if clock is not None else lambda: datetime.now(UTC)

    async def list(self, user_id: int) -> Sequence[TaskSeries]:
        """
        List non-deleted series owned by a user.

        Purpose:
            Provide the recurring-task list.

        Args:
            user_id: Owner identifier.

        Returns:
            Sequence[TaskSeries]: Non-deleted series in repository order.

        Notes:
            - Performs no writes and does not commit.
        """
        return await self._repository.list_series(user_id)

    async def get(self, user_id: int, series_id: int) -> TaskSeries:
        """
        Load one owned series.

        Purpose:
            Resolve a series for a detail response.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.

        Returns:
            TaskSeries: The matching non-deleted series.

        Raises:
            NotFoundError: If the series does not exist for this user.

        Notes:
            - Performs no writes and does not commit.
        """
        return await self._require_series(user_id, series_id)

    async def list_details(self, user_id: int) -> Sequence[SeriesDetail]:
        """
        List owned series together with their template metadata.

        Purpose:
            Build the recurring-task list response with labels and template
            reminders.

        Args:
            user_id: Owner identifier.

        Returns:
            Sequence[SeriesDetail]: Non-deleted series details in repository
                order.

        Notes:
            - Performs no writes and does not commit.
        """
        series_list = await self._repository.list_series(user_id)
        return [await self._detail(user_id, series) for series in series_list]

    async def get_detail(self, user_id: int, series_id: int) -> SeriesDetail:
        """
        Load one owned series with its template metadata.

        Purpose:
            Build a recurring-task detail response with labels and template
            reminders.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.

        Returns:
            SeriesDetail: The matching non-deleted series detail.

        Raises:
            NotFoundError: If the series does not exist for this user.

        Notes:
            - Performs no writes and does not commit.
        """
        return await self._detail(user_id, await self._require_series(user_id, series_id))

    async def create(
        self,
        user_id: int,
        *,
        title: str,
        description: str | None,
        priority: Priority,
        due_date: date,
        due_time: time | None,
        all_day: bool,
        timezone: str,
        repeat: RepeatRule,
        project_id: int | None,
        label_ids: Sequence[int],
        reminders_enabled: bool,
        reminders: Sequence[ReminderInput],
        now: datetime,
    ) -> TaskSeries:
        """
        Create a recurring-series template without materializing occurrences.

        Purpose:
            Validate and persist the template content, schedule, repeat rule,
            labels, and template reminders; future occurrences are projected
            virtually from this template.

        Args:
            user_id: Owner identifier.
            title: Series title; surrounding whitespace is removed.
            description: Optional description snapshot.
            priority: Priority snapshot for occurrences.
            due_date: First local occurrence date and schedule anchor.
            due_time: Naive local wall-clock time, or ``None`` for all-day
                series.
            all_day: Whether occurrences span the whole local day.
            timezone: IANA timezone of the series.
            repeat: Validated repeat rule anchored to ``due_date``.
            project_id: Optional owned project.
            label_ids: Owned label identifiers copied to occurrences.
            reminders_enabled: Master reminder toggle for occurrences.
            reminders: Template reminder rules.
            now: Current instant stored as the materialization watermark.

        Returns:
            TaskSeries: The flushed series template.

        Raises:
            BadRequestError: If the title is empty, the schedule or timezone is
                invalid, the date is outside the supported range, the repeat
                rule is invalid, or a reminder rule is invalid.
            NotFoundError: If the project or a label does not exist for this
                user.

        Notes:
            - Creates no ``tasks`` rows.
            - ``materialized_through`` is set to ``now`` so past dates are not
              backfilled by the outdated job.
            - Flushes through the ports but does not commit.
        """
        normalized_title = self._normalize_title(title)
        self._validate_schedule(all_day=all_day, time_of_day=due_time)
        zone = self._references.named_timezone(timezone)
        self._require_date(due_date)
        self._require_repeat(repeat, due_date)
        await self._references.validate_project(user_id, project_id)
        owned_label_ids = await self._references.validate_labels(user_id, label_ids)
        validated_reminders = self._validate_reminders(reminders)
        series = TaskSeries(
            user_id=user_id,
            project_id=project_id,
            title=normalized_title,
            description=description,
            priority=priority.value,
            time_of_day=due_time,
            timezone=zone.key,
            starts_on=due_date,
            materialized_through=now,
            all_day=all_day,
            reminders_enabled=reminders_enabled,
        )
        _apply_repeat_rule(series, repeat)
        series = await self._repository.add_series(series)
        await self._repository.add_series_labels(series.id, user_id, owned_label_ids)
        for reminder in validated_reminders:
            await self._reminder_repository.add_reminder(
                build_series_reminder(
                    reminder,
                    user_id=user_id,
                    series_id=series.id,
                    timezone_name=series.timezone,
                )
            )
        await self._unit_of_work.flush()
        return series

    async def create_from_task(
        self,
        user_id: int,
        task: Task,
        *,
        repeat: RepeatRule,
        now: datetime,
    ) -> TaskSeries:
        """
        Convert a one-off task into a recurring series template.

        Purpose:
            Snapshot the task into a template and attach the existing task as
            its first materialized occurrence without creating future rows.

        Args:
            user_id: Owner identifier.
            task: One-off task to convert; the caller owns recurrence-lock and
                deadline validation.
            repeat: Repeat rule anchored to the task's local due date.
            now: Current instant stored as the materialization watermark.

        Returns:
            TaskSeries: The flushed series template with the task attached.

        Raises:
            BadRequestError: If the task schedule, timezone, date, repeat rule,
                or reminder configuration is invalid, or the project is
                archived.
            NotFoundError: If the task project or one of its labels does not
                exist for this user.

        Notes:
            - Sets ``original_occurrence_on`` to ``task.due_date`` and clears
              ``overridden_fields`` on the attached task.
            - ``materialized_through`` is set to ``now`` so later dates are
              projected virtually instead of backfilled.
            - Flushes through the ports but does not commit.
        """
        self._require_date(task.due_date)
        self._validate_schedule(all_day=task.all_day, time_of_day=task.due_time)
        zone = self._references.named_timezone(task.timezone)
        self._require_repeat(repeat, task.due_date)
        await self._references.validate_project(user_id, task.project_id)
        labels = await self._task_repository.list_task_labels(user_id, task.id)
        owned_label_ids = await self._references.validate_labels(
            user_id,
            tuple(label.id for label in labels),
        )
        reminder_inputs = [
            reminder_input_from_row(reminder)
            for reminder in await self._reminder_repository.list_task_reminders(
                user_id,
                task.id,
            )
        ]
        series = TaskSeries(
            user_id=user_id,
            project_id=task.project_id,
            title=task.title,
            description=task.description,
            priority=task.priority,
            time_of_day=task.due_time,
            timezone=zone.key,
            starts_on=task.due_date,
            materialized_through=now,
            all_day=task.all_day,
            reminders_enabled=task.reminders_enabled,
        )
        _apply_repeat_rule(series, repeat)
        series = await self._repository.add_series(series)
        await self._repository.add_series_labels(series.id, user_id, owned_label_ids)
        for reminder in reminder_inputs:
            await self._reminder_repository.add_reminder(
                build_series_reminder(
                    reminder,
                    user_id=user_id,
                    series_id=series.id,
                    timezone_name=series.timezone,
                )
            )
        task.series_id = series.id
        task.original_occurrence_on = task.due_date
        task.overridden_fields = []
        await self._task_repository.save_task(task)
        await self._unit_of_work.flush()
        return series

    async def update(
        self,
        user_id: int,
        series_id: int,
        *,
        title: str | None = None,
        description: str | None | UnsetType = UNSET,
        priority: Priority | None = None,
        starts_on: date | None = None,
        time_of_day: time | None = None,
        all_day: bool | None = None,
        timezone: str | None = None,
        repeat: RepeatRule | None = None,
        project_id: int | None | UnsetType = UNSET,
        label_ids: Sequence[int] | None = None,
        reminders_enabled: bool | None = None,
        reminders: Sequence[ReminderInput] | None = None,
        now: datetime | None = None,
    ) -> TaskSeries:
        """
        Update a series template and propagate ``All tasks`` changes.

        Purpose:
            Apply content with per-field override skips, synchronize labels and
            reminders, and update the schedule for future virtual occurrences
            without moving materialized task dates.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            title: New title; ``None`` keeps the current title.
            description: New description; omit to keep and pass ``None`` to
                clear it.
            priority: New priority snapshot.
            starts_on: New local schedule anchor; ``None`` keeps the current
                anchor.
            time_of_day: New naive local wall-clock time; ``None`` keeps the
                current time for timed series.
            all_day: New all-day flag; ``None`` keeps the current flag.
            timezone: New IANA timezone for the template and future virtuals.
            repeat: New repeat rule; ``None`` keeps the current rule.
            project_id: New optional project; omit to keep and pass ``None`` to
                clear it.
            label_ids: Complete new template label selection.
            reminders_enabled: New master reminder toggle.
            reminders: Complete new template reminder rules.
            now: Current instant used to reset the watermark on schedule
                changes. Defaults to the service clock.

        Returns:
            TaskSeries: The updated series template.

        Raises:
            NotFoundError: If the series, project, or a label does not exist for
                this user.
            BadRequestError: If the title is empty, the schedule or timezone is
                invalid, the date is outside the supported range, the repeat
                rule is invalid, or a reminder rule is invalid.

        Notes:
            - Content, labels, and reminders apply to all non-deleted
              materialized tasks except fields listed in
              ``overridden_fields``.
            - Schedule and timezone changes affect the template and future
              virtual occurrences only; materialized ``due_date``,
              ``due_time``, ``all_day``, ``timezone``, ``due_at``, and
              reminder slots are left untouched.
            - Project changes update the template and every non-deleted
              materialized task in place so later reads and responses see the
              new project.
            - A schedule change forces ``materialized_through`` to ``now``.
            - Moving ``starts_on`` to or beyond ``repeat_cutoff_on`` clamps the
              cutoff to the new anchor.
            - Locks the series row and its task rows and does not commit.
        """
        series = await self._require_series(user_id, series_id, for_update=True)
        current_rule = _repeat_rule(series)
        resolved_now = now if now is not None else self._clock()
        resolved_starts_on = starts_on if starts_on is not None else series.starts_on
        resolved_all_day = all_day if all_day is not None else series.all_day
        resolved_time_of_day = time_of_day if time_of_day is not None else series.time_of_day
        if resolved_all_day and time_of_day is not None:
            raise BadRequestError(
                _ALL_DAY_WITH_TIME,
                description=ALL_DAY_WITH_TIME_DESCRIPTION,
            )
        if resolved_all_day:
            resolved_time_of_day = None
        self._require_date(resolved_starts_on)
        self._validate_schedule(
            all_day=resolved_all_day,
            time_of_day=resolved_time_of_day,
        )
        resolved_rule = repeat if repeat is not None else current_rule
        self._require_repeat(resolved_rule, resolved_starts_on)
        zone = (
            self._references.named_timezone(timezone)
            if timezone is not None
            else ZoneInfo(series.timezone)
        )
        if not isinstance(project_id, UnsetType):
            await self._references.validate_project(user_id, project_id)
        owned_label_ids = (
            await self._references.validate_labels(user_id, label_ids)
            if label_ids is not None
            else None
        )
        validated_reminders = self._validate_reminders(reminders) if reminders is not None else None

        previous_reminders_enabled = series.reminders_enabled
        previous_starts_on = series.starts_on
        previous_time_of_day = series.time_of_day
        previous_all_day = series.all_day
        previous_timezone = series.timezone
        schedule_changed = (
            resolved_starts_on != previous_starts_on
            or resolved_time_of_day != previous_time_of_day
            or resolved_all_day != previous_all_day
            or zone.key != previous_timezone
            or resolved_rule != current_rule
        )
        timezone_changed = zone.key != previous_timezone
        content_changes: dict[str, object] = {}
        if title is not None:
            content_changes["title"] = self._normalize_title(title)
        if not isinstance(description, UnsetType):
            content_changes["description"] = description
        if priority is not None:
            content_changes["priority"] = priority.value
        if reminders_enabled is not None:
            content_changes["reminders_enabled"] = reminders_enabled
        tasks = await self._repository.get_series_tasks_for_update(
            series.id,
            user_id,
        )
        apply_all_tasks_content(series, tasks, content_changes)
        series.starts_on = resolved_starts_on
        series.all_day = resolved_all_day
        series.time_of_day = resolved_time_of_day
        series.timezone = zone.key
        if not isinstance(project_id, UnsetType):
            series.project_id = project_id
        _apply_repeat_rule(series, resolved_rule)
        if (
            starts_on is not None
            and series.repeat_cutoff_on is not None
            and resolved_starts_on >= series.repeat_cutoff_on
        ):
            series.repeat_cutoff_on = resolved_starts_on
        series.updated_at = resolved_now
        await self._repository.save_series(series)

        if content_changes:
            for task in tasks:
                if any(not is_overridden(task, field) for field in content_changes):
                    task.updated_at = resolved_now
                    await self._task_repository.save_task(task)
        if not isinstance(project_id, UnsetType):
            for task in tasks:
                task.project_id = series.project_id
                task.updated_at = resolved_now
                await self._task_repository.save_task(task)
        if owned_label_ids is not None:
            await self._repository.replace_series_labels(
                series.id,
                user_id,
                owned_label_ids,
            )
            await self._sync_task_labels(
                user_id,
                series.id,
                owned_label_ids,
                tasks=tasks,
            )
        await self._sync_reminders(
            user_id,
            series,
            validated_reminders=validated_reminders,
            toggle_changed=(
                reminders_enabled is not None and reminders_enabled != previous_reminders_enabled
            ),
            timezone_changed=timezone_changed,
            tasks=tasks,
            now=resolved_now,
        )
        if schedule_changed:
            await self._repository.set_materialized_through(
                series,
                resolved_now,
                force=True,
            )
        await self._unit_of_work.flush()
        return series

    async def truncate(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
        now: datetime,
    ) -> None:
        """
        Truncate a series at a selected original occurrence date.

        Purpose:
            Implement permanent ``this_and_following`` deletion by moving the
            cutoff backwards and soft-deleting selected and later tasks.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            occurrence_on: Original occurrence date that becomes the exclusive
                cutoff.
            now: Deletion timestamp.

        Returns:
            None: The changes stay in the current unit of work.

        Raises:
            NotFoundError: If the series does not exist for this user.
            BadRequestError: If ``occurrence_on`` is neither on the current
                recurrence grid nor a non-deleted persisted occurrence.

        Notes:
            - Truncating at the first occurrence is equivalent to deleting the
              whole series.
            - A persisted occurrence retained after a repeat narrowing remains
              a valid truncation date even when it is outside the current
              ``repeat.end``.
            - Never changes ``repeat_count``, so the cutoff works beyond the
              99-occurrence count limit.
            - Cancels reminder slots and active deliveries for affected tasks.
            - Locks the series row and its task rows and does not commit.
        """
        series = await self._require_series(user_id, series_id, for_update=True)
        rule = _repeat_rule(series)
        if not self._is_grid_occurrence(rule, series.starts_on, occurrence_on):
            persisted = await self._task_repository.get_task_by_series_occurrence(
                user_id,
                series.id,
                occurrence_on,
            )
            if persisted is None or not self._is_outside_repeat_end(series, occurrence_on):
                raise BadRequestError(
                    _GRID_ERROR,
                    description=GRID_ERROR_DESCRIPTION,
                )
        if occurrence_on == series.starts_on:
            await self._delete_all_locked(user_id, series, now)
            await self._unit_of_work.flush()
            return
        tasks = await self._repository.get_series_tasks_for_update(series.id, user_id)
        for task in tasks:
            if (
                task.original_occurrence_on is not None
                and task.original_occurrence_on >= occurrence_on
            ):
                await self._reminder_repository.cancel_task_reminders(user_id, task.id)
        await self._repository.truncate_series(series, occurrence_on)
        await self._task_repository.soft_delete_series_tasks_from_occurrence(
            user_id,
            series.id,
            occurrence_on,
            now,
        )
        await self._unit_of_work.flush()

    async def delete(
        self,
        user_id: int,
        series_id: int,
        now: datetime | None = None,
    ) -> None:
        """
        Delete a series and all of its materialized history.

        Purpose:
            Implement ``scope=all`` deletion: hide every non-deleted task and
            the template, stop future virtual occurrences, and cancel
            deliveries.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            now: Deletion timestamp. Defaults to the service clock.

        Returns:
            None: The changes stay in the current unit of work.

        Raises:
            NotFoundError: If the series does not exist for this user.

        Notes:
            - Includes completed, overdue, and open tasks.
            - The template remains in the database as a soft-deleted audit row.
            - Cancels template and instance reminder slots and active
              deliveries.
            - Locks the series row and its task rows and does not commit.
        """
        resolved_now = now if now is not None else self._clock()
        series = await self._require_series(user_id, series_id, for_update=True)
        await self._delete_all_locked(user_id, series, resolved_now)
        await self._unit_of_work.flush()

    async def detach_all(
        self,
        user_id: int,
        series_id: int,
        now: datetime,
    ) -> None:
        """
        Stop repeating by detaching every materialized task from the series.

        Purpose:
            Implement ``repeat=null`` on ``All tasks``: turn history into
            locked one-off tasks and soft-delete the template.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            now: Deletion timestamp for the template.

        Returns:
            None: The changes stay in the current unit of work.

        Raises:
            NotFoundError: If the series does not exist for this user.

        Notes:
            - Clears ``series_id``, ``original_occurrence_on``, and
              ``overridden_fields`` and sets ``recurrence_locked`` on every
              non-deleted task.
            - Soft-deletes the template and cancels template and instance
              reminder slots and active deliveries.
            - Locks the series row and its task rows and does not commit.
        """
        series = await self._require_series(user_id, series_id, for_update=True)
        tasks = await self._repository.get_series_tasks_for_update(series.id, user_id)
        for task in tasks:
            await self._reminder_repository.cancel_task_reminders(user_id, task.id)
            task.series_id = None
            task.original_occurrence_on = None
            task.overridden_fields = []
            task.recurrence_locked = True
            await self._task_repository.save_task(task)
        await self._reminder_repository.cancel_series_reminders(user_id, series.id)
        await self._repository.soft_delete_series(series, now, uuid4())
        await self._unit_of_work.flush()

    async def _delete_all_locked(
        self,
        user_id: int,
        series: TaskSeries,
        now: datetime,
    ) -> None:
        """
        Delete all history of an already locked series.

        Purpose:
            Share the delete-all rule between explicit deletion and truncation
            at the first occurrence.

        Args:
            user_id: Owner identifier.
            series: Series row already locked by the caller.
            now: Deletion timestamp.

        Returns:
            None: The changes stay in the current unit of work.

        Notes:
            - Cancels reminder slots and active deliveries for every task and
              the template.
            - Soft-deletes every non-deleted task and the template.
            - Does not flush or commit; the caller owns the transaction.
        """
        tasks = await self._repository.get_series_tasks_for_update(series.id, user_id)
        for task in tasks:
            await self._reminder_repository.cancel_task_reminders(user_id, task.id)
        await self._task_repository.soft_delete_all_series_tasks(
            user_id,
            series.id,
            now,
        )
        await self._reminder_repository.cancel_series_reminders(user_id, series.id)
        await self._repository.soft_delete_series(series, now, uuid4())

    async def _sync_task_labels(
        self,
        user_id: int,
        series_id: int,
        label_ids: Sequence[int],
        *,
        tasks: Sequence[Task] | None = None,
    ) -> None:
        """
        Apply a template label selection to non-overridden materialized tasks.

        Purpose:
            Keep ``All tasks`` labels consistent without overwriting a
            ``This task`` label override.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            label_ids: Complete new label selection.
            tasks: Already locked series tasks, or ``None`` to load them.

        Returns:
            None: The changes stay in the current unit of work.

        Notes:
            - Skips tasks whose ``overridden_fields`` contains ``label_ids``.
            - Locks the selected task rows through the repository query when
              ``tasks`` is omitted.
            - Does not commit.
        """
        resolved_tasks = (
            tasks
            if tasks is not None
            else await self._repository.get_series_tasks_for_update(
                series_id,
                user_id,
            )
        )
        for task in resolved_tasks:
            if is_overridden(task, "label_ids"):
                continue
            await self._task_repository.replace_task_labels(
                task.id,
                user_id,
                label_ids,
            )

    async def _sync_reminders(
        self,
        user_id: int,
        series: TaskSeries,
        *,
        validated_reminders: Sequence[ReminderInput] | None,
        toggle_changed: bool,
        timezone_changed: bool,
        tasks: Sequence[Task],
        now: datetime,
    ) -> None:
        """
        Synchronize template and instance reminders after a series edit.

        Purpose:
            Replace template rules when provided, retarget template timezones,
            and rebuild open instance reminders with independent per-field
            override checks for rules and the master toggle.

        Args:
            user_id: Owner identifier.
            series: Updated series template.
            validated_reminders: New template reminder rules, or ``None`` when
                unchanged.
            toggle_changed: Whether ``reminders_enabled`` changed.
            timezone_changed: Whether the template timezone changed.
            tasks: Already locked non-deleted series tasks.
            now: Current instant used to compute instance slots.

        Returns:
            None: The changes stay in the current unit of work.

        Notes:
            - Completed tasks never receive active instance reminders.
            - Instance reminders created from a template are single-shot.
            - Template scheduled reminders are retargeted to a changed series
              timezone.
            - A task overriding ``reminders`` keeps its local rules while still
              accepting a local ``reminders_enabled`` change, and vice versa.
            - A timezone-only change leaves instance slots untouched.
            - Does not commit.
        """
        if validated_reminders is not None:
            await self._reminder_repository.delete_series_reminders(user_id, series.id)
            for reminder in validated_reminders:
                await self._reminder_repository.add_reminder(
                    build_series_reminder(
                        reminder,
                        user_id=user_id,
                        series_id=series.id,
                        timezone_name=series.timezone,
                    )
                )
        if timezone_changed:
            for template in await self._reminder_repository.list_series_reminders(
                user_id,
                series.id,
            ):
                if template.kind == ReminderKind.SCHEDULED.value:
                    template.timezone = series.timezone
                    await self._reminder_repository.save_reminder(template)
        if validated_reminders is None and not toggle_changed:
            return
        for task in tasks:
            await self._sync_instance_reminders(
                user_id,
                series,
                task,
                validated_reminders=validated_reminders,
                toggle_changed=toggle_changed,
                now=now,
            )

    async def _sync_instance_reminders(
        self,
        user_id: int,
        series: TaskSeries,
        task: Task,
        *,
        validated_reminders: Sequence[ReminderInput] | None,
        toggle_changed: bool,
        now: datetime,
    ) -> None:
        """
        Apply reminder changes to one materialized series task.

        Purpose:
            Skip a task field-by-field: a local rule override does not block a
            master-toggle change, and a local toggle override does not block a
            rule change.

        Args:
            user_id: Owner identifier.
            series: Updated series template.
            task: Non-deleted materialized task.
            validated_reminders: New template rules, or ``None`` when unchanged.
            toggle_changed: Whether the series master toggle changed.
            now: Current instant used as the lower bound for new slots.

        Returns:
            None: The changes stay in the current unit of work.

        Notes:
            - Completed tasks only lose active slots; rule changes also replace
              their rule rows with unarmed single-shot rows.
            - A disabled master toggle keeps rows but clears active slots.
            - Disabled rules stay stored with ``next_run_at=None``.
            - Toggle-only changes rebuild persisted rows in place, so an
              already delivered single-shot reminder stays stored but unarmed.
            - All-day rules rebuild from local start-of-day through the shared
              rebuild helpers.
            - Rebuilt instance reminders are single-shot.
            - Does not commit.
        """
        rules_changed = validated_reminders is not None and not is_overridden(
            task,
            "reminders",
        )
        toggle_applies = toggle_changed and not is_overridden(
            task,
            "reminders_enabled",
        )
        if not rules_changed and not toggle_applies:
            return
        await self._reminder_repository.cancel_task_reminders(user_id, task.id)
        inactive = (
            task.completed_at is not None
            or not series.reminders_enabled
            or not task.reminders_enabled
        )
        if not rules_changed:
            for reminder in await self._reminder_repository.list_task_reminders(
                user_id,
                task.id,
            ):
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
                await self._reminder_repository.update_reminder_next_run_at(
                    reminder,
                    next_run_at,
                )
            return
        configs: Sequence[ReminderInput] = validated_reminders or ()
        await self._reminder_repository.delete_task_reminders(user_id, task.id)
        for config in configs:
            if inactive or not config.enabled:
                await self._reminder_repository.add_reminder(
                    self._inactive_instance_reminder(config, task, series)
                )
                continue
            try:
                row = build_rebuilt_task_reminder(
                    config,
                    user_id=user_id,
                    task_id=task.id,
                    due_at=task.due_at,
                    timezone=task.timezone or series.timezone,
                    all_day=task.all_day,
                    now=now,
                )
            except ReminderConfigurationError as error:
                raise BadRequestError(str(error)) from error
            if row is None:
                continue
            row.single_shot = True
            await self._reminder_repository.add_reminder(row)

    def _inactive_instance_reminder(
        self,
        config: ReminderInput,
        task: Task,
        series: TaskSeries,
    ) -> TaskReminder:
        """
        Build one unarmed single-shot instance rule.

        Purpose:
            Preserve a disabled or inactive template rule on a materialized
            occurrence without scheduling any delivery.

        Args:
            config: Validated reminder rule from the template or local rules.
            task: Materialized occurrence that owns the rule.
            series: Series template holding the task timezone.

        Returns:
            TaskReminder: Rule row with ``next_run_at=None``.

        Notes:
            - Scheduled rules keep their interval, wall time, and the task
              timezone.
            - Before-due rules keep their offset and never carry a timezone.
            - Performs no persistence.
        """
        if config.kind is ReminderKind.BEFORE_DUE:
            return TaskReminder(
                user_id=task.user_id,
                task_id=task.id,
                kind=config.kind.value,
                enabled=config.enabled,
                single_shot=True,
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
            single_shot=True,
            offset_minutes=None,
            interval_days=config.interval_days,
            time_of_day=config.time_of_day,
            timezone=task.timezone or series.timezone,
            next_run_at=None,
        )

    async def _require_series(
        self,
        user_id: int,
        series_id: int,
        *,
        for_update: bool = False,
    ) -> TaskSeries:
        """
        Load a series or raise a not-found error.

        Purpose:
            Treat missing series and another user's series identically.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            for_update: Whether to lock the row until the transaction ends.

        Returns:
            TaskSeries: The matching non-deleted series.

        Raises:
            NotFoundError: If no series matches the user and identifier.

        Notes:
            - Performs no writes and does not commit.
        """
        series = await self._repository.get_series(
            user_id,
            series_id,
            for_update=for_update,
        )
        if series is None:
            raise NotFoundError(_SERIES_NOT_FOUND)
        return series

    async def _detail(self, user_id: int, series: TaskSeries) -> SeriesDetail:
        """
        Load the labels and template reminders of a series.

        Purpose:
            Build the shared series-detail response shape.

        Args:
            user_id: Owner identifier.
            series: Series to enrich.

        Returns:
            SeriesDetail: The series with its related data.

        Notes:
            - Missing or deleted labels are omitted by the repository.
            - Performs no writes and does not commit.
        """
        labels = await self._repository.list_series_labels(user_id, series.id)
        reminders = await self._reminder_repository.list_series_reminders(user_id, series.id)
        return SeriesDetail(series=series, labels=labels, reminders=reminders)

    def _normalize_title(self, title: str) -> str:
        """
        Trim a series title and reject an empty result.

        Purpose:
            Apply the shared title rule before writes.

        Args:
            title: Candidate title.

        Returns:
            str: The trimmed title.

        Raises:
            BadRequestError: If the trimmed title is empty.
        """
        normalized = title.strip()
        if not normalized:
            raise BadRequestError(_TITLE_REQUIRED)
        return normalized

    def _validate_schedule(self, *, all_day: bool, time_of_day: time | None) -> None:
        """
        Validate the mutual exclusion of all-day mode and a wall-clock time.

        Purpose:
            Enforce the database schedule invariant before persistence.

        Args:
            all_day: Whether the series spans whole local days.
            time_of_day: Optional naive local wall-clock time.

        Returns:
            None: The schedule is valid.

        Raises:
            BadRequestError: If a timed value carries timezone information, an
                all-day series has a time, or a timed series lacks one.
        """
        if time_of_day is not None and (
            time_of_day.tzinfo is not None or time_of_day.utcoffset() is not None
        ):
            raise BadRequestError(_TIME_OF_DAY_AWARE)
        if all_day and time_of_day is not None:
            raise BadRequestError(
                _ALL_DAY_WITH_TIME,
                description=ALL_DAY_WITH_TIME_DESCRIPTION,
            )
        if not all_day and time_of_day is None:
            raise BadRequestError(
                _TIMED_WITHOUT_TIME,
                description=TIMED_WITHOUT_TIME_DESCRIPTION,
            )

    def _require_date(self, value: date) -> None:
        """
        Require a supported inclusive calendar date.

        Purpose:
            Reject series anchors that cannot be projected or materialized.

        Args:
            value: Candidate local date.

        Returns:
            None: The date is supported.

        Raises:
            BadRequestError: If the date is outside the supported range.
        """
        try:
            require_supported_date(value)
        except ValueError as error:
            raise BadRequestError(_INVALID_RANGE) from error

    def _require_repeat(self, rule: RepeatRule, starts_on: date) -> None:
        """
        Require a valid repeat rule anchored to one start date.

        Purpose:
            Apply the shared recurrence policy before persistence or grid use
            and classify an until bound before the stored anchor as request
            validation rather than a bad request.

        Args:
            rule: Candidate repeat rule.
            starts_on: Local date of the first occurrence.

        Returns:
            None: The rule is valid.

        Raises:
            AppError: With ``ErrorCode.VALIDATION_ERROR`` when an until end
                precedes ``starts_on``.
            BadRequestError: If the interval, end condition, or another bound
                is invalid.
        """
        require_repeat_until_anchor(rule, starts_on)
        try:
            validate_repeat_rule(rule, starts_on)
        except ValueError as error:
            raise BadRequestError(str(error)) from error

    def _validate_reminders(
        self,
        reminders: Sequence[ReminderInput],
    ) -> tuple[ReminderInput, ...]:
        """
        Validate a complete template reminder selection.

        Purpose:
            Apply the shared reminder contract and translate domain failures
            into request errors.

        Args:
            reminders: Template reminder rules.

        Returns:
            tuple[ReminderInput, ...]: The validated rules in input order.

        Raises:
            BadRequestError: If a reminder rule is invalid or duplicated.
        """
        try:
            return validate_reminder_inputs(reminders)
        except ReminderConfigurationError as error:
            raise BadRequestError(str(error)) from error

    def _is_outside_repeat_end(self, series: TaskSeries, occurrence_on: date) -> bool:
        """
        Report whether a persisted date is retained history beyond the current repeat end.

        Purpose:
            Keep truncation compatible with dates that were materialized before
            ``repeat.end`` shrank while still rejecting legacy off-grid dates.

        Args:
            series: Series template with persisted repeat columns.
            occurrence_on: Candidate original occurrence date.

        Returns:
            bool: ``True`` when the date is on the raw interval grid but outside
                the current ``after_count`` or ``until`` end.

        Notes:
            - A ``never`` end never admits an off-grid date as retained history.
            - Compares against the same interval grid with an unbounded end.
            - Performs no writes.
        """
        if series.repeat_end_type == RepeatEndType.NEVER.value:
            return False
        raw_rule = RepeatRule(
            period=RepeatPeriod(series.repeat_period),
            interval=series.repeat_interval,
            end=RepeatEnd(RepeatEndType.NEVER),
        )
        try:
            return is_occurrence(raw_rule, series.starts_on, occurrence_on)
        except ValueError:
            return False

    def _is_grid_occurrence(
        self,
        rule: RepeatRule,
        starts_on: date,
        occurrence_on: date,
    ) -> bool:
        """
        Report whether a date belongs to the current recurrence grid.

        Purpose:
            Reject off-grid truncation dates as required by ``this_and_following``
            deletion.

        Args:
            rule: Current repeat rule.
            starts_on: Current schedule anchor.
            occurrence_on: Candidate original occurrence date.

        Returns:
            bool: ``True`` when the date is a supported occurrence.

        Raises:
            BadRequestError: If the stored rule is no longer valid.
        """
        try:
            return is_occurrence(rule, starts_on, occurrence_on)
        except ValueError as error:
            raise BadRequestError(str(error)) from error


def _repeat_rule(series: TaskSeries) -> RepeatRule:
    """
    Recover a repeat rule from a persisted template.

    Purpose:
        Reuse the persisted schedule for validation, truncation, and partial
        updates.

    Args:
        series: Series template with persisted repeat columns.

    Returns:
        RepeatRule: The equivalent immutable rule.

    Notes:
        - Performs no writes.
    """
    return RepeatRule(
        period=RepeatPeriod(series.repeat_period),
        interval=series.repeat_interval,
        end=RepeatEnd(
            type=RepeatEndType(series.repeat_end_type),
            count=series.repeat_count,
            until=series.repeat_until,
        ),
    )


def _apply_repeat_rule(series: TaskSeries, rule: RepeatRule) -> None:
    """
    Write a repeat rule into a series template.

    Purpose:
        Keep template repeat columns consistent across creation, conversion,
        and updates.

    Args:
        series: Series template to mutate.
        rule: Validated repeat rule.

    Returns:
        None: The template is updated in place.

    Notes:
        - Performs no persistence.
    """
    series.repeat_period = rule.period.value
    series.repeat_interval = rule.interval
    series.repeat_end_type = rule.end.type.value
    series.repeat_count = rule.end.count
    series.repeat_until = rule.end.until
