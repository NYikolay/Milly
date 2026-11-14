from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import is_dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, cast
from uuid import UUID

from backend.domain.entities import (
    ColorPalette,
    Label,
    Project,
    ReminderDelivery,
    Task,
    TaskReminder,
    TaskSeries,
    TaskSeriesExclusion,
)
from backend.domain.enums import DeliveryStatus, ReminderKind
from backend.domain.task_management.models import ProjectReminderContext, TaskListCursor
from backend.domain.task_management.policies import HORIZON_DAYS

_ACTIVE_DELIVERY_STATUSES = {
    DeliveryStatus.PENDING.value,
    DeliveryStatus.FAILED.value,
    DeliveryStatus.SENDING.value,
}


class FakeSender:
    """Telegram sender double that records widgets and can fail on demand."""

    def __init__(self, *, message_id: int | None = 1, error: Exception | None = None) -> None:
        """
        Configure the sender double.

        Purpose:
            Let dispatcher tests assert the outgoing widget and state and
            simulate Telegram failures.

        Args:
            message_id: Identifier returned by successful sends.
            error: Exception raised by every send when provided.
        """
        self.message_id = message_id
        self.error = error
        self.calls: list[tuple[int, str]] = []
        self.widget_calls: list[tuple[int, str, str]] = []
        self.text_calls: list[tuple[int, str]] = []

    @property
    def states(self) -> list[dict[str, Any]]:
        """Return decoded widget states for recorded sends."""
        return [json.loads(state) for _, state in self.calls]

    async def send_widget(self, chat_id: int, *, html: str, chat_data: str) -> int | None:
        """
        Record a widget send and optionally raise a configured error.

        Purpose:
            Mirror the Telegram sender contract used by the dispatcher.

        Args:
            chat_id: Telegram chat identifier.
            html: Widget HTML document.
            chat_data: Encoded reminder state rendered by the widget.

        Returns:
            int | None: Configured Telegram message identifier.

        Raises:
            Exception: The configured error when ``error`` is set.
        """
        self.calls.append((chat_id, chat_data))
        self.widget_calls.append((chat_id, html, chat_data))
        if self.error is not None:
            raise self.error
        return self.message_id

    async def send_text(self, chat_id: int, *, text: str) -> int | None:
        """
        Record a text send and optionally raise a configured error.

        Purpose:
            Mirror the Telegram text-delivery contract used by the dispatcher.

        Args:
            chat_id: Telegram chat identifier.
            text: HTML-formatted reminder text.

        Returns:
            int | None: Configured Telegram message identifier.

        Raises:
            Exception: The configured error when ``error`` is set.
        """
        self.text_calls.append((chat_id, text))
        if self.error is not None:
            raise self.error
        return self.message_id


class FakeTaskManagementRepository:
    """In-memory repository implementing the task-management persistence contract."""

    def __init__(self) -> None:
        """Initialize empty collections, counters, and a default palette color."""
        self.user_timezones: dict[int, str] = {}
        self.telegram_ids: dict[int, int] = {}
        self.bot_api_versions: dict[int, str | None] = {}
        self.colors: dict[int, ColorPalette] = {
            1: ColorPalette(
                id=1,
                slug="default",
                name="Default",
                hex="#000000",
                sort_order=1,
                is_active=True,
            )
        }
        self.projects: dict[int, Project] = {}
        self.labels: dict[int, Label] = {}
        self.tasks: dict[int, Any] = {}
        self.series: dict[int, Any] = {}
        self.exclusions: dict[int, TaskSeriesExclusion] = {}
        self.reminders: dict[int, Any] = {}
        self.deliveries: dict[int, ReminderDelivery] = {}
        self.task_labels: set[tuple[int, int]] = set()
        self.series_labels: set[tuple[int, int]] = set()
        self.batch_calls: list[tuple[str, tuple[int, ...]]] = []
        self.series_batch_calls: list[tuple[tuple[int, ...], bool]] = []
        self.label_batch_calls: list[tuple[tuple[int, ...],]] = []
        self.series_label_reads: list[int] = []
        self.series_reminder_reads: list[int] = []
        self.project_read_ids: list[int] = []
        self.task_label_calls: list[tuple[int, int, tuple[int, ...]]] = []
        self.bulk_calls: list[str] = []
        self.due_reminder_limits: list[int] = []
        self.commits = 0
        self.rollbacks = 0
        self.flush_calls = 0
        self.saved_labels: list[int] = []
        self.saved_projects: list[int] = []
        self.saved_tasks: list[int] = []
        self.saved_series: list[int] = []
        self.saved_reminders: list[int] = []
        self.save_reminder_batches = 0
        self.claimed_series_ids: list[int] = []
        self.blocked_series_ids: set[int] = set()
        self.series_errors: dict[int, Exception] = {}
        self.post_write_errors: dict[int, Exception] = {}
        self.task_errors: set[int] = set()
        self.simulate_stale_project_response = False
        self.stale_project_tasks: dict[int, Any] = {}
        self.on_claim: Callable[[], None] | None = None
        self.on_add_task_occurrence: Callable[[Any], None] | None = None
        self.on_series_lock: Callable[[int], None] | None = None
        self.events: list[tuple[str, int | None]] = []
        self.locked_series_reads: list[int] = []
        self.materialization_candidate_calls: list[
            tuple[datetime, int, tuple[int, int] | None]
        ] = []
        self.reminder_candidate_calls: list[
            tuple[datetime, datetime, int, tuple[int, int] | None]
        ] = []
        self._next_ids: dict[str, int] = {}
        self._transaction_state: dict[str, Any] | None = None

    def _next_id(self, name: str, collection: dict[int, Any]) -> int:
        """Return the next identifier for a collection."""
        next_id = max(collection, default=0) + 1
        self._next_ids[name] = next_id
        return next_id

    def _record(self, event: str, series_id: int | None = None) -> None:
        """Record a repository call in execution order."""
        self.events.append((event, series_id))

    def _snapshot_state(self) -> dict[str, Any]:
        """Capture mutable collections and dataclass fields for rollback."""
        attributes: list[tuple[Any, dict[str, Any]]] = []
        for collection in (
            self.colors,
            self.projects,
            self.labels,
            self.series,
            self.tasks,
            self.exclusions,
            self.reminders,
            self.deliveries,
        ):
            for entity in collection.values():
                if is_dataclass(entity) and not isinstance(entity, type):
                    attributes.append((entity, dict(entity.__dict__)))
        return {
            "colors": dict(self.colors),
            "projects": dict(self.projects),
            "labels": dict(self.labels),
            "series": dict(self.series),
            "tasks": dict(self.tasks),
            "exclusions": dict(self.exclusions),
            "reminders": dict(self.reminders),
            "deliveries": dict(self.deliveries),
            "task_labels": set(self.task_labels),
            "series_labels": set(self.series_labels),
            "attributes": attributes,
        }

    def _begin_transaction(self) -> None:
        """Capture the pre-transaction state before the first mutating call."""
        if self._transaction_state is None:
            self._transaction_state = self._snapshot_state()

    def _restore_transaction_state(self) -> None:
        """Restore the state captured before the current transaction began."""
        state = self._transaction_state
        if state is None:
            return
        for name in (
            "colors",
            "projects",
            "labels",
            "series",
            "tasks",
            "exclusions",
            "reminders",
            "deliveries",
        ):
            target = getattr(self, name)
            target.clear()
            target.update(state[name])
        self.task_labels.clear()
        self.task_labels.update(state["task_labels"])
        self.series_labels.clear()
        self.series_labels.update(state["series_labels"])
        for entity, attributes in state["attributes"]:
            if is_dataclass(entity):
                entity_state = vars(entity)
                entity_state.clear()
                entity_state.update(attributes)
        self._transaction_state = None

    def _series_ids_for_reminders(self, reminders: Sequence[Any]) -> set[int]:
        """Return series ids linked directly or through instance tasks."""
        series_ids: set[int] = set()
        for reminder in reminders:
            if reminder.series_id is not None:
                series_ids.add(reminder.series_id)
                continue
            if reminder.task_id is None:
                continue
            task = self.tasks.get(reminder.task_id)
            if task is not None and task.series_id is not None:
                series_ids.add(task.series_id)
        return series_ids

    def insert_color(self, color: Any) -> Any:
        """Insert a palette color and return it."""
        if not color.id:
            color.id = self._next_id("color", self.colors)
        self.colors[color.id] = color
        return color

    def insert_project(self, project: Project) -> Any:
        """Insert a domain project and return it."""
        if not project.id:
            project.id = self._next_id("project", self.projects)
        self.projects[project.id] = project
        return project

    def insert_label(self, label: Any) -> Any:
        """Insert a label and return it."""
        if not label.id:
            label.id = self._next_id("label", self.labels)
        self.labels[label.id] = label
        return label

    def insert_task(self, task: Any) -> Any:
        """Insert a task and return it."""
        if not task.id:
            task.id = self._next_id("task", self.tasks)
        self.tasks[task.id] = task
        return task

    def insert_series(self, series: Any) -> Any:
        """Insert a series and return it."""
        if not series.id:
            series.id = self._next_id("series", self.series)
        self.series[series.id] = series
        return series

    def insert_exclusion(self, exclusion: TaskSeriesExclusion) -> TaskSeriesExclusion:
        """Insert an exclusion once per series and occurrence date."""
        for existing in self.exclusions.values():
            if (
                existing.series_id == exclusion.series_id
                and existing.occurrence_on == exclusion.occurrence_on
            ):
                return existing
        if not exclusion.id:
            exclusion.id = self._next_id("exclusion", self.exclusions)
        self.exclusions[exclusion.id] = exclusion
        return exclusion

    def insert_reminder(self, reminder: Any) -> Any:
        """Insert a reminder and return it."""
        if not reminder.id:
            reminder.id = self._next_id("reminder", self.reminders)
        self.reminders[reminder.id] = reminder
        return reminder

    def insert_delivery(self, delivery: ReminderDelivery) -> ReminderDelivery:
        """Insert a delivery and return it."""
        if not delivery.id:
            delivery.id = self._next_id("delivery", self.deliveries)
        self.deliveries[delivery.id] = delivery
        return delivery

    def _project_is_active(self, project_id: int | None) -> bool:
        """Return whether an optional project reference is active."""
        if project_id is None:
            return True
        project = self.projects.get(project_id)
        return project is not None and project.deleted_at is None and project.archived_at is None

    def _task_order_key(self, task: Any) -> tuple[date, int, time, int, int]:
        """Return the merged-list ordering key of a persisted task."""
        return (
            task.due_date,
            0 if task.all_day else 1,
            task.due_time or time.min,
            1,
            task.id,
        )

    def _cursor_order_key(self, cursor: TaskListCursor) -> tuple[date, int, time, int, int]:
        """Return the merged-list ordering key of a cursor."""
        identifier = cursor.series_id if cursor.source == "series" else cursor.task_id
        return (
            cursor.due_date,
            0 if cursor.all_day else 1,
            cursor.due_time or time.min,
            0 if cursor.source == "series" else 1,
            identifier or 0,
        )

    def _task_after_cursor(self, task: Any, cursor: TaskListCursor) -> bool:
        """Return whether a task sorts after a merged-list cursor."""
        return self._task_order_key(task) > self._cursor_order_key(cursor)

    def _cancel_deliveries(self, reminder_ids: set[int]) -> None:
        """Cancel active deliveries for the selected reminders."""
        for delivery in self.deliveries.values():
            if (
                delivery.reminder_id in reminder_ids
                and delivery.status in _ACTIVE_DELIVERY_STATUSES
            ):
                delivery.status = DeliveryStatus.CANCELLED.value
                delivery.locked_at = None
                delivery.next_attempt_at = None

    async def list_palette_colors(self) -> Any:
        """Return every palette color ordered by display position."""
        return sorted(self.colors.values(), key=lambda color: (color.sort_order, color.id))

    async def list_active_palette_colors(self) -> Any:
        """Return active palette colors ordered by display position."""
        return [color for color in await self.list_palette_colors() if color.is_active]

    async def get_palette_color(self, color_id: int) -> Any:
        """Return one palette color."""
        return self.colors.get(color_id)

    async def get_palette_colors_by_ids(
        self,
        color_ids: Sequence[int],
    ) -> Any:
        """Return palette colors keyed by identifier and record the batch call."""
        self.batch_calls.append(("get_palette_colors_by_ids", tuple(color_ids)))
        return {
            color_id: self.colors[color_id] for color_id in color_ids if color_id in self.colors
        }

    async def get_default_palette_color(self) -> Any:
        """Return the first active palette color."""
        colors = await self.list_active_palette_colors()
        return colors[0] if colors else None

    async def count_active_palette_colors(self) -> int:
        """Count active palette colors."""
        return sum(1 for color in self.colors.values() if color.is_active)

    async def palette_color_is_used(self, color_id: int) -> bool:
        """Return whether a project or label references a color."""
        return any(project.color_id == color_id for project in self.projects.values()) or any(
            label.color_id == color_id for label in self.labels.values()
        )

    async def get_user_timezone(self, user_id: int) -> str | None:
        """Return the stored timezone for a user."""
        return self.user_timezones.get(user_id)

    async def get_telegram_id(self, user_id: int) -> int | None:
        """Return the linked Telegram chat identifier for a user."""
        return self.telegram_ids.get(user_id)

    async def get_bot_api_version(self, user_id: int) -> str | None:
        """Return the stored Telegram client Bot API version for a user."""
        return self.bot_api_versions.get(user_id)

    async def list_projects(
        self,
        user_id: int,
        *,
        include_archived: bool,
        limit: int,
        after_archived: bool | None,
        after_name: str | None,
        after_project_id: int | None,
    ) -> Any:
        """List one cursor-bounded page of projects with lower-case name keys."""
        rows = sorted(
            (
                (project, project.name.lower())
                for project in self.projects.values()
                if project.user_id == user_id
                and project.deleted_at is None
                and (include_archived or project.archived_at is None)
            ),
            key=lambda row: (
                row[0].archived_at is not None,
                row[1],
                row[0].id,
            ),
        )
        if after_archived is not None and after_name is not None and after_project_id is not None:
            rows = [
                row
                for row in rows
                if (
                    row[0].archived_at is not None,
                    row[1],
                    row[0].id,
                )
                > (after_archived, after_name, after_project_id)
            ]
        return rows[:limit]

    async def get_project(
        self,
        user_id: int,
        project_id: int,
        *,
        for_update: bool = False,
    ) -> Any:
        """Return a non-deleted domain project owned by a user."""
        self.project_read_ids.append(project_id)
        project = self.projects.get(project_id)
        if project is None or project.user_id != user_id or project.deleted_at is not None:
            return None
        return project

    async def get_projects_by_ids(
        self,
        user_id: int,
        project_ids: Sequence[int],
    ) -> Any:
        """Return non-deleted projects owned by a user keyed by identifier."""
        self.batch_calls.append(("get_projects_by_ids", tuple(project_ids)))
        projects = [await self.get_project(user_id, project_id) for project_id in project_ids]
        return {project.id: project for project in projects if project is not None}

    async def project_name_exists(
        self,
        user_id: int,
        name: str,
        *,
        exclude_project_id: int | None = None,
    ) -> bool:
        """Return whether another active project uses the name."""
        return any(
            project.user_id == user_id
            and project.deleted_at is None
            and project.archived_at is None
            and project.id != exclude_project_id
            and project.name.lower() == name.lower()
            for project in self.projects.values()
        )

    async def add_project(self, project: Any) -> Any:
        """Persist a project."""
        return self.insert_project(project)

    async def save_project(self, project: Any) -> None:
        """Persist changed project fields and record the save."""
        self.saved_projects.append(project.id)
        self.projects[project.id] = project

    async def count_projects(self, user_id: int, *, archived: bool) -> int:
        """Count non-deleted projects in one archive state."""
        return sum(
            1
            for project in self.projects.values()
            if project.user_id == user_id
            and project.deleted_at is None
            and ((project.archived_at is not None) == archived)
        )

    async def project_progress(self, user_id: int, project_id: int) -> tuple[int, int]:
        """Count all and completed tasks of a project."""
        tasks = [
            task
            for task in self.tasks.values()
            if task.user_id == user_id and task.project_id == project_id and task.deleted_at is None
        ]
        return len(tasks), sum(1 for task in tasks if task.completed_at is not None)

    async def project_progress_for_projects(
        self,
        user_id: int,
        project_ids: Sequence[int],
    ) -> dict[int, tuple[int, int]]:
        """Count all and completed tasks grouped by project and record the batch call."""
        self.batch_calls.append(("project_progress_for_projects", tuple(project_ids)))
        progress: dict[int, tuple[int, int]] = {}
        for project_id in project_ids:
            tasks = [
                task
                for task in self.tasks.values()
                if task.user_id == user_id
                and task.project_id == project_id
                and task.deleted_at is None
            ]
            if tasks:
                progress[project_id] = (
                    len(tasks),
                    sum(1 for task in tasks if task.completed_at is not None),
                )
        return progress

    async def today_progress(
        self,
        user_id: int,
        start: datetime,
        end: datetime,
    ) -> tuple[int, int]:
        """Count all and completed tasks due within a window."""
        tasks = [
            task
            for task in self.tasks.values()
            if task.user_id == user_id and task.deleted_at is None and start <= task.due_at < end
        ]
        return len(tasks), sum(1 for task in tasks if task.completed_at is not None)

    async def soft_delete_project(
        self,
        project: Any,
        batch_id: UUID,
        deleted_at: datetime,
    ) -> None:
        """Soft-delete a project, its series, tasks, and active deliveries."""
        project.deleted_at = deleted_at
        project.deletion_batch_id = batch_id
        series_ids: set[int] = set()
        task_ids: set[int] = set()
        for series in self.series.values():
            if series.project_id == project.id and series.user_id == project.user_id:
                series.deleted_at = deleted_at
                series.deletion_batch_id = batch_id
                series_ids.add(series.id)
        for task in self.tasks.values():
            if task.project_id == project.id and task.user_id == project.user_id:
                task.deleted_at = deleted_at
                task.deletion_batch_id = batch_id
                task_ids.add(task.id)
        reminder_ids = {
            reminder.id
            for reminder in self.reminders.values()
            if reminder.user_id == project.user_id
            and (reminder.task_id in task_ids or reminder.series_id in series_ids)
        }
        for reminder_id in reminder_ids:
            self.reminders[reminder_id].next_run_at = None
        self._cancel_deliveries(reminder_ids)

    async def list_labels(self, user_id: int) -> Any:
        """List non-deleted labels owned by a user."""
        return sorted(
            (
                label
                for label in self.labels.values()
                if label.user_id == user_id and label.deleted_at is None
            ),
            key=lambda label: (label.name.lower(), label.id),
        )

    async def get_label(
        self,
        user_id: int,
        label_id: int,
        *,
        for_update: bool = False,
    ) -> Any:
        """Return a non-deleted label owned by a user."""
        label = self.labels.get(label_id)
        if label is None or label.user_id != user_id or label.deleted_at is not None:
            return None
        return label

    async def get_labels_by_ids(
        self,
        user_id: int,
        label_ids: Sequence[int],
    ) -> Any:
        """Record the batch and return matching non-deleted owned labels."""
        self.label_batch_calls.append((tuple(label_ids),))
        return [
            self.labels[label_id]
            for label_id in label_ids
            if label_id in self.labels
            and self.labels[label_id].user_id == user_id
            and self.labels[label_id].deleted_at is None
        ]

    async def label_name_exists(
        self,
        user_id: int,
        name: str,
        *,
        exclude_label_id: int | None = None,
    ) -> bool:
        """Return whether another non-deleted label uses the name."""
        return any(
            label.user_id == user_id
            and label.deleted_at is None
            and label.id != exclude_label_id
            and label.name.lower() == name.lower()
            for label in self.labels.values()
        )

    async def add_label(self, label: Any) -> Any:
        """Persist a label."""
        return self.insert_label(label)

    async def save_label(self, label: Any) -> None:
        """Persist changed label fields and record the save."""
        self.saved_labels.append(label.id)
        self.labels[label.id] = label

    async def soft_delete_label(self, label: Any, deleted_at: datetime) -> None:
        """Soft-delete a label."""
        label.deleted_at = deleted_at

    async def planned_tasks_count(self, user_id: int) -> int:
        """Count incomplete tasks in active plans."""
        return sum(
            1
            for task in self.tasks.values()
            if task.user_id == user_id
            and task.deleted_at is None
            and task.completed_at is None
            and self._project_is_active(task.project_id)
        )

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
        after: TaskListCursor | None = None,
    ) -> Any:
        """List tasks applying service filters and the cursor page bounds."""
        tasks = [
            task
            for task in self.tasks.values()
            if task.user_id == user_id and task.deleted_at is None
        ]
        if date_start is not None:
            tasks = [task for task in tasks if task.due_at >= date_start]
        if date_end is not None:
            tasks = [task for task in tasks if task.due_at < date_end]
        if project_ids:
            tasks = [task for task in tasks if task.project_id in project_ids]
        if priorities:
            tasks = [task for task in tasks if str(task.priority) in priorities]
        if status == "open":
            tasks = [task for task in tasks if task.completed_at is None]
        elif status == "completed":
            tasks = [task for task in tasks if task.completed_at is not None]
        elif status == "overdue":
            tasks = [task for task in tasks if task.completed_at is None and task.due_at < now]
        if recurrence == "one_off":
            tasks = [task for task in tasks if task.series_id is None]
        elif recurrence == "recurring":
            tasks = [task for task in tasks if task.series_id is not None]
        if query:
            lowered = query.lower()
            tasks = [
                task
                for task in tasks
                if lowered in task.title.lower() or lowered in (task.description or "").lower()
            ]
        if not include_archived_projects:
            tasks = [task for task in tasks if self._project_is_active(task.project_id)]
        if after is not None:
            tasks = [task for task in tasks if self._task_after_cursor(task, after)]
        return sorted(tasks, key=self._task_order_key)[:limit]

    async def list_tasks_in_due_date_range(
        self,
        user_id: int,
        start_on: date,
        end_on: date,
        *,
        now: datetime,
        after: TaskListCursor | None,
        limit: int,
        filters: Any,
    ) -> Any:
        """List persisted tasks in an inclusive local due-date range."""
        tasks = [
            task
            for task in self.tasks.values()
            if task.user_id == user_id
            and task.deleted_at is None
            and start_on <= task.due_date <= end_on
        ]
        if filters.project_ids:
            tasks = [task for task in tasks if task.project_id in filters.project_ids]
        if filters.priorities:
            priorities = {priority.value for priority in filters.priorities}
            tasks = [task for task in tasks if str(task.priority) in priorities]
        if filters.status == "open":
            tasks = [task for task in tasks if task.completed_at is None]
        elif filters.status == "completed":
            tasks = [task for task in tasks if task.completed_at is not None]
        elif filters.status == "overdue":
            tasks = [task for task in tasks if task.completed_at is None and task.due_at < now]
        if filters.recurrence == "one_off":
            tasks = [task for task in tasks if task.series_id is None]
        elif filters.recurrence == "recurring":
            tasks = [task for task in tasks if task.series_id is not None]
        if filters.repeat_period is not None:
            tasks = [
                task
                for task in tasks
                if task.series_id in self.series
                and self.series[task.series_id].repeat_period == filters.repeat_period.value
            ]
        if filters.query:
            lowered = filters.query.lower()
            tasks = [
                task
                for task in tasks
                if lowered in task.title.lower() or lowered in (task.description or "").lower()
            ]
        if not filters.include_archived_projects:
            tasks = [task for task in tasks if self._project_is_active(task.project_id)]
        if after is not None:
            tasks = [task for task in tasks if self._task_after_cursor(task, after)]
        return sorted(tasks, key=self._task_order_key)[:limit]

    async def get_task(
        self,
        user_id: int,
        task_id: int,
        *,
        for_update: bool = False,
    ) -> Any:
        """Return a non-deleted task owned by a user."""
        if task_id in self.task_errors:
            raise RuntimeError("task lookup failed")
        if self.simulate_stale_project_response and task_id in self.stale_project_tasks:
            return self.stale_project_tasks[task_id]
        task = self.tasks.get(task_id)
        if task is None or task.user_id != user_id or task.deleted_at is not None:
            return None
        return task

    async def add_task(self, task: Any) -> Any:
        """Persist a task."""
        self._begin_transaction()
        return self.insert_task(task)

    async def add_tasks(self, tasks: Sequence[Any]) -> Sequence[Any]:
        """Persist multiple tasks in one batch and return their generated entities."""
        self._begin_transaction()
        series_ids = {task.series_id for task in tasks if task.series_id is not None}
        if series_ids:
            for series_id in sorted(series_ids):
                self._record("add_tasks", series_id)
        else:
            self._record("add_tasks")
        self.bulk_calls.append("add_tasks")
        return [self.insert_task(replace(task, id=0)) for task in tasks]

    async def save_task(self, task: Any) -> None:
        """Persist changed task fields and record the save."""
        self._begin_transaction()
        self.saved_tasks.append(task.id)
        self.tasks[task.id] = task

    async def soft_delete_task(
        self,
        task: Any,
        deleted_at: datetime,
        batch_id: UUID | None = None,
    ) -> None:
        """Soft-delete a task."""
        self._begin_transaction()
        task.deleted_at = deleted_at
        task.deletion_batch_id = batch_id

    async def hard_delete_tasks(self, task_ids: Sequence[int], user_id: int) -> None:
        """Physically delete owned tasks with their labels, reminders, and deliveries."""
        self._begin_transaction()
        owned_task_ids = {
            task_id
            for task_id in task_ids
            if task_id in self.tasks and self.tasks[task_id].user_id == user_id
        }
        self.task_labels = {pair for pair in self.task_labels if pair[0] not in owned_task_ids}
        reminder_ids = {
            reminder.id
            for reminder in self.reminders.values()
            if reminder.task_id in owned_task_ids
        }
        for reminder_id in reminder_ids:
            self.reminders.pop(reminder_id, None)
        self.deliveries = {
            delivery_id: delivery
            for delivery_id, delivery in self.deliveries.items()
            if delivery.reminder_id not in reminder_ids
        }
        for task_id in owned_task_ids:
            self.tasks.pop(task_id, None)

    async def add_task_labels(
        self,
        task_id: int,
        user_id: int,
        label_ids: Sequence[int],
    ) -> None:
        """Assign labels to a task and record the owner argument."""
        self._begin_transaction()
        self.task_label_calls.append((task_id, user_id, tuple(label_ids)))
        for label_id in label_ids:
            self.task_labels.add((task_id, label_id))

    async def add_task_label_rows(self, rows: Sequence[Any]) -> None:
        """Assign multiple task-label rows in one batch."""
        self._begin_transaction()
        self.bulk_calls.append("add_task_label_rows")
        for row in rows:
            self.task_labels.add((row.task_id, row.label_id))

    async def replace_task_labels(
        self,
        task_id: int,
        user_id: int,
        label_ids: Sequence[int],
    ) -> None:
        """Replace all labels assigned to a task."""
        self._begin_transaction()
        self.task_labels = {pair for pair in self.task_labels if pair[0] != task_id}
        await self.add_task_labels(task_id, user_id, label_ids)

    async def list_task_labels(self, user_id: int, task_id: int) -> Any:
        """Return labels assigned to a task."""
        return [
            self.labels[label_id]
            for pair_task_id, label_id in sorted(self.task_labels)
            if pair_task_id == task_id
            and label_id in self.labels
            and self.labels[label_id].user_id == user_id
            and self.labels[label_id].deleted_at is None
        ]

    async def list_task_labels_for_tasks(
        self,
        user_id: int,
        task_ids: Sequence[int],
    ) -> Any:
        """Return labels assigned to each requested task."""
        self.batch_calls.append(("list_task_labels_for_tasks", tuple(task_ids)))
        return {task_id: await self.list_task_labels(user_id, task_id) for task_id in task_ids}

    async def list_task_reminders(
        self,
        user_id: int,
        task_id: int,
    ) -> Any:
        """Return reminders attached to a task."""
        return sorted(
            (
                reminder
                for reminder in self.reminders.values()
                if reminder.user_id == user_id and reminder.task_id == task_id
            ),
            key=lambda reminder: reminder.id,
        )

    async def list_task_reminders_for_tasks(
        self,
        user_id: int,
        task_ids: Sequence[int],
    ) -> Any:
        """Return reminders attached to each requested task."""
        self.batch_calls.append(("list_task_reminders_for_tasks", tuple(task_ids)))
        return {task_id: await self.list_task_reminders(user_id, task_id) for task_id in task_ids}

    async def list_series_reminders(
        self,
        user_id: int,
        series_id: int,
    ) -> Any:
        """Return template reminders attached to a series."""
        self.series_reminder_reads.append(series_id)
        return sorted(
            (
                reminder
                for reminder in self.reminders.values()
                if reminder.user_id == user_id and reminder.series_id == series_id
            ),
            key=lambda reminder: reminder.id,
        )

    async def add_reminder(self, reminder: Any) -> Any:
        """Persist a reminder."""
        self._begin_transaction()
        return self.insert_reminder(reminder)

    async def save_reminder(self, reminder: Any) -> None:
        """Persist changed reminder fields and record the save."""
        self._begin_transaction()
        self.saved_reminders.append(reminder.id)
        self.reminders[reminder.id] = reminder

    async def add_reminders(self, reminders: Sequence[Any]) -> None:
        """Persist multiple reminders, then raise configured post-write errors."""
        self._begin_transaction()
        series_ids = self._series_ids_for_reminders(reminders)
        if series_ids:
            for series_id in sorted(series_ids):
                self._record("add_reminders", series_id)
        else:
            self._record("add_reminders")
        self.bulk_calls.append("add_reminders")
        for reminder in reminders:
            self.insert_reminder(reminder)
        for series_id in sorted(series_ids):
            error = self.post_write_errors.get(series_id)
            if error is not None:
                raise error

    async def delete_task_reminders(self, user_id: int, task_id: int) -> None:
        """Delete task reminders and their deliveries."""
        self._begin_transaction()
        reminder_ids = {
            reminder.id
            for reminder in self.reminders.values()
            if reminder.user_id == user_id and reminder.task_id == task_id
        }
        for reminder_id in reminder_ids:
            self.reminders.pop(reminder_id, None)
        self.deliveries = {
            delivery_id: delivery
            for delivery_id, delivery in self.deliveries.items()
            if delivery.reminder_id not in reminder_ids
        }

    async def delete_series_reminders(self, user_id: int, series_id: int) -> None:
        """Delete series template reminders."""
        self._begin_transaction()
        reminder_ids = {
            reminder.id
            for reminder in self.reminders.values()
            if reminder.user_id == user_id and reminder.series_id == series_id
        }
        for reminder_id in reminder_ids:
            self.reminders.pop(reminder_id, None)

    async def cancel_task_reminders(self, user_id: int, task_id: int) -> None:
        """Clear task reminder slots and cancel active deliveries."""
        self._begin_transaction()
        reminder_ids = {
            reminder.id
            for reminder in self.reminders.values()
            if reminder.user_id == user_id and reminder.task_id == task_id
        }
        for reminder_id in reminder_ids:
            self.reminders[reminder_id].next_run_at = None
        self._cancel_deliveries(reminder_ids)

    async def cancel_series_reminders(self, user_id: int, series_id: int) -> None:
        """Clear template and instance reminder slots and cancel active deliveries."""
        self._begin_transaction()
        task_ids = {
            task.id
            for task in self.tasks.values()
            if task.user_id == user_id and task.series_id == series_id
        }
        reminder_ids = {
            reminder.id
            for reminder in self.reminders.values()
            if reminder.user_id == user_id
            and (reminder.series_id == series_id or reminder.task_id in task_ids)
        }
        for reminder_id in reminder_ids:
            self.reminders[reminder_id].next_run_at = None
        self._cancel_deliveries(reminder_ids)

    async def pause_project_reminders(self, user_id: int, project_id: int) -> None:
        """Clear reminder slots and cancel deliveries for a project."""
        task_ids = {
            task.id
            for task in self.tasks.values()
            if task.user_id == user_id and task.project_id == project_id
        }
        series_ids = {
            series.id
            for series in self.series.values()
            if series.user_id == user_id and series.project_id == project_id
        }
        reminder_ids = {
            reminder.id
            for reminder in self.reminders.values()
            if reminder.user_id == user_id
            and (reminder.task_id in task_ids or reminder.series_id in series_ids)
        }
        for reminder_id in reminder_ids:
            self.reminders[reminder_id].next_run_at = None
        self._cancel_deliveries(reminder_ids)

    async def list_project_reminder_contexts(
        self,
        user_id: int,
        project_id: int,
    ) -> list[ProjectReminderContext]:
        """Return read-only reminder contexts for a project's series and tasks."""
        contexts: list[ProjectReminderContext] = []
        for series in sorted(self.series.values(), key=lambda item: item.id):
            if (
                series.user_id != user_id
                or series.project_id != project_id
                or series.deleted_at is not None
            ):
                continue
            for reminder in sorted(self.reminders.values(), key=lambda item: item.id):
                if reminder.user_id == user_id and reminder.series_id == series.id:
                    contexts.append(
                        ProjectReminderContext(
                            reminder=reminder,
                            task_due_at=None,
                            series_timezone=series.timezone,
                            is_series=True,
                        )
                    )
        for task in sorted(self.tasks.values(), key=lambda item: item.id):
            if (
                task.user_id != user_id
                or task.project_id != project_id
                or task.deleted_at is not None
                or task.completed_at is not None
                or not task.reminders_enabled
            ):
                continue
            if task.series_id is not None:
                owning_series = self.series.get(task.series_id)
                if (
                    owning_series is None
                    or owning_series.deleted_at is not None
                    or not owning_series.reminders_enabled
                ):
                    continue
            for reminder in sorted(self.reminders.values(), key=lambda item: item.id):
                if reminder.user_id == user_id and reminder.task_id == task.id:
                    contexts.append(
                        ProjectReminderContext(
                            reminder=reminder,
                            task_due_at=task.due_at,
                            series_timezone=None,
                            is_series=False,
                            task_all_day=task.all_day,
                            task_timezone=task.timezone,
                        )
                    )
        return contexts

    async def save_reminders(self, reminders: Sequence[Any]) -> None:
        """Persist changed reminders as one batch and record the batch."""
        self._begin_transaction()
        self.save_reminder_batches += 1
        for reminder in reminders:
            self.saved_reminders.append(reminder.id)
            self.reminders[reminder.id] = reminder

    async def project_is_active(self, user_id: int, project_id: int) -> bool:
        """Return whether a project exists and is neither archived nor deleted."""
        project = self.projects.get(project_id)
        return (
            project is not None
            and project.user_id == user_id
            and project.deleted_at is None
            and project.archived_at is None
        )

    async def list_series(self, user_id: int) -> Any:
        """List non-deleted series owned by a user."""
        return sorted(
            (
                series
                for series in self.series.values()
                if series.user_id == user_id and series.deleted_at is None
            ),
            key=lambda series: series.id,
        )

    async def get_series(
        self,
        user_id: int,
        series_id: int,
        *,
        for_update: bool = False,
        include_deleted: bool = False,
    ) -> Any:
        """Return a series owned by a user, including soft-deleted rows on demand."""
        if for_update:
            self.locked_series_reads.append(series_id)
            if self.on_series_lock is not None:
                self.on_series_lock(series_id)
            if series_id in self.blocked_series_ids:
                return None
        series = self.series.get(series_id)
        if series is None or series.user_id != user_id:
            return None
        if not include_deleted and series.deleted_at is not None:
            return None
        return series

    async def get_series_by_ids(
        self,
        user_id: int,
        series_ids: Sequence[int],
        *,
        include_deleted: bool = False,
    ) -> Any:
        """Record the batch and return owned series keyed by identifier."""
        self.series_batch_calls.append((tuple(series_ids), include_deleted))
        result: dict[int, TaskSeries] = {}
        for series_id in series_ids:
            series = await self.get_series(
                user_id,
                series_id,
                include_deleted=include_deleted,
            )
            if series is not None:
                result[series_id] = series
        return result

    async def add_series(self, series: Any) -> Any:
        """Persist a series."""
        self._begin_transaction()
        return self.insert_series(series)

    async def save_series(self, series: Any) -> None:
        """Persist changed series fields and record the save."""
        self._begin_transaction()
        self._record("save_series", series.id)
        self.saved_series.append(series.id)
        self.series[series.id] = series

    async def soft_delete_series(
        self,
        series: Any,
        deleted_at: datetime,
        batch_id: UUID | None = None,
    ) -> None:
        """Soft-delete a series."""
        self._begin_transaction()
        series.deleted_at = deleted_at
        series.deletion_batch_id = batch_id

    async def add_series_labels(
        self,
        series_id: int,
        user_id: int,
        label_ids: Sequence[int],
    ) -> None:
        """Assign labels to a series."""
        self._begin_transaction()
        for label_id in label_ids:
            self.series_labels.add((series_id, label_id))

    async def replace_series_labels(
        self,
        series_id: int,
        user_id: int,
        label_ids: Sequence[int],
    ) -> None:
        """Replace all labels assigned to a series."""
        self._begin_transaction()
        self.series_labels = {pair for pair in self.series_labels if pair[0] != series_id}
        await self.add_series_labels(series_id, user_id, label_ids)

    async def list_series_labels(self, user_id: int, series_id: int) -> Any:
        """Return labels assigned to a series."""
        self.series_label_reads.append(series_id)
        return [
            self.labels[label_id]
            for pair_series_id, label_id in sorted(self.series_labels)
            if pair_series_id == series_id
            and label_id in self.labels
            and self.labels[label_id].user_id == user_id
            and self.labels[label_id].deleted_at is None
        ]

    async def list_series_for_generation(self, now: datetime) -> Any:
        """List active series that may need new instances."""
        self._record("list_series_for_generation")
        threshold = now + timedelta(days=HORIZON_DAYS) - timedelta(days=1)
        utc_today = now.astimezone(UTC).date()
        return sorted(
            (
                series
                for series in self.series.values()
                if series.deleted_at is None
                and (series.generated_through is None or series.generated_through < threshold)
                and (series.ends_on is None or series.ends_on >= utc_today - timedelta(days=1))
                and self._project_is_active(series.project_id)
            ),
            key=lambda series: series.id,
        )

    async def claim_series_for_generation(
        self,
        series_id: int,
        user_id: int,
    ) -> Any:
        """Return a series for generation unless the fake marks it locked."""
        self._record("claim_series_for_generation", series_id)
        self.claimed_series_ids.append(series_id)
        if series_id in self.series_errors:
            raise self.series_errors[series_id]
        if series_id in self.blocked_series_ids:
            return None
        series = self.series.get(series_id)
        if series is None or series.user_id != user_id or series.deleted_at is not None:
            return None
        return series

    async def get_series_tasks_for_update(
        self,
        series_id: int,
        user_id: int,
    ) -> Any:
        """Return non-deleted tasks of a series."""
        return sorted(
            (
                task
                for task in self.tasks.values()
                if task.series_id == series_id
                and task.user_id == user_id
                and task.deleted_at is None
            ),
            key=lambda task: (task.due_at, task.id),
        )

    async def series_due_slot_exists(
        self,
        series_id: int,
        user_id: int,
        due_at: datetime,
        *,
        exclude_task_id: int | None = None,
    ) -> bool:
        """Return whether another non-deleted task occupies a series due slot."""
        return any(
            task.series_id == series_id
            and task.user_id == user_id
            and task.deleted_at is None
            and task.due_at == due_at
            and task.id != exclude_task_id
            for task in self.tasks.values()
        )

    async def list_future_series_tasks(
        self,
        series_id: int,
        user_id: int,
        now: datetime,
    ) -> Any:
        """Return future, incomplete, non-deleted instances of a series."""
        return sorted(
            (
                task
                for task in self.tasks.values()
                if task.series_id == series_id
                and task.user_id == user_id
                and task.deleted_at is None
                and task.completed_at is None
                and task.due_at > now
            ),
            key=lambda task: (task.due_at, task.id),
        )

    async def list_series_due_times(
        self,
        series_id: int,
        user_id: int,
        *,
        now: datetime,
    ) -> Sequence[datetime]:
        """Return due times already generated for a series at or after now."""
        return [
            task.due_at
            for task in self.tasks.values()
            if task.series_id == series_id
            and task.user_id == user_id
            and task.deleted_at is None
            and task.due_at >= now
        ]

    async def list_active_series(self, user_id: int) -> Any:
        """List non-deleted series owned by a user."""
        return await self.list_series(user_id)

    async def list_materialization_candidates(
        self,
        now: datetime,
        limit: int,
        *,
        after: tuple[int, int] | None = None,
    ) -> Sequence[tuple[int, int]]:
        """List series behind their materialization watermark after a cursor."""
        self.materialization_candidate_calls.append((now, limit, after))
        pairs = sorted(
            (
                (series.user_id, series.id)
                for series in self.series.values()
                if series.deleted_at is None and series.materialized_through < now
            ),
            key=lambda pair: pair,
        )
        if after is not None:
            pairs = [pair for pair in pairs if pair > after]
        return pairs[:limit]

    async def list_reminder_materialization_candidates(
        self,
        now: datetime,
        window_end: datetime,
        limit: int,
        *,
        after: tuple[int, int] | None = None,
    ) -> Sequence[tuple[int, int]]:
        """List reminder-enabled series behind the reminder window after a cursor."""
        self.reminder_candidate_calls.append((now, window_end, limit, after))
        candidates: list[tuple[int, int]] = []
        for series in self.series.values():
            if (
                series.deleted_at is not None
                or not series.reminders_enabled
                or series.materialized_through >= window_end
                or not self._project_is_active(series.project_id)
            ):
                continue
            has_template_reminder = any(
                reminder.user_id == series.user_id
                and reminder.series_id == series.id
                and reminder.enabled
                for reminder in self.reminders.values()
            )
            if has_template_reminder:
                candidates.append((series.user_id, series.id))
        pairs = sorted(candidates)
        if after is not None:
            pairs = [pair for pair in pairs if pair > after]
        return pairs[:limit]

    async def add_exclusion(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
    ) -> None:
        """Exclude one occurrence date from a series idempotently."""
        self._begin_transaction()
        self.insert_exclusion(
            TaskSeriesExclusion(
                user_id=user_id,
                series_id=series_id,
                occurrence_on=occurrence_on,
            )
        )

    async def list_exclusions(
        self,
        user_id: int,
        series_id: int,
        start_on: date,
        end_on: date,
    ) -> set[date]:
        """List excluded occurrence dates in an inclusive range."""
        return {
            exclusion.occurrence_on
            for exclusion in self.exclusions.values()
            if exclusion.user_id == user_id
            and exclusion.series_id == series_id
            and start_on <= exclusion.occurrence_on <= end_on
        }

    async def has_exclusion(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
    ) -> bool:
        """Return whether one occurrence date is excluded from a series."""
        return any(
            exclusion.user_id == user_id
            and exclusion.series_id == series_id
            and exclusion.occurrence_on == occurrence_on
            for exclusion in self.exclusions.values()
        )

    async def set_materialized_through(
        self,
        series: Any,
        value: datetime,
        *,
        force: bool = False,
    ) -> None:
        """Advance a series watermark unless that would move it backwards."""
        self._begin_transaction()
        if not force and value <= series.materialized_through:
            return
        series.materialized_through = value
        self.series[series.id] = series

    async def truncate_series(self, series: Any, cutoff_on: date) -> None:
        """Move a series cutoff backwards without touching its repeat count."""
        self._begin_transaction()
        if series.repeat_cutoff_on is None or cutoff_on < series.repeat_cutoff_on:
            series.repeat_cutoff_on = cutoff_on
        self.series[series.id] = series

    async def get_task_by_series_occurrence(
        self,
        user_id: int,
        series_id: int,
        original_occurrence_on: date,
        *,
        for_update: bool = False,
        include_deleted: bool = False,
    ) -> Any:
        """Return a series task by its stable original occurrence date."""
        for task in self.tasks.values():
            if (
                task.user_id == user_id
                and task.series_id == series_id
                and task.original_occurrence_on == original_occurrence_on
                and (include_deleted or task.deleted_at is None)
            ):
                return task
        return None

    async def list_series_tasks_by_date(
        self,
        user_id: int,
        series_id: int,
        due_date: date,
    ) -> Any:
        """Return non-deleted series tasks on one local due date."""
        return sorted(
            (
                task
                for task in self.tasks.values()
                if task.user_id == user_id
                and task.series_id == series_id
                and task.deleted_at is None
                and task.due_date == due_date
            ),
            key=lambda task: (not task.all_day, task.due_time or time.min, task.id),
        )

    async def list_series_due_dates(
        self,
        user_id: int,
        series_id: int,
        start_on: date,
        end_on: date,
    ) -> set[date]:
        """Return distinct original occurrence dates materialized for a series."""
        return {
            task.original_occurrence_on
            for task in self.tasks.values()
            if task.user_id == user_id
            and task.series_id == series_id
            and task.deleted_at is None
            and task.original_occurrence_on is not None
            and start_on <= task.original_occurrence_on <= end_on
        }

    async def list_series_tasks_after_occurrence(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
    ) -> Any:
        """Return non-deleted series tasks after an original occurrence date."""
        return sorted(
            (
                task
                for task in self.tasks.values()
                if task.user_id == user_id
                and task.series_id == series_id
                and task.deleted_at is None
                and task.original_occurrence_on is not None
                and task.original_occurrence_on > occurrence_on
            ),
            key=lambda task: (task.original_occurrence_on, task.id),
        )

    async def add_task_occurrence(self, task: Any) -> tuple[Any, bool]:
        """Persist one occurrence idempotently by series and original date."""
        self._begin_transaction()
        if self.on_add_task_occurrence is not None:
            self.on_add_task_occurrence(task)
        existing = await self.get_task_by_series_occurrence(
            task.user_id,
            task.series_id,
            task.original_occurrence_on,
        )
        if existing is not None:
            return existing, False
        return self.insert_task(task), True

    async def update_series_tasks_content_skipping_overrides(
        self,
        user_id: int,
        series_id: int,
        *,
        values: Mapping[str, object],
    ) -> int:
        """Apply content values to non-deleted tasks without overriding fields."""
        self._begin_transaction()
        supported = {"title", "description", "priority", "reminders_enabled"}
        unsupported = set(values) - supported
        if unsupported:
            fields = ", ".join(sorted(unsupported))
            raise ValueError(f"Unsupported series content fields: {fields}")
        updated = 0
        now = datetime.now(UTC)
        for task in self.tasks.values():
            if (
                task.user_id != user_id
                or task.series_id != series_id
                or task.deleted_at is not None
            ):
                continue
            for field, value in values.items():
                if field in task.overridden_fields:
                    continue
                setattr(task, field, value)
                task.updated_at = now
                updated += 1
        return updated

    async def set_series_tasks_project(
        self,
        user_id: int,
        series_id: int,
        project_id: int | None,
    ) -> int:
        """Move every non-deleted task of a series to a project."""
        self._begin_transaction()
        updated = 0
        now = datetime.now(UTC)
        for task in self.tasks.values():
            if task.user_id == user_id and task.series_id == series_id and task.deleted_at is None:
                if self.simulate_stale_project_response:
                    self.stale_project_tasks[task.id] = replace(
                        task,
                        overridden_fields=list(task.overridden_fields),
                    )
                task.project_id = project_id
                task.updated_at = now
                updated += 1
        return updated

    async def soft_delete_series_tasks_from_occurrence(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
        now: datetime,
    ) -> int:
        """Soft-delete materialized occurrences at or after an original date."""
        self._begin_transaction()
        deleted = 0
        for task in self.tasks.values():
            if (
                task.user_id == user_id
                and task.series_id == series_id
                and task.deleted_at is None
                and task.original_occurrence_on is not None
                and task.original_occurrence_on >= occurrence_on
            ):
                task.deleted_at = now
                deleted += 1
        return deleted

    async def soft_delete_all_series_tasks(
        self,
        user_id: int,
        series_id: int,
        now: datetime,
    ) -> int:
        """Soft-delete every non-deleted task of a series."""
        self._begin_transaction()
        deleted = 0
        for task in self.tasks.values():
            if task.user_id == user_id and task.series_id == series_id and task.deleted_at is None:
                task.deleted_at = now
                deleted += 1
        return deleted

    async def list_due_reminders(
        self,
        now: datetime,
        *,
        limit: int,
    ) -> Any:
        """List due reminders whose owner is active and enabled, up to the limit."""
        self.due_reminder_limits.append(limit)
        due: list[TaskReminder] = []
        for reminder in self.reminders.values():
            if not reminder.enabled or reminder.next_run_at is None or reminder.next_run_at > now:
                continue
            if reminder.task_id is not None:
                task = self.tasks.get(reminder.task_id)
                if (
                    task is None
                    or task.user_id != reminder.user_id
                    or task.deleted_at is not None
                    or task.completed_at is not None
                    or not task.reminders_enabled
                    or not self._project_is_active(task.project_id)
                ):
                    continue
            elif reminder.series_id is not None:
                series = self.series.get(reminder.series_id)
                if (
                    series is None
                    or series.user_id != reminder.user_id
                    or series.deleted_at is not None
                    or not series.reminders_enabled
                    or not self._project_is_active(series.project_id)
                ):
                    continue
            else:
                continue
            due.append(reminder)
        return sorted(due, key=lambda reminder: (reminder.next_run_at, reminder.id))[:limit]

    async def claim_due_reminder(
        self,
        reminder_id: int,
        now: datetime,
    ) -> Any:
        """Return a due reminder for simulated locking."""
        reminder = self.reminders.get(reminder_id)
        if (
            reminder is None
            or not reminder.enabled
            or reminder.next_run_at is None
            or reminder.next_run_at > now
        ):
            return None
        if self.on_claim is not None:
            self.on_claim()
        return reminder

    async def update_reminder_next_run_at(
        self,
        reminder: Any,
        next_run_at: datetime | None,
    ) -> None:
        """Update a reminder slot."""
        self._begin_transaction()
        reminder.next_run_at = next_run_at

    async def has_sent_delivery(self, user_id: int, reminder_id: int) -> bool:
        """Return whether a reminder already has a successful delivery."""
        return any(
            delivery.user_id == user_id
            and delivery.reminder_id == reminder_id
            and delivery.status == DeliveryStatus.SENT.value
            for delivery in self.deliveries.values()
        )

    async def get_delivery(
        self,
        reminder_id: int,
        scheduled_for: datetime,
    ) -> Any:
        """Return a delivery by its idempotency key."""
        return next(
            (
                delivery
                for delivery in self.deliveries.values()
                if delivery.reminder_id == reminder_id and delivery.scheduled_for == scheduled_for
            ),
            None,
        )

    async def add_delivery(self, delivery: Any) -> Any:
        """Persist a delivery."""
        return self.insert_delivery(delivery)

    async def save_delivery(self, delivery: Any) -> None:
        """Persist changed delivery fields in the in-memory implementation."""
        self.deliveries[delivery.id] = delivery

    async def mark_delivery_sending(
        self,
        delivery: Any,
        now: datetime,
    ) -> None:
        """Claim a delivery for sending."""
        delivery.status = DeliveryStatus.SENDING.value
        delivery.locked_at = now
        delivery.attempts += 1
        delivery.next_attempt_at = None

    async def mark_delivery_sent(
        self,
        delivery: Any,
        sent_at: datetime,
        telegram_message_id: int | None,
    ) -> None:
        """Mark a delivery as successfully sent."""
        delivery.status = DeliveryStatus.SENT.value
        delivery.sent_at = sent_at
        delivery.telegram_message_id = telegram_message_id
        delivery.locked_at = None
        delivery.next_attempt_at = None
        delivery.last_error = None

    async def mark_delivery_pending(
        self,
        delivery: Any,
        next_attempt_at: datetime,
        last_error: str | None,
    ) -> None:
        """Mark a delivery for a later retry."""
        delivery.status = DeliveryStatus.PENDING.value
        delivery.next_attempt_at = next_attempt_at
        delivery.locked_at = None
        delivery.last_error = last_error

    async def mark_delivery_failed(
        self,
        delivery: Any,
        next_attempt_at: datetime | None,
        last_error: str | None,
    ) -> None:
        """Mark a delivery as finally failed."""
        delivery.status = DeliveryStatus.FAILED.value
        delivery.next_attempt_at = next_attempt_at
        delivery.locked_at = None
        delivery.last_error = last_error

    async def cancel_delivery(self, delivery: Any) -> None:
        """Cancel a delivery without sending it."""
        delivery.status = DeliveryStatus.CANCELLED.value
        delivery.locked_at = None
        delivery.next_attempt_at = None

    async def reactivate_delivery(self, delivery: Any) -> None:
        """Reset a cancelled delivery to pending."""
        delivery.status = DeliveryStatus.PENDING.value
        delivery.attempts = 0
        delivery.locked_at = None
        delivery.next_attempt_at = None
        delivery.sent_at = None
        delivery.telegram_message_id = None
        delivery.last_error = None

    async def commit(self) -> None:
        """Record a commit and accept the current in-memory state."""
        self._record("commit")
        self.commits += 1
        self._transaction_state = None

    async def rollback(self) -> None:
        """Record a rollback and restore the state captured at transaction start."""
        self._record("rollback")
        self.rollbacks += 1
        self._restore_transaction_state()

    async def flush(self) -> None:
        """Record a flush in the in-memory implementation."""
        self.flush_calls += 1


def fixed_now() -> datetime:
    """Return the fixed test clock value."""
    return datetime(2026, 11, 4, 12, 0, tzinfo=UTC)


def make_project(
    *,
    project_id: int = 0,
    user_id: int = 7,
    name: str = "Work",
    color_id: int = 1,
    icon: str | None = None,
    archived_at: datetime | None = None,
    deleted_at: datetime | None = None,
) -> Project:
    """Build a domain project with deterministic values."""
    return Project(
        id=project_id,
        user_id=user_id,
        name=name,
        description=None,
        color_id=color_id,
        icon=icon,
        archived_at=archived_at,
        deleted_at=deleted_at,
        deletion_batch_id=None,
    )


def make_label(
    *,
    label_id: int = 0,
    user_id: int = 7,
    name: str = "Home",
    deleted_at: datetime | None = None,
) -> Any:
    """Build a domain label with deterministic values.

    Notes:
        - The ``Any`` return keeps legacy ORM-row repository tests type-compatible
          until the Task 18 bridge cleanup.
    """
    return Label(
        id=label_id,
        user_id=user_id,
        name=name,
        color_id=1,
        deleted_at=deleted_at,
    )


def make_task(
    *,
    task_id: int | None = None,
    user_id: int = 7,
    series_id: int | None = None,
    project_id: int | None = None,
    title: str = "Task",
    description: str | None = None,
    priority: str = "neither",
    due_at: datetime | None = None,
    due_date: date | None = None,
    due_time: time | None = None,
    all_day: bool = False,
    timezone: str = "UTC",
    deadline_at: datetime | None = None,
    recurrence_locked: bool = False,
    original_occurrence_on: date | None = None,
    overridden_fields: Sequence[str] | None = None,
    completed_at: datetime | None = None,
    reminders_enabled: bool = False,
    deleted_at: datetime | None = None,
) -> Any:
    """Build a domain task with deterministic values.

    Purpose:
        Produce tasks with consistent local date, time, and override defaults
        for tests of persisted and series-derived occurrences.

    Args:
        due_at: Absolute due moment; defaults to the fixed test clock.
        due_date: Local due date; defaults to the date part of ``due_at``.
        due_time: Local due time; defaults from ``due_at`` for timed tasks.
        all_day: Whether the task occupies the whole local due date.
        overridden_fields: Field names overridden on a series occurrence.
        Other arguments mirror :class:`backend.domain.entities.Task`.

    Returns:
        Task: The constructed domain task.

    Notes:
        - The ``Any`` return keeps legacy ORM-row repository tests
          type-compatible until the Task 18 bridge cleanup.
        - ``overridden_fields`` is always reassigned to a fresh list.
    """
    resolved_due_at = due_at if due_at is not None else fixed_now()
    resolved_due_date = due_date if due_date is not None else resolved_due_at.date()
    resolved_due_time = due_time
    if resolved_due_time is None and not all_day:
        resolved_due_time = resolved_due_at.timetz().replace(tzinfo=None)
    return Task(
        id=cast(int, task_id),
        user_id=user_id,
        series_id=series_id,
        project_id=project_id,
        title=title,
        description=description,
        priority=priority,
        due_at=resolved_due_at,
        due_date=resolved_due_date,
        due_time=resolved_due_time,
        all_day=all_day,
        timezone=timezone,
        deadline_at=deadline_at,
        recurrence_locked=recurrence_locked,
        original_occurrence_on=original_occurrence_on,
        overridden_fields=list(overridden_fields or []),
        completed_at=completed_at,
        reminders_enabled=reminders_enabled,
        deleted_at=deleted_at,
        deletion_batch_id=None,
    )


def make_series(
    *,
    series_id: int | None = None,
    user_id: int = 7,
    project_id: int | None = None,
    title: str = "Daily",
    description: str | None = None,
    priority: str = "neither",
    frequency: str = "daily",
    interval_days: int = 1,
    time_of_day: Any = None,
    timezone: str = "UTC",
    starts_on: Any = None,
    ends_on: Any = None,
    generated_through: datetime | None = None,
    all_day: bool = False,
    repeat_period: str = "day",
    repeat_interval: int = 1,
    repeat_end_type: str = "never",
    repeat_count: int | None = None,
    repeat_until: date | None = None,
    repeat_cutoff_on: date | None = None,
    materialized_through: datetime | None = None,
    reminders_enabled: bool = False,
    deleted_at: datetime | None = None,
) -> Any:
    """Build a domain series with deterministic values.

    Purpose:
        Produce templates with the lazy repeat defaults and a fixed
        materialization watermark for occurrence tests.

    Args:
        repeat_period: Repeat calendar unit; defaults to ``"day"``.
        repeat_interval: Repeat interval; defaults to ``1``.
        repeat_end_type: Repeat end mode; defaults to ``"never"``.
        materialized_through: Materialization watermark; defaults to the fixed
            test clock.
        Other arguments mirror :class:`backend.domain.entities.TaskSeries`.

    Returns:
        TaskSeries: The constructed domain series.

    Notes:
        - The ``Any`` return keeps legacy ORM-row repository tests
          type-compatible until the Task 18 bridge cleanup.
        - Legacy ``frequency``, ``interval_days``, ``ends_on``, and
          ``generated_through`` arguments remain only for the migration window.
    """
    return TaskSeries(
        id=cast(int, series_id),
        user_id=user_id,
        project_id=project_id,
        title=title,
        description=description,
        priority=priority,
        frequency=frequency,
        interval_days=interval_days,
        time_of_day=time_of_day,
        timezone=timezone,
        starts_on=starts_on,
        ends_on=ends_on,
        generated_through=generated_through,
        all_day=all_day,
        repeat_period=repeat_period,
        repeat_interval=repeat_interval,
        repeat_end_type=repeat_end_type,
        repeat_count=repeat_count,
        repeat_until=repeat_until,
        repeat_cutoff_on=repeat_cutoff_on,
        materialized_through=(
            materialized_through if materialized_through is not None else fixed_now()
        ),
        reminders_enabled=reminders_enabled,
        deleted_at=deleted_at,
        deletion_batch_id=None,
    )


def make_exclusion(
    *,
    exclusion_id: int = 0,
    user_id: int = 7,
    series_id: int,
    occurrence_on: date,
) -> TaskSeriesExclusion:
    """
    Build a series exclusion for one occurrence date.

    Purpose:
        Provide deterministic exclusion rows for repository and fake tests.

    Args:
        exclusion_id: Identifier to assign; ``0`` leaves it unassigned.
        user_id: Owning user identifier.
        series_id: Series whose occurrence is excluded.
        occurrence_on: Original occurrence date to suppress.

    Returns:
        TaskSeriesExclusion: The constructed exclusion.
    """
    return TaskSeriesExclusion(
        id=exclusion_id,
        user_id=user_id,
        series_id=series_id,
        occurrence_on=occurrence_on,
    )


def make_reminder(
    *,
    reminder_id: int | None = None,
    user_id: int = 7,
    task_id: int | None = None,
    series_id: int | None = None,
    kind: ReminderKind = ReminderKind.BEFORE_DUE,
    enabled: bool = True,
    single_shot: bool = False,
    offset_minutes: int | None = 30,
    interval_days: int | None = None,
    time_of_day: Any = None,
    timezone: str | None = None,
    next_run_at: datetime | None = None,
) -> Any:
    """Build a domain reminder with deterministic values.

    Notes:
        - The ``Any`` return keeps legacy ORM-row repository tests
          type-compatible until the Task 18 bridge cleanup.
    """
    return TaskReminder(
        id=cast(int, reminder_id),
        user_id=user_id,
        task_id=task_id,
        series_id=series_id,
        kind=kind.value,
        enabled=enabled,
        single_shot=single_shot,
        offset_minutes=offset_minutes,
        interval_days=interval_days,
        time_of_day=time_of_day,
        timezone=timezone,
        next_run_at=next_run_at,
    )


def make_delivery(
    *,
    delivery_id: int | None = None,
    reminder_id: int,
    user_id: int = 7,
    scheduled_for: datetime,
    status: str = "pending",
    attempts: int = 0,
    locked_at: datetime | None = None,
    next_attempt_at: datetime | None = None,
) -> Any:
    """Build a domain reminder delivery with deterministic values.

    Notes:
        - The ``Any`` return keeps legacy ORM-row repository tests
          type-compatible until the Task 18 bridge cleanup.
    """
    return ReminderDelivery(
        id=cast(int, delivery_id),
        reminder_id=reminder_id,
        user_id=user_id,
        scheduled_for=scheduled_for,
        status=status,
        attempts=attempts,
        locked_at=locked_at,
        next_attempt_at=next_attempt_at,
        sent_at=None,
        telegram_message_id=None,
        last_error=None,
    )
