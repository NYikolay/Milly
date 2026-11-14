"""Narrow collaborator ports used by task-management application services."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, time
from typing import Protocol

from backend.domain.entities import ColorPalette, Label, Project, Task, TaskSeries
from backend.domain.enums import Priority
from backend.domain.task_management.models import (
    UNSET,
    ReminderInput,
    RepeatRule,
    SeriesDetail,
    UnsetType,
)


class ProjectReader(Protocol):
    """
    Read-only project contract consumed by task, series, and reminder services.

    Purpose:
        Replace a concrete project service dependency with the minimal project
        lookups needed for ownership and lifecycle checks.

    Notes:
        - Implementations return ``None`` for missing or cross-user projects.
        - Performs no writes and does not commit.
    """

    async def get_project(
        self,
        user_id: int,
        project_id: int,
        *,
        for_update: bool = False,
    ) -> Project | None:
        """
        Load a non-deleted project owned by a user.

        Purpose:
            Resolve a project for validation or enrichment.

        Args:
            user_id: Owner identifier.
            project_id: Project identifier.
            for_update: Whether to lock the row until the transaction ends.

        Returns:
            Project | None: The matching project, or ``None`` including when it
                belongs to another user or is soft-deleted.

        Notes:
            - Performs no writes and does not commit.
        """
        ...

    async def project_is_active(self, user_id: int, project_id: int) -> bool:
        """
        Check whether a project is active.

        Purpose:
            Gate reminder delivery and series generation on an unarchived,
            non-deleted project.

        Args:
            user_id: Owner identifier.
            project_id: Project identifier.

        Returns:
            bool: ``True`` when the project exists, is not deleted, and is not
                archived.

        Notes:
            - Performs no writes and does not commit.
        """
        ...

    async def get_projects_by_ids(
        self,
        user_id: int,
        project_ids: Sequence[int],
    ) -> dict[int, Project]:
        """
        Load non-deleted projects grouped by identifier.

        Purpose:
            Enrich task details with project data in one query.

        Args:
            user_id: Owner identifier.
            project_ids: Project identifiers to load.

        Returns:
            dict[int, Project]: Owned non-deleted projects keyed by identifier;
                missing or cross-user projects are absent.

        Notes:
            - Returns an empty mapping without a query for an empty input.
            - Performs no writes and does not commit.
        """
        ...

    async def today_progress(
        self,
        user_id: int,
        start: datetime,
        end: datetime,
    ) -> tuple[int, int]:
        """
        Count all and completed tasks due within a time window.

        Purpose:
            Build the dashboard "today" progress summary from UTC bounds of the
            user's local day.

        Args:
            user_id: Owner identifier.
            start: Inclusive lower bound for ``tasks.due_at``.
            end: Exclusive upper bound for ``tasks.due_at``.

        Returns:
            tuple[int, int]: Total non-deleted task count and the subset with a
                completion timestamp.

        Notes:
            - Performs no writes and does not commit.
        """
        ...


class ProjectReminderCommands(Protocol):
    """
    Project reminder lifecycle commands consumed by the project service.

    Purpose:
        Keep project archive and unarchive workflows independent of the full
        reminder persistence contract and of the resume policy implementation.

    Notes:
        - Implementations own context reads and slot recomputation but never
          commit; the request unit of work owns the transaction boundary.
    """

    async def pause_project(self, user_id: int, project_id: int) -> None:
        """
        Stop reminder delivery for an archived project.

        Purpose:
            Clear reminder slots and cancel active deliveries for the project's
            tasks and series while the project is archived.

        Args:
            user_id: Owner identifier.
            project_id: Project identifier.

        Returns:
            None: The changes stay in the current unit of work.

        Notes:
            - Performs one bulk repository write and no commit.
        """
        ...

    async def resume_project(self, user_id: int, project_id: int, now: datetime) -> None:
        """
        Recompute future reminder slots for an unarchived project.

        Purpose:
            Restore delivery for the project's tasks and series without
            backfilling slots missed while the project was archived.

        Args:
            user_id: Owner identifier.
            project_id: Project identifier.
            now: Current instant used as the lower bound for scheduled slots.

        Returns:
            None: The changes stay in the current unit of work.

        Notes:
            - Template series reminders keep ``next_run_at=None`` and scheduled
              templates adopt the series timezone.
            - Task slots are recomputed from the task due time.
            - Saves all changed reminders in one batch and does not commit.
        """
        ...


class LabelReader(Protocol):
    """
    Read-only label contract consumed by task and series services.

    Purpose:
        Replace a concrete label service dependency with the minimal
        ownership-checked label lookups needed before assignment.

    Notes:
        - Implementations omit unknown, soft-deleted, and cross-user labels.
        - Performs no writes and does not commit.
    """

    async def get_label(
        self,
        user_id: int,
        label_id: int,
        *,
        for_update: bool = False,
    ) -> Label | None:
        """
        Load a non-deleted label owned by a user.

        Purpose:
            Resolve a label for validation or enrichment.

        Args:
            user_id: Owner identifier.
            label_id: Label identifier.
            for_update: Whether to lock the row until the transaction ends.

        Returns:
            Label | None: The matching label, or ``None`` including when it
                belongs to another user or is soft-deleted.

        Notes:
            - Performs no writes and does not commit.
        """
        ...

    async def get_labels_by_ids(
        self,
        user_id: int,
        label_ids: Sequence[int],
    ) -> Sequence[Label]:
        """
        Load multiple non-deleted labels owned by a user.

        Purpose:
            Validate a label selection before assigning it to a task or series.

        Args:
            user_id: Owner identifier.
            label_ids: Requested label identifiers.

        Returns:
            Sequence[Label]: Matching owned labels; unknown or soft-deleted
                identifiers are omitted.

        Notes:
            - Performs no writes and does not commit.
        """
        ...


class TaskReader(Protocol):
    """
    Read-only task contract consumed by the reminder dispatcher.

    Purpose:
        Replace a concrete task service dependency with the minimal task lookup
        and label reads needed to resolve reminder content and ownership.

    Notes:
        - Implementations return ``None`` for missing or cross-user tasks.
        - Performs no writes and does not commit.
    """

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
            Resolve a task for reminder delivery or validation.

        Args:
            user_id: Owner identifier.
            task_id: Task identifier.
            for_update: Whether to lock the row until the transaction ends.

        Returns:
            Task | None: The matching task, or ``None`` including when it
                belongs to another user or is soft-deleted.

        Notes:
            - Performs no writes and does not commit.
        """
        ...

    async def list_task_labels(self, user_id: int, task_id: int) -> Sequence[Label]:
        """
        List non-deleted labels assigned to a task.

        Purpose:
            Resolve the label names and palette references shown in a reminder
            widget.

        Args:
            user_id: Owner identifier.
            task_id: Task identifier.

        Returns:
            Sequence[Label]: Assigned non-deleted labels ordered by identifier.

        Notes:
            - Performs no writes and does not commit.
        """
        ...


class SeriesReader(Protocol):
    """
    Read-only series contract consumed by the reminder dispatcher.

    Purpose:
        Replace a concrete series service dependency with the minimal series
        lookup and label reads needed to resolve reminder content and ownership.

    Notes:
        - Implementations return ``None`` for missing or cross-user series.
        - Performs no writes and does not commit.
    """

    async def get_series(
        self,
        user_id: int,
        series_id: int,
        *,
        for_update: bool = False,
        include_deleted: bool = False,
    ) -> TaskSeries | None:
        """
        Load a series owned by a user.

        Purpose:
            Resolve a series for reminder delivery or recurrence inspection.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            for_update: Whether to lock the row until the transaction ends.
            include_deleted: Whether soft-deleted series are returned.

        Returns:
            TaskSeries | None: The matching series, or ``None`` including when
                it belongs to another user or is soft-deleted while deletion is
                not requested.

        Notes:
            - Performs no writes and does not commit.
        """
        ...

    async def list_series_labels(self, user_id: int, series_id: int) -> Sequence[Label]:
        """
        List non-deleted labels assigned to a series.

        Purpose:
            Resolve the label names and palette references shown in a reminder
            widget.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.

        Returns:
            Sequence[Label]: Assigned non-deleted labels ordered by identifier.

        Notes:
            - Performs no writes and does not commit.
        """
        ...


class SeriesOperations(Protocol):
    """
    Series use-case contract consumed by the task service.

    Purpose:
        Let task workflows convert, update, detach, and delete series without
        depending on the concrete series service implementation.

    Notes:
        - Implementations own their validation and persistence but never
          commit; the UnitOfWork owns the transaction boundary.
    """

    async def get(self, user_id: int, series_id: int) -> TaskSeries:
        """
        Load one owned series or fail.

        Purpose:
            Resolve a series for a detail response or task workflow.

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
        ...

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
        ...

    async def create_from_task(
        self,
        user_id: int,
        task: Task,
        *,
        repeat: RepeatRule,
        now: datetime,
    ) -> TaskSeries:
        """
        Convert a one-off task into a recurring series.

        Purpose:
            Snapshot the task into a new series template, attach the task as
            its first materialized occurrence, and leave future dates virtual.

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
            - Sets ``original_occurrence_on`` to the task due date and clears
              ``overridden_fields`` on the attached task.
            - Flushes through the persistence ports but does not commit.
        """
        ...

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
        Update a series template and propagate all-task edits.

        Purpose:
            Apply content with per-field override skips and change the schedule
            for future virtual occurrences without moving materialized rows.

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
                changes.

        Returns:
            TaskSeries: The updated series template.

        Raises:
            NotFoundError: If the series, project, or a label does not exist for
                this user.
            BadRequestError: If the title, schedule, timezone, date, repeat, or
                reminder rule is invalid.

        Notes:
            - Content, labels, and reminders apply to non-deleted materialized
              tasks except fields listed in ``overridden_fields``.
            - Schedule and timezone changes affect future virtual occurrences
              only.
            - Flushes but does not commit.
        """
        ...

    async def truncate(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
        now: datetime,
    ) -> None:
        """
        Truncate a series at an original occurrence date.

        Purpose:
            Implement permanent ``this_and_following`` deletion through
            ``repeat_cutoff_on`` and soft-delete selected and later rows.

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
            BadRequestError: If the date is not on the recurrence grid and not
                retained history.

        Notes:
            - Truncating at the first occurrence is equivalent to ``all``.
            - Cancels reminders and deliveries for affected rows.
            - Locks the series row and does not commit.
        """
        ...

    async def delete(
        self,
        user_id: int,
        series_id: int,
        now: datetime,
    ) -> None:
        """
        Delete a series and all of its materialized history.

        Purpose:
            Implement ``scope=all`` deletion and stop future virtual
            occurrences while keeping the template as a soft-deleted audit row.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            now: Deletion timestamp.

        Returns:
            None: The deletion stays in the current unit of work.

        Raises:
            NotFoundError: If the series does not exist for this user.

        Notes:
            - Includes completed, overdue, and open tasks.
            - Cancels template and instance reminder slots and deliveries.
            - Locks the series row and does not commit.
        """
        ...

    async def detach_all(
        self,
        user_id: int,
        series_id: int,
        now: datetime,
    ) -> None:
        """
        Stop repeating by detaching every materialized task from the series.

        Purpose:
            Implement ``repeat=null`` on ``All tasks`` by turning history into
            locked one-off tasks and soft-deleting the template.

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
              ``overridden_fields`` and sets ``recurrence_locked``.
            - Cancels reminder slots and deliveries.
            - Locks the series row and does not commit.
        """
        ...


class PalettePolicy(Protocol):
    """
    Palette validation contract consumed by project and label services.

    Purpose:
        Resolve colors and enforce the last-active-color invariant without
        depending on the concrete palette service implementation.

    Notes:
        - Implementations raise domain errors for missing or unavailable
          colors.
        - Performs no writes and does not commit.
    """

    async def get_color(self, color_id: int) -> ColorPalette:
        """
        Load a palette color for display.

        Purpose:
            Return the stored color of an existing project or label even when
            the palette entry is no longer active.

        Args:
            color_id: Palette color identifier.

        Returns:
            ColorPalette: The matching color regardless of its active state.

        Raises:
            NotFoundError: If the color does not exist.

        Notes:
            - Performs no writes and does not commit.
        """
        ...

    async def get_colors(self, color_ids: Sequence[int]) -> dict[int, ColorPalette]:
        """
        Load multiple palette colors for display.

        Purpose:
            Resolve the stored colors of a project page in one query while
            preserving the not-found contract of single lookups.

        Args:
            color_ids: Palette color identifiers to load.

        Returns:
            dict[int, ColorPalette]: Matching colors keyed by identifier,
                including colors that are no longer active.

        Raises:
            NotFoundError: If any requested color does not exist.

        Notes:
            - Returns an empty mapping without a query for an empty input.
            - Performs no writes and does not commit.
        """
        ...

    async def resolve_for_write(self, color_id: int | None) -> ColorPalette:
        """
        Resolve the palette color for a new project or label.

        Purpose:
            Apply the default active color when no selection is provided and
            reject missing or inactive selections.

        Args:
            color_id: Requested palette color identifier, or ``None``.

        Returns:
            ColorPalette: The selected or default active color.

        Raises:
            BadRequestError: If the requested color is missing or inactive, or
                no default active color exists.

        Notes:
            - Performs no writes and does not commit.
        """
        ...

    async def ensure_active(self, color_id: int) -> ColorPalette:
        """
        Load an explicit color that must be active.

        Purpose:
            Validate a color change on an existing project or label.

        Args:
            color_id: Requested palette color identifier.

        Returns:
            ColorPalette: The matching active color.

        Raises:
            BadRequestError: If the color is missing or inactive.

        Notes:
            - Performs no writes and does not commit.
        """
        ...

    async def ensure_can_deactivate(self, color_id: int) -> None:
        """
        Ensure deactivating a color leaves another active color.

        Purpose:
            Protect the invariant that clients can always select a color.

        Args:
            color_id: Palette color about to be deactivated.

        Returns:
            None: The operation is allowed.

        Raises:
            ConflictError: If no other active color remains.

        Notes:
            - Deactivating an already inactive or missing color is allowed.
            - Performs no writes and does not commit.
        """
        ...

    async def ensure_can_delete(self, color_id: int) -> None:
        """
        Ensure deleting a color leaves another active color.

        Purpose:
            Protect the invariant that clients can always select a color.

        Args:
            color_id: Palette color about to be deleted.

        Returns:
            None: The operation is allowed.

        Raises:
            ConflictError: If no other active color remains.

        Notes:
            - Deleting an already inactive or missing color is allowed.
            - Performs no writes and does not commit.
        """
        ...


class ReminderSender(Protocol):
    """
    Delivery contract for sending a reminder widget to a Telegram chat.

    Purpose:
        Keep the reminder dispatcher independent of the Telegram transport.

    Notes:
        - Implementations may raise transport-specific errors; the dispatcher
          classifies them for retry.
    """

    async def send_widget(self, chat_id: int, *, html: str, chat_data: str) -> int | None:
        """
        Send a reminder HTML widget with encoded state.

        Purpose:
            Deliver the rendered reminder card to the user's Telegram chat
            without a caption.

        Args:
            chat_id: Telegram chat identifier from the user's profile.
            html: Complete Bot API widget HTML document.
            chat_data: Encoded reminder state rendered by the widget.

        Returns:
            int | None: Telegram message identifier when available.

        Raises:
            Exception: Implementation-specific delivery failures.

        Notes:
            - Has an external side effect; the dispatcher records the outcome
              in a delivery row.
        """
        ...

    async def send_text(self, chat_id: int, *, text: str) -> int | None:
        """
        Send a reminder as a formatted HTML text message.

        Purpose:
            Deliver reminders to Telegram clients that cannot render widgets.

        Args:
            chat_id: Telegram chat identifier from the user's profile.
            text: HTML-formatted reminder text.

        Returns:
            int | None: Telegram message identifier when available.

        Raises:
            Exception: Implementation-specific delivery failures.

        Notes:
            - The caller must HTML-escape every user-provided string.
            - Has an external side effect; the dispatcher records the outcome
              in a delivery row.
        """
        ...
