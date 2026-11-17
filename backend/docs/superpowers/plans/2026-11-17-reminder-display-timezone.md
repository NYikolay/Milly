# Reminder Display Timezone Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Render the reminder due time in the user's current profile timezone so Telegram reminder text matches the Mini App.

**Architecture:** The dispatcher already resolves the delivery target (reminder topic or profile chat). This change adds one read of `users.timezone` through the existing `AccountRepository.get_user_timezone` port and passes it to `render_reminder_text` as `timezone_name`, falling back to `reminder.timezone`. Scheduled slot computation stays untouched.

**Tech Stack:** Python 3.14, asyncio, SQLAlchemy 2.x async, pytest, ruff, mypy.

**Spec:** `docs/superpowers/specs/2026-11-17-reminder-display-timezone-design.md`

## Global Constraints

- No new runtime or dev dependencies.
- All new and changed functions keep English docstrings updated per `AGENTS.md`.
- Reminder topic routing with profile-chat fallback must not change.
- `scheduled` reminder slot math must not change; only the rendered timezone changes.
- Do not commit unless the human partner explicitly asks.

## Review Focus

- One-off `before_due` rows with `timezone = NULL`: the due line must use the profile timezone, not UTC.
- A profile timezone changed after reminder creation: the new profile timezone must win over the stored reminder timezone.
- Missing user timezone: fall back to `reminder.timezone`, then UTC.
- Scheduled slot computation: unchanged next-run values after dispatch.
- Series reminders without `due_at`: no due line, unchanged output.

---

### Task 1: Render due time in the current profile timezone

**Files:**
- Modify: `src/backend/application/task_management/reminders.py` (`ReminderDispatcher.dispatch_due`)
- Modify: `src/backend/application/ports/task_management.py` (`AccountRepository.get_user_timezone` docstring)
- Modify: `src/backend/infrastructure/persistence/sqlalchemy/account_repository.py` (`get_user_timezone` docstring)
- Modify: `src/backend/application/task_management/reminder_presenter.py` (`render_reminder_text` docstring note)
- Modify: `README.md` (section «Напоминания»)
- Test: `tests/test_task_management_reminders.py`

**Interfaces:**
- Consumes: `AccountRepository.get_user_timezone(user_id: int) -> str | None`, `render_reminder_text(content, *, kind, offset_minutes, now, timezone_name: str | None) -> str`
- Produces: no new public API; `ReminderDispatcher.dispatch_due() -> int` renders due times in the current user timezone.

- [ ] **Step 1: Write the failing test for a legacy before-due reminder**

Add to `tests/test_task_management_reminders.py` next to the other dispatch text tests:

```python
async def test_dispatch_renders_before_due_due_time_in_the_user_timezone() -> None:
    """A legacy before-due reminder without a timezone renders in the profile timezone."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    repository.user_timezones[USER_ID] = "Europe/Moscow"
    task = repository.insert_task(
        make_task(
            task_id=1,
            title="Task",
            due_at=fixed_now() + timedelta(minutes=30),
            timezone="Asia/Tokyo",
            reminders_enabled=True,
        )
    )
    repository.insert_reminder(
        make_reminder(
            reminder_id=1,
            task_id=task.id,
            kind=ReminderKind.BEFORE_DUE,
            offset_minutes=30,
            timezone=None,
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    sender = FakeSender()

    sent = await make_dispatcher(repository, sender).dispatch_due()

    assert sent == 1
    _, text = sender.calls[0]
    assert "📅 Срок: сегодня, 15:30" in text
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `poetry run pytest tests/test_task_management_reminders.py::test_dispatch_renders_before_due_due_time_in_the_user_timezone -v`

Expected: FAIL — the text contains `📅 Срок: сегодня, 12:30` because the presenter falls back to UTC.

- [ ] **Step 3: Write the failing test for a scheduled reminder after a timezone change**

Add to `tests/test_task_management_reminders.py`:

```python
async def test_dispatch_renders_scheduled_due_time_in_the_current_user_timezone() -> None:
    """A scheduled reminder renders its due time in the current profile timezone."""
    repository = FakeTaskManagementRepository()
    make_scheduled_reminder(repository)
    repository.user_timezones[USER_ID] = "Europe/Moscow"
    sender = FakeSender()

    sent = await make_dispatcher(repository, sender).dispatch_due()

    assert sent == 1
    _, text = sender.calls[0]
    assert "📅 Срок: завтра, 15:00" in text
```

- [ ] **Step 4: Run the test to verify it fails**

Run: `poetry run pytest tests/test_task_management_reminders.py::test_dispatch_renders_scheduled_due_time_in_the_current_user_timezone -v`

Expected: FAIL — the text contains `📅 Срок: завтра, 12:00` because the reminder's stored UTC timezone is used.

- [ ] **Step 5: Implement the timezone resolution**

In `src/backend/application/task_management/reminders.py`, inside `dispatch_due`, after the missing-target branch and before `kind = ReminderKind(reminder.kind)`:

```python
                display_timezone = (
                    await self._account_repository.get_user_timezone(reminder.user_id)
                ) or reminder.timezone
```

Change the render call to pass `timezone_name=display_timezone` instead of `timezone_name=reminder.timezone`.

- [ ] **Step 6: Run the targeted tests to verify they pass**

Run: `poetry run pytest tests/test_task_management_reminders.py -q`

Expected: PASS. The existing `test_dispatch_sends_text_with_task_details` still shows `завтра, 12:00` because that fixture has no profile timezone and falls back to the reminder's UTC timezone.

- [ ] **Step 7: Add the fallback regression test**

Add to `tests/test_task_management_reminders.py`:

```python
async def test_dispatch_falls_back_to_the_reminder_timezone_without_a_user_timezone() -> None:
    """A missing profile timezone falls back to the reminder timezone."""
    repository = FakeTaskManagementRepository()
    seed_telegram(repository)
    task = repository.insert_task(
        make_task(
            task_id=1,
            title="Task",
            due_at=fixed_now() + timedelta(days=1),
            timezone="Asia/Tokyo",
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
            timezone="Asia/Tokyo",
            next_run_at=fixed_now() - timedelta(minutes=1),
        )
    )
    sender = FakeSender()

    sent = await make_dispatcher(repository, sender).dispatch_due()

    assert sent == 1
    _, text = sender.calls[0]
    assert "📅 Срок: завтра, 21:00" in text
```

- [ ] **Step 8: Run the new fallback test**

Run: `poetry run pytest tests/test_task_management_reminders.py::test_dispatch_falls_back_to_the_reminder_timezone_without_a_user_timezone -v`

Expected: PASS.

- [ ] **Step 9: Update docstrings and README**

- In `dispatch_due` Notes add a bullet: due times are rendered in the user's current profile timezone, falling back to the reminder timezone when the profile has none.
- In `AccountRepository.get_user_timezone` (protocol) and the SQLAlchemy adapter, extend the Purpose to include rendering reminder text in the user's current timezone.
- In `render_reminder_text`, extend Notes with: callers pass the user's current profile timezone so the due line matches the Mini App.
- In `README.md` (section «Напоминания»), add a sentence that the due time in reminder text is rendered in the user's current profile timezone, so a timezone change is reflected in reminders.

- [ ] **Step 10: Run the full backend verification**

```bash
poetry run pytest -q
poetry run ruff check .
poetry run ruff format --check src tests
poetry run mypy src tests
graphify update .
```

Expected: all commands pass; `graphify update .` reports the graph updated.
