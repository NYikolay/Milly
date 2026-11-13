from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import cast

from backend.application.ports.collaborators import ProjectReader
from backend.application.ports.task_management import (
    ReminderRepository,
    SeriesRepository,
    TaskRepository,
)
from backend.domain.entities import Task, TaskSeries
from backend.domain.enums import (
    RepeatEndType,
    RepeatPeriod,
    SeriesFrequency,
    TaskRecurrence,
)
from backend.domain.task_management.models import (
    RepeatEnd,
    RepeatRule,
    TaskDetail,
    VirtualTaskDetail,
)
from backend.domain.task_management.recurrence import localize_occurrence

__all__ = ["TaskDetails", "repeat_rule_from_series"]


def repeat_rule_from_series(series: TaskSeries) -> RepeatRule:
    """
    Recover the immutable repeat rule stored on a series template.

    Purpose:
        Share one mapping from persisted repeat columns to the recurrence
        policy DTO used by virtual details, filtering, and projections.

    Args:
        series: Series template with persisted repeat columns.

    Returns:
        RepeatRule: The equivalent immutable rule.

    Notes:
        - Legacy frequency fields are ignored.
        - Performs no writes and does not commit.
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


class TaskDetails:
    """Assembles persisted and virtual task details with related data."""

    def __init__(
        self,
        task_repository: TaskRepository,
        series_repository: SeriesRepository,
        project_reader: ProjectReader,
        reminder_repository: ReminderRepository | None = None,
    ) -> None:
        """
        Initialize the detail assembler with read-only collaborators.

        Purpose:
            Share task-detail assembly between task use cases without
            duplicating batch-query logic.

        Args:
            task_repository: Task-label and task-reminder reads.
            series_repository: Owning-series reads, including soft-deleted rows,
                and series-label reads.
            project_reader: Project enrichment and batch project reads.
            reminder_repository: Template reminder reads for virtual details;
                defaults to ``task_repository`` for compatibility with
                aggregate fakes.

        Notes:
            - Performs no writes and does not commit.
        """
        self._task_repository = task_repository
        self._series_repository = series_repository
        self._project_reader = project_reader
        self._reminder_repository: ReminderRepository = (
            reminder_repository
            if reminder_repository is not None
            else cast(ReminderRepository, task_repository)
        )

    async def detail(self, user_id: int, task: Task) -> TaskDetail:
        """
        Load the labels, reminders, project, series, and repeat of a task.

        Purpose:
            Build the persisted task-detail response shape.

        Args:
            user_id: Owner identifier.
            task: Task to enrich.

        Returns:
            TaskDetail: The task with its related data and repeat rule.

        Notes:
            - The series is loaded including soft-deleted rows so history keeps
              its repeat rule and lock state.
            - Missing or deleted projects resolve as ``None``.
            - Performs no writes and does not commit.
        """
        labels = await self._task_repository.list_task_labels(user_id, task.id)
        reminders_by_task = await self._task_repository.list_task_reminders_for_tasks(
            user_id,
            (task.id,),
        )
        project = (
            await self._project_reader.get_project(user_id, task.project_id)
            if task.project_id is not None
            else None
        )
        series = (
            await self._series_repository.get_series(
                user_id,
                task.series_id,
                include_deleted=True,
            )
            if task.series_id is not None
            else None
        )
        return TaskDetail(
            task=task,
            labels=labels,
            reminders=reminders_by_task.get(task.id, ()),
            project=project,
            series=series,
            repeat=repeat_rule_from_series(series) if series is not None else None,
        )

    async def details(
        self,
        user_id: int,
        tasks: Sequence[Task],
    ) -> Sequence[TaskDetail]:
        """
        Load related data for a page of tasks with batch queries.

        Purpose:
            Avoid one label, reminder, project, or series query per task when
            building a task list response.

        Args:
            user_id: Owner identifier.
            tasks: Tasks belonging to the page.

        Returns:
            Sequence[TaskDetail]: The tasks with labels, reminders, projects,
                series, and repeat rules attached in the same order as ``tasks``.

        Notes:
            - Returns immediately without issuing batch queries for an empty
              page.
            - The series batch query is skipped when no task has a series
              reference.
            - Series are loaded including soft-deleted rows so history keeps its
              repeat rule and lock state.
            - Performs no writes and does not commit.
        """
        if not tasks:
            return []
        task_ids = tuple(task.id for task in tasks)
        project_ids = tuple(
            sorted({task.project_id for task in tasks if task.project_id is not None})
        )
        series_ids = tuple(sorted({task.series_id for task in tasks if task.series_id is not None}))
        labels_by_task = await self._task_repository.list_task_labels_for_tasks(
            user_id,
            task_ids,
        )
        reminders_by_task = await self._task_repository.list_task_reminders_for_tasks(
            user_id,
            task_ids,
        )
        projects_by_id = await self._project_reader.get_projects_by_ids(user_id, project_ids)
        series_by_id = (
            await self._series_repository.get_series_by_ids(
                user_id,
                series_ids,
                include_deleted=True,
            )
            if series_ids
            else {}
        )
        return [
            TaskDetail(
                task=task,
                labels=labels_by_task.get(task.id, ()),
                reminders=reminders_by_task.get(task.id, ()),
                project=(
                    projects_by_id.get(task.project_id) if task.project_id is not None else None
                ),
                series=series_by_id.get(task.series_id) if task.series_id is not None else None,
                repeat=(
                    repeat_rule_from_series(series_by_id[task.series_id])
                    if task.series_id is not None and task.series_id in series_by_id
                    else None
                ),
            )
            for task in tasks
        ]

    async def detail_virtual(
        self,
        user_id: int,
        series: TaskSeries,
        occurrence_on: date,
    ) -> VirtualTaskDetail:
        """
        Build one virtual series occurrence from its template.

        Purpose:
            Project a grid date as a task detail without writing a task row.

        Args:
            user_id: Owner identifier.
            series: Non-deleted series template providing the snapshot.
            occurrence_on: Local grid date of the occurrence.

        Returns:
            VirtualTaskDetail: The computed occurrence with template labels,
                reminders, project, repeat rule, and localized due instant.

        Raises:
            ValueError: If the template schedule or occurrence date is invalid.
            OverflowError: If the localized instant is outside the supported
                datetime range.

        Notes:
            - Delegates to ``virtual_details`` so template related-data reads
              stay consistent between single and batched projection.
            - Performs no writes and does not commit.
        """
        details = await self.virtual_details(user_id, series, (occurrence_on,))
        return details[0]

    async def virtual_details(
        self,
        user_id: int,
        series: TaskSeries,
        occurrences: Sequence[date],
    ) -> Sequence[VirtualTaskDetail]:
        """
        Build multiple virtual occurrences with one template related-data read.

        Purpose:
            Project a series date range without repeating label, reminder, and
            project queries for every occurrence.

        Args:
            user_id: Owner identifier.
            series: Non-deleted series template providing the snapshot.
            occurrences: Local grid dates to project.

        Returns:
            Sequence[VirtualTaskDetail]: Computed occurrences in input order
                with template labels, reminders, project, repeat rule, and
                localized due instants.

        Raises:
            ValueError: If the template schedule or an occurrence date is
                invalid.
            OverflowError: If a localized instant is outside the supported
                datetime range.

        Notes:
            - All-day occurrences resolve to the last microsecond of the local
              day; timed occurrences use the template wall-clock time.
            - Returns immediately without related-data queries for an empty
              input.
            - Template labels, reminders, and project are read once per call.
            - Performs no writes and does not commit.
        """
        if not occurrences:
            return []
        labels = await self._series_repository.list_series_labels(user_id, series.id)
        reminders = await self._reminder_repository.list_series_reminders(user_id, series.id)
        project = (
            await self._project_reader.get_project(user_id, series.project_id)
            if series.project_id is not None
            else None
        )
        repeat = repeat_rule_from_series(series)
        return [
            VirtualTaskDetail(
                series=series,
                labels=labels,
                reminders=reminders,
                project=project,
                occurrence_on=occurrence_on,
                due_at=localize_occurrence(
                    occurrence_on,
                    series.time_of_day,
                    series.timezone,
                    all_day=series.all_day,
                ),
                repeat=repeat,
            )
            for occurrence_on in occurrences
        ]

    def classify_recurrence(self, series: TaskSeries | None) -> TaskRecurrence:
        """
        Classify a task recurrence mode from its optional series.

        Purpose:
            Map the stored series frequency to the legacy client-facing value
            while treating missing series as one-off.

        Args:
            series: Owning series including soft-deleted rows, or ``None``.

        Returns:
            TaskRecurrence: ``PERIODIC`` for periodic series, ``REGULAR`` for
                daily series, and ``ONE_OFF`` without a series or with an
                unexpected stored frequency.

        Notes:
            - Legacy compatibility helper; new lazy-recurrence paths use
              ``repeat_rule_from_series`` instead.
            - Performs no writes and does not commit.
        """
        if series is None:
            return TaskRecurrence.ONE_OFF
        if series.frequency == SeriesFrequency.PERIODIC.value:
            return TaskRecurrence.PERIODIC
        if series.frequency == SeriesFrequency.DAILY.value:
            return TaskRecurrence.REGULAR
        return TaskRecurrence.ONE_OFF
