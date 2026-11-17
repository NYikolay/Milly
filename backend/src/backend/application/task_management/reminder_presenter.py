"""Presentation helpers rendering reminder text for delivery."""

from __future__ import annotations

import html
from datetime import UTC, datetime
from math import ceil
from zoneinfo import ZoneInfo

from backend.domain.enums import Priority, ReminderKind
from backend.domain.task_management.models import ReminderContent

_PRIORITY_DISPLAYS: dict[str, str] = {
    Priority.URGENT_IMPORTANT.value: "Срочные и важные",
    Priority.IMPORTANT_NOT_URGENT.value: "Важные, но не срочные",
    Priority.URGENT_NOT_IMPORTANT.value: "Срочные, но не важные",
}
_VISIBLE_LABELS = 3
_MONTHS = (
    "января",
    "февраля",
    "марта",
    "апреля",
    "мая",
    "июня",
    "июля",
    "августа",
    "сентября",
    "октября",
    "ноября",
    "декабря",
)


def render_reminder_text(
    content: ReminderContent,
    *,
    kind: ReminderKind,
    offset_minutes: int | None,
    now: datetime,
    timezone_name: str | None,
) -> str:
    """
    Render a reminder as a formatted Telegram HTML message.

    Purpose:
        Deliver a friendly reminder through ``sendMessage`` with the task
        title, project, due time, rule, priority, and labels.

    Args:
        content: Resolved owner data for the reminder.
        kind: Reminder rule kind that produced the delivery.
        offset_minutes: Configured before-due offset when ``kind`` is
            ``ReminderKind.BEFORE_DUE``.
        now: Current instant used for relative day labels and countdowns.
        timezone_name: IANA timezone used to render the due instant. Falls back
            to UTC when empty.

    Returns:
        str: Telegram HTML text with emojis and one detail per line.

    Notes:
        - Project, due date, priority, and labels are omitted when absent.
        - The default priority is omitted.
        - At most three labels are listed; the remaining count is appended.
        - Every user-provided string is HTML-escaped before interpolation.
        - Callers pass the user's current profile timezone so the due line
          matches the Mini App.
    """
    title = html.escape(content.title, quote=False)
    lines = ["⏰ <b>Напоминание о задаче</b>", "", f"📝 <b>{title}</b>"]
    if content.project_name:
        project = html.escape(content.project_name, quote=False)
        lines.append(f"📁 Проект: {project}")
    if content.due_at is not None:
        due = _format_due(
            content.due_at,
            now=now,
            timezone_name=timezone_name,
        )
        lines.append(f"📅 Срок: {due}")
    lines.append(
        "🔔 "
        + _format_rule(
            content,
            kind=kind,
            offset_minutes=offset_minutes,
            now=now,
        )
    )
    priority = _PRIORITY_DISPLAYS.get(content.priority)
    if priority is not None:
        lines.append(f"⭐ Приоритет: {html.escape(priority, quote=False)}")
    labels = list(content.labels)
    if labels:
        visible = labels[:_VISIBLE_LABELS]
        names = ", ".join(html.escape(label.name, quote=False) for label in visible)
        remaining = len(labels) - len(visible)
        if remaining:
            names = f"{names} и ещё {remaining}"
        lines.append(f"🏷 Метки: {names}")
    lines.extend(["", "✅ Откройте Milly, чтобы отметить задачу выполненной."])
    return "\n".join(lines)


def _format_rule(
    content: ReminderContent,
    *,
    kind: ReminderKind,
    offset_minutes: int | None,
    now: datetime,
) -> str:
    """
    Format the reminder rule shown in the message.

    Purpose:
        Tell the user why the reminder was delivered: remaining time before the
        deadline or a scheduled reminder.

    Args:
        content: Resolved owner data for the reminder.
        kind: Reminder rule kind that produced the delivery.
        offset_minutes: Configured before-due offset when ``kind`` is
            ``ReminderKind.BEFORE_DUE``.
        now: Current instant used as the countdown reference.

    Returns:
        str: Rendered rule such as ``За 1 час до срока`` or ``По расписанию``.

    Notes:
        - A passed deadline collapses to ``Срок наступил``.
    """
    if kind is ReminderKind.BEFORE_DUE:
        countdown = _countdown_minutes(content.due_at, now=now, offset_minutes=offset_minutes)
        if countdown == 0:
            return "Срок наступил"
        return f"За {_format_duration(countdown, accusative=True)} до срока"
    return "По расписанию"


def _countdown_minutes(
    due_at: datetime | None,
    *,
    now: datetime,
    offset_minutes: int | None,
) -> int:
    """
    Return whole minutes left until the due instant.

    Purpose:
        Render an accurate before-due countdown even when delivery runs late.

    Args:
        due_at: Task due instant when known.
        now: Current instant used as the reference point.
        offset_minutes: Configured offset used when no due instant is known.

    Returns:
        int: Remaining whole minutes, rounded up, never below zero.

    Notes:
        - A configured offset is the fallback for series reminders without a
          due instant.
    """
    if due_at is not None:
        return max(0, ceil((due_at - now).total_seconds() / 60))
    return max(0, offset_minutes or 0)


def _format_duration(total_minutes: int, *, accusative: bool = False) -> str:
    """
    Format a minute count as Russian days, hours, and minutes.

    Purpose:
        Keep the countdown natural for values from one minute to many days.

    Args:
        total_minutes: Positive number of minutes.
        accusative: Whether the duration follows ``За`` and needs the
            accusative singular minute form.

    Returns:
        str: Human-readable duration such as ``1 день 2 часа``.

    Notes:
        - Zero parts are omitted; only nonzero units are shown.
        - Only the feminine singular ``минута`` changes in the accusative.
    """
    days, remainder = divmod(total_minutes, 1440)
    hours, minutes = divmod(remainder, 60)
    parts: list[str] = []
    if days:
        parts.append(_plural(days, "день", "дня", "дней"))
    if hours:
        parts.append(_plural(hours, "час", "часа", "часов"))
    if minutes:
        one = "минуту" if accusative else "минута"
        parts.append(_plural(minutes, one, "минуты", "минут"))
    return " ".join(parts)


def _plural(value: int, one: str, few: str, many: str) -> str:
    """
    Attach the correct Russian plural form to a number.

    Purpose:
        Render durations without awkward forms like ``2 день``.

    Args:
        value: Nonzero quantity.
        one: Form for 1, 21, 31, and similar.
        few: Form for 2-4, 22-24, and similar.
        many: Form for 0, 5-20, and similar.

    Returns:
        str: Quantity followed by the selected form.
    """
    if 11 <= value % 100 <= 14:
        form = many
    elif value % 10 == 1:
        form = one
    elif 2 <= value % 10 <= 4:
        form = few
    else:
        form = many
    return f"{value} {form}"


def _format_due(due_at: datetime, *, now: datetime, timezone_name: str | None) -> str:
    """
    Format a due instant as a relative Russian date and time.

    Purpose:
        Show ``сегодня``/``завтра`` when useful and a day with month otherwise.

    Args:
        due_at: Timezone-aware due instant.
        now: Current instant used for relative day labels.
        timezone_name: IANA timezone for rendering. Falls back to UTC when
            empty.

    Returns:
        str: Rendered date such as ``завтра, 18:00``.

    Notes:
        - The year is appended only when it differs from the current year.
    """
    tzinfo = ZoneInfo(timezone_name) if timezone_name else UTC
    local_due = due_at.astimezone(tzinfo)
    local_now = now.astimezone(tzinfo)
    days_ahead = (local_due.date() - local_now.date()).days
    if days_ahead == 0:
        label = "сегодня"
    elif days_ahead == 1:
        label = "завтра"
    elif days_ahead == -1:
        label = "вчера"
    else:
        label = f"{local_due.day} {_MONTHS[local_due.month - 1]}"
        if local_due.year != local_now.year:
            label = f"{label} {local_due.year}"
    return f"{label}, {local_due:%H:%M}"
