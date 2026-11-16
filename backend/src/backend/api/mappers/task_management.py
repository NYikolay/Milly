"""Mappers from task-management domain DTOs to API response models."""

from __future__ import annotations

from datetime import date
from typing import cast

from backend.api.task_schemas import (
    AfterCountRepeatEnd,
    ColorResponse,
    LabelResponse,
    NeverRepeatEnd,
    ProjectProgressResponse,
    ProjectResponse,
    ReminderResponse,
    RepeatResponse,
    SeriesResponse,
    TaskLabelResponse,
    TaskListResponse,
    TaskResponse,
    UntilRepeatEndResponse,
)
from backend.domain.entities import ColorPalette, Label, TaskReminder, TaskSeries
from backend.domain.enums import Priority, ReminderKind, RepeatEndType, RepeatPeriod
from backend.domain.task_management.models import (
    ProjectSummary,
    RepeatEnd,
    RepeatRule,
    SeriesDetail,
    TaskItem,
    TaskPage,
    VirtualTaskDetail,
)


def reminder_response(reminder: TaskReminder) -> ReminderResponse:
    """
    Map a domain reminder to its API response.

    Purpose:
        Serialize reminder configuration together with the next computed slot
        for task and series responses without depending on ORM rows.

    Args:
        reminder: Domain task or series reminder.

    Returns:
        ReminderResponse: Reminder fields exposed to clients.
    """
    return ReminderResponse(
        id=reminder.id,
        kind=ReminderKind(reminder.kind),
        enabled=reminder.enabled,
        offset_minutes=reminder.offset_minutes,
        interval_days=reminder.interval_days,
        time_of_day=reminder.time_of_day,
        timezone=reminder.timezone,
        next_run_at=reminder.next_run_at,
    )


def _repeat_end_response(
    end: RepeatEnd,
) -> NeverRepeatEnd | AfterCountRepeatEnd | UntilRepeatEndResponse:
    """
    Map one domain repeat end onto its API response variant.

    Purpose:
        Preserve the discriminated ``type`` wire shape used by requests
        without re-applying request-only supported-date validation to stored
        history.

    Args:
        end: Domain repeat end condition.

    Returns:
        NeverRepeatEnd | AfterCountRepeatEnd | UntilRepeatEndResponse: The
            matching response variant.

    Notes:
        - Domain validation guarantees the required count or until date is
          present for the selected type.
    """
    if end.type is RepeatEndType.AFTER_COUNT:
        return AfterCountRepeatEnd(count=cast(int, end.count))
    if end.type is RepeatEndType.UNTIL:
        return UntilRepeatEndResponse(date=cast(date, end.until))
    return NeverRepeatEnd()


def repeat_response(rule: RepeatRule) -> RepeatResponse:
    """
    Map a domain repeat rule to its API response.

    Purpose:
        Serialize the anchored calendar rule shared by task and series
        responses.

    Args:
        rule: Domain repeat rule.

    Returns:
        RepeatResponse: Period, interval, and discriminated end condition.
    """
    return RepeatResponse(
        period=rule.period,
        interval=rule.interval,
        end=_repeat_end_response(rule.end),
    )


def _series_repeat(series: TaskSeries) -> RepeatRule:
    """
    Recover the repeat rule stored on a series template.

    Purpose:
        Serialize a template rule consistently, including templates that are
        soft-deleted after their tasks were materialized.

    Args:
        series: Series template with persisted lazy repeat columns.

    Returns:
        RepeatRule: The equivalent domain repeat rule.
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


def task_response(detail: TaskItem) -> TaskResponse:
    """
    Map a persisted task or virtual occurrence to its API response.

    Purpose:
        Serialize one task consistently across list and mutation routes,
        including stable occurrence identity and override state.

    Args:
        detail: Persisted task detail or computed virtual occurrence.

    Returns:
        TaskResponse: The task or occurrence with labels, reminders, repeat
            rule, and schedule fields.

    Notes:
        - Virtual occurrences expose ``id = None`` and timestamps from the
          template.
        - Persisted series tasks report ``original_occurrence_on`` as
          ``occurrence_on`` even after a local due-date move.
        - ``due_at`` is copied directly from the domain task or occurrence and
          is never reconstructed from UTC midnight.
    """
    if isinstance(detail, VirtualTaskDetail):
        series = detail.series
        return TaskResponse(
            id=None,
            series_id=series.id,
            occurrence_on=detail.occurrence_on,
            is_virtual=True,
            is_exception=False,
            project_id=series.project_id,
            title=series.title,
            description=series.description,
            priority=Priority(series.priority),
            due_date=detail.occurrence_on,
            due_time=series.time_of_day,
            all_day=series.all_day,
            timezone=series.timezone,
            due_at=detail.due_at,
            deadline_at=None,
            completed_at=None,
            reminders_enabled=series.reminders_enabled,
            recurrence_locked=False,
            repeat=repeat_response(detail.repeat),
            labels=[TaskLabelResponse(id=label.id, name=label.name) for label in detail.labels],
            reminders=[reminder_response(reminder) for reminder in detail.reminders],
            created_at=series.created_at,
            updated_at=series.updated_at,
        )
    task = detail.task
    return TaskResponse(
        id=task.id,
        series_id=task.series_id,
        occurrence_on=task.original_occurrence_on,
        is_virtual=False,
        is_exception=detail.is_exception,
        project_id=task.project_id,
        title=task.title,
        description=task.description,
        priority=Priority(task.priority),
        due_date=task.due_date,
        due_time=task.due_time,
        all_day=task.all_day,
        timezone=task.timezone,
        due_at=task.due_at,
        deadline_at=task.deadline_at,
        completed_at=task.completed_at,
        reminders_enabled=task.reminders_enabled,
        recurrence_locked=task.recurrence_locked,
        repeat=repeat_response(detail.repeat) if detail.repeat is not None else None,
        labels=[TaskLabelResponse(id=label.id, name=label.name) for label in detail.labels],
        reminders=[reminder_response(reminder) for reminder in detail.reminders],
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def task_list_response(page: TaskPage, *, next_cursor: str | None = None) -> TaskListResponse:
    """
    Map one domain task page to its API response.

    Purpose:
        Serialize every task on the page together with the transport cursor
        encoded by the query layer.

    Args:
        page: Task page returned by the task service.
        next_cursor: Opaque cursor for the next page, or ``None`` on the last
            page.

    Returns:
        TaskListResponse: Task responses and the next-page cursor.

    Raises:
        AssertionError: If ``page.next_cursor`` is set but no encoded
            ``next_cursor`` token is supplied.

    Notes:
        - Callers must encode ``page.next_cursor`` whenever it is not ``None``;
          dropping it would silently truncate pagination for clients.
    """
    assert page.next_cursor is None or next_cursor is not None, (
        "page.next_cursor requires an encoded next_cursor token"
    )
    return TaskListResponse(
        items=[task_response(detail) for detail in page.items],
        next_cursor=next_cursor,
    )


def series_response(detail: SeriesDetail) -> SeriesResponse:
    """
    Map a domain series detail to its API response.

    Purpose:
        Serialize one recurring series template with its lazy repeat rule,
        truncation boundary, labels, and template reminders.

    Args:
        detail: Series detail returned by the series service.

    Returns:
        SeriesResponse: The series fields exposed to clients.

    Notes:
        - ``truncated_before`` is the exclusive cutoff set by
          ``this_and_following`` and is independent of the repeat rule.
    """
    series = detail.series
    return SeriesResponse(
        id=series.id,
        project_id=series.project_id,
        title=series.title,
        description=series.description,
        priority=Priority(series.priority),
        due_date=series.starts_on,
        due_time=series.time_of_day,
        all_day=series.all_day,
        timezone=series.timezone,
        repeat=repeat_response(_series_repeat(series)),
        truncated_before=series.repeat_cutoff_on,
        reminders_enabled=series.reminders_enabled,
        labels=[TaskLabelResponse(id=label.id, name=label.name) for label in detail.labels],
        reminders=[reminder_response(reminder) for reminder in detail.reminders],
        created_at=series.created_at,
        updated_at=series.updated_at,
    )


def color_response(color: ColorPalette) -> ColorResponse:
    """
    Map a domain palette color to its API response.

    Purpose:
        Expose the public color fields used by palette, project, and label
        responses.

    Args:
        color: Domain palette color.

    Returns:
        ColorResponse: Palette fields exposed to clients.
    """
    return ColorResponse(
        id=color.id,
        slug=color.slug,
        name=color.name,
        hex=color.hex,
    )


def project_response(summary: ProjectSummary) -> ProjectResponse:
    """
    Map a domain project summary to its API response.

    Purpose:
        Serialize the project, its resolved palette color, and progress
        counters consistently across project routes.

    Args:
        summary: Project summary returned by the project service.

    Returns:
        ProjectResponse: Project fields with color and progress data.
    """
    return ProjectResponse(
        id=summary.project.id,
        name=summary.project.name,
        description=summary.project.description,
        icon=summary.project.icon,
        color=color_response(summary.color),
        progress=ProjectProgressResponse(
            total=summary.progress.total,
            completed=summary.progress.completed,
            remaining=summary.progress.remaining,
        ),
        archived_at=summary.project.archived_at,
        created_at=summary.project.created_at,
        updated_at=summary.project.updated_at,
    )


def label_response(label: Label, color: ColorPalette) -> LabelResponse:
    """
    Map a domain label and its resolved color to an API response.

    Purpose:
        Serialize a label with the palette color referenced by its response
        contract.

    Args:
        label: Domain label owned by the authenticated user.
        color: Resolved palette color of the label.

    Returns:
        LabelResponse: Label fields with its embedded color.
    """
    return LabelResponse(
        id=label.id,
        name=label.name,
        color=color_response(color),
        created_at=label.created_at,
        updated_at=label.updated_at,
    )
