"""Shared override rules for ``This task`` and ``All tasks`` edits."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, time

from backend.application.task_management.error_descriptions import (
    ALL_DAY_WITH_TIME_DESCRIPTION,
    TIMED_WITHOUT_TIME_DESCRIPTION,
)
from backend.application.task_management.task_inputs import (
    normalize_task_title,
    validate_task_due_at,
)
from backend.core.errors import BadRequestError
from backend.domain.entities import Task, TaskSeries
from backend.domain.enums import Priority
from backend.domain.task_management.recurrence import localize_occurrence

CONTENT_OVERRIDE_FIELDS = frozenset(
    {
        "title",
        "description",
        "priority",
        "label_ids",
        "reminders_enabled",
        "reminders",
    }
)
SCHEDULE_OVERRIDE_FIELDS = frozenset({"due_date", "due_time", "all_day"})

_ALL_DAY_WITH_TIME = "All-day tasks must not include due_time"
_TIMED_WITHOUT_TIME = "Timed tasks require due_time"
_TIME_OF_DAY_AWARE = "Time of day must be timezone-naive"

_SCALAR_CONTENT_FIELDS = frozenset({"title", "description", "priority", "reminders_enabled"})

__all__ = [
    "CONTENT_OVERRIDE_FIELDS",
    "SCHEDULE_OVERRIDE_FIELDS",
    "apply_all_tasks_content",
    "apply_this_task_changes",
    "is_overridden",
    "merge_overridden_fields",
    "normalize_schedule",
    "reminder_slots_must_rebuild",
]


def merge_overridden_fields(existing: Sequence[str], changed: Iterable[str]) -> list[str]:
    """
    Merge override field names with stable order and no duplicates.

    Purpose:
        Accumulate fields edited through ``This task`` so later ``All tasks``
        edits can skip each overridden field independently.

    Args:
        existing: Field names already recorded on the task.
        changed: Newly edited field names.

    Returns:
        list[str]: Existing names in their original order followed by new names
            in first-seen order.

    Notes:
        - Null values are still represented by their field name.
        - Pure function with no side effects.
    """
    merged: list[str] = []
    seen: set[str] = set()
    for field in (*existing, *changed):
        if field in seen:
            continue
        seen.add(field)
        merged.append(field)
    return merged


def is_overridden(task: Task, field: str) -> bool:
    """
    Report whether one task field was edited locally.

    Purpose:
        Apply per-field override semantics consistently across content,
        schedule, reminder, and label synchronization.

    Args:
        task: Materialized task carrying ``overridden_fields``.
        field: Candidate field name.

    Returns:
        bool: ``True`` when the field name is recorded on the task.

    Notes:
        - Pure function with no side effects.
    """
    return field in task.overridden_fields


def normalize_schedule(
    due_date: date,
    due_time: time | None,
    all_day: bool,
    timezone: str,
) -> tuple[date, time | None, bool, datetime]:
    """
    Normalize a task schedule and resolve its absolute due instant.

    Purpose:
        Enforce all-day/time invariants once for ``This task``, ``All tasks``,
        and one-off edits, then localize the final schedule in the task
        timezone.

    Args:
        due_date: Final local due date.
        due_time: Final naive wall-clock time, or ``None`` for all-day.
        all_day: Whether the task occupies the whole local day.
        timezone: IANA timezone of the task.

    Returns:
        tuple[date, time | None, bool, datetime]: Normalized date, time,
            all-day flag, and aware due instant. All-day tasks resolve to the
            last microsecond of the local day.

    Raises:
        BadRequestError: If the wall time is timezone-aware, an all-day task
            carries a time, a timed task lacks one, the date is unsupported, or
            the localized instant is outside the supported range.

    Notes:
        - All-day input returns ``due_time=None`` even when a time was supplied
          only through the caller's merge rules.
        - Pure function with no side effects.
    """
    if due_time is not None and (due_time.tzinfo is not None or due_time.utcoffset() is not None):
        raise BadRequestError(_TIME_OF_DAY_AWARE)
    if all_day and due_time is not None:
        raise BadRequestError(
            _ALL_DAY_WITH_TIME,
            description=ALL_DAY_WITH_TIME_DESCRIPTION,
        )
    if not all_day and due_time is None:
        raise BadRequestError(
            _TIMED_WITHOUT_TIME,
            description=TIMED_WITHOUT_TIME_DESCRIPTION,
        )
    try:
        due_at = localize_occurrence(
            due_date,
            due_time,
            timezone,
            all_day=all_day,
        )
    except (ValueError, OverflowError) as error:
        raise BadRequestError(str(error)) from error
    validate_task_due_at(due_at)
    return due_date, None if all_day else due_time, all_day, due_at


def apply_this_task_changes(
    task: Task,
    changes: Mapping[str, object],
    *,
    now: datetime,
) -> list[str]:
    """
    Apply a ``This task`` change set to one materialized occurrence.

    Purpose:
        Normalize content and schedule fields, recalculate ``due_at`` in
        ``tasks.timezone``, and report the names that must be recorded as
        overrides.

    Args:
        task: Materialized occurrence to mutate in place.
        changes: Provided fields. Content keys are ``title``, ``description``,
            ``priority``, ``label_ids``, ``reminders_enabled``, and
            ``reminders``; schedule keys are ``due_date``, ``due_time``, and
            ``all_day``. Label and reminder values are recorded here but
            persisted by the caller.
        now: Current instant accepted for parity with mutation callers.

    Returns:
        list[str]: Deduplicated changed field names, schedule fields first.

    Raises:
        BadRequestError: If the title is empty or the final schedule does not
            satisfy the all-day/time contract or supported range.

    Notes:
        - ``all_day=True`` without an explicit ``due_time`` clears the saved
          time; ``all_day=False`` without one reuses it and fails when absent.
        - ``deadline_at``, ``project_id``, ``timezone``, and ``repeat`` are not
          accepted here; callers reject them before applying changes.
        - Performs no persistence.
    """
    del now
    previous = (task.due_date, task.due_time, task.all_day)
    has_schedule = any(field in changes for field in SCHEDULE_OVERRIDE_FIELDS)
    recorded: list[str] = []
    if has_schedule:
        due_date = changes.get("due_date", task.due_date)
        if not isinstance(due_date, date):
            raise BadRequestError("Task due date is invalid")
        all_day_value = changes.get("all_day", task.all_day)
        all_day = bool(all_day_value)
        if "due_time" in changes:
            due_time = changes["due_time"]
            if due_time is not None and not isinstance(due_time, time):
                raise BadRequestError(_TIME_OF_DAY_AWARE)
        else:
            due_time = task.due_time
        if all_day and "due_time" not in changes:
            due_time = None
        task.due_date, task.due_time, task.all_day, task.due_at = normalize_schedule(
            due_date,
            due_time if isinstance(due_time, time) else None,
            all_day,
            task.timezone,
        )
        for field in ("due_date", "due_time", "all_day"):
            if (
                field in changes
                or getattr(task, field)
                != previous[("due_date", "due_time", "all_day").index(field)]
            ):
                recorded.append(field)
    for field in changes:
        if field not in CONTENT_OVERRIDE_FIELDS:
            continue
        if field == "title":
            task.title = normalize_task_title(str(changes["title"]))
        elif field == "description":
            task.description = changes["description"]  # type: ignore[assignment]
        elif field == "priority":
            priority = changes["priority"]
            task.priority = priority.value if isinstance(priority, Priority) else str(priority)
        elif field == "reminders_enabled":
            task.reminders_enabled = bool(changes["reminders_enabled"])
        recorded.append(field)
    return merge_overridden_fields([], recorded)


def apply_all_tasks_content(
    series: TaskSeries,
    tasks: Sequence[Task],
    changes: Mapping[str, object],
) -> None:
    """
    Apply ``All tasks`` scalar content to a template and its materialized tasks.

    Purpose:
        Share per-field override skips between every content field while
        leaving label and reminder persistence to the series service.

    Args:
        series: Series template to update in place.
        tasks: Non-deleted materialized tasks of the series.
        changes: Present content fields; ``title``, ``description``,
            ``priority``, and ``reminders_enabled`` mutate in place, while
            ``label_ids`` and ``reminders`` are recorded by the caller.

    Returns:
        None: Changes stay in the current unit of work.

    Notes:
        - A present ``description=None`` is applied as an explicit clear.
        - Each field is skipped independently on a task whose
          ``overridden_fields`` names it.
        - Title normalization happens here; invalid empty titles raise before
          any task mutation.
    """
    for field, value in changes.items():
        if field not in _SCALAR_CONTENT_FIELDS:
            continue
        if field == "title":
            normalized_title = normalize_task_title(str(value))
            series.title = normalized_title
            for task in tasks:
                if not is_overridden(task, field):
                    task.title = normalized_title
            continue
        if field == "priority":
            priority = value.value if isinstance(value, Priority) else str(value)
            series.priority = priority
            for task in tasks:
                if not is_overridden(task, field):
                    task.priority = priority
            continue
        if field == "reminders_enabled":
            enabled = bool(value)
            series.reminders_enabled = enabled
            for task in tasks:
                if not is_overridden(task, field):
                    task.reminders_enabled = enabled
            continue
        series.description = value  # type: ignore[assignment]
        for task in tasks:
            if not is_overridden(task, field):
                task.description = value  # type: ignore[assignment]


def reminder_slots_must_rebuild(changed_fields: Iterable[str]) -> bool:
    """
    Report whether changed fields require rebuilding instance reminder slots.

    Purpose:
        Avoid rearming an already delivered single-shot reminder on title-only
        edits while rebuilding slots for schedule and reminder changes.

    Args:
        changed_fields: Field names changed by the edit.

    Returns:
        bool: ``True`` for any schedule, ``reminders``, or
            ``reminders_enabled`` field; ``False`` otherwise.

    Notes:
        - Pure function with no side effects.
    """
    rebuild_fields = SCHEDULE_OVERRIDE_FIELDS | {"reminders", "reminders_enabled"}
    return any(field in rebuild_fields for field in changed_fields)
