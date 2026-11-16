# Reminder Widget Version Fallback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Send reminder widgets only to Telegram clients reporting Bot API 10.4+, and send a friendly HTML text reminder to everyone else.

**Architecture:** The dispatcher reads the stored `bot_api_version` through `AccountRepository`, decides between `send_widget` and the new `send_text`, and renders the fallback through `reminder_presenter.render_reminder_text`. Version parsing and text rendering stay in the application layer; Telegram transport changes stay behind `ReminderSender`.

**Tech Stack:** Python 3.14, pytest, SQLAlchemy 2, Telegram Bot API, mypy, ruff.

**Spec:** `docs/superpowers/specs/2026-11-12-reminder-widget-version-fallback-design.md`

## Global Constraints

- Threshold is exactly `(10, 4)` and compares numeric major/minor parts.
- `None`, empty, or non-numeric versions fall back to text.
- Widget behavior, state format, and the static template must not change.
- Fallback text uses Telegram HTML parse mode and escapes every user string.
- Emojis are required in the fallback text: ⏰, 📝, 📁, 📅, 🔔, ⭐, 🏷, ✅.
- Missing optional fields are omitted; the footer is always present.
- No new runtime or dev dependencies.
- Do not commit unless explicitly requested.

## Review Focus

- `10.10` must be newer than `10.4`, not lexicographically smaller.
- A `null` stored version must never attempt `sendWidget`.
- Titles/projects/labels containing `<`, `>`, or `&` must not break HTML parsing.
- More than three labels must still produce one readable line.
- Sending text must record the same delivery outcome and message ID as a widget.

---

### Task 1: Read the stored Bot API version

**Files:**
- Modify: `src/backend/application/ports/task_management.py:160-210`
- Modify: `src/backend/infrastructure/persistence/sqlalchemy/account_repository.py`
- Modify: `tests/task_management_fakes.py:83-90,328-334`
- Test: `tests/test_task_management_repository.py:1211-1244`
- Test: `tests/test_port_contracts.py:18-98,122-135`

**Interfaces:**
- Consumes: `telegram_profiles.bot_api_version`.
- Produces: `AccountRepository.get_bot_api_version(user_id: int) -> str | None`.

- [ ] **Step 1: Write the failing repository test**

Add after `test_get_telegram_id_reads_the_linked_profile`:

```python
async def test_get_bot_api_version_reads_the_linked_profile() -> None:
    """Reminder targeting resolves the stored Telegram client version."""
    session = RecordingSession(results=[RecordingResult(scalar="10.4")])
    repository = make_account_repository(session)

    version = await repository.get_bot_api_version(USER_ID)
    sql = compile_statement(session.statements[-1])

    assert version == "10.4"
    assert "telegram_profiles.bot_api_version" in sql
    assert "telegram_profiles.user_id = 7" in sql
```

Add `"get_bot_api_version"` to `ALL_AGGREGATE_METHODS` and to the
`AccountRepository` set in `AGGREGATE_METHODS`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `poetry run pytest tests/test_task_management_repository.py tests/test_port_contracts.py -q`
Expected: FAIL because the protocol and adapter lack `get_bot_api_version`.

- [ ] **Step 3: Implement the protocol method and adapter**

Add to `AccountRepository`:

```python
async def get_bot_api_version(self, user_id: int) -> str | None:
```

Implement in `SqlAlchemyAccountRepository` by selecting
`TelegramProfileRow.bot_api_version` filtered by `user_id`. Extend the fake with
`self.bot_api_versions: dict[int, str | None] = {}` and a matching async method.

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_task_management_repository.py tests/test_port_contracts.py -q`
Expected: PASS.

---

### Task 2: Version gate and friendly text renderer

**Files:**
- Modify: `src/backend/application/task_management/reminder_presenter.py`
- Test: `tests/test_task_management_reminders.py`

**Interfaces:**
- Consumes: `ReminderContent`, `ReminderKind`, `_format_due`, `_format_rule`,
  `_PRIORITY_DISPLAYS`.
- Produces:
  - `supports_widget(bot_api_version: str | None) -> bool`
  - `render_reminder_text(content, *, kind, offset_minutes, now, timezone_name) -> str`

- [ ] **Step 1: Write failing presenter tests**

Add:

```python
@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("10.4", True),
        ("10.10", True),
        ("10.4.1", True),
        ("10.04", True),
        ("10.3", False),
        ("8.0-beta+1", False),
        ("", False),
        (None, False),
    ],
)
def test_supports_widget_compares_numeric_bot_api_versions(
    version: str | None,
    expected: bool,
) -> None:
    """Widgets require a numeric Bot API version of at least 10.4."""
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
```

Import `render_reminder_text` and `supports_widget` in the test module.

- [ ] **Step 2: Run tests to verify they fail**

Run: `poetry run pytest tests/test_task_management_reminders.py -q -k "supports_widget or render_reminder_text"`
Expected: FAIL because the functions do not exist.

- [ ] **Step 3: Implement the version gate and renderer**

Add `import html`, `_WIDGET_MIN_BOT_API_VERSION = (10, 4)`, a
`_BOT_API_VERSION_PATTERN`, public `supports_widget`, and public
`render_reminder_text`. Reuse `_format_due`, `_format_rule`,
`_PRIORITY_DISPLAYS`, and `_VISIBLE_LABELS`. Use `html.escape(value,
quote=False)` for titles, project names, priority names, and label names.

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_task_management_reminders.py -q -k "supports_widget or render_reminder_text"`
Expected: PASS.

---

### Task 3: Add the text transport

**Files:**
- Modify: `src/backend/application/ports/collaborators.py:757-792`
- Modify: `src/backend/infrastructure/telegram/sender.py`
- Modify: `tests/task_management_fakes.py:30-78`
- Test: `tests/test_reminder_delivery.py`
- Test: `tests/test_port_contracts.py:247`

**Interfaces:**
- Consumes: Telegram Bot API `sendMessage`.
- Produces: `ReminderSender.send_text(chat_id: int, *, text: str) -> int | None`.

- [ ] **Step 1: Write failing transport tests**

Add:

```python
async def test_telegram_sender_posts_text_with_html_parse_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The sender posts HTML text and returns the message ID."""
    settings = Settings(_env_file=None, telegram_bot_token="123:secret")
    sender = TelegramBotSender(settings)
    captured: dict[str, Any] = {}

    def fake_urlopen(request: Request, timeout: float | None = None) -> FakeResponse:
        """Capture the request and return a successful Telegram payload."""
        captured["url"] = request.full_url
        captured["data"] = request.data
        return FakeResponse(b'{"ok": true, "result": {"message_id": 43}}')

    monkeypatch.setattr(telegram_sender, "urlopen", fake_urlopen)

    message_id = await sender.send_text(7, text="<b>Напоминание</b>")

    assert message_id == 43
    assert captured["url"] == "https://api.telegram.org/bot123:secret/sendMessage"
    data = cast(bytes, captured["data"]).decode("utf-8")
    assert parse_qs(data) == {
        "chat_id": ["7"],
        "text": ["<b>Напоминание</b>"],
        "parse_mode": ["HTML"],
    }
```

Update `COLLABORATOR_METHODS["ReminderSender"]` to
`{"send_widget", "send_text"}`. Add `send_text` to `FakeSender` recording
`text_calls: list[tuple[int, str]]`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `poetry run pytest tests/test_reminder_delivery.py tests/test_port_contracts.py -q`
Expected: FAIL because `send_text` is missing.

- [ ] **Step 3: Implement `send_text`**

Add the protocol method with a docstring. In `TelegramBotSender`, implement
`send_text` by calling a blocking `_post_text(token, chat_id, text)` helper in a
worker thread. Reuse the existing success check and safe error handling. Post
`chat_id`, `text`, and `parse_mode=HTML` as form data to
`https://api.telegram.org/bot{token}/sendMessage`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_reminder_delivery.py tests/test_port_contracts.py -q`
Expected: PASS.

---

### Task 4: Choose the transport in the dispatcher

**Files:**
- Modify: `src/backend/application/task_management/reminders.py`
- Modify: `tests/task_management_fakes.py:150-152`
- Modify: `tests/test_task_management_integration.py:132`
- Test: `tests/test_task_management_reminders.py`

**Interfaces:**
- Consumes: `AccountRepository.get_bot_api_version`, `supports_widget`,
  `render_reminder_text`, `ReminderSender.send_text`.
- Produces: version-dependent delivery in `ReminderDispatcher.dispatch_due`.

- [ ] **Step 1: Write failing dispatcher tests**

Update `seed_telegram` to also seed `repository.bot_api_versions[USER_ID] =
bot_api_version` with a default of `"10.4"`. Set `"10.4"` in the integration
fixture. Add:

```python
async def test_dispatch_sends_text_for_old_bot_api() -> None:
    """A client below Bot API 10.4 receives text instead of a widget."""
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)
    repository.bot_api_versions[USER_ID] = "10.3"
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `poetry run pytest tests/test_task_management_reminders.py -q -k "bot_api"`
Expected: FAIL because the dispatcher always sends a widget.

- [ ] **Step 3: Implement the transport branch**

After resolving `chat_id`, read `bot_api_version`. If `supports_widget(version)`
send the existing widget; otherwise call
`send_text(chat_id, text=render_reminder_text(...))`. Keep the existing
exception handling, delivery marking, commits, and message-ID recording.

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_task_management_reminders.py -q -k "bot_api"`
Expected: PASS.

---

### Task 5: Full verification

**Files:** none.

- [ ] **Step 1: Run the full test suite**

Run: `poetry run pytest -q`
Expected: all tests pass.

- [ ] **Step 2: Run lint, formatting, and type checks**

Run: `poetry run ruff check .`
Run: `poetry run ruff format --check src tests`
Run: `poetry run mypy src tests`
Expected: no errors.

- [ ] **Step 3: Update the knowledge graph**

Run: `graphify update .`
Expected: command completes successfully.
