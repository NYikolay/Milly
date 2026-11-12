"""Presentation helpers rendering and packaging reminder widgets for delivery."""

from __future__ import annotations

import html
import json
import re
from datetime import UTC, datetime
from functools import lru_cache
from math import ceil
from pathlib import Path
from zoneinfo import ZoneInfo

from backend.domain.enums import Priority, ReminderKind
from backend.domain.task_management.models import ReminderContent

_DEFAULT_COLOR = "#007AFF"
_WIDGET_MIN_BOT_API_VERSION = (9, 6)
_BOT_API_VERSION_PATTERN = re.compile(r"(\d+)(?:\.(\d+))?(?:\.\d+)*")
_PRIORITY_DISPLAYS: dict[str, tuple[str, str]] = {
    Priority.URGENT_IMPORTANT.value: ("Срочные и важные", "#FF3B30"),
    Priority.IMPORTANT_NOT_URGENT.value: ("Важные, но не срочные", "#FFCC00"),
    Priority.URGENT_NOT_IMPORTANT.value: ("Срочные, но не важные", "#FF9500"),
}
_VISIBLE_LABELS = 3
_WIDGET_REVISION = 1
_STATE_LIMIT = 1024
_WIDGET_PATH = Path("static") / "reminder-widget.html"
_ICONS_PATH = Path("static") / "icons" / "projects-icons"
_PROJECT_ICON_PLACEHOLDER = "<!--MILLY_PROJECT_ICON-->"
_SVG_COLOR_PATTERN = re.compile(r'(fill|stroke)="(#[0-9a-fA-F]{3,8})"')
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


@lru_cache(maxsize=1)
def load_reminder_widget_html() -> str:
    """
    Load the static Bot API widget document from the project root.

    Purpose:
        Send one immutable HTML template while reminder-specific data travels
        in the widget state.

    Returns:
        str: Complete HTML document from ``static/reminder-widget.html`` relative
            to the process working directory.

    Raises:
        FileNotFoundError: If the widget template is missing.

    Notes:
        - The document is read once and cached for the process lifetime.
        - The template contains no network calls and renders its state through
          ``window.TelegramWidget``.
    """
    return _WIDGET_PATH.read_text(encoding="utf-8")


def render_reminder_widget_html(project_icon: str | None) -> str:
    """
    Render the static widget with the selected project icon inlined.

    Purpose:
        Give Telegram a self-contained immutable widget document; the sandbox
        has no network access and cannot load ``static/icons`` at runtime.

    Args:
        project_icon: Icon key stored on the project row, or ``None``.

    Returns:
        str: The static template with the matching icon inserted into the
            project badge, or the unchanged template for missing or unknown
            icon keys.

    Notes:
        - Only files present in ``static/icons/projects-icons`` are eligible;
          the database value is never used as a filesystem path.
        - The selected icon is compacted to keep the document inside the Bot
          API size limits.
    """
    html = load_reminder_widget_html()
    icon = _project_icons().get(project_icon or "")
    if icon is None:
        return html
    return html.replace(_PROJECT_ICON_PLACEHOLDER, icon, 1)


def supports_widget(bot_api_version: str | None) -> bool:
    """
    Decide whether a Telegram client can render reminder widgets.

    Purpose:
        Gate widget delivery on the Bot API version reported by the client and
        fall back to text for older, missing, or malformed values.

    Args:
        bot_api_version: Client-reported Bot API version, or ``None``.

    Returns:
        bool: ``True`` when the version is numerically at least ``9.6``.

    Notes:
        - Comparison uses ``(major, minor)`` tuples, so ``9.10`` is newer than
          ``9.6``.
        - Patch and extra numeric components are ignored.
        - Surrounding whitespace is ignored; non-numeric suffixes invalidate the
          version.
    """
    if bot_api_version is None:
        return False
    match = _BOT_API_VERSION_PATTERN.fullmatch(bot_api_version.strip())
    if match is None:
        return False
    major = int(match.group(1))
    minor = int(match.group(2) or 0)
    return (major, minor) >= _WIDGET_MIN_BOT_API_VERSION


def render_reminder_text(
    content: ReminderContent,
    *,
    kind: ReminderKind,
    offset_minutes: int | None,
    now: datetime,
    timezone_name: str | None,
) -> str:
    """
    Render the text fallback for clients without widget support.

    Purpose:
        Deliver a friendly reminder through ``sendMessage`` with the same task
        details shown by the widget.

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
        lines.append(f"⭐ Приоритет: {html.escape(priority[0], quote=False)}")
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


@lru_cache(maxsize=1)
def _project_icons() -> dict[str, str]:
    """
    Load and compact bundled project icons keyed by filename stem.

    Purpose:
        Build the whitelist of icon keys accepted from project rows.

    Returns:
        dict[str, str]: Compact inline SVG per bundled icon name.

    Notes:
        - A missing icon directory yields an empty mapping so delivery keeps
          the default folder icon.
        - The files are read once for the process lifetime.
    """
    if not _ICONS_PATH.is_dir():
        return {}
    icons: dict[str, str] = {}
    for path in sorted(_ICONS_PATH.glob("*.svg")):
        compact = _compact_project_icon(path.read_text(encoding="utf-8"))
        if compact:
            icons[path.stem] = compact
    return icons


def _compact_project_icon(svg: str) -> str:
    """
    Reduce a bundled SVG to the markup needed inside the widget badge.

    Purpose:
        Fit one icon inside the widget compressed-size limit and inherit the
        badge foreground color.

    Args:
        svg: Full SVG document read from the project icon directory.

    Returns:
        str: Compact SVG markup, or an empty string when the document has no
            ``<svg>`` root.

    Notes:
        - Root width, height, class, and namespace are dropped because CSS
          sizes the badge icon.
        - Hard-coded fill and stroke colors become ``currentColor``.
    """
    match = re.search(r"<svg\b([^>]*)>(.*)</svg>", svg, flags=re.DOTALL)
    if match is None:
        return ""
    attributes, body = match.groups()
    view_box = _svg_attribute(attributes, "viewBox") or "0 0 24 24"
    fill = _svg_attribute(attributes, "fill") or "currentColor"
    if fill.startswith("#"):
        fill = "currentColor"
    body = re.sub(r'\sclass="[^"]*"', "", body)
    body = re.sub(r'\sxmlns="[^"]*"', "", body)
    body = _SVG_COLOR_PATTERN.sub(r'\1="currentColor"', body)
    return f'<svg viewBox="{view_box}" fill="{fill}">{body}</svg>'


def _svg_attribute(attributes: str, name: str) -> str | None:
    """
    Read one attribute from an SVG opening tag.

    Purpose:
        Preserve the view box and root fill without adding an XML dependency.

    Args:
        attributes: Raw attribute text from the ``<svg>`` opening tag.
        name: Attribute name to read.

    Returns:
        str | None: Attribute value, or ``None`` when absent.
    """
    match = re.search(rf'{re.escape(name)}="([^"]+)"', attributes)
    return match.group(1) if match is not None else None


def build_reminder_widget_state(
    content: ReminderContent,
    *,
    kind: ReminderKind,
    offset_minutes: int | None,
    now: datetime,
    timezone_name: str | None,
) -> str:
    """
    Build the JSON state consumed by the static reminder widget.

    Purpose:
        Encode the task title, project display data, labels, priority, due
        label, reminder rule, and status for delivery through the Bot API
        widget state.

    Args:
        content: Resolved owner data for the reminder.
        kind: Reminder rule kind that produced the delivery.
        offset_minutes: Configured before-due offset when ``kind`` is
            ``ReminderKind.BEFORE_DUE``.
        now: Current instant used for relative day labels and countdowns.
        timezone_name: IANA timezone used to render the due instant. Falls back
            to UTC when empty.

    Returns:
        str: Compact UTF-8 JSON state for the reminder widget.

    Notes:
        - The Bot API caps widget state at 1024 bytes; oversized titles,
          project names, and label names are truncated with an ellipsis to fit.
        - At most three labels are sent; the remaining count goes to
          ``labels_more``.
        - The default priority is omitted from the state.
        - The widget is read-only, so the revision is always 1.
        - User text is JSON-encoded and rendered through ``textContent``, so it
          is never interpreted as HTML.
    """
    due = (
        f"Срок {_format_due(content.due_at, now=now, timezone_name=timezone_name)}"
        if content.due_at is not None
        else ""
    )
    state: dict[str, object] = {
        "rev": _WIDGET_REVISION,
        "title": content.title,
        "project": content.project_name or "",
        "color": content.project_color or _DEFAULT_COLOR,
        "due": due,
        "rule": _format_rule(
            content,
            kind=kind,
            offset_minutes=offset_minutes,
            now=now,
        ),
        "status": "pending",
    }
    labels = list(content.labels)
    if labels:
        state["labels"] = [
            {"name": label.name, "color": label.color or _DEFAULT_COLOR}
            for label in labels[:_VISIBLE_LABELS]
        ]
        state["labels_more"] = max(0, len(labels) - _VISIBLE_LABELS)
    priority = _PRIORITY_DISPLAYS.get(content.priority)
    if priority is not None:
        state["priority"] = {"name": priority[0], "color": priority[1]}
    return _serialize_state(state)


def _serialize_state(state: dict[str, object]) -> str:
    """
    Serialize widget state and keep it within the Bot API byte limit.

    Purpose:
        Avoid Telegram rejecting a reminder when multi-byte titles, project
        names, or labels push the JSON state over 1024 bytes.

    Args:
        state: Widget state values with mutable title, project, and label names.

    Returns:
        str: Compact UTF-8 JSON state no longer than 1024 bytes when title,
            project, and label names are the only variable-length fields.

    Notes:
        - The longest variable-length string is shortened first.
        - A label that cannot shrink further is dropped and counted in
          ``labels_more``.
        - Truncated text always ends with an ellipsis.
    """
    text = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
    while len(text.encode("utf-8")) > _STATE_LIMIT:
        if not _shrink_state(state):
            break
        text = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
    return text


def _shrink_state(state: dict[str, object]) -> bool:
    """
    Shorten the longest mutable state field by one truncation step.

    Purpose:
        Bring the serialized widget state under the Bot API limit while
        preferring to preserve the task title and project.

    Args:
        state: Widget state mutated in place.

    Returns:
        bool: ``True`` when a field changed, ``False`` when nothing can shrink.

    Notes:
        - Labels are removed only after their names are too short to truncate.
        - A removed label increments ``labels_more``.
    """
    candidates: list[tuple[int, str, int | None]] = []
    for key in ("title", "project"):
        value = state.get(key)
        if isinstance(value, str) and value:
            candidates.append((len(value.encode("utf-8")), key, None))
    labels = state.get("labels")
    if isinstance(labels, list):
        for index, label in enumerate(labels):
            if isinstance(label, dict):
                name = label.get("name")
                if isinstance(name, str) and name:
                    candidates.append((len(name.encode("utf-8")), "labels", index))
    if not candidates:
        return False

    _, key, label_index = max(candidates)
    if key == "labels":
        if not isinstance(labels, list) or label_index is None:
            return False
        label = labels[label_index]
        if not isinstance(label, dict):
            return False
        name = label.get("name")
        if not isinstance(name, str):
            return False
        shrunk = _shrink_text(name)
        if shrunk:
            label["name"] = shrunk
        else:
            labels.pop(index)
            more = state.get("labels_more", 0)
            state["labels_more"] = (more if isinstance(more, int) else 0) + 1
            if not labels:
                state.pop("labels", None)
                state.pop("labels_more", None)
        return True

    value = state[key]
    if not isinstance(value, str):
        return False
    state[key] = _shrink_text(value)
    return True


def _shrink_text(value: str) -> str:
    """
    Shorten a display string while keeping a trailing ellipsis.

    Purpose:
        Free enough state bytes without splitting a UTF-8 character.

    Args:
        value: Current display text.

    Returns:
        str: Text without its last two characters plus an ellipsis, or an empty
            string when two or fewer characters remain.
    """
    if len(value) <= 2:
        return ""
    return value[:-2].rstrip() + "…"


def _format_rule(
    content: ReminderContent,
    *,
    kind: ReminderKind,
    offset_minutes: int | None,
    now: datetime,
) -> str:
    """
    Format the reminder rule shown under the widget heading.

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
