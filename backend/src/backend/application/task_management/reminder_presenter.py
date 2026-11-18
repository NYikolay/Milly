"""Presentation helpers rendering reminder text for delivery."""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from backend.domain.enums import Priority
from backend.domain.task_management.models import ReminderContent

_PRIORITY_DISPLAYS: dict[str, str] = {
    Priority.URGENT_IMPORTANT.value: "Срочные и важные",
    Priority.IMPORTANT_NOT_URGENT.value: "Важные, но не срочные",
    Priority.URGENT_NOT_IMPORTANT.value: "Срочные, но не важные",
}
_VISIBLE_LABELS = 3
_HASHTAG_SEPARATOR = re.compile(r"\W+", flags=re.UNICODE)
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
    now: datetime,
    timezone_name: str | None,
) -> str:
    """
    Render a reminder as a formatted Telegram HTML message.

    Purpose:
        Deliver a friendly reminder through ``sendMessage`` with clickable
        hashtags for the labels and project, followed by the task title, due
        time, project, and priority.

    Args:
        content: Resolved owner data for the reminder.
        now: Current instant used for relative day labels.
        timezone_name: IANA timezone used to render the due instant. Falls back
            to UTC when empty.

    Returns:
        str: Telegram HTML text grouped into blocks separated by blank lines.

    Notes:
        - The hashtag block is omitted when neither labels nor a project exist.
        - At most three labels are listed; the remaining count is appended as
          ``+N``.
        - Labels and the project become lowercase unique hashtags; spaces and
          punctuation are collapsed into underscores.
        - Project, due date, and priority are omitted when absent.
        - The default priority is omitted.
        - Every user-provided string is HTML-escaped before interpolation.
        - Callers pass the user's current profile timezone so the due line
          matches the Mini App.
    """
    blocks: list[str] = []
    hashtags = _format_hashtags(content)
    if hashtags:
        blocks.append(hashtags)
    blocks.append("⏰ <b>Напоминание о задаче</b>")
    title = html.escape(content.title, quote=False)
    summary = [f"📝 <b>{title}</b>"]
    if content.due_at is not None:
        due = _format_due(
            content.due_at,
            now=now,
            timezone_name=timezone_name,
        )
        summary.append(f"📅 Срок: {due}")
    blocks.append("\n".join(summary))
    meta: list[str] = []
    if content.project_name:
        project = html.escape(content.project_name, quote=False)
        meta.append(f"📁 Проект: {project}")
    priority = _PRIORITY_DISPLAYS.get(content.priority)
    if priority is not None:
        meta.append(f"⭐️ Приоритет: {html.escape(priority, quote=False)}")
    if meta:
        blocks.append("\n".join(meta))
    blocks.append("✅ Откройте Milly, чтобы отметить задачу выполненной.")
    return "\n\n\n".join(blocks)


def _format_hashtags(content: ReminderContent) -> str:
    """
    Render labels and the project as one line of unique Telegram hashtags.

    Purpose:
        Put the task's labels and project into clickable hashtags at the top of
        the reminder.

    Args:
        content: Resolved owner data for the reminder.

    Returns:
        str: Space-separated hashtags, optionally followed by ``+N`` for labels
            beyond the visible limit, or an empty string when none exist.

    Notes:
        - Labels keep their order and the project hashtag follows them.
        - Duplicate hashtags are collapsed case-insensitively.
        - Only the first three labels are rendered; the rest become ``+N``.
    """
    visible = list(content.labels[:_VISIBLE_LABELS])
    candidates = [label.name for label in visible]
    if content.project_name:
        candidates.append(content.project_name)
    tags: list[str] = []
    seen: set[str] = set()
    for name in candidates:
        tag = _hashtag(name)
        if tag is None or tag in seen:
            continue
        seen.add(tag)
        tags.append(tag)
    if not tags:
        return ""
    remaining = len(content.labels) - len(visible)
    if remaining:
        tags.append(f"+{remaining}")
    return " ".join(tags)


def _hashtag(name: str) -> str | None:
    """
    Normalize a label or project name into a Telegram hashtag.

    Purpose:
        Keep hashtags valid and clickable regardless of spaces, punctuation, or
        an existing leading ``#``.

    Args:
        name: Raw label or project name.

    Returns:
        str | None: Lowercase ``#``-prefixed token, or ``None`` when the name
            has no letters, digits, or underscores.

    Notes:
        - Runs of non-word characters become a single underscore.
        - Leading and trailing underscores are removed.
    """
    token = _HASHTAG_SEPARATOR.sub("_", name.strip().removeprefix("#")).strip("_").lower()
    return f"#{token}" if token else None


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
