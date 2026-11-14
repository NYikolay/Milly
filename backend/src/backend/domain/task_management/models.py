"""Frozen task-management DTOs shared by application and transport layers.

``RepeatInput`` is an alias of :class:`RepeatRule` for call sites that describe
caller-supplied repeat data.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Literal

from backend.domain.entities import (
    ColorPalette,
    Label,
    Project,
    Task,
    TaskReminder,
    TaskSeries,
)
from backend.domain.enums import (
    Priority,
    ReminderKind,
    RepeatEndType,
    RepeatPeriod,
)


class UnsetType:
    """Sentinel type for optional series update fields that were not provided."""


UNSET = UnsetType()


@dataclass(frozen=True)
class RepeatEnd:
    """End condition of a repeat rule."""

    type: RepeatEndType
    count: int | None = None
    until: date | None = None


_DEFAULT_REPEAT_END = RepeatEnd(RepeatEndType.NEVER)


@dataclass(frozen=True)
class RepeatRule:
    """Anchored calendar rule that describes how a series repeats."""

    period: RepeatPeriod
    interval: int = 1
    end: RepeatEnd = _DEFAULT_REPEAT_END


RepeatInput = RepeatRule


@dataclass(frozen=True)
class TaskFilters:
    """Filters applied when listing tasks."""

    date: date | None = None
    project_ids: tuple[int, ...] = ()
    priorities: tuple[Priority, ...] = ()
    status: Literal["all", "open", "completed", "overdue"] = "all"
    recurrence: Literal["all", "one_off", "recurring"] = "all"
    repeat_period: RepeatPeriod | None = None
    query: str | None = None
    include_archived_projects: bool = False

    def __post_init__(self) -> None:
        """
        Reject recurrence filters outside the lazy recurrence contract.

        Purpose:
            Fail fast when a caller forwards a legacy ``regular`` or
            ``periodic`` filter that no longer has a domain meaning.

        Raises:
            ValueError: If ``recurrence`` is not ``all``, ``one_off``, or ``recurring``.
        """
        if self.recurrence not in ("all", "one_off", "recurring"):
            raise ValueError(f"Unsupported recurrence filter: {self.recurrence!r}")


@dataclass(frozen=True)
class TaskDetail:
    """A persisted task with labels, reminders, project, and series metadata."""

    task: Task
    labels: Sequence[Label]
    reminders: Sequence[TaskReminder]
    project: Project | None
    series: TaskSeries | None = None
    repeat: RepeatRule | None = None
    is_virtual: Literal[False] = False
    is_exception: bool = False

    def __post_init__(self) -> None:
        """
        Derive exception state from the task's overridden fields.

        Purpose:
            Keep ``is_exception`` consistent with the persisted override list
            regardless of the value supplied at construction.
        """
        object.__setattr__(self, "is_exception", bool(self.task.overridden_fields))


@dataclass(frozen=True)
class VirtualTaskDetail:
    """A computed series occurrence without a persisted task row."""

    series: TaskSeries
    labels: Sequence[Label]
    reminders: Sequence[TaskReminder]
    project: Project | None
    occurrence_on: date
    due_at: datetime
    repeat: RepeatRule
    is_virtual: Literal[True] = True
    is_exception: Literal[False] = False


TaskItem = TaskDetail | VirtualTaskDetail


@dataclass(frozen=True)
class TaskListCursor:
    """Ordering key of the last task or series occurrence on a page."""

    due_date: date
    all_day: bool
    due_time: time | None
    source: Literal["task", "series"]
    task_id: int | None
    series_id: int | None


@dataclass(frozen=True)
class TaskPage:
    """One page of persisted or virtual occurrences with a cursor for the next page."""

    items: Sequence[TaskItem]
    next_cursor: TaskListCursor | None


@dataclass(frozen=True)
class ProjectProgress:
    """Task completion counters for one project."""

    total: int
    completed: int
    remaining: int


@dataclass(frozen=True)
class ProjectSummary:
    """A project with its progress and resolved palette color."""

    project: Project
    progress: ProjectProgress
    color: ColorPalette


@dataclass(frozen=True)
class ProjectListCursor:
    """Ordering key of the last project on a page."""

    is_archived: bool
    name_key: str
    project_id: int


@dataclass(frozen=True)
class ProjectPage:
    """One page of project summaries with a cursor for the next page."""

    items: Sequence[ProjectSummary]
    next_cursor: ProjectListCursor | None


@dataclass(frozen=True)
class SeriesDetail:
    """A recurring series with its labels and template reminders."""

    series: TaskSeries
    labels: Sequence[Label]
    reminders: Sequence[TaskReminder]


@dataclass(frozen=True)
class ReminderInput:
    """Validated reminder rule supplied when creating or updating tasks."""

    kind: ReminderKind
    enabled: bool = True
    offset_minutes: int | None = None
    interval_days: int | None = None
    time_of_day: time | None = None


@dataclass(frozen=True)
class ReminderLabel:
    """Resolved label data displayed in a reminder widget."""

    name: str
    color: str | None = None


@dataclass(frozen=True)
class ReminderContent:
    """Resolved task or series data used to render a reminder widget."""

    title: str
    due_at: datetime | None
    project_name: str | None
    project_color: str | None = None
    project_icon: str | None = None
    priority: str = Priority.NEITHER.value
    labels: Sequence[ReminderLabel] = ()


@dataclass(frozen=True)
class ProjectReminderContext:
    """Reminder rule with task or series data needed to recompute its slot."""

    reminder: TaskReminder
    task_due_at: datetime | None
    series_timezone: str | None
    is_series: bool
    task_all_day: bool = False
    task_timezone: str = "UTC"
