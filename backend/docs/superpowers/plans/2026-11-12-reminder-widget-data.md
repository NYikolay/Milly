# Reminder Widget Data Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Populate the new Telegram reminder widget with labels, priority, and the project icon/color already owned by the backend.

**Architecture:** Extend the reminder content DTO with resolved label and priority data, load it in the dispatcher, encode it in `chat_data`, and inline the selected project SVG into the immutable widget HTML at send time. Icons are resolved from the DB value through a whitelist of files in `static/icons/projects-icons/`.

**Tech Stack:** Python 3.14, FastAPI/Pydantic, SQLAlchemy, pytest, mypy, ruff.

**Spec:** Design agreed in the 2026-11-12 session: widget state contract `rev/title/project/color/labels/labels_more/priority/due/rule/status`, project icon inlined into `<!--MILLY_PROJECT_ICON-->` because widgets have no network access.

## Global Constraints

- Bot API widget state is limited to 1024 UTF-8 bytes; HTML is limited to 32768 bytes and 4096 bytes after zlib level 9.
- Widgets have no network access; static icon files must be inlined into the sent HTML.
- User text is rendered through `textContent`; never inject user text into HTML.
- Do not add runtime dependencies.
- Do not commit unless explicitly requested.

## Review Focus

- A project with no icon or an unknown icon must still render the default folder icon.
- More than three labels must render the first three plus the remaining count.
- Oversized Cyrillic titles, projects, and labels must keep the state within 1024 bytes.
- Every icon file must fit the widget's 4096-byte compressed limit.

---

### Task 1: Presenter state contract

**Files:**
- Modify: `src/backend/domain/task_management/models.py`
- Modify: `src/backend/application/task_management/reminder_presenter.py`
- Test: `tests/test_task_management_reminders.py`

**Interfaces:**
- Consumes: `ReminderContent`
- Produces: `ReminderLabel(name: str, color: str | None)`, `build_reminder_widget_state(...) -> str`

- [ ] **Step 1: Write failing presenter tests**

Add tests for labels, three-label cap, priority mapping, and oversized state with labels.

- [ ] **Step 2: Run tests and verify they fail**

Run: `poetry run pytest tests/test_task_management_reminders.py -q`
Expected: failures for missing `labels`/`priority`/`labels_more`.

- [ ] **Step 3: Implement `ReminderLabel`, extend `ReminderContent`, and serialize labels/priority**

Add up to three labels, `labels_more`, priority display mapping, and extend truncation to title, project, and label names.

- [ ] **Step 4: Run tests and verify they pass**

Run: `poetry run pytest tests/test_task_management_reminders.py -q`

### Task 2: Dispatcher data loading

**Files:**
- Modify: `src/backend/application/ports/collaborators.py`
- Modify: `src/backend/application/task_management/reminders.py`
- Modify: `src/backend/composition/task_management.py`
- Modify: `tests/task_management_fakes.py`
- Test: `tests/test_task_management_reminders.py`
- Test: `tests/test_port_contracts.py`

**Interfaces:**
- Consumes: `TaskReader.list_task_labels`, `SeriesReader.list_series_labels`, `PaletteRepository.get_palette_colors_by_ids`
- Produces: `ReminderContent.labels`, `ReminderContent.priority`, `ReminderContent.project_icon`

- [ ] **Step 1: Write failing dispatcher tests**

Seed a task with a label and priority, a series with a label, and assert the sent state.

- [ ] **Step 2: Run tests and verify they fail**

Run: `poetry run pytest tests/test_task_management_reminders.py -q`
Expected: missing labels/priority in state.

- [ ] **Step 3: Extend reader protocols and load label colors/priority/project icon**

Batch label colors through the palette repository and pass resolved data into `ReminderContent`.

- [ ] **Step 4: Run tests and verify they pass**

Run: `poetry run pytest tests/test_task_management_reminders.py tests/test_port_contracts.py -q`

### Task 3: Project icon inlining

**Files:**
- Modify: `src/backend/application/task_management/reminder_presenter.py`
- Modify: `src/backend/application/task_management/reminders.py`
- Test: `tests/test_task_management_reminders.py`

**Interfaces:**
- Produces: `render_reminder_widget_html(project_icon: str | None) -> str`

- [ ] **Step 1: Write failing icon tests**

Assert a known icon replaces the placeholder, an unknown icon leaves the template unchanged, and every icon fits the raw/compressed limits.

- [ ] **Step 2: Run tests and verify they fail**

Run: `poetry run pytest tests/test_task_management_reminders.py -q`
Expected: `render_reminder_widget_html` is missing.

- [ ] **Step 3: Implement icon loading, compaction, and fallback**

Read only known files from `static/icons/projects-icons/`, inline the selected SVG into the placeholder, and leave the default folder icon otherwise.

- [ ] **Step 4: Run tests and verify they pass**

Run: `poetry run pytest tests/test_task_management_reminders.py -q`

### Task 4: Full verification

- [ ] **Step 1: Run the project checks**

Run:

```bash
poetry run pytest -q
poetry run ruff check .
poetry run ruff format --check src tests
poetry run mypy src tests
graphify update .
```
