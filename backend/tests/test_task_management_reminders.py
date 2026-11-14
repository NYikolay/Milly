from __future__ import annotations

import json
import zlib
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any, cast

import pytest

from backend.application.task_management.occurrence_materializer import (
    OccurrenceMaterializer,
)
from backend.application.task_management.project_reminders import ProjectReminderService
from backend.application.task_management.reminder_presenter import (
    build_reminder_widget_state,
    load_reminder_widget_html,
    render_reminder_text,
    render_reminder_widget_html,
    supports_widget,
)
from backend.application.task_management.reminders import (
    ReminderDispatcher,
    build_instance_reminder,
)
from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_mutations import TaskMutationService
from backend.application.task_management.task_references import TaskReferences
from backend.application.task_management.tasks import TaskService
from backend.domain.entities import Task, TaskReminder
from backend.domain.enums import EditScope, Priority, ReminderKind, RepeatPeriod
from backend.domain.task_management.models import (
    ReminderContent,
    ReminderInput,
    ReminderLabel,
    RepeatRule,
)
from backend.domain.task_management.policies import next_reminder_slot
from tests.logging_helpers import LogRecorder
from tests.task_management_fakes import (
    FakeSender,
    FakeTaskManagementRepository,
    fixed_now,
    make_delivery,
    make_label,
    make_project,
    make_reminder,
    make_series,
    make_task,
)

USER_ID = 7
TELEGRAM_ID = 7007


class RecordingUnitOfWork:
    """Unit-of-work double that records transaction calls."""

    def __init__(self, events: list[str] | None = None) -> None:
        """
        Initialize an empty call log and an optional shared event log.

        Args:
            events: Shared ordered event log that receives transaction calls.
        """
        self.calls: list[str] = []
        self._events = events

    async def flush(self) -> None:
        """Record a flush request."""
        self._record("flush")

    async def commit(self) -> None:
        """Record a commit request."""
        self._record("commit")

    async def rollback(self) -> None:
        """Record a rollback request."""
        self._record("rollback")

    def _record(self, call: str) -> None:
        """Append a transaction call to the local and optional shared logs."""
        self.calls.append(call)
        if self._events is not None:
            self._events.append(f"uow.{call}")


class EventRecordingRepository(FakeTaskManagementRepository):
    """Fake repository that records dispatcher operations in a shared log."""

    def __init__(self, events: list[str]) -> None:
        """Initialize the fake and store the shared event log."""
        super().__init__()
        self.dispatch_events = events

    async def claim_due_reminder(
        self,
        reminder_id: int,
        now: datetime,
    ) -> TaskReminder | None:
        """Record a claim and delegate to the fake."""
        self.dispatch_events.append("claim")
        return cast(TaskReminder | None, await super().claim_due_reminder(reminder_id, now))

    async def mark_delivery_sending(self, delivery: Any, now: datetime) -> None:
        """Record a sending claim and delegate to the fake."""
        self.dispatch_events.append("mark_sending")
        await super().mark_delivery_sending(delivery, now)

    async def mark_delivery_sent(
        self,
        delivery: Any,
        sent_at: datetime,
        telegram_message_id: int | None,
    ) -> None:
        """Record a sent mark and delegate to the fake."""
        self.dispatch_events.append("mark_sent")
        await super().mark_delivery_sent(delivery, sent_at, telegram_message_id)

    async def update_reminder_next_run_at(
        self,
        reminder: TaskReminder,
        next_run_at: datetime | None,
    ) -> None:
        """Record a slot update and delegate to the fake."""
        self.dispatch_events.append("update_slot")
        await super().update_reminder_next_run_at(reminder, next_run_at)


class EventRecordingSender(FakeSender):
    """Sender double that records sends in a shared event log."""

    def __init__(
        self,
        events: list[str],
        *,
        message_id: int | None = 1,
        error: Exception | None = None,
    ) -> None:
        """Initialize the sender double and store the shared event log."""
        super().__init__(message_id=message_id, error=error)
        self._events = events

    async def send_widget(self, chat_id: int, *, html: str, chat_data: str) -> int | None:
        """Record a widget send and delegate to the fake sender."""
        self._events.append("send")
        return await super().send_widget(chat_id, html=html, chat_data=chat_data)

    async def send_text(self, chat_id: int, *, text: str) -> int | None:
        """Record a text send and delegate to the fake sender."""
        self._events.append("send")
        return await super().send_text(chat_id, text=text)


def make_dispatcher(
    repository: FakeTaskManagementRepository,
    sender: FakeSender,
) -> ReminderDispatcher:
    """Build a reminder dispatcher with the fixed clock."""
    return ReminderDispatcher(
        repository,
        repository,
        repository,
        repository,
        repository,
        repository,
        repository,
        sender,
        clock=fixed_now,
    )


def seed_telegram(
    repository: FakeTaskManagementRepository,
    *,
    bot_api_version: str | None = "10.4",
) -> None:
    """Link a distinct Telegram chat identifier and client version to the test user."""
    repository.telegram_ids[USER_ID] = TELEGRAM_ID
    repository.bot_api_versions[USER_ID] = bot_api_version


def make_scheduled_reminder(
    repository: FakeTaskManagementRepository,
) -> tuple[Task, TaskReminder]:
    """Seed a due scheduled reminder and return its task and reminder."""
    seed_telegram(repository)
    task = repository.insert_task(
        make_task(
            task_id=1,
            title="Task Title",
            due_at=fixed_now() + timedelta(days=1),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
        )
    )
    return task, reminder


def make_content(
    *,
    title: str = "Task Title",
    due_at: datetime | None = None,
    project_name: str | None = None,
    project_color: str | None = None,
    project_icon: str | None = None,
    priority: str = Priority.NEITHER.value,
    labels: tuple[ReminderLabel, ...] = (),
) -> ReminderContent:
    """Build reminder content with deterministic defaults."""
    return ReminderContent(
        title=title,
        due_at=due_at,
        project_name=project_name,
        project_color=project_color,
        project_icon=project_icon,
        priority=priority,
        labels=labels,
    )


def widget_state(
    content: ReminderContent,
    *,
    kind: ReminderKind = ReminderKind.SCHEDULED,
    offset_minutes: int | None = None,
    timezone_name: str | None = "UTC",
) -> dict[str, Any]:
    """Build and decode a reminder widget state for assertions."""
    return cast(
        dict[str, Any],
        json.loads(
            build_reminder_widget_state(
                content,
                kind=kind,
                offset_minutes=offset_minutes,
                now=fixed_now(),
                timezone_name=timezone_name,
            )
        ),
    )


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("10.4", True),
        ("10.10", True),
        ("10.4.1", True),
        ("10.04", True),
        ("10.3", True),
        ("9.6", True),
        ("9.6.1", True),
        ("9.10", True),
        ("9.5", False),
        ("9.5.9", False),
        ("8.0-beta+1", False),
        ("", False),
        (None, False),
    ],
)
def test_supports_widget_compares_numeric_bot_api_versions(
    version: str | None,
    expected: bool,
) -> None:
    """Widgets require a numeric Bot API version of at least 9.6."""
    assert supports_widget(version) is expected


def test_render_reminder_text_includes_all_available_details() -> None:
    """The fallback text carries the title, project, due date, rule, priority, and emojis."""
    content = make_content(
        title="Купить молоко",
        due_at=datetime(2026, 11, 5, 18, 0, tzinfo=UTC),
        project_name="Дом",
        priority=Priority.URGENT_IMPORTANT.value,
        labels=(ReminderLabel(name="Срочно", color="#FF3B30"),),
    )

    text = render_reminder_text(
        content,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        now=fixed_now(),
        timezone_name="UTC",
    )

    assert text == (
        "⏰ <b>Напоминание о задаче</b>\n\n"
        "📝 <b>Купить молоко</b>\n"
        "📁 Проект: Дом\n"
        "📅 Срок: завтра, 18:00\n"
        "🔔 По расписанию\n"
        "⭐ Приоритет: Срочные и важные\n"
        "🏷 Метки: Срочно\n\n"
        "✅ Откройте Milly, чтобы отметить задачу выполненной."
    )


def test_render_reminder_text_omits_missing_optional_fields() -> None:
    """A series reminder without project, due date, priority, or labels stays short."""
    text = render_reminder_text(
        make_content(title="Daily"),
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        now=fixed_now(),
        timezone_name="UTC",
    )

    assert "📁" not in text
    assert "📅" not in text
    assert "⭐" not in text
    assert "🏷" not in text
    assert "🔔 По расписанию" in text


def test_render_reminder_text_limits_labels_and_escapes_user_text() -> None:
    """Only three labels are listed and HTML characters are escaped."""
    content = make_content(
        title="<b>Купить</b> & молоко",
        labels=(
            ReminderLabel(name="<срочно>", color=None),
            ReminderLabel(name="дом", color=None),
            ReminderLabel(name="работа", color=None),
            ReminderLabel(name="личное", color=None),
        ),
    )

    text = render_reminder_text(
        content,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        now=fixed_now(),
        timezone_name="UTC",
    )

    assert "📝 <b>&lt;b&gt;Купить&lt;/b&gt; &amp; молоко</b>" in text
    assert "🏷 Метки: &lt;срочно&gt;, дом, работа и ещё 1" in text
    assert "<срочно>" not in text


def test_reminder_widget_uses_project_static_template() -> None:
    """The delivered document is the project-root static widget template."""
    template = Path("static/reminder-widget.html")
    assert template.is_file()

    html = load_reminder_widget_html()

    assert html == template.read_text(encoding="utf-8")
    assert html.startswith("<!doctype html>")
    assert 'id="widget"' in html
    assert "TelegramWidget" in html
    encoded = html.encode("utf-8")
    assert len(encoded) <= 32768
    assert len(zlib.compress(encoded, 9)) <= 4096


def test_reminder_widget_inlines_selected_project_icon() -> None:
    """A known project icon replaces the template placeholder."""
    html = render_reminder_widget_html("briefcase")

    assert "<!--MILLY_PROJECT_ICON-->" not in html
    assert 'fill="currentColor"' in html
    assert "M22 13.478" in html


def test_reminder_widget_keeps_default_icon_for_unknown_project_icon() -> None:
    """Missing or unknown project icons leave the default folder fallback."""
    template = load_reminder_widget_html()

    assert render_reminder_widget_html(None) == template
    assert render_reminder_widget_html("not-a-project-icon") == template
    assert render_reminder_widget_html("../briefcase") == template


@pytest.mark.parametrize(
    "icon_path",
    sorted(Path("static/icons/projects-icons").glob("*.svg")),
    ids=lambda path: path.stem,
)
def test_project_icon_widget_stays_within_telegram_limits(icon_path: Path) -> None:
    """Every bundled project icon fits the immutable widget size limits."""
    html = render_reminder_widget_html(icon_path.stem).encode("utf-8")

    assert b"<!--MILLY_PROJECT_ICON-->" not in html
    assert len(html) <= 32768
    assert len(zlib.compress(html, 9)) <= 4096


def test_project_icon_uses_current_color() -> None:
    """Hard-coded icon colors are replaced so the icon contrasts with the badge."""
    html = render_reminder_widget_html("cake")

    assert 'fill="#000000"' not in html
    assert 'fill="currentColor"' in html


def test_reminder_widget_state_renders_scheduled_task() -> None:
    """A scheduled reminder encodes task, project, color, due, rule, and status."""
    content = make_content(
        title="Купить молоко",
        due_at=datetime(2026, 11, 5, 18, 0, tzinfo=UTC),
        project_name="Дом",
        project_color="#0A84FF",
    )

    state = widget_state(content)

    assert state == {
        "rev": 1,
        "title": "Купить молоко",
        "project": "Дом",
        "color": "#0A84FF",
        "due": "Срок завтра, 18:00",
        "rule": "По расписанию",
        "status": "pending",
    }


def test_reminder_widget_state_formats_due_in_reminder_timezone() -> None:
    """The due label is rendered in the reminder timezone, not UTC."""
    content = make_content(due_at=datetime(2026, 11, 4, 18, 0, tzinfo=UTC))

    state = widget_state(content, timezone_name="Europe/Moscow")

    assert state["due"] == "Срок сегодня, 21:00"


def test_reminder_widget_state_formats_far_due_date_with_month() -> None:
    """A due date beyond tomorrow uses the day and month name."""
    content = make_content(due_at=datetime(2026, 12, 15, 10, 30, tzinfo=UTC))

    state = widget_state(content)

    assert state["due"] == "Срок 15 декабря, 10:30"


def test_reminder_widget_state_omits_missing_optional_fields() -> None:
    """A series reminder without a due instant or project leaves those rows empty."""
    content = make_content(title="Daily", due_at=None)

    state = widget_state(content)

    assert state["due"] == ""
    assert state["project"] == ""
    assert state["color"] == "#007AFF"
    assert state["rule"] == "По расписанию"


def test_reminder_widget_state_renders_labels_and_priority() -> None:
    """Assigned labels and a non-default priority reach the widget state."""
    content = make_content(
        labels=(
            ReminderLabel(name="Работа", color="#FF3B30"),
            ReminderLabel(name="Дом", color="#34C759"),
        ),
        priority=Priority.URGENT_IMPORTANT.value,
    )

    state = widget_state(content)

    assert state["labels"] == [
        {"name": "Работа", "color": "#FF3B30"},
        {"name": "Дом", "color": "#34C759"},
    ]
    assert state["labels_more"] == 0
    assert state["priority"] == {
        "name": "Срочные и важные",
        "color": "#FF3B30",
    }


def test_reminder_widget_state_limits_labels_to_three() -> None:
    """Only three label names are sent while the rest are counted."""
    labels = tuple(ReminderLabel(name=f"Метка {index}", color="#007AFF") for index in range(1, 6))

    state = widget_state(make_content(labels=labels))

    assert [label["name"] for label in state["labels"]] == [
        "Метка 1",
        "Метка 2",
        "Метка 3",
    ]
    assert state["labels_more"] == 2


def test_reminder_widget_state_fits_bot_api_limit_with_labels() -> None:
    """Oversized multi-byte labels are shrunk or dropped to fit the state limit."""
    content = make_content(
        title="😀" * 120,
        due_at=datetime(2026, 11, 5, 12, 0, tzinfo=UTC),
        project_name="😀" * 120,
        project_color="#0A84FF",
        priority=Priority.URGENT_IMPORTANT.value,
        labels=tuple(ReminderLabel(name="😀" * 60, color="#FF3B30") for _ in range(5)),
    )

    state = build_reminder_widget_state(
        content,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        now=fixed_now(),
        timezone_name="UTC",
    )

    decoded = json.loads(state)
    assert len(state.encode("utf-8")) <= 1024
    assert decoded["labels_more"] >= 2


@pytest.mark.parametrize(
    ("offset_minutes", "expected"),
    [
        (1, "За 1 минуту до срока"),
        (2, "За 2 минуты до срока"),
        (5, "За 5 минут до срока"),
        (30, "За 30 минут до срока"),
        (60, "За 1 час до срока"),
        (90, "За 1 час 30 минут до срока"),
        (120, "За 2 часа до срока"),
        (1440, "За 1 день до срока"),
        (2880, "За 2 дня до срока"),
        (7200, "За 5 дней до срока"),
    ],
)
def test_reminder_widget_state_before_due_shows_remaining_time(
    offset_minutes: int,
    expected: str,
) -> None:
    """A before-due reminder shows the remaining time with Russian plurals."""
    content = make_content(due_at=fixed_now() + timedelta(minutes=offset_minutes))

    state = widget_state(
        content,
        kind=ReminderKind.BEFORE_DUE,
        offset_minutes=offset_minutes,
    )

    assert state["rule"] == expected


def test_reminder_widget_state_before_due_marks_passed_deadline() -> None:
    """A before-due reminder sent after the deadline says the deadline passed."""
    content = make_content(due_at=fixed_now() - timedelta(minutes=5))

    state = widget_state(
        content,
        kind=ReminderKind.BEFORE_DUE,
        offset_minutes=30,
    )

    assert state["rule"] == "Срок наступил"


def test_reminder_widget_state_preserves_user_text() -> None:
    """User text is carried as data and never interpreted as widget markup."""
    content = make_content(title="<b>Важно</b> & срочно", project_name="R&D")

    state = widget_state(content)

    assert state["title"] == "<b>Важно</b> & срочно"
    assert state["project"] == "R&D"


def test_reminder_widget_state_fits_bot_api_limit() -> None:
    """Oversized multi-byte state is truncated to the Bot API widget limit."""
    content = make_content(
        title="😀" * 120,
        due_at=datetime(2026, 11, 5, 12, 0, tzinfo=UTC),
        project_name="😀" * 120,
        project_color="#0A84FF",
    )

    state = build_reminder_widget_state(
        content,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        now=fixed_now(),
        timezone_name="UTC",
    )

    decoded = json.loads(state)
    assert len(state.encode("utf-8")) <= 1024
    assert decoded["title"].endswith("…")
    assert decoded["project"].endswith("…")


async def test_dispatch_renders_task_details_in_widget_state() -> None:
    """The dispatcher renders the task title, project, color, and due date."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    project = repository.insert_project(make_project(project_id=1, name="Дом"))
    task = repository.insert_task(
        make_task(
            task_id=1,
            project_id=project.id,
            title="Купить молоко",
            description="Взять 2 литра",
            priority=Priority.URGENT_IMPORTANT.value,
            due_at=datetime(2026, 11, 5, 18, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    assert sender.calls[0][0] == TELEGRAM_ID
    state = sender.states[0]
    assert state["title"] == "Купить молоко"
    assert state["project"] == "Дом"
    assert state["color"] == "#000000"
    assert state["due"] == "Срок завтра, 18:00"
    assert state["rule"] == "По расписанию"


async def test_dispatch_renders_task_labels_and_priority_in_widget_state() -> None:
    """Assigned task labels and priority reach the delivered widget state."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    project = repository.insert_project(make_project(project_id=1, name="Дом"))
    label = repository.insert_label(make_label(label_id=1, name="Срочно"))
    task = repository.insert_task(
        make_task(
            task_id=1,
            project_id=project.id,
            title="Купить молоко",
            priority=Priority.URGENT_IMPORTANT.value,
            due_at=datetime(2026, 11, 5, 18, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    repository.task_labels.add((task.id, label.id))
    repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    state = sender.states[0]
    assert state["labels"] == [{"name": "Срочно", "color": "#000000"}]
    assert state["labels_more"] == 0
    assert state["priority"] == {
        "name": "Срочные и важные",
        "color": "#FF3B30",
    }


async def test_dispatch_renders_series_labels_and_priority_in_widget_state() -> None:
    """Assigned series labels and priority reach the delivered widget state."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    label = repository.insert_label(make_label(label_id=1, name="Дом"))
    series = repository.insert_series(
        make_series(
            series_id=1,
            title="Полить цветы",
            priority=Priority.IMPORTANT_NOT_URGENT.value,
            time_of_day=time(9, 0),
            starts_on=fixed_now().date(),
            reminders_enabled=True,
        )
    )
    repository.series_labels.add((series.id, label.id))
    repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            series_id=series.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    state = sender.states[0]
    assert state["labels"] == [{"name": "Дом", "color": "#000000"}]
    assert state["priority"] == {
        "name": "Важные, но не срочные",
        "color": "#FFCC00",
    }


async def test_dispatch_inlines_project_icon_into_widget_html() -> None:
    """The delivered HTML carries the icon selected by the project row."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    project = repository.insert_project(make_project(project_id=1, name="Дом", icon="briefcase"))
    task = repository.insert_task(
        make_task(
            task_id=1,
            project_id=project.id,
            title="Купить молоко",
            due_at=datetime(2026, 11, 5, 18, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    html = sender.widget_calls[0][1]
    assert "<!--MILLY_PROJECT_ICON-->" not in html
    assert "M22 13.478" in html


async def test_dispatch_sends_packaged_widget_with_state() -> None:
    """A due reminder is sent as the packaged widget with encoded state."""
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    chat_id, html, chat_data = sender.widget_calls[0]
    assert chat_id == TELEGRAM_ID
    assert html == load_reminder_widget_html()
    state = json.loads(chat_data)
    assert state["title"] == "Task Title"
    assert state["due"] == "Срок завтра, 12:00"
    assert state["rule"] == "По расписанию"


async def test_dispatch_sends_text_for_old_bot_api() -> None:
    """A client below Bot API 9.6 receives text instead of a widget."""
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)
    repository.bot_api_versions[USER_ID] = "9.5"
    sender = FakeSender(message_id=55)
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    assert sender.widget_calls == []
    chat_id, text = sender.text_calls[0]
    assert chat_id == TELEGRAM_ID
    assert "📝 <b>Task Title</b>" in text
    assert repository.deliveries[1].status == "sent"
    assert repository.deliveries[1].telegram_message_id == 55


async def test_dispatch_sends_text_for_missing_bot_api_version() -> None:
    """A null stored version falls back to text."""
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)
    repository.bot_api_versions.clear()
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    assert sender.widget_calls == []
    assert len(sender.text_calls) == 1


async def test_dispatch_sends_text_for_invalid_bot_api_version() -> None:
    """A non-numeric client version falls back to text."""
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)
    repository.bot_api_versions[USER_ID] = "8.0-beta+1"
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    assert sender.widget_calls == []
    assert len(sender.text_calls) == 1


async def test_dispatch_renders_series_reminder_without_due_line() -> None:
    """A series reminder without a due instant leaves the due and project rows empty."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    series = repository.insert_series(
        make_series(
            series_id=1,
            title="Daily",
            time_of_day=time(9, 0),
            starts_on=fixed_now().date(),
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            series_id=series.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    state = sender.states[0]
    assert state["title"] == "Daily"
    assert state["due"] == ""
    assert state["project"] == ""
    assert state["color"] == "#007AFF"
    assert state["rule"] == "По расписанию"


def test_next_reminder_slot_jumps_over_many_intervals() -> None:
    """Advance a long-stale scheduled reminder without stepping interval by interval."""
    reminder = make_reminder(
        reminder_id=1,
        task_id=1,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        interval_days=1,
        time_of_day=time(9, 0),
        timezone="UTC",
    )
    result = next_reminder_slot(
        reminder,
        current=datetime(2025, 1, 1, 9, 0, tzinfo=UTC),
        now=datetime(2100, 12, 1, tzinfo=UTC),
    )
    assert result is not None
    assert result > datetime(2100, 12, 1, tzinfo=UTC)


def test_next_reminder_slot_returns_the_first_slot_after_current() -> None:
    """Do not skip an interval that is still ahead of the current instant."""
    reminder = make_reminder(
        reminder_id=1,
        task_id=1,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        interval_days=1,
        time_of_day=time(9, 0),
        timezone="UTC",
    )
    result = next_reminder_slot(
        reminder,
        current=datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
        now=datetime(2026, 11, 5, 8, 0, tzinfo=UTC),
    )
    assert result == datetime(2026, 11, 5, 9, 0, tzinfo=UTC)


async def test_dispatch_creates_keyed_delivery_sends_and_advances_slot() -> None:
    """A due reminder creates one delivery, sends text, and advances the slot."""
    repository = FakeTaskManagementRepository()
    task, reminder = make_scheduled_reminder(repository)
    sender = FakeSender(message_id=321)
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    assert [state["title"] for state in sender.states] == ["Task Title"]
    assert USER_ID != TELEGRAM_ID
    delivery = repository.deliveries[1]
    assert (delivery.reminder_id, delivery.scheduled_for) == (
        reminder.id,
        datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
    )
    assert delivery.status == "sent"
    assert delivery.sent_at == fixed_now()
    assert delivery.telegram_message_id == 321
    assert delivery.locked_at is None
    assert reminder.next_run_at == datetime(2026, 11, 5, 9, 0, tzinfo=UTC)
    assert repository.commits >= 1


async def test_dispatch_due_passes_batch_limit() -> None:
    """Dispatch asks the repository for at most one bounded batch."""
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    await dispatcher.dispatch_due()

    assert repository.due_reminder_limits == [100]


async def test_dispatch_due_stops_at_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    """A run that reaches the soft deadline leaves every reminder for the next run."""
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)
    sender = FakeSender()
    ticks = iter([0.0] + [240.0] * 10)
    dispatcher = ReminderDispatcher(
        repository,
        repository,
        repository,
        repository,
        repository,
        repository,
        repository,
        sender,
        clock=fixed_now,
        monotonic=lambda: next(ticks),
    )
    recorder = LogRecorder()
    monkeypatch.setattr("backend.application.task_management.reminders.logger", recorder)

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    assert sender.calls == []
    assert repository.deliveries == {}
    _, _, summary = next(
        call for call in recorder.calls if call[1] == "task.reminder_dispatch_summary"
    )
    assert summary["timed_out"] is True


async def test_dispatch_due_finishes_in_flight_send() -> None:
    """Crossing the deadline stops the loop only after the current send completes."""
    repository = FakeTaskManagementRepository()
    _, first_reminder = make_scheduled_reminder(repository)
    second_task = repository.insert_task(
        make_task(
            task_id=2,
            title="Second",
            due_at=fixed_now() + timedelta(days=1),
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            reminder_id=2,
            task_id=second_task.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 30),
            timezone="UTC",
            next_run_at=datetime(2026, 11, 4, 9, 30, tzinfo=UTC),
        )
    )
    claims: list[int] = []
    repository.on_claim = lambda: claims.append(1)
    sender = FakeSender()
    ticks = iter([0.0, 239.9, 250.0, 250.0])
    dispatcher = ReminderDispatcher(
        repository,
        repository,
        repository,
        repository,
        repository,
        repository,
        repository,
        sender,
        clock=fixed_now,
        monotonic=lambda: next(ticks),
    )

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    assert claims == [1]
    assert [state["title"] for state in sender.states] == ["Task Title"]
    assert repository.deliveries[1].reminder_id == first_reminder.id
    assert 2 not in repository.deliveries


async def test_dispatch_skips_sent_key_and_only_advances_slot() -> None:
    """An already sent key is never sent twice."""
    repository = FakeTaskManagementRepository()
    task, reminder = make_scheduled_reminder(repository)
    existing = repository.insert_delivery(
        make_delivery(
            delivery_id=1,
            reminder_id=reminder.id,
            scheduled_for=datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
            status="sent",
            attempts=1,
        )
    )
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    assert sender.calls == []
    assert existing.status == "sent"
    assert reminder.next_run_at == datetime(2026, 11, 5, 9, 0, tzinfo=UTC)


async def test_dispatch_reactivates_cancelled_delivery() -> None:
    """A cancelled delivery for the current slot is reactivated instead of duplicated."""
    repository = FakeTaskManagementRepository()
    task, reminder = make_scheduled_reminder(repository)
    cancelled = repository.insert_delivery(
        make_delivery(
            delivery_id=1,
            reminder_id=reminder.id,
            scheduled_for=datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
            status="cancelled",
            attempts=2,
            locked_at=fixed_now(),
        )
    )
    sender = FakeSender(message_id=9)
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    assert len(repository.deliveries) == 1
    assert cancelled.status == "sent"
    assert cancelled.attempts == 1
    assert cancelled.telegram_message_id == 9


async def test_before_due_success_clears_next_run() -> None:
    """A sent before-due reminder is final and clears its slot."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    task = repository.insert_task(
        make_task(
            task_id=1,
            title="Task",
            due_at=fixed_now() + timedelta(hours=1),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            offset_minutes=30,
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    assert reminder.next_run_at is None
    assert repository.deliveries[1].status == "sent"


async def test_sender_failure_marks_pending_with_backoff_and_clears_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A retryable Telegram failure leaves a pending delivery with backoff."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    task = repository.insert_task(
        make_task(
            task_id=1,
            title="Task",
            due_at=fixed_now() + timedelta(hours=1),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            offset_minutes=30,
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    sender = FakeSender(error=RuntimeError("telegram is down"))
    dispatcher = make_dispatcher(repository, sender)
    recorder = LogRecorder()
    monkeypatch.setattr("backend.application.task_management.reminders.logger", recorder)

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    delivery = repository.deliveries[1]
    assert delivery.status == "pending"
    assert delivery.attempts == 1
    assert delivery.locked_at is None
    assert delivery.next_attempt_at is not None
    assert delivery.next_attempt_at > fixed_now()
    assert delivery.last_error == "RuntimeError"
    assert reminder.next_run_at == fixed_now() - timedelta(minutes=1)
    _, event, failure = next(
        call for call in recorder.calls if call[1] == "task.reminder_delivery_failed"
    )
    assert event == "task.reminder_delivery_failed"
    assert failure["reminder_id"] == reminder.id
    assert failure["attempts"] == 1
    assert failure["final"] is False
    assert failure["error_type"] == "RuntimeError"
    assert "telegram is down" not in repr(recorder.calls)


async def test_final_failure_marks_failed_and_clears_before_due_slot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The fifth failed attempt is final and clears a before-due slot."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    task = repository.insert_task(
        make_task(
            task_id=1,
            title="Task",
            due_at=fixed_now() + timedelta(hours=1),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            offset_minutes=30,
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    delivery = repository.insert_delivery(
        make_delivery(
            delivery_id=1,
            reminder_id=reminder.id,
            scheduled_for=fixed_now() - timedelta(minutes=1),
            status="pending",
            attempts=4,
        )
    )
    sender = FakeSender(error=RuntimeError("telegram is down"))
    dispatcher = make_dispatcher(repository, sender)
    recorder = LogRecorder()
    monkeypatch.setattr("backend.application.task_management.reminders.logger", recorder)

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    assert delivery.status == "failed"
    assert delivery.attempts == 5
    assert delivery.locked_at is None
    assert reminder.next_run_at is None
    level, _, failure = next(
        call for call in recorder.calls if call[1] == "task.reminder_delivery_failed"
    )
    assert level == "error"
    assert failure["final"] is True
    assert failure["attempts"] == 5


async def test_dispatch_ignores_disabled_master_toggle_and_archived_projects() -> None:
    """Archived projects and disabled master toggles produce no deliveries."""
    repository = FakeTaskManagementRepository()
    archived = repository.insert_project(make_project(project_id=1, archived_at=fixed_now()))
    repository.insert_task(
        make_task(
            task_id=1,
            project_id=archived.id,
            due_at=fixed_now() + timedelta(hours=1),
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=1,
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    repository.insert_task(
        make_task(
            task_id=2,
            title="Disabled",
            due_at=fixed_now() + timedelta(hours=1),
            reminders_enabled=False,
        )
    )
    repository.insert_reminder(
        make_reminder(
            reminder_id=2,
            task_id=2,
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    assert sender.calls == []
    assert repository.deliveries == {}


async def test_missing_telegram_profile_fails_delivery_without_sending(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A user without a Telegram profile fails the slot without calling the sender."""
    repository = FakeTaskManagementRepository()
    _, reminder = make_scheduled_reminder(repository)
    repository.telegram_ids.clear()
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)
    recorder = LogRecorder()
    monkeypatch.setattr("backend.application.task_management.reminders.logger", recorder)

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    assert sender.calls == []
    delivery = repository.deliveries[1]
    assert delivery.status == "failed"
    assert delivery.locked_at is None
    assert delivery.last_error == "Telegram profile is missing"
    assert reminder.next_run_at == datetime(2026, 11, 5, 9, 0, tzinfo=UTC)
    _, _, failure = next(
        call for call in recorder.calls if call[1] == "task.reminder_delivery_failed"
    )
    assert failure["reason"] == "telegram_profile_missing"
    assert failure["final"] is True


async def test_dispatch_logs_summary_with_failure_counters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Summarize sent, retry, and due counts at the end of a run."""
    recorder = LogRecorder()
    monkeypatch.setattr("backend.application.task_management.reminders.logger", recorder)
    repository = FakeTaskManagementRepository()
    _, reminder = make_scheduled_reminder(repository)
    sender = FakeSender(error=RuntimeError("telegram is down"))
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    _, _, summary = next(
        call for call in recorder.calls if call[1] == "task.reminder_dispatch_summary"
    )
    assert sent == 0
    assert summary["sent"] == 0
    assert summary["retry_scheduled"] == 1
    assert summary["due_count"] == 1
    assert summary["processed"] == 1
    assert summary["timed_out"] is False
    assert summary["batch_full"] is False
    assert summary["errors"] == 0


async def test_dispatch_summary_marks_full_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mark the summary when the candidate count reaches the batch size."""
    recorder = LogRecorder()
    monkeypatch.setattr("backend.application.task_management.reminders.logger", recorder)
    monkeypatch.setattr("backend.application.task_management.reminders._DISPATCH_BATCH_SIZE", 1)
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)
    dispatcher = make_dispatcher(repository, FakeSender())

    await dispatcher.dispatch_due()

    level, _, summary = next(
        call for call in recorder.calls if call[1] == "task.reminder_dispatch_summary"
    )
    assert level == "warning"
    assert summary["batch_full"] is True


async def test_unexpected_dispatch_error_logs_traceback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Log a traceback when one reminder cannot be processed."""
    recorder = LogRecorder()
    monkeypatch.setattr("backend.application.task_management.reminders.logger", recorder)
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)

    def fail_claim() -> None:
        """Raise a repository failure for the claimed reminder."""
        raise RuntimeError("database is down")

    repository.on_claim = fail_claim
    dispatcher = make_dispatcher(repository, FakeSender())

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    _, _, failure = next(
        call for call in recorder.calls if call[1] == "task.reminder_dispatch_failed"
    )
    assert failure["reminder_id"] is not None
    assert failure["error_type"] == "RuntimeError"
    assert failure["exc_info"] is True
    _, _, summary = next(
        call for call in recorder.calls if call[1] == "task.reminder_dispatch_summary"
    )
    assert summary["errors"] == 1


async def test_unexpected_failure_keeps_earlier_delivery_and_continues() -> None:
    """A later unexpected error rolls back only that reminder and keeps earlier sends."""
    repository = FakeTaskManagementRepository()
    first_task, first_reminder = make_scheduled_reminder(repository)
    second_task = repository.insert_task(
        make_task(
            task_id=2,
            title="Second",
            due_at=fixed_now() + timedelta(days=1),
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            reminder_id=2,
            task_id=second_task.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 30),
            timezone="UTC",
            next_run_at=datetime(2026, 11, 4, 9, 30, tzinfo=UTC),
        )
    )
    repository.task_errors.add(second_task.id)
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    assert [state["title"] for state in sender.states] == ["Task Title"]
    assert repository.deliveries[1].status == "sent"
    assert first_reminder.next_run_at == datetime(2026, 11, 5, 9, 0, tzinfo=UTC)
    assert repository.rollbacks == 1
    assert 2 not in repository.deliveries


async def test_archived_project_after_claim_cancels_delivery_without_sending() -> None:
    """An archive that lands between listing and claiming cancels the delivery."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project(project_id=1))
    seed_telegram(repository)
    task = repository.insert_task(
        make_task(
            task_id=1,
            project_id=project.id,
            due_at=fixed_now() + timedelta(hours=1),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            offset_minutes=30,
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    repository.on_claim = lambda: setattr(project, "archived_at", fixed_now())
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    assert sender.calls == []
    delivery = repository.deliveries[1]
    assert delivery.status == "cancelled"
    assert delivery.locked_at is None
    assert delivery.next_attempt_at is None
    assert reminder.next_run_at is None


async def test_expired_lease_is_reclaimed_and_sent() -> None:
    """A sending delivery with an expired lease can be claimed by another worker."""
    repository = FakeTaskManagementRepository()
    _, reminder = make_scheduled_reminder(repository)
    delivery = repository.insert_delivery(
        make_delivery(
            delivery_id=1,
            reminder_id=reminder.id,
            scheduled_for=datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
            status="sending",
            attempts=1,
            locked_at=fixed_now() - timedelta(minutes=6),
        )
    )
    sender = FakeSender(message_id=77)
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    assert delivery.status == "sent"
    assert delivery.attempts == 2
    assert delivery.telegram_message_id == 77


async def test_pending_delivery_with_future_retry_is_skipped() -> None:
    """A pending delivery waiting for its backoff is not sent early."""
    repository = FakeTaskManagementRepository()
    _, reminder = make_scheduled_reminder(repository)
    delivery = repository.insert_delivery(
        make_delivery(
            delivery_id=1,
            reminder_id=reminder.id,
            scheduled_for=datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
            status="pending",
            attempts=1,
            next_attempt_at=fixed_now() + timedelta(minutes=5),
        )
    )
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    assert sender.calls == []
    assert delivery.status == "pending"
    assert delivery.next_attempt_at == fixed_now() + timedelta(minutes=5)
    assert reminder.next_run_at == datetime(2026, 11, 4, 9, 0, tzinfo=UTC)


async def test_rollback_of_middle_candidate_still_processes_third() -> None:
    """A rollback for one candidate does not abort the remaining loop."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    first = repository.insert_task(
        make_task(
            task_id=1,
            title="First",
            due_at=fixed_now() + timedelta(days=1),
            reminders_enabled=True,
        )
    )
    second = repository.insert_task(
        make_task(
            task_id=2,
            title="Second",
            due_at=fixed_now() + timedelta(days=1),
            reminders_enabled=True,
        )
    )
    third = repository.insert_task(
        make_task(
            task_id=3,
            title="Third",
            due_at=fixed_now() + timedelta(days=1),
            reminders_enabled=True,
        )
    )
    for index, task in enumerate((first, second, third), start=1):
        repository.insert_reminder(
            make_reminder(
                reminder_id=index,
                task_id=task.id,
                kind=ReminderKind.SCHEDULED,
                offset_minutes=None,
                interval_days=1,
                time_of_day=time(9 + index, 0),
                timezone="UTC",
                next_run_at=datetime(2026, 11, 4, 9 + index, 0, tzinfo=UTC),
            )
        )
    repository.task_errors.add(second.id)
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 2
    assert [state["title"] for state in sender.states] == ["First", "Third"]
    assert repository.rollbacks == 1
    assert sorted(delivery.reminder_id for delivery in repository.deliveries.values()) == [1, 3]


async def test_disabled_series_toggle_cancels_instance_delivery() -> None:
    """An overdue instance reminder stops when its parent series toggle is off."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    series = repository.insert_series(
        make_series(
            series_id=1,
            time_of_day=time(9, 0),
            starts_on=fixed_now().date(),
            reminders_enabled=False,
        )
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            due_at=fixed_now() - timedelta(days=1),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=5),
        )
    )
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    assert sender.calls == []
    assert repository.deliveries[1].status == "cancelled"
    assert reminder.next_run_at is None


async def test_dispatch_commits_sending_sent_and_slot_update() -> None:
    """The dispatcher commits the sending claim, sent mark, and slot update in order."""
    events: list[str] = []
    repository = EventRecordingRepository(events)
    _, reminder = make_scheduled_reminder(repository)
    uow = RecordingUnitOfWork(events)
    sender = EventRecordingSender(events)
    dispatcher = ReminderDispatcher(
        repository,
        repository,
        repository,
        repository,
        repository,
        repository,
        uow,
        sender,
        clock=fixed_now,
    )

    await dispatcher.dispatch_due()

    assert events == [
        "claim",
        "mark_sending",
        "uow.commit",
        "send",
        "mark_sent",
        "uow.commit",
        "update_slot",
        "uow.commit",
    ]
    assert uow.calls == ["commit", "commit", "commit"]
    assert repository.deliveries[1].status == "sent"
    assert reminder.next_run_at == datetime(2026, 11, 5, 9, 0, tzinfo=UTC)


async def test_dispatch_commits_when_claimed_candidate_is_skipped() -> None:
    """The claim branch commits only when the candidate is no longer deliverable."""
    events: list[str] = []
    repository = EventRecordingRepository(events)
    _, reminder = make_scheduled_reminder(repository)
    repository.on_claim = lambda: setattr(reminder, "next_run_at", None)
    uow = RecordingUnitOfWork(events)
    sender = EventRecordingSender(events)
    dispatcher = ReminderDispatcher(
        repository,
        repository,
        repository,
        repository,
        repository,
        repository,
        uow,
        sender,
        clock=fixed_now,
    )

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    assert events == ["claim", "uow.commit"]
    assert uow.calls == ["commit"]
    assert sender.calls == []
    assert repository.deliveries == {}


async def test_sent_mark_is_committed_before_slot_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A slot update failure after sending does not cause a duplicate message."""
    repository = FakeTaskManagementRepository()
    _, reminder = make_scheduled_reminder(repository)
    original_update = repository.update_reminder_next_run_at
    calls = 0

    async def flaky_update(
        target: TaskReminder,
        next_run_at: datetime | None,
    ) -> None:
        """Fail the first slot update and accept later attempts."""
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("slot update failed")
        await original_update(target, next_run_at)

    monkeypatch.setattr(repository, "update_reminder_next_run_at", flaky_update)
    sender = FakeSender()
    dispatcher = make_dispatcher(repository, sender)

    sent = await dispatcher.dispatch_due()

    assert sent == 0
    assert [state["title"] for state in sender.states] == ["Task Title"]
    assert repository.deliveries[1].status == "sent"
    assert repository.rollbacks == 1

    resumed = await dispatcher.dispatch_due()

    assert resumed == 0
    assert len(sender.calls) == 1
    assert reminder.next_run_at == datetime(2026, 11, 5, 9, 0, tzinfo=UTC)


def test_domain_reminder_validation_uses_domain_error() -> None:
    """Domain policies do not raise the transport-level BadRequestError."""
    from backend.domain.task_management.errors import ReminderConfigurationError
    from backend.domain.task_management.models import ReminderInput
    from backend.domain.task_management.policies import validate_reminder_inputs

    with pytest.raises(ReminderConfigurationError):
        validate_reminder_inputs([ReminderInput(kind=ReminderKind.BEFORE_DUE, enabled=True)])


async def test_project_reminder_service_recomputes_slots_and_saves_once() -> None:
    """Resume recomputes task slots and retargets templates in one batch save."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project())
    series = repository.insert_series(
        make_series(
            project_id=project.id,
            time_of_day=time(9, 0),
            timezone="Asia/Tokyo",
            starts_on=date(2026, 11, 1),
        )
    )
    template = repository.insert_reminder(
        make_reminder(
            series_id=series.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now(),
        )
    )
    task = repository.insert_task(
        make_task(
            project_id=project.id,
            due_at=fixed_now() + timedelta(days=1),
            reminders_enabled=True,
        )
    )
    task_reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            offset_minutes=30,
            next_run_at=fixed_now(),
        )
    )
    service = ProjectReminderService(repository)

    await service.resume_project(USER_ID, project.id, fixed_now())

    assert task_reminder.next_run_at == task.due_at - timedelta(minutes=30)
    assert template.next_run_at is None
    assert template.timezone == "Asia/Tokyo"
    assert repository.save_reminder_batches == 1


async def test_project_reminder_service_clears_unresolvable_slots() -> None:
    """Unknown zones and datetime overflow clear slots instead of failing resume."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project())
    zone_task = repository.insert_task(
        make_task(
            project_id=project.id,
            due_at=fixed_now() + timedelta(days=1),
            reminders_enabled=True,
        )
    )
    zone_reminder = repository.insert_reminder(
        make_reminder(
            task_id=zone_task.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="Missing/Zone",
            next_run_at=fixed_now(),
        )
    )
    overflow_task = repository.insert_task(
        make_task(
            project_id=project.id,
            due_at=datetime.min.replace(tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    overflow_reminder = repository.insert_reminder(
        make_reminder(
            task_id=overflow_task.id,
            kind=ReminderKind.BEFORE_DUE,
            offset_minutes=1,
            next_run_at=fixed_now(),
        )
    )
    service = ProjectReminderService(repository)

    await service.resume_project(USER_ID, project.id, fixed_now())

    assert zone_reminder.next_run_at is None
    assert overflow_reminder.next_run_at is None
    assert repository.save_reminder_batches == 1


async def test_project_reminder_service_pause_keeps_the_bulk_pause() -> None:
    """Pause delegates to the bulk repository call without saving contexts."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project())
    task = repository.insert_task(
        make_task(
            project_id=project.id,
            due_at=fixed_now() + timedelta(days=1),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(make_reminder(task_id=task.id, next_run_at=fixed_now()))
    service = ProjectReminderService(repository)

    await service.pause_project(USER_ID, project.id)

    assert reminder.next_run_at is None
    assert repository.save_reminder_batches == 0


async def test_all_day_before_due_materialization_anchors_at_start_of_local_day() -> None:
    """An all-day occurrence anchors its before-due slot at the local start of day."""
    repository = FakeTaskManagementRepository()
    series = make_series(
        series_id=1,
        user_id=USER_ID,
        starts_on=date(2026, 11, 4),
        all_day=True,
        time_of_day=None,
        timezone="Europe/Moscow",
        materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
        reminders_enabled=True,
    )
    repository.insert_series(series)
    repository.insert_reminder(
        make_reminder(
            user_id=USER_ID,
            series_id=series.id,
            kind=ReminderKind.BEFORE_DUE,
            offset_minutes=120,
            next_run_at=None,
        )
    )
    materializer = OccurrenceMaterializer(repository, repository, repository, repository)
    now = datetime(2026, 11, 3, 18, 59, 30, tzinfo=UTC)

    task = await materializer.materialize_occurrence(
        USER_ID,
        series.id,
        date(2026, 11, 4),
        completed=False,
        reminder_mode="due_window",
        now=now,
    )

    assert task.all_day is True
    assert task.due_time is None
    instance = next(
        reminder for reminder in repository.reminders.values() if reminder.task_id == task.id
    )
    assert instance.next_run_at == datetime(2026, 11, 3, 19, 0, tzinfo=UTC)
    assert instance.single_shot is True


def make_occurrence_materializer(
    repository: FakeTaskManagementRepository,
) -> OccurrenceMaterializer:
    """Build the occurrence materializer over the fake repository ports."""
    return OccurrenceMaterializer(repository, repository, repository, repository)


def make_series_service(repository: FakeTaskManagementRepository) -> SeriesService:
    """Build the real series service over the fake repository ports."""
    references = TaskReferences(repository, repository, repository)
    return SeriesService(
        repository,
        repository,
        repository,
        references,
        repository,
        clock=fixed_now,
    )


def make_task_mutation_service(
    repository: FakeTaskManagementRepository,
) -> TaskMutationService:
    """Build the real task mutation service over the fake repository ports."""
    references = TaskReferences(repository, repository, repository)
    details = TaskDetails(repository, repository, repository, repository)
    return TaskMutationService(
        repository,
        repository,
        repository,
        references,
        details,
        make_series_service(repository),
        repository,
        clock=fixed_now,
    )


def make_task_service(repository: FakeTaskManagementRepository) -> TaskService:
    """Build the real task service over the fake repository ports."""
    references = TaskReferences(repository, repository, repository)
    details = TaskDetails(repository, repository, repository, repository)
    return TaskService(
        repository,
        repository,
        repository,
        references,
        details,
        repository,
        clock=fixed_now,
        series_service=make_series_service(repository),
        occurrence_materializer=make_occurrence_materializer(repository),
    )


def test_instance_reminder_is_single_shot() -> None:
    """An instance reminder is always single-shot and starts at its computed slot."""
    template = make_reminder(
        reminder_id=1,
        task_id=None,
        series_id=1,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        interval_days=2,
        time_of_day=time(9, 0),
        timezone="Europe/Moscow",
    )
    occurrence_on = date(2026, 11, 10)
    due_at = datetime(2026, 11, 10, 6, 0, tzinfo=UTC)

    reminder = build_instance_reminder(
        template,
        task_id=42,
        due_at=due_at,
        occurrence_on=occurrence_on,
        timezone="Europe/Moscow",
        repeat_rule=RepeatRule(period=RepeatPeriod.DAY),
        starts_on=occurrence_on,
        all_day=False,
        now=fixed_now(),
    )

    assert reminder is not None
    assert reminder.single_shot is True
    assert reminder.task_id == 42
    assert reminder.next_run_at == due_at
    assert reminder.timezone == "Europe/Moscow"


async def test_single_shot_reminder_does_not_reschedule_after_delivery() -> None:
    """A delivered single-shot reminder stays unarmed instead of moving to the next interval."""
    repository = FakeTaskManagementRepository()
    _task, reminder = make_scheduled_reminder(repository)
    reminder.single_shot = True
    dispatcher = make_dispatcher(repository, FakeSender())

    sent = await dispatcher.dispatch_due()

    assert sent == 1
    assert reminder.next_run_at is None
    assert repository.deliveries[1].status == "sent"


async def test_resume_does_not_rearm_delivered_single_shot() -> None:
    """Project resume leaves a single-shot reminder with a sent delivery unarmed."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project())
    task = repository.insert_task(
        make_task(
            project_id=project.id,
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=None,
        )
    )
    repository.insert_delivery(
        make_delivery(
            reminder_id=reminder.id,
            scheduled_for=datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
            status="sent",
        )
    )
    service = ProjectReminderService(repository)

    await service.resume_project(USER_ID, project.id, fixed_now())

    assert reminder.next_run_at is None
    assert repository.save_reminder_batches == 1


async def test_resume_rearms_undelivered_single_shot() -> None:
    """Project resume rebuilds an undelivered single-shot reminder slot normally."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project())
    task = repository.insert_task(
        make_task(
            project_id=project.id,
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=None,
        )
    )
    service = ProjectReminderService(repository)

    await service.resume_project(USER_ID, project.id, fixed_now())

    assert reminder.next_run_at == datetime(2026, 11, 5, 9, 0, tzinfo=UTC)


async def test_scheduled_reminder_uses_task_timezone_not_user_timezone() -> None:
    """Instance scheduled wall time follows the task timezone, not user or legacy template data."""
    repository = FakeTaskManagementRepository()
    repository.user_timezones[USER_ID] = "UTC"
    series = repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 10),
            time_of_day=time(9, 0),
            timezone="Europe/Moscow",
            materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            series_id=series.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=None,
        )
    )
    materializer = make_occurrence_materializer(repository)

    task = await materializer.materialize_occurrence(
        USER_ID,
        series.id,
        date(2026, 11, 10),
        completed=False,
        reminder_mode="future_scheduled",
        now=fixed_now(),
    )

    instance = next(
        reminder for reminder in repository.reminders.values() if reminder.task_id == task.id
    )
    assert instance.timezone == "Europe/Moscow"
    assert instance.next_run_at == datetime(2026, 11, 10, 6, 0, tzinfo=UTC)


def test_all_day_before_due_anchors_at_start_of_local_day() -> None:
    """An all-day before-due slot anchors at local start of day, not the end-of-day due_at."""
    template = make_reminder(
        reminder_id=1,
        task_id=None,
        series_id=1,
        kind=ReminderKind.BEFORE_DUE,
        offset_minutes=120,
        next_run_at=None,
    )
    due_at = datetime(2026, 11, 10, 20, 59, 59, 999999, tzinfo=UTC)

    reminder = build_instance_reminder(
        template,
        task_id=42,
        due_at=due_at,
        occurrence_on=date(2026, 11, 10),
        timezone="Europe/Moscow",
        repeat_rule=RepeatRule(period=RepeatPeriod.DAY),
        starts_on=date(2026, 11, 10),
        all_day=True,
        now=datetime(2026, 11, 9, 12, 0, tzinfo=UTC),
    )

    assert reminder is not None
    assert reminder.next_run_at == datetime(2026, 11, 9, 19, 0, tzinfo=UTC)
    assert reminder.single_shot is True


def test_all_day_scheduled_uses_local_start_of_day_wall_time() -> None:
    """An all-day scheduled slot uses the local start-of-day anchor and task timezone."""
    template = make_reminder(
        reminder_id=1,
        task_id=None,
        series_id=1,
        kind=ReminderKind.SCHEDULED,
        offset_minutes=None,
        interval_days=1,
        time_of_day=time(9, 0),
        timezone="UTC",
    )
    due_at = datetime(2026, 11, 10, 20, 59, 59, 999999, tzinfo=UTC)

    reminder = build_instance_reminder(
        template,
        task_id=42,
        due_at=due_at,
        occurrence_on=date(2026, 11, 10),
        timezone="Europe/Moscow",
        repeat_rule=RepeatRule(period=RepeatPeriod.DAY),
        starts_on=date(2026, 11, 10),
        all_day=True,
        now=datetime(2026, 11, 9, 12, 0, tzinfo=UTC),
    )

    assert reminder is not None
    assert reminder.next_run_at == datetime(2026, 11, 10, 6, 0, tzinfo=UTC)
    assert reminder.timezone == "Europe/Moscow"


async def test_this_task_date_change_rebuilds_open_slots_from_new_due_at() -> None:
    """A local date edit moves an open occurrence reminder slot to its new due time."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 5),
            time_of_day=time(9, 0),
            reminders_enabled=True,
        )
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 5),
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            single_shot=True,
            offset_minutes=30,
            next_run_at=datetime(2026, 11, 5, 8, 30, tzinfo=UTC),
        )
    )
    service = make_task_mutation_service(repository)

    detail = await service.update(
        USER_ID,
        task.id,
        scope=EditScope.THIS,
        due_date=date(2026, 11, 6),
        due_time=time(10, 0),
        now=fixed_now(),
    )

    assert detail.task.due_at == datetime(2026, 11, 6, 10, 0, tzinfo=UTC)
    assert {"due_date", "due_time"} <= set(detail.task.overridden_fields)
    reminders = await repository.list_task_reminders(USER_ID, task.id)
    assert len(reminders) == 1
    assert reminders[0].next_run_at == datetime(2026, 11, 6, 9, 30, tzinfo=UTC)
    assert reminders[0].single_shot is True


async def test_this_task_title_change_does_not_rearm_delivered_single_shot() -> None:
    """A title-only local edit leaves an already delivered single-shot reminder unarmed."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(series_id=1, starts_on=date(2026, 11, 5), time_of_day=time(9, 0))
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 5),
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=None,
        )
    )
    delivery = repository.insert_delivery(
        make_delivery(
            reminder_id=reminder.id,
            scheduled_for=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            status="sent",
        )
    )
    service = make_task_mutation_service(repository)

    await service.update(USER_ID, task.id, scope=EditScope.THIS, title="Renamed", now=fixed_now())

    assert task.title == "Renamed"
    assert reminder.next_run_at is None
    assert delivery.status == "sent"


async def test_this_task_reminder_change_records_overrides_and_rebuilds_slots() -> None:
    """A local reminder edit is recorded as an override and rebuilt as single-shot."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(series_id=1, starts_on=date(2026, 11, 5), time_of_day=time(9, 0))
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 5),
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    service = make_task_mutation_service(repository)

    detail = await service.update(
        USER_ID,
        task.id,
        scope=EditScope.THIS,
        reminders=(
            ReminderInput(
                ReminderKind.SCHEDULED,
                interval_days=1,
                time_of_day=time(10, 0),
            ),
        ),
        now=fixed_now(),
    )

    assert "reminders" in detail.task.overridden_fields
    reminders = await repository.list_task_reminders(USER_ID, task.id)
    assert len(reminders) == 1
    assert reminders[0].single_shot is True
    assert reminders[0].timezone == "UTC"
    assert reminders[0].next_run_at == datetime(2026, 11, 5, 10, 0, tzinfo=UTC)


async def test_all_tasks_reminders_skips_overridden_reminder_fields() -> None:
    """All tasks leaves local reminder rules and the local master toggle untouched."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 5),
            time_of_day=time(9, 0),
            reminders_enabled=True,
        )
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 5),
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
            overridden_fields=["reminders", "reminders_enabled"],
        )
    )
    local_reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            single_shot=True,
            offset_minutes=15,
            next_run_at=datetime(2026, 11, 5, 8, 45, tzinfo=UTC),
        )
    )
    service = make_task_mutation_service(repository)

    await service.update(
        USER_ID,
        task.id,
        scope=EditScope.ALL,
        reminders=(
            ReminderInput(
                ReminderKind.SCHEDULED,
                interval_days=1,
                time_of_day=time(10, 0),
            ),
        ),
        reminders_enabled=False,
        now=fixed_now(),
    )

    assert local_reminder.offset_minutes == 15
    assert local_reminder.next_run_at == datetime(2026, 11, 5, 8, 45, tzinfo=UTC)
    assert task.reminders_enabled is True


async def test_all_tasks_title_only_does_not_rearm_delivered_single_shot() -> None:
    """All tasks title-only edits leave delivered single-shot reminders unarmed."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(series_id=1, starts_on=date(2026, 11, 5), time_of_day=time(9, 0))
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 5),
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=None,
        )
    )
    service = make_task_mutation_service(repository)

    await service.update(USER_ID, task.id, scope=EditScope.ALL, title="Renamed", now=fixed_now())

    assert series.title == "Renamed"
    assert task.title == "Renamed"
    assert reminder.next_run_at is None


async def test_delete_truncate_detach_cancel_task_and_template_deliveries() -> None:
    """Delete, truncate, and detach stop deliveries for affected task and template rules."""
    delete_repository = FakeTaskManagementRepository()
    delete_series = delete_repository.insert_series(
        make_series(series_id=1, starts_on=date(2026, 11, 2), time_of_day=time(9, 0))
    )
    delete_task = delete_repository.insert_task(
        make_task(
            task_id=1,
            series_id=delete_series.id,
            original_occurrence_on=date(2026, 11, 2),
            due_at=datetime(2026, 11, 2, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    delete_task_reminder = delete_repository.insert_reminder(
        make_reminder(
            task_id=delete_task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    delete_template = delete_repository.insert_reminder(
        make_reminder(
            series_id=delete_series.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    delete_task_delivery = delete_repository.insert_delivery(
        make_delivery(
            reminder_id=delete_task_reminder.id,
            scheduled_for=delete_task_reminder.next_run_at or fixed_now(),
        )
    )
    delete_template_delivery = delete_repository.insert_delivery(
        make_delivery(
            reminder_id=delete_template.id,
            scheduled_for=delete_template.next_run_at or fixed_now(),
        )
    )

    await make_series_service(delete_repository).delete(USER_ID, delete_series.id, fixed_now())

    assert delete_task_reminder.next_run_at is None
    assert delete_template.next_run_at is None
    assert delete_task_delivery.status == "cancelled"
    assert delete_template_delivery.status == "cancelled"

    truncate_repository = FakeTaskManagementRepository()
    truncate_series = truncate_repository.insert_series(
        make_series(series_id=1, starts_on=date(2026, 11, 2), time_of_day=time(9, 0))
    )
    kept_task = truncate_repository.insert_task(
        make_task(
            task_id=1,
            series_id=truncate_series.id,
            original_occurrence_on=date(2026, 11, 2),
            due_at=datetime(2026, 11, 2, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    kept_reminder = truncate_repository.insert_reminder(
        make_reminder(
            task_id=kept_task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() + timedelta(days=3),
        )
    )
    dropped_task = truncate_repository.insert_task(
        make_task(
            task_id=2,
            series_id=truncate_series.id,
            original_occurrence_on=date(2026, 11, 4),
            due_at=datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    dropped_reminder = truncate_repository.insert_reminder(
        make_reminder(
            task_id=dropped_task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    dropped_delivery = truncate_repository.insert_delivery(
        make_delivery(
            reminder_id=dropped_reminder.id,
            scheduled_for=dropped_reminder.next_run_at or fixed_now(),
        )
    )

    await make_series_service(truncate_repository).truncate(
        USER_ID,
        truncate_series.id,
        date(2026, 11, 4),
        fixed_now(),
    )

    assert dropped_reminder.next_run_at is None
    assert dropped_delivery.status == "cancelled"
    assert kept_reminder.next_run_at == fixed_now() + timedelta(days=3)

    detach_repository = FakeTaskManagementRepository()
    detach_series = detach_repository.insert_series(
        make_series(series_id=1, starts_on=date(2026, 11, 2), time_of_day=time(9, 0))
    )
    detach_task = detach_repository.insert_task(
        make_task(
            task_id=1,
            series_id=detach_series.id,
            original_occurrence_on=date(2026, 11, 2),
            due_at=datetime(2026, 11, 2, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    detach_task_reminder = detach_repository.insert_reminder(
        make_reminder(
            task_id=detach_task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    detach_template = detach_repository.insert_reminder(
        make_reminder(
            series_id=detach_series.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    detach_task_delivery = detach_repository.insert_delivery(
        make_delivery(
            reminder_id=detach_task_reminder.id,
            scheduled_for=detach_task_reminder.next_run_at or fixed_now(),
        )
    )
    detach_template_delivery = detach_repository.insert_delivery(
        make_delivery(
            reminder_id=detach_template.id,
            scheduled_for=detach_template.next_run_at or fixed_now(),
        )
    )

    await make_series_service(detach_repository).detach_all(
        USER_ID,
        detach_series.id,
        fixed_now(),
    )

    assert detach_task_reminder.next_run_at is None
    assert detach_template.next_run_at is None
    assert detach_task_delivery.status == "cancelled"
    assert detach_template_delivery.status == "cancelled"


async def test_cancel_series_reminders_includes_materialized_instance_reminders() -> None:
    """A series-wide cancellation also stops reminders attached to materialized tasks."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(series_id=1, starts_on=date(2026, 11, 2), time_of_day=time(9, 0))
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 2),
            due_at=datetime(2026, 11, 2, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    instance_reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    template = repository.insert_reminder(
        make_reminder(
            series_id=series.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    instance_delivery = repository.insert_delivery(
        make_delivery(
            reminder_id=instance_reminder.id,
            scheduled_for=instance_reminder.next_run_at or fixed_now(),
        )
    )
    template_delivery = repository.insert_delivery(
        make_delivery(
            reminder_id=template.id,
            scheduled_for=template.next_run_at or fixed_now(),
        )
    )

    await repository.cancel_series_reminders(USER_ID, series.id)

    assert instance_reminder.next_run_at is None
    assert template.next_run_at is None
    assert instance_delivery.status == "cancelled"
    assert template_delivery.status == "cancelled"


async def test_outdated_materialization_keeps_future_scheduled_and_drops_past_before_due() -> None:
    """Outdated rows drop passed before-due rules and keep future scheduled slots."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 2),
            time_of_day=time(9, 0),
            materialized_through=datetime(2026, 11, 2, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            series_id=series.id,
            kind=ReminderKind.BEFORE_DUE,
            offset_minutes=30,
            next_run_at=None,
        )
    )
    repository.insert_reminder(
        make_reminder(
            series_id=series.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(10, 0),
            timezone="UTC",
            next_run_at=None,
        )
    )
    now = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)

    created = await make_occurrence_materializer(repository).materialize_outdated_series(
        USER_ID,
        series.id,
        now,
    )

    assert created == 3
    instances = [reminder for reminder in repository.reminders.values() if reminder.task_id]
    assert [reminder.kind for reminder in instances] == [
        ReminderKind.SCHEDULED.value,
        ReminderKind.SCHEDULED.value,
        ReminderKind.SCHEDULED.value,
    ]
    assert all(reminder.next_run_at is not None for reminder in instances)
    assert all(reminder.next_run_at > now for reminder in instances)
    assert all(reminder.single_shot is True for reminder in instances)


async def test_disabled_series_keeps_instance_rules_unarmed() -> None:
    """A disabled series toggle stores instance rules without arming delivery slots."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 10),
            time_of_day=time(9, 0),
            materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
            reminders_enabled=False,
        )
    )
    repository.insert_reminder(
        make_reminder(
            series_id=series.id,
            kind=ReminderKind.BEFORE_DUE,
            offset_minutes=30,
            next_run_at=None,
        )
    )
    materializer = make_occurrence_materializer(repository)

    task = await materializer.materialize_occurrence(
        USER_ID,
        series.id,
        date(2026, 11, 10),
        completed=False,
        reminder_mode="future_scheduled",
        now=fixed_now(),
    )

    instance = next(
        reminder for reminder in repository.reminders.values() if reminder.task_id == task.id
    )
    assert instance.next_run_at is None
    assert instance.single_shot is True


async def test_completed_task_gets_no_active_deliveries() -> None:
    """Completing a materialized occurrence clears slots and cancels its deliveries."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(series_id=1, starts_on=date(2026, 11, 4), time_of_day=time(9, 0))
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 4),
            due_at=datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    delivery = repository.insert_delivery(
        make_delivery(
            reminder_id=reminder.id,
            scheduled_for=reminder.next_run_at or fixed_now(),
        )
    )

    await make_task_service(repository).complete(USER_ID, task.id)

    assert task.completed_at == fixed_now()
    assert reminder.next_run_at is None
    assert delivery.status == "cancelled"


async def test_moved_scheduled_slot_is_owned_by_trigger_occurrence_and_single_shot() -> None:
    """A moved scheduled slot stays on the occurrence that triggered it and never reschedules."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 2),
            time_of_day=time(10, 0),
            repeat_period="week",
            repeat_interval=1,
            materialized_through=datetime(2026, 11, 1, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            series_id=series.id,
            kind=ReminderKind.SCHEDULED,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=None,
        )
    )
    now = datetime(2026, 11, 9, 9, 0, tzinfo=UTC)

    created = await make_occurrence_materializer(repository).materialize_due_reminders(
        now,
        now + timedelta(minutes=1),
    )

    assert created == 1
    task = next(iter(repository.tasks.values()))
    assert task.original_occurrence_on == date(2026, 11, 9)
    instance = next(
        reminder for reminder in repository.reminders.values() if reminder.task_id == task.id
    )
    assert instance.next_run_at == now
    assert next_reminder_slot(instance, current=now, now=now + timedelta(minutes=1)) is None


async def test_all_tasks_disabled_rule_stays_stored_unarmed() -> None:
    """All tasks keeps a disabled rule on the template and materialized open tasks."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 5),
            time_of_day=time(9, 0),
            reminders_enabled=True,
        )
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 5),
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    service = make_task_mutation_service(repository)

    await service.update(
        USER_ID,
        task.id,
        scope=EditScope.ALL,
        reminders=(
            ReminderInput(
                ReminderKind.SCHEDULED,
                enabled=False,
                interval_days=1,
                time_of_day=time(10, 0),
            ),
        ),
        now=fixed_now(),
    )

    template_reminders = await repository.list_series_reminders(USER_ID, series.id)
    task_reminders = await repository.list_task_reminders(USER_ID, task.id)
    assert len(template_reminders) == 1
    assert template_reminders[0].enabled is False
    assert template_reminders[0].next_run_at is None
    assert len(task_reminders) == 1
    assert task_reminders[0].enabled is False
    assert task_reminders[0].single_shot is True
    assert task_reminders[0].next_run_at is None


@pytest.mark.parametrize(
    ("task_reminders_enabled", "series_reminders_enabled"),
    [(False, True), (True, False)],
)
async def test_resume_keeps_disabled_task_rules_unarmed(
    task_reminders_enabled: bool,
    series_reminders_enabled: bool,
) -> None:
    """Project resume does not arm rules disabled by the task or series toggle."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project())
    series = repository.insert_series(
        make_series(
            series_id=1,
            project_id=project.id,
            starts_on=date(2026, 11, 5),
            time_of_day=time(9, 0),
            reminders_enabled=series_reminders_enabled,
        )
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            project_id=project.id,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 5),
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            reminders_enabled=task_reminders_enabled,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=None,
        )
    )
    service = ProjectReminderService(repository)

    await service.resume_project(USER_ID, project.id, fixed_now())

    assert reminder.next_run_at is None


@pytest.mark.parametrize(
    ("kind", "offset_minutes", "interval_days", "time_of_day", "expected"),
    [
        (
            ReminderKind.BEFORE_DUE,
            120,
            None,
            None,
            datetime(2026, 11, 9, 22, 0, tzinfo=UTC),
        ),
        (
            ReminderKind.SCHEDULED,
            None,
            1,
            time(9, 0),
            datetime(2026, 11, 10, 9, 0, tzinfo=UTC),
        ),
    ],
)
async def test_resume_all_day_rules_anchor_at_local_start_of_day(
    kind: ReminderKind,
    offset_minutes: int | None,
    interval_days: int | None,
    time_of_day: time | None,
    expected: datetime,
) -> None:
    """Resume rebuilds all-day rules from local start-of-day, not end-of-day due_at."""
    repository = FakeTaskManagementRepository()
    project = repository.insert_project(make_project())
    task = repository.insert_task(
        make_task(
            project_id=project.id,
            due_at=datetime(2026, 11, 10, 23, 59, 59, 999999, tzinfo=UTC),
            due_date=date(2026, 11, 10),
            all_day=True,
            timezone="UTC",
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=kind,
            single_shot=True,
            offset_minutes=offset_minutes,
            interval_days=interval_days,
            time_of_day=time_of_day,
            timezone="UTC" if kind is ReminderKind.SCHEDULED else None,
            next_run_at=None,
        )
    )
    service = ProjectReminderService(repository)

    await service.resume_project(USER_ID, project.id, fixed_now())

    assert reminder.next_run_at == expected


async def test_uncomplete_all_day_before_due_anchors_at_start_of_day() -> None:
    """Uncomplete rebuilds an all-day before-due slot from local start-of-day."""
    repository = FakeTaskManagementRepository()
    task = repository.insert_task(
        make_task(
            task_id=1,
            due_at=datetime(2026, 11, 10, 23, 59, 59, 999999, tzinfo=UTC),
            due_date=date(2026, 11, 10),
            all_day=True,
            timezone="UTC",
            completed_at=fixed_now() - timedelta(days=1),
            reminders_enabled=True,
        )
    )
    reminder = repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            single_shot=True,
            offset_minutes=120,
            next_run_at=None,
        )
    )
    service = make_task_mutation_service(repository)

    await service.uncomplete(USER_ID, task.id, now=fixed_now())

    assert task.completed_at is None
    assert reminder.next_run_at == datetime(2026, 11, 9, 22, 0, tzinfo=UTC)


async def test_uncomplete_does_not_rearm_delivered_single_shot_or_disabled_rule() -> None:
    """Uncomplete keeps delivered single-shot and disabled rules stored but unarmed."""
    repository = FakeTaskManagementRepository()
    task = repository.insert_task(
        make_task(
            task_id=1,
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            completed_at=fixed_now() - timedelta(hours=1),
            reminders_enabled=True,
        )
    )
    delivered = repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=None,
        )
    )
    repository.insert_delivery(
        make_delivery(
            reminder_id=delivered.id,
            scheduled_for=datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
            status="sent",
        )
    )
    disabled = repository.insert_reminder(
        make_reminder(
            reminder_id=2,
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            enabled=False,
            single_shot=True,
            offset_minutes=30,
            next_run_at=None,
        )
    )
    service = make_task_mutation_service(repository)

    await service.uncomplete(USER_ID, task.id, now=fixed_now())

    assert delivered.next_run_at is None
    assert disabled.next_run_at is None


async def test_this_task_all_day_date_change_anchors_at_start_of_day() -> None:
    """A This task all-day date edit rebuilds before-due from the new local start of day."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 10),
            all_day=True,
            time_of_day=None,
            reminders_enabled=True,
        )
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 10),
            due_at=datetime(2026, 11, 10, 23, 59, 59, 999999, tzinfo=UTC),
            due_date=date(2026, 11, 10),
            all_day=True,
            timezone="UTC",
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            single_shot=True,
            offset_minutes=120,
            next_run_at=datetime(2026, 11, 9, 22, 0, tzinfo=UTC),
        )
    )
    service = make_task_mutation_service(repository)

    await service.update(
        USER_ID,
        task.id,
        scope=EditScope.THIS,
        due_date=date(2026, 11, 11),
        now=fixed_now(),
    )

    reminders = await repository.list_task_reminders(USER_ID, task.id)
    assert len(reminders) == 1
    assert reminders[0].next_run_at == datetime(2026, 11, 10, 22, 0, tzinfo=UTC)


async def test_all_tasks_all_day_reminder_change_anchors_at_start_of_day() -> None:
    """An All tasks reminder edit rebuilds all-day instance slots from local start-of-day."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 10),
            all_day=True,
            time_of_day=None,
            reminders_enabled=True,
        )
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 10),
            due_at=datetime(2026, 11, 10, 23, 59, 59, 999999, tzinfo=UTC),
            due_date=date(2026, 11, 10),
            all_day=True,
            timezone="UTC",
            reminders_enabled=True,
        )
    )
    service = make_task_mutation_service(repository)

    await service.update(
        USER_ID,
        task.id,
        scope=EditScope.ALL,
        reminders=(ReminderInput(ReminderKind.BEFORE_DUE, offset_minutes=120),),
        now=fixed_now(),
    )

    reminders = await repository.list_task_reminders(USER_ID, task.id)
    assert len(reminders) == 1
    assert reminders[0].next_run_at == datetime(2026, 11, 9, 22, 0, tzinfo=UTC)


async def test_series_toggle_reenable_does_not_rearm_delivered_single_shot() -> None:
    """A series reminder toggle off->on keeps delivered single-shot rows unarmed."""
    repository = FakeTaskManagementRepository()
    series = repository.insert_series(
        make_series(
            series_id=1,
            starts_on=date(2026, 11, 5),
            time_of_day=time(9, 0),
            reminders_enabled=False,
        )
    )
    task = repository.insert_task(
        make_task(
            task_id=1,
            series_id=series.id,
            original_occurrence_on=date(2026, 11, 5),
            due_at=datetime(2026, 11, 5, 9, 0, tzinfo=UTC),
            reminders_enabled=True,
        )
    )
    delivered = repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.SCHEDULED,
            single_shot=True,
            offset_minutes=None,
            interval_days=1,
            time_of_day=time(9, 0),
            timezone="UTC",
            next_run_at=None,
        )
    )
    repository.insert_delivery(
        make_delivery(
            reminder_id=delivered.id,
            scheduled_for=datetime(2026, 11, 4, 9, 0, tzinfo=UTC),
            status="sent",
        )
    )
    repository.insert_reminder(
        make_reminder(
            reminder_id=2,
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            enabled=False,
            single_shot=True,
            offset_minutes=30,
            next_run_at=None,
        )
    )
    service = make_task_mutation_service(repository)

    await service.update(
        USER_ID,
        task.id,
        scope=EditScope.ALL,
        reminders_enabled=True,
        now=fixed_now(),
    )

    reminders = await repository.list_task_reminders(USER_ID, task.id)
    assert len(reminders) == 2
    assert all(reminder.next_run_at is None for reminder in reminders)
    assert any(reminder.enabled is False for reminder in reminders)
