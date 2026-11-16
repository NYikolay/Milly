# Lazy Recurring Tasks (Google Tasks Model) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace eager 90-day recurring-task materialization with a Google Tasks-like model: one `task_series` template, virtual future occurrences, lazy `tasks` rows on completion/outdated/reminder/`This task`, stable `original_occurrence_on` identity, per-occurrence overrides, stop repeating, and three delete scopes.

**Architecture:** `POST /tasks` is the only create entry. A recurring create writes only a `task_series` template and returns a virtual first occurrence (`id=null`). Future occurrences are computed by a pure domain recurrence policy; `tasks` rows appear only on completion, outdated materialization, reminder-window materialization, or a local `This task` edit. `All tasks` updates the template and every non-deleted materialized task while skipping fields recorded in `overridden_fields`. `This and following` editing is not supported; only deletion uses it. Stop repeating detaches history, locks it from recurrence, and soft-deletes the template irreversibly.

**Tech Stack:** Python 3.14, FastAPI 0.156.x, Pydantic 2.x, SQLAlchemy 2.x async, PostgreSQL, Alembic, Taskiq, pytest, zoneinfo.

**Spec (binding authority):** `docs/superpowers/specs/2026-11-13-lazy-recurring-tasks-design.md`

---

## Global Constraints

- Required process: SOLID + KISS + TDD. Write the failing test before implementation.
- Every new/changed function, method, and class needs an English docstring; update the docstring in the same change when signature, behavior, or raised exceptions change.
- Layer boundaries: `core.errors` knows no FastAPI/HTTP; `api` may depend on `core.errors`; `composition` is the only composition root; `main.py` only assembles.
- All API errors use the flat envelope via `ErrorCode`/`ERROR_SPECS`. No string error codes in routes. `message` is technical English; `description` is Russian client text; `request_id` always matches `X-Request-ID`; no request bodies, tokens, SQL, stack traces, or Pydantic `input`/`ctx`/`url` in `details`.
- New/changed routers use `StandardizedAPIRouter` and document `400`, `404`, `422`, `500`, `503`. There is **no user-facing `409`** for recurring tasks.
- Supported local dates: `2025-01-01..2100-12-31` (`MIN_SUPPORTED_DATE..MAX_SUPPORTED_DATE`). Supported aware datetimes: `2025-01-01T00:00:00Z..2100-12-31T23:59:59.999999Z`.
- `repeat.period` is `day|week|month|year`; `repeat.interval` is an integer `1..99`.
- `repeat.end` is one of `{"type":"never"}`, `{"type":"after_count","count":1..99}` (count includes the first occurrence), `{"type":"until","date":"YYYY-MM-DD"}` (inclusive, `>= due_date`/`starts_on`).
- Month/year arithmetic is anchored to `starts_on`, clamps to the last day of the target month, and never accumulates drift.
- `all_day=true` forbids `due_time`; `all_day=false` requires `due_time`. `due_date` is always required.
- `due_at`: for timed tasks the localized `due_date + due_time`; for all-day tasks the end of the local day (`23:59:59.999999`). Reminder anchors for all-day use the start of the local day.
- `deadline_at` is allowed only for one-off tasks (`series_id IS NULL`) and must be `>= due_at` (timed) or `>= the start of due_date` (all-day). Recurring tasks reject deadlines at API, service, and DB level.
- `OCCURRENCE_READ_HORIZON_DAYS = 90`. The horizon only computes virtual occurrences; it never writes rows.
- New series receive `materialized_through = now`; no past backfill. Archived/deleted-project series advance the watermark without creating rows.
- The only materialization triggers are completion, outdated processing, reminder-window processing, and a `This task` edit. No speculative future rows.
- Project progress counters remain based on materialized tasks only; `today_progress` includes virtual open occurrences for today and persisted completed tasks.
- Occurrence identity: `original_occurrence_on` is stable; API `occurrence_on` equals it; `due_date` is the current date and may be moved by `This task`. Duplicate `due_date` values inside one series are allowed.
- Uniqueness: partial unique `(series_id, original_occurrence_on)` where `series_id IS NOT NULL AND deleted_at IS NULL`. There is no unique `(series_id, due_date)`.
- `overridden_fields` may contain only: `title`, `description`, `priority`, `label_ids`, `reminders_enabled`, `reminders`, `due_date`, `due_time`, `all_day`. Never `project_id` or `timezone`.
- `repeat_cutoff_on` is exclusive, permanent, and only decreases (except clamped to a new `starts_on`). Truncation never uses `repeat_count`, so it works for series with more than 99 occurrences.
- `scope` is always a query parameter, never a body field.
  - `PATCH` scopes: `this|all`; `this_and_following` is `422 validation_error`; missing scope for a series task is `400`.
  - `DELETE` scopes: `this|this_and_following|all`; missing scope for a series task is `400`.
  - One-off tasks do not take `scope` (delete may accept only `this`).
- Instance reminders created from a series template have `single_shot=true`. After successful or final failed delivery `next_run_at=NULL`; project resume must not re-arm a delivered single-shot reminder. Template reminders keep `single_shot=false`.
- Scheduled reminder wall time uses `tasks.timezone`; series templates use the series timezone; existing reminder rows keep their stored timezone on migration.
- Completing an existing open persisted occurrence must set `completed_at=now`, cancel deliveries, and clear slots. Completing an already completed row is idempotent.
- Stop repeating: `PATCH task/occurrence` with `scope=all` and explicit `repeat:null`. Materialize the selected virtual occurrence, apply content, detach all non-deleted materialized tasks (`series_id=NULL`, `original_occurrence_on=NULL`, `overridden_fields=[]`, `recurrence_locked=true`), soft-delete the template. Irreversible.
- Migration revision is `0007_lazy_recurring_tasks`, `down_revision = "0006_telegram_bot_api_version"`. The final schema has no `frequency`, `interval_days`, `ends_on`, or `generated_through`.
- `TaskReminder.interval_days` remains (it is a reminder cadence, not a series field) and is not a stale symbol.
- Old `SeriesFrequency`/`TaskRecurrence` enums and old entity fields stay only until the Task 15 cleanup; no new code may read them after Task 2.
- This is a cross-cutting type/schema migration. Each task must make its targeted test cycle pass; the full suite may remain red until Task 16. Never make a red legacy test pass by reintroducing a removed field.
- Commits happen in the isolated worktree; do not push or merge.
- Verification commands: `poetry run pytest -q`, `poetry run ruff check .`, `poetry run ruff format --check src tests`, `poetry run mypy src tests`, `graphify update .`.

### Exact API error messages

| HTTP | `code` | `message` | `description` |
| --- | --- | --- | --- |
| 400 | `bad_request` | `All-day tasks must not include due_time` | `Для задачи на весь день нельзя указывать время.` |
| 400 | `bad_request` | `Timed tasks require due_time` | `Укажите время задачи или отметьте её как задачу на весь день.` |
| 400 | `bad_request` | `Recurring tasks do not accept a deadline` | `У повторяющихся задач не может быть дедлайна.` |
| 400 | `bad_request` | `Deadline must not be before the task due time` | `Дедлайн не может быть раньше срока задачи.` |
| 400 | `bad_request` | `Edit scope is required for recurring task occurrences` | `Укажите область изменения повторяющейся задачи.` |
| 400 | `bad_request` | `Recurrence can only be changed for all tasks` | `Повторение задачи меняется для всех задач серии.` |
| 400 | `bad_request` | `Project can only be changed for all tasks` | `Проект задачи меняется для всех задач серии.` |
| 400 | `bad_request` | `Timezone can only be changed for all tasks` | `Часовой пояс задачи меняется для всех задач серии.` |
| 400 | `bad_request` | `This task cannot be made recurring again` | `Эту задачу нельзя снова сделать повторяющейся.` |
| 400 | `bad_request` | `Deletion scope is required for recurring task occurrences` | `Укажите область удаления повторяющейся задачи.` |
| 400 | `bad_request` | `Series occurrence date is not on the recurrence grid` | `Эту дату нельзя использовать для усечения серии.` |
| 404 | `not_found` | `Task occurrence not found` | `Экземпляр повторяющейся задачи не найден.` |

`422 validation_error` is used for: missing `due_date`, invalid `due_time` range, `repeat.interval` outside `1..99`, `repeat.end.count` outside `1..99`, `repeat.end.until < due_date`, invalid/unknown `scope`, `this_and_following` on `PATCH`, invalid `repeat.period`, and `repeat:null` on `PATCH /task-series/{id}`.

### Forbidden stale reasoning

- No "A1" terminology, no A1-only edit mode, and no conditional "date edit only for completed rows".
- No `repeat_count` truncation; truncation uses only `repeat_cutoff_on`.
- No `All tasks` propagation that overwrites fields listed in `overridden_fields`.
- No "timezone is never accepted by PATCH": timezone is accepted only with `scope=all`.
- No unique `(series_id, due_date)`.
- No `409` and no `ConflictError` mapping for duplicate dates.
- No `POST /task-series`, no 90-day eager generation, no `generate_task_series`.
- No final `frequency`/`interval_days`/`ends_on`/`generated_through`; no final `SeriesFrequency`/`TaskRecurrence`.
- No virtual occurrence rows written "just in case".

## Review Focus

| Risk | Required behavior | Owning task tests |
| --- | --- | --- |
| Moved occurrence identity `20.11 -> 14.11` | After `This task` moves the 20.11 occurrence to 14.11, 14.11 still has its normal occurrence; the moved task answers on original date 20.11 and is deleted by `original_occurrence_on`, never by `due_date`. | Task 9 `test_this_task_move_20_11_to_14_11_preserves_identity`, `test_delete_this_moved_task_keeps_regular_14_11_instance`; Task 10 occurrence deletion tests; Task 16 integration scenario. |
| `overridden_fields` merge including nulls | A field explicitly set to `null` via `This task` is recorded and is not overwritten by a later `All tasks`; scalar, label, and reminder fields all obey the same skip rule. | Task 9 `test_this_task_null_override_survives_all_tasks`, `test_all_tasks_skips_each_overridden_content_field`, `test_all_tasks_skips_overridden_reminder_fields`; Task 6 `test_series_content_update_skips_overridden_fields`; Task 16 integration. |
| `>99` cutoff permanence | `this_and_following` on a series with more than 99 occurrences sets a date cutoff (not `repeat_count`); changing `repeat` later does not resurrect dates. | Task 5 `test_truncate_cutoff_is_permanent_beyond_99_occurrences`; Task 6 `test_truncate_sets_cutoff_not_repeat_count`, `test_truncate_survives_repeat_expansion`; Task 9 delete-scope tests. |
| Single-shot reminder after delivery | Instance reminder becomes `single_shot=true`, `next_run_at=NULL` after delivery, and project resume does not re-arm a delivered one. | Task 5 `test_single_shot_reminder_maps_to_entity_and_row`; Task 8 materialization single-shot tests; Task 11 `test_single_shot_reminder_does_not_reschedule_after_delivery`, `test_resume_does_not_rearm_delivered_single_shot`. |
| All-day reminder anchor | `before_due` for all-day uses the start of the local `due_date`, while `due_at`/sorting uses end-of-day. | Task 1 `test_all_day_due_at_is_end_of_local_day`; Task 11 `test_all_day_before_due_anchors_at_start_of_local_day`, `test_all_day_scheduled_uses_local_wall_time`. |
| Complete open persisted row | If reminder/outdated already materialized an open row, `complete` must set `completed_at`, cancel deliveries, clear slots, and be idempotent for completed rows. | Task 8 `test_complete_open_persisted_occurrence_sets_completed_at_and_cancels_deliveries`, `test_complete_completed_occurrence_is_idempotent`; Task 10 complete tests; Task 13 route test. |
| Concurrent materialization/idempotency | Completion, outdated job, reminder job, and `This task` can race; series row is locked `FOR UPDATE`, `(series_id, original_occurrence_on)` is unique, and a conflict returns the existing row. | Task 4 `test_add_task_occurrence_is_idempotent_on_unique_conflict`; Task 5 candidate/lock tests; Task 8 `test_duplicate_materialization_returns_existing_row`, `test_jobs_use_for_update_skip_locked_and_commit_per_series`; Task 16 integration. |

---

### Task 1: Domain recurrence policy, enums, and repeat DTOs

**Files:**
- Modify: `src/backend/domain/enums.py`
- Modify: `src/backend/domain/task_management/models.py`
- Create: `src/backend/domain/task_management/recurrence.py`
- Test: `tests/test_task_management_recurrence.py` (create)

**Interfaces:**
- Produces in `domain/enums.py`: `RepeatPeriod(StrEnum)` (`DAY/WEEK/MONTH/YEAR`), `RepeatEndType(StrEnum)` (`NEVER/AFTER_COUNT/UNTIL`), `EditScope(StrEnum)` (`THIS/ALL`), `DeletionScope(StrEnum)` (`THIS/THIS_AND_FOLLOWING/ALL`). Keep `SeriesFrequency` and `TaskRecurrence` temporarily.
- Produces in `domain/task_management/models.py`: `RepeatEnd(type: RepeatEndType, count: int | None = None, until: date | None = None)`, `RepeatRule(period: RepeatPeriod, interval: int = 1, end: RepeatEnd = RepeatEnd(RepeatEndType.NEVER))`, and the alias `RepeatInput = RepeatRule` documented in the module docstring.
- Produces in `recurrence.py`:
  - `validate_repeat_rule(rule: RepeatRule, starts_on: date) -> None`.
  - `add_months_clamped(value: date, months: int) -> date`.
  - `add_years_clamped(value: date, years: int) -> date`.
  - `occurrence_dates_between(rule, starts_on, start_on, end_on) -> tuple[date, ...]` (inclusive bounds).
  - `occurrence_on_or_after(rule, starts_on, lower_bound) -> date | None`.
  - `occurrence_index(rule, starts_on, occurrence_on) -> int | None` (0-based).
  - `next_occurrence(rule, starts_on, after) -> date | None`.
  - `is_occurrence(rule, starts_on, occurrence_on) -> bool`.
  - `localize_occurrence(occurrence_on: date, time_of_day: time | None, timezone: str, *, all_day: bool) -> datetime` (all-day returns end-of-day).
- Consumes `localize_wall_time`, `MIN_SUPPORTED_DATE`, `MAX_SUPPORTED_DATE` from `src/backend/domain/task_management/policies.py`.

- [ ] **Step 1: Write failing recurrence tests**

Create `tests/test_task_management_recurrence.py` with exact assertions:
- `test_monthly_clamps_without_accumulated_drift`: anchor 2026-01-31, interval 1 -> `31.01, 28.02, 31.03, 30.04`; `add_months_clamped(2028-02-29, 12) == 2029-02-28`.
- `test_yearly_leap_day_clamps_and_recovers`: 2028-02-29 yearly -> `2029-02-28`, `2032-02-29`.
- `test_day_week_month_year_intervals_one_and_99`: weekly interval 2 keeps the weekday; interval 99 stays on the grid.
- `test_after_count_includes_first_occurrence`: count 3 on a daily rule returns exactly 3 dates; `occurrence_index(..., third) == 2`; absent after end.
- `test_until_is_inclusive`: until 2026-09-20 with starts 2026-09-11 and interval 5 -> `09-11, 09-16`; `until == starts_on` yields one occurrence.
- `test_until_before_starts_on_is_rejected` and `test_interval_and_count_bounds`: interval/count 0 and 100 raise `ValueError`.
- `test_occurrence_on_or_after_next_occurrence_and_is_occurrence`: lower bound between grid dates returns the next grid date; clamped dates count as occurrences.
- `test_dst_gap_and_fold_use_localize_wall_time`: Berlin 2026-03-29 02:30 -> first valid moment; autumn fold uses `fold=0`.
- `test_all_day_due_at_is_end_of_local_day`: `localize_occurrence(date(2026,11,15), None, "Europe/Moscow", all_day=True)` has wall time `23:59:59.999999`.
- `test_supported_date_bounds_and_overflow`: starts on `MIN_SUPPORTED_DATE`, moving past `MAX_SUPPORTED_DATE` stops instead of overflowing.
- `test_scope_enums_match_api_contract`: `EditScope` values are exactly `this|all`; `DeletionScope` values are exactly `this|this_and_following|all`.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_task_management_recurrence.py -q`
Expected: FAIL (missing enums, DTOs, and `recurrence` module).

- [ ] **Step 3: Implement the policy**

Implement the anchored arithmetic (`day` + k*interval, `week` + 7*k*interval, calendar months/years), approximate index plus backward/forward correction, inclusive `until`, exclusive `after_count` via `index >= count`, and supported-date clamping. Use `localize_wall_time`; for all-day return `datetime.combine(occurrence_on, time(23, 59, 59, 999999))` localized in the task/series timezone. Validate end-type consistency and `until >= starts_on`. Do not remove old enums or old entity fields yet.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_task_management_recurrence.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/backend/domain/enums.py src/backend/domain/task_management/models.py src/backend/domain/task_management/recurrence.py tests/test_task_management_recurrence.py
git commit -m "feat: add lazy recurrence policy and repeat DTOs"
```

---

### Task 2: Domain entities, DTOs, and fakes

**Files:**
- Modify: `src/backend/domain/entities.py`
- Modify: `src/backend/domain/task_management/models.py`
- Modify: `tests/task_management_fakes.py`
- Test: `tests/test_domain_entities.py`
- Test: `tests/test_task_management_domain_models.py` (create)

**Interfaces:**
- `Task` gains `due_date: date`, `due_time: time | None`, `all_day: bool = False`, `timezone: str = "UTC"`, `deadline_at: datetime | None = None`, `recurrence_locked: bool = False`, `original_occurrence_on: date | None = None`, `overridden_fields: list[str] = field(default_factory=list)`. `due_at` remains required.
- `TaskReminder` gains `single_shot: bool = False`.
- `TaskSeries` gains `all_day: bool = False`, `repeat_period: str = "day"`, `repeat_interval: int = 1`, `repeat_end_type: str = "never"`, `repeat_count: int | None = None`, `repeat_until: date | None = None`, `repeat_cutoff_on: date | None = None`, `materialized_through: datetime`; `time_of_day` becomes `time | None`. Old fields remain temporarily and are never read by new code; Task 15 deletes them.
- New `TaskSeriesExclusion(id: int = 0, user_id: int, series_id: int, occurrence_on: date, created_at: datetime = ...)`.
- `TaskDetail` replaces `recurrence` with `series: TaskSeries | None`, `repeat: RepeatRule | None`, `is_virtual: Literal[False] = False`, `is_exception: bool = False`. `is_exception == bool(task.overridden_fields)`.
- New `VirtualTaskDetail(series, labels, reminders, project, occurrence_on: date, due_at: datetime, repeat: RepeatRule, is_virtual: Literal[True] = True, is_exception: Literal[False] = False)`. Add `TaskItem = TaskDetail | VirtualTaskDetail`.
- `TaskFilters`: `recurrence: Literal["all", "one_off", "recurring"] = "all"`, add `repeat_period: RepeatPeriod | None = None`.
- `TaskListCursor`: `due_date: date`, `all_day: bool`, `due_time: time | None`, `source: Literal["task", "series"]`, `task_id: int | None`, `series_id: int | None`.
- `TaskPage.items: Sequence[TaskItem]`.
- `tests/task_management_fakes.py`: `make_task` defaults new fields consistently (`due_date` from `due_at` when omitted), `make_series` defaults repeat fields and `materialized_through=fixed_now()`, new `make_exclusion`; `FakeTaskManagementRepository` stores `exclusions` and `insert_exclusion`.

- [ ] **Step 1: Write failing entity/DTO tests**

Test names and assertions:
- `test_task_exposes_all_day_deadline_and_override_fields`: constructing `make_task(all_day=True, due_time=None)` yields `all_day=True`, `due_time is None`, `timezone="UTC"`, `deadline_at is None`, `recurrence_locked is False`, `overridden_fields == []`.
- `test_task_series_exposes_repeat_cutoff_and_materialized_through`: repeat defaults `day/1/never`, nullable `time_of_day`, `repeat_cutoff_on is None`, `materialized_through == fixed_now()`.
- `test_virtual_detail_has_no_task_id_and_original_date`: `VirtualTaskDetail.is_virtual is True`, `is_exception is False`, `occurrence_on` equals the grid date.
- `test_persisted_detail_flags_overrides`: a task with `original_occurrence_on != due_date` and non-empty `overridden_fields` produces `is_exception is True`.
- `test_cursor_carries_virtual_source_and_due_time`: cursor source `series`, `task_id=None`, `series_id=7`.
- `test_task_filters_use_new_recurrence_literals`: `one_off|recurring` accepted, legacy `regular|periodic` rejected.
- `test_fake_repository_round_trips_exclusions`: `insert_exclusion` is idempotent by `(series_id, occurrence_on)`.

```python
def test_task_exposes_all_day_deadline_and_override_fields() -> None:
    task = make_task(all_day=True, due_time=None)
    assert (task.all_day, task.due_time, task.timezone) == (True, None, "UTC")
    assert task.deadline_at is None and task.recurrence_locked is False
    assert task.overridden_fields == []
```

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_domain_entities.py tests/test_task_management_domain_models.py -q`
Expected: FAIL (missing fields/classes/factories).

- [ ] **Step 3: Implement entities, DTOs, and fakes**

Use frozen dataclasses for DTOs and mutable dataclasses for entities. Keep `TaskSeries.materialized_through` non-optional and place required fields before defaulted fields. Document the temporary deprecated series fields in the class docstring and mark them "do not use after Task 2". Reassign `overridden_fields` lists; never mutate JSONB-shaped lists in place.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_domain_entities.py tests/test_task_management_domain_models.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/backend/domain/entities.py src/backend/domain/task_management/models.py tests/task_management_fakes.py tests/test_domain_entities.py tests/test_task_management_domain_models.py
git commit -m "feat: extend domain entities for virtual occurrences"
```

---

### Task 3: ORM models and Alembic 0007

**Files:**
- Modify: `src/backend/models/task.py`
- Modify: `src/backend/models/task_series.py`
- Modify: `src/backend/models/task_reminder.py`
- Create: `src/backend/models/task_series_exclusion.py`
- Modify: `src/backend/models/__init__.py`
- Create: `alembic/versions/0007_lazy_recurring_tasks.py`
- Test: `tests/test_task_management_models.py`
- Test: `tests/test_task_management_migration.py`

**Interfaces:**
- `TaskRow` columns: `due_date DATE NOT NULL`, `due_time TIME NULL`, `all_day BOOLEAN NOT NULL DEFAULT false`, `timezone VARCHAR(64) NOT NULL`, `deadline_at TIMESTAMPTZ NULL`, `recurrence_locked BOOLEAN NOT NULL DEFAULT false`, `original_occurrence_on DATE NULL`, `overridden_fields JSONB NOT NULL DEFAULT '[]'`.
- `TaskRow` checks: all-day/time exclusivity, `deadline_at IS NULL OR series_id IS NULL`, `(series_id IS NULL AND original_occurrence_on IS NULL) OR (series_id IS NOT NULL AND original_occurrence_on IS NOT NULL)`, `jsonb_typeof(overridden_fields)='array'`.
- `TaskRow` indexes: drop `uq_tasks_series_id_due_at`; add partial unique `uq_tasks_series_id_original_occurrence_on (series_id, original_occurrence_on) WHERE series_id IS NOT NULL AND deleted_at IS NULL`; add `ix_tasks_user_id_due_date_due_time_id (user_id, due_date, all_day, due_time, id) WHERE deleted_at IS NULL`; add `ix_tasks_user_id_series_id_original_occurrence_on (user_id, series_id, original_occurrence_on) WHERE deleted_at IS NULL`; keep other tenant indexes.
- `TaskSeriesRow` columns: `repeat_period`, `repeat_interval`, `repeat_end_type`, `repeat_count`, `repeat_until`, `repeat_cutoff_on`, `all_day`, nullable `time_of_day`, `materialized_through`; remove `frequency`, `interval_days`, `ends_on`, `generated_through` plus their checks/indexes.
- `TaskSeriesRow` checks and indexes exactly as spec 9.1, including `repeat_cutoff_on IS NULL OR repeat_cutoff_on >= starts_on` and the two partial `materialized_through` indexes.
- `TaskReminderRow.single_shot BOOLEAN NOT NULL DEFAULT false`.
- New `TaskSeriesExclusionRow` table `task_series_exclusions` with identity `id`, `user_id`, `series_id`, `occurrence_on`, `created_at`, unique `(series_id, occurrence_on)`, composite FK `(series_id, user_id) -> task_series(id, user_id) ON DELETE CASCADE`, index `(user_id, series_id)`.
- Migration `0007_lazy_recurring_tasks` with `down_revision = "0006_telegram_bot_api_version"`; revision id is 24 chars.

- [ ] **Step 1: Write failing model and migration tests**

- `test_task_series_matches_lazy_schema`: new repeat/cutoff/all-day/materialized columns present; `time_of_day` nullable; old columns absent; checks declared.
- `test_tasks_have_occurrence_identity_and_override_columns`: new columns present; `original_occurrence_on` nullable; `overridden_fields` is JSONB with default `[]`.
- `test_no_unique_series_due_date_but_unique_series_occurrence`: the old partial unique index is absent; the new partial unique index and `ix_tasks_user_id_due_date_due_time_id` are present.
- `test_multiple_series_tasks_may_share_due_date`: model-level assertion and a comment pointing to the DB partial unique key.
- `test_exclusions_table_registered_with_composite_fk`: table in `Base.metadata`, unique `(series_id, occurrence_on)`, FK target `task_series(id, user_id)`.
- `test_task_reminders_have_single_shot_default_false`.
- `test_migration_0007_chain_and_revision_length`: `0006 -> 0007`, revision id <= 32 chars.
- `test_migration_0007_backfills_series_and_tasks`: rendered SQL contains `repeat_period = 'day'`, `LEAST(interval_days, 99)`, `repeat_end_type`, `original_occurrence_on`, `overridden_fields`, `single_shot`.
- `test_migration_0007_preserves_existing_reminder_timezone`: migration does not rewrite `task_reminders.timezone`; only `single_shot` is backfilled.
- `test_migration_0007_deletes_future_eager_rows`: rendered SQL contains `DELETE FROM tasks` with `series_id IS NOT NULL`, `completed_at IS NULL`, `due_at > now()`, `deleted_at IS NULL`.
- `test_migration_0007_drops_old_columns_and_replaces_unique_index`: rendered SQL drops `frequency`, `interval_days`, `ends_on`, `generated_through`, `uq_tasks_series_id_due_at`; creates `uq_tasks_series_id_original_occurrence_on`.
- `test_migration_0007_downgrade_renders_lossy_mapping`: daily/interval 1 -> `daily`, others -> `periodic`; documented as lossy.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_task_management_models.py tests/test_task_management_migration.py -q`
Expected: FAIL (old schema and missing revision).

- [ ] **Step 3: Implement models and migration**

Migration order: add nullable columns and `single_shot`; backfill series (`daily -> day/1`, `periodic -> day/LEAST(interval_days,99)`, `ends_on` -> `until`, `materialized_through=now()`); backfill tasks (`due_date`/`due_time` from `due_at` in series/user timezone, `timezone`, `original_occurrence_on=due_date` for series rows, `overridden_fields='[]'`, `deadline_at=NULL`, `recurrence_locked=false`); set `single_shot=true` for reminders whose `task_id` belongs to a series task; physically delete future eager open rows; set NOT NULL; add checks; drop old columns/checks/indexes; replace the unique index; create exclusions and new indexes. Do not rewrite existing `task_reminders.timezone`; preserve stored values. Downgrade recreates old columns with documented lossy normalization and drops new structures.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_task_management_models.py tests/test_task_management_migration.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/backend/models alembic/versions/0007_lazy_recurring_tasks.py tests/test_task_management_models.py tests/test_task_management_migration.py
git commit -m "feat: add lazy recurring task schema and migration"
```

---

### Task 4: Task repository and mappers

**Files:**
- Modify: `src/backend/application/ports/task_management.py`
- Modify: `src/backend/infrastructure/persistence/sqlalchemy/task_repository.py`
- Modify: `src/backend/infrastructure/persistence/sqlalchemy/mappers.py`
- Test: `tests/test_task_management_repository.py`
- Test: `tests/test_sqlalchemy_mappers.py`

**Interfaces:**
- `TaskRepository` adds:
  - `get_task_by_series_occurrence(user_id, series_id, original_occurrence_on, *, for_update=False, include_deleted=False) -> Task | None`
  - `list_tasks_in_due_date_range(user_id, start_on, end_on, *, after: TaskListCursor | None, limit: int, filters: TaskFilters) -> Sequence[Task]`
  - `list_series_tasks_by_date(user_id, series_id, due_date) -> Sequence[Task]`
  - `list_series_due_dates(user_id, series_id, start_on, end_on) -> set[date]` returning non-deleted `original_occurrence_on` values.
  - `list_series_tasks_after_occurrence(user_id, series_id, occurrence_on) -> Sequence[Task]`
  - `add_task_occurrence(task: Task) -> Task` (idempotent on the partial unique key)
  - `update_series_tasks_content_skipping_overrides(user_id, series_id, *, values: Mapping[str, object]) -> int`
  - `set_series_tasks_project(user_id, series_id, project_id: int | None) -> int`
  - `soft_delete_series_tasks_from_occurrence(user_id, series_id, occurrence_on, now) -> int`
  - `soft_delete_all_series_tasks(user_id, series_id, now) -> int`
- `list_tasks` stays for unfiltered persistence and uses the new ordering key.
- Reuse existing `list_task_labels_for_tasks` and `list_task_reminders_for_tasks` for materialization snapshots; add a bulk helper only if the current two-query shape cannot serve a batch.
- Mappers: `task_to_row`/`task_to_entity` cover `due_date`, `due_time`, `all_day`, `timezone`, `deadline_at`, `recurrence_locked`, `original_occurrence_on`, `overridden_fields`; series mapper covers repeat fields/cutoff/materialized watermark; reminder mapper covers `single_shot`; new exclusion row/entity mapper.
- Consumes `Task`/`TaskSeries`/`TaskSeriesExclusion` entities and `TaskListCursor`.

- [ ] **Step 1: Write failing repository/mapper tests**

- `test_get_task_by_series_occurrence_uses_original_date_and_tenant`: SQL filters `user_id`, `series_id`, `original_occurrence_on`; optional `deleted_at IS NULL`; `FOR UPDATE` only when requested.
- `test_list_tasks_filters_by_local_due_date_and_new_cursor_key`: SQL uses `tasks.due_date BETWEEN ...`; ORDER BY `(due_date, all_day, due_time, id)`; no UTC `due_at` day bounds.
- `test_list_series_due_dates_returns_original_occurrences`: multiple tasks on one `due_date` still return their distinct `original_occurrence_on` values.
- `test_add_task_occurrence_is_idempotent_on_unique_conflict`: an `ON CONFLICT`/`IntegrityError` path re-selects and returns the existing non-deleted row; no exception leaks.
- `test_update_series_task_content_skips_overridden_fields_per_column`: one UPDATE per content column with a JSONB guard such as `NOT (overridden_fields @> '["title"]'::jsonb)`; `updated_at` set explicitly.
- `test_set_series_tasks_project_updates_all_non_deleted_tasks`: no `overridden_fields` guard for project.
- `test_soft_delete_series_tasks_from_occurrence_uses_original_date`: rows at or after the original date are soft-deleted, moved `due_date` values do not affect selection.
- `test_task_mapper_round_trip_preserves_lazy_fields` and `test_series_reminder_and_exclusion_mappers_round_trip_new_fields`.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_task_management_repository.py tests/test_sqlalchemy_mappers.py -q`
Expected: FAIL (missing methods/columns/mapper fields).

- [ ] **Step 3: Implement ports, SQLAlchemy repository methods, and mappers**

Repositories flush only; never commit. All statements are tenant-scoped by `user_id`. Lock order is series-before-task. Use `overridden_fields` JSONB containment checks per column; never mutate JSONB lists in place. The idempotent insert catches the unique conflict and re-selects; do not translate duplicate dates into a user-facing conflict.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_task_management_repository.py tests/test_sqlalchemy_mappers.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/backend/application/ports/task_management.py src/backend/infrastructure/persistence/sqlalchemy/task_repository.py src/backend/infrastructure/persistence/sqlalchemy/mappers.py tests/test_task_management_repository.py tests/test_sqlalchemy_mappers.py
git commit -m "feat: add occurrence-aware task repository operations"
```

---

### Task 5: Series and reminder repositories

**Files:**
- Modify: `src/backend/application/ports/task_management.py`
- Modify: `src/backend/infrastructure/persistence/sqlalchemy/series_repository.py`
- Modify: `src/backend/infrastructure/persistence/sqlalchemy/reminder_repository.py`
- Test: `tests/test_task_management_repository.py`
- Test: `tests/test_sqlalchemy_mappers.py`

**Interfaces:**
- `SeriesRepository` adds:
  - `list_active_series(user_id) -> Sequence[TaskSeries]`
  - `list_materialization_candidates(now, limit) -> Sequence[tuple[int, int]]` (user_id, series_id); includes archived/deleted-project series so their watermark can advance.
  - `list_reminder_materialization_candidates(now, window_end, limit) -> Sequence[tuple[int, int]]`; excludes archived/deleted projects.
  - Reuse the existing `get_series(user_id, series_id, for_update=True, include_deleted=...)`; do not add a duplicate lock method.
  - `add_exclusion(user_id, series_id, occurrence_on) -> None` (idempotent)
  - `list_exclusions(user_id, series_id, start_on, end_on) -> set[date]`
  - `has_exclusion(user_id, series_id, occurrence_on) -> bool`
  - `set_materialized_through(series, value, *, force=False) -> None` (monotonic unless `force`)
  - `truncate_series(series, cutoff_on) -> None` (sets `LEAST(existing, cutoff_on)`)
- `ReminderRepository` adds `has_sent_delivery(user_id, reminder_id) -> bool`; maps `single_shot` on add/save/list; `update_reminder_next_run_at(reminder, None)` remains the delivery stop primitive.
- Consumes `TaskSeriesExclusion` entity and `TaskSeries`/`TaskReminder`.

- [ ] **Step 1: Write failing tests**

- `test_list_active_series_excludes_soft_deleted_templates`.
- `test_materialization_candidates_include_archived_and_deleted_projects_for_watermark_advance`: candidate query filters `materialized_through < now` and `deleted_at IS NULL`, but does not filter project archived/deleted.
- `test_materialization_candidates_use_for_update_skip_locked`.
- `test_reminder_candidates_use_template_slots_and_skip_archived_projects`.
- `test_add_exclusion_is_idempotent_and_tenant_scoped`.
- `test_truncate_series_only_decreases_cutoff`: existing 2026-12-01 + new 2026-11-20 -> 2026-11-20; reverse order leaves 2026-11-20.
- `test_truncate_cutoff_is_permanent_beyond_99_occurrences`: a daily series with 150 materialized/future grid dates truncates by date, not `repeat_count`.
- `test_set_materialized_through_is_monotonic_without_force`: no decrease; `force=True` only used by explicit schedule reset.
- `test_single_shot_reminder_maps_to_entity_and_row`.
- `test_has_sent_delivery_detects_sent_single_shot`.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_task_management_repository.py tests/test_sqlalchemy_mappers.py -q`
Expected: FAIL (missing series/exclusion/reminder methods and `single_shot`).

- [ ] **Step 3: Implement repositories**

Flush only. Candidate queries use `FOR UPDATE SKIP LOCKED` and return stable `(user_id, series_id)` tuples. Exclusion insert uses `ON CONFLICT DO NOTHING`. `truncate_series` uses SQL `LEAST` so the cutoff can only decrease. Do not reset `repeat_count`; it is unrelated to truncation. Reminder selection keeps existing ordering and timezone storage; only the `single_shot` flag and delivery-stop behavior change.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_task_management_repository.py tests/test_sqlalchemy_mappers.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/backend/application/ports/task_management.py src/backend/infrastructure/persistence/sqlalchemy/series_repository.py src/backend/infrastructure/persistence/sqlalchemy/reminder_repository.py tests/test_task_management_repository.py tests/test_sqlalchemy_mappers.py
git commit -m "feat: add series materialization and exclusion repositories"
```

---

### Task 6: Series template lifecycle

**Files:**
- Modify: `src/backend/application/task_management/series.py`
- Modify: `src/backend/application/ports/task_management.py` (only if a missing helper is needed)
- Test: `tests/test_task_management_series.py`

**Interfaces:**
- `SeriesService.create(user_id, *, title, description, priority, due_date, due_time, all_day, timezone, repeat, project_id, label_ids, reminders_enabled, reminders, now) -> TaskSeries`: validates a repeat rule, stores template content/schedule/labels/reminders, sets `materialized_through=now`; creates no `tasks` rows.
- `SeriesService.create_from_task(user_id, task: Task, *, repeat: RepeatRule, now: datetime) -> TaskSeries`: builds a template from a one-off task for one-off -> recurring, attaches the task as the first materialized occurrence (`original_occurrence_on=task.due_date`, `overridden_fields=[]`), sets `materialized_through=now`; creates no future rows.
- `SeriesService.update(user_id, series_id, *, changes...) -> TaskSeries`: updates content and/or schedule; content propagates to all non-deleted materialized tasks with per-field override skip; schedule changes reset `materialized_through` and leave materialized `due_date`/`due_time`/`all_day`/`tasks.timezone` untouched; timezone affects the template and future virtuals only; project updates template and all tasks; `repeat` changes future virtuals only; cutoff clamps to a new `starts_on`.
- `SeriesService.truncate(user_id, series_id, occurrence_on, now) -> None`: cutoff at the selected original occurrence; first occurrence delegates to delete-all.
- `SeriesService.delete(user_id, series_id, now) -> None`: equivalent to delete scope `all`.
- `SeriesService.detach_all(user_id, series_id, now) -> None`: stop repeating: detach all non-deleted tasks, clear `overridden_fields`, set `recurrence_locked=true`, soft-delete template, cancel template/instance deliveries.
- `SeriesService` never calls a materializer or generation service.
- Consumes the recurrence policy, series/task/reminder repositories, and Task 4's skip-overrides content update.

- [ ] **Step 1: Write failing series tests**

- `test_create_template_writes_no_task_rows`: one series row, `repository.tasks == {}`, `materialized_through == fixed_now()`.
- `test_schedule_update_resets_watermark_without_moving_materialized_dates`: materialized task keeps its `due_date`/`due_at`; watermark becomes `now`; future virtuals use the new schedule.
- `test_timezone_update_affects_template_and_future_virtual_only`: materialized task timezone and reminder slots unchanged.
- `test_project_update_propagates_to_all_series_tasks`.
- `test_series_content_update_skips_overridden_fields`: title changes on the template and non-overridden tasks; an overridden title stays.
- `test_truncate_sets_cutoff_not_repeat_count`: after truncation, `repeat_count` is unchanged and `repeat_cutoff_on == occurrence_on`.
- `test_truncate_cutoff_is_permanent_beyond_99_occurrences`: no index/count derivation.
- `test_truncate_survives_repeat_expansion`: a later `repeat` change does not clear or increase the cutoff.
- `test_truncate_first_occurrence_equals_delete_all`.
- `test_cutoff_clamped_to_new_starts_on`: `starts_on >= cutoff` sets cutoff to `starts_on` (no future occurrences).
- `test_detach_all_locks_tasks_and_soft_deletes_template`: all non-deleted tasks have `series_id=None`, `original_occurrence_on=None`, `overridden_fields=[]`, `recurrence_locked=True`; template `deleted_at=now`.
- `test_delete_all_soft_deletes_history_and_template`.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_task_management_series.py -q`
Expected: FAIL (old frequency/interval/generation API).

- [ ] **Step 3: Implement the template lifecycle**

Remove materializer/generation calls. Use the recurrence policy for validation and grid checks. One helper applies content to the template and calls `update_series_tasks_content_skipping_overrides`; labels and reminders are synchronized separately with the same override skip. On schedule changes, update the template, clamp the cutoff, force `materialized_through=now`, and leave materialized task schedules untouched. All writes flush only; the request-scoped session commits after the response. Task 9 will consolidate the override merge into `occurrence_overrides.py`; behavior must not change.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_task_management_series.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/backend/application/task_management/series.py src/backend/application/ports/task_management.py tests/test_task_management_series.py
git commit -m "feat: make series templates lazy"
```

---

### Task 7: Task create, occurrence catalog, list merge, and today progress

**Files:**
- Modify: `src/backend/application/task_management/tasks.py`
- Modify: `src/backend/application/task_management/task_details.py`
- Create: `src/backend/application/task_management/occurrence_catalog.py`
- Test: `tests/test_task_management_tasks.py`
- Test: `tests/test_task_management_integration.py`

**Interfaces:**
- `TaskService.create(user_id, *, title, description, priority, due_date, due_time, all_day, timezone, deadline_at, project_id, label_ids, reminders_enabled, reminders, repeat) -> TaskDetail | VirtualTaskDetail`.
  - One-off: persists one task with `due_at`, `deadline_at`, `timezone` (request value or `users.timezone`), `recurrence_locked=False`, `original_occurrence_on=None`.
  - Recurring: validates repeat; creates only a template via `SeriesService.create`; returns `VirtualTaskDetail` with `id=None`, `series_id`, `occurrence_on=due_date`, `is_virtual=True`, `is_exception=False`, `repeat`.
- `OccurrenceCatalog.list_virtual(user_id, *, start_on, end_on, filters, now) -> Sequence[VirtualTaskDetail]` and `get_virtual(user_id, series, occurrence_on, now) -> VirtualTaskDetail | None`.
- `TaskService.list(user_id, filters, limit, after) -> TaskPage`: merges persisted tasks and virtual occurrences, dedupes by `(series_id, original_occurrence_on)`, and sorts by `(due_date, all_day, due_time, source_key)` where `source_key` is `task:{id}` or `series:{series_id}`. `recurrence=one_off` includes detached `recurrence_locked` tasks; `recurring` includes series tasks and virtuals; `repeat_period` matches templates only.
- `TaskService.today_progress(user_id) -> tuple[int, int]`: persisted total/completed plus virtual open occurrences for today (completed counts only persisted).
- `TaskDetails.detail/detail_virtual` produce both detail variants; `classify_recurrence` is no longer used by new paths and is deleted in Task 15. Load the template for persisted series tasks even when soft-deleted so `repeat` and `recurrence_locked` stay available on history.
- Consumes `SeriesService`, recurrence policy, series/task repositories, exclusions, and `OCCURRENCE_READ_HORIZON_DAYS`.

- [ ] **Step 1: Write failing service/integration tests**

- `test_create_recurring_task_persists_only_template_and_returns_virtual`: `isinstance(detail, VirtualTaskDetail)`, `detail.series.id` set, `repository.tasks == {}`, one series.
- `test_create_one_off_timed_all_day_and_deadline`: exact `due_at`, all-day `due_time=None`, deadline persisted.
- `test_create_all_day_with_time_returns_400_exact_message`, `test_create_timed_without_time_returns_400_exact_message`, `test_create_recurring_with_deadline_returns_400_exact_message`, `test_deadline_before_due_returns_400_exact_message`.
- `test_list_merges_persisted_and_virtual_without_duplicates`: a persisted completed occurrence suppresses the virtual duplicate.
- `test_list_date_includes_moved_persisted_task_and_normal_occurrence`: a task with `original_occurrence_on=20.11` and `due_date=14.11` appears on 14.11 with its normal 14.11 occurrence; both are returned (duplicate date allowed).
- `test_list_skips_exclusions_cutoff_repeat_end_and_archived_projects`.
- `test_list_overdue_includes_persisted_and_unmaterialized_virtual`: only unmaterialized virtual overdue occurrences are appended (race window).
- `test_list_recurrence_filters_include_locked_one_off_and_series`.
- `test_repeat_period_filter_matches_templates_only`.
- `test_list_date_filter_generates_virtual_outside_read_horizon`: a past/future explicit date still produces its virtual occurrence.
- `test_list_without_date_uses_90_day_horizon`: first virtual is `today`, last at most `today + 90`; no rows written.
- `test_today_progress_counts_virtual_and_persisted`.
- `test_repeat_after_count_one_has_no_future_virtuals`.
- Integration seed: `test_integration_create_recurring_list_virtual_complete`.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_task_management_tasks.py tests/test_task_management_integration.py -q`
Expected: FAIL (old signatures/catalog missing).

- [ ] **Step 3: Implement create, catalog, merge, progress**

Catalog: load active series, skip soft-deleted templates and archived/deleted projects, compute dates with `occurrence_dates_between`, skip exclusions, dates at/after `repeat_cutoff_on`, dates beyond `repeat.end`, and dates with an existing non-deleted task at `original_occurrence_on`. List: fetch persisted rows for the exact date or horizon; merge in memory with source keys; page with cursor. Never write virtual rows.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_task_management_tasks.py tests/test_task_management_integration.py -q`
Expected: PASS for the targeted tests.

- [ ] **Step 5: Commit**

```bash
git add src/backend/application/task_management/tasks.py src/backend/application/task_management/task_details.py src/backend/application/task_management/occurrence_catalog.py tests/test_task_management_tasks.py tests/test_task_management_integration.py
git commit -m "feat: create and list virtual task occurrences"
```

---

### Task 8: Occurrence materializer and Taskiq jobs

**Files:**
- Create: `src/backend/application/task_management/occurrence_materializer.py`
- Create: `src/backend/tasks/materialization.py`
- Modify: `src/backend/tasks/scheduler.py`
- Modify: `src/backend/tasks/broker.py`
- Test: `tests/test_task_materialization.py` (create)
- Test: `tests/test_task_management_reminders.py` (materialization subset)
- Test: `tests/test_task_management_tasks.py` (complete integration)

**Interfaces:**
- `OccurrenceMaterializer.materialize_occurrence(user_id, series_id, occurrence_on, *, completed: bool, reminder_mode: Literal["none", "future_scheduled", "due_window"], now: datetime) -> Task`.
- `OccurrenceMaterializer.materialize_outdated(now, limit=100) -> int`.
- `OccurrenceMaterializer.materialize_due_reminders(now, window_end, limit=100) -> int`.
- Tasks: `materialize_outdated_occurrences`, `materialize_due_occurrence_reminders`, both `@broker.task` with cron `* * * * *`.
- Consumes `SeriesRepository`, `TaskRepository`, `ReminderRepository`, recurrence policy, reminder policy; no `SeriesMaterializer`.

- [ ] **Step 1: Write failing materializer/job tests**

- `test_outdated_materialization_creates_open_row_and_advances_watermark`: one open row, `completed_at is None`, `original_occurrence_on` on the grid, watermark `now`.
- `test_outdated_materialization_is_idempotent`: second run creates 0 rows.
- `test_outdated_materialization_limits_100_and_resumes_next_run`: watermark moves to the last processed occurrence; the next run handles the rest.
- `test_archived_project_advances_watermark_without_rows`: `repository.tasks == {}`, watermark `now`.
- `test_complete_open_persisted_occurrence_sets_completed_at_and_cancels_deliveries`: existing open row is updated, active deliveries cancelled, slots cleared.
- `test_complete_completed_occurrence_is_idempotent`.
- `test_duplicate_materialization_returns_existing_row` and `test_concurrent_claim_returns_none_without_duplicate`.
- `test_reminder_window_materializes_only_the_due_occurrence`: one row, instance reminders; no future rows.
- `test_reminder_skips_excluded_cutoff_existing_and_moved_original_dates`: a moved task blocks its original date.
- `test_scheduled_reminder_on_non_occurrence_day_moves_to_next_occurrence`.
- `test_outdated_keeps_future_scheduled_and_drops_past_before_due`.
- `test_materialization_snapshots_labels_and_reminders_with_single_shot`: missing row only when absent; reminders get `single_shot=True`.
- `test_jobs_use_for_update_skip_locked_and_commit_per_series`; `test_job_cron_every_minute`.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_task_materialization.py -q`
Expected: FAIL (module/jobs missing).

- [ ] **Step 3: Implement the materializer and jobs**

Lock the series `FOR UPDATE`, validate grid/exclusion/cutoff/end or an existing persisted row, and create exactly one task snapshot with `original_occurrence_on=occurrence_on`, series timezone, all-day/timed fields, labels, and reminders. Completion snapshots `completed_at=now` and `next_run_at=None`. Outdated uses `(materialized_through, now]`, caps at 100 per series, skips archived rows but advances the watermark, and commits per series. Reminder materialization computes the nearest slot in the dispatch window, anchors `before_due` at start-of-day for all-day, moves `scheduled` off-grid slots to the next occurrence, and skips archived/excluded/cutoff dates. Register both jobs; remove the old 15-minute schedule in Task 15.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_task_materialization.py tests/test_task_management_tasks.py -q`
Expected: PASS for the targeted materialization/complete tests.

- [ ] **Step 5: Commit**

```bash
git add src/backend/application/task_management/occurrence_materializer.py src/backend/tasks/materialization.py src/backend/tasks/scheduler.py src/backend/tasks/broker.py tests/test_task_materialization.py tests/test_task_management_reminders.py tests/test_task_management_tasks.py
git commit -m "feat: materialize task occurrences lazily"
```

---

### Task 9: Overrides and task mutations

**Files:**
- Create: `src/backend/application/task_management/occurrence_overrides.py`
- Modify: `src/backend/application/task_management/task_mutations.py`
- Modify: `src/backend/application/task_management/series.py` (call the shared override helper)
- Test: `tests/test_task_management_tasks.py`
- Test: `tests/test_task_management_occurrences.py` (create)

**Interfaces:**
- In `occurrence_overrides.py`:
  - `CONTENT_OVERRIDE_FIELDS = frozenset({"title", "description", "priority", "label_ids", "reminders_enabled", "reminders"})`
  - `SCHEDULE_OVERRIDE_FIELDS = frozenset({"due_date", "due_time", "all_day"})`
  - `merge_overridden_fields(existing: Sequence[str], changed: Iterable[str]) -> list[str]`
  - `is_overridden(task: Task, field: str) -> bool`
  - `apply_this_task_changes(task: Task, changes: Mapping[str, object], *, now: datetime) -> list[str]` (normalizes all-day/time, recalculates `due_at`, returns the field names to record).
  - `apply_all_tasks_content(series: TaskSeries, tasks: Sequence[Task], changes: Mapping[str, object]) -> None` (skips per-field overrides, including null values).
  - `normalize_schedule(due_date, due_time, all_day, timezone) -> tuple[date, time | None, bool, datetime]`.
  - `reminder_slots_must_rebuild(changed_fields: Iterable[str]) -> bool` (true for schedule/reminder fields, false for title-only).
- `TaskMutationService.update(user_id, task_id, *, scope: EditScope | None = None, changes..., repeat: RepeatRule | None | UnsetType = UNSET, now: datetime) -> TaskDetail`.
- `TaskMutationService.delete(user_id, task_id, *, scope: DeletionScope | None = None, now: datetime) -> None`.
- `TaskMutationService.uncomplete(user_id, task_id, now) -> TaskDetail` (never recreates a soft-deleted series).
- `TaskService.complete` delegates open-row completion to the materializer primitive and remains idempotent.

- [ ] **Step 1: Write failing mutation/override tests**

- `test_this_task_content_updates_only_selected_task_and_records_overrides`: template and sibling tasks unchanged; `overridden_fields` contains the changed names.
- `test_this_task_null_override_survives_all_tasks`: `description` set to `None` via `This task` is recorded; a later `All tasks` description does not overwrite it.
- `test_all_tasks_skips_each_overridden_content_field`: parameterized over title/description/priority/label_ids/reminders_enabled/reminders.
- `test_all_tasks_updates_completed_and_overdue_content_but_preserves_dates`: completed stays completed; dates and timezones unchanged.
- `test_this_task_moves_occurrence_20_11_to_14_11_and_preserves_identity`: `due_date=14.11`, `original_occurrence_on=20.11`, `overridden_fields` includes `due_date`; 14.11 still has its normal occurrence; duplicate dates allowed.
- `test_this_task_move_to_occupied_due_date_is_allowed`.
- `test_this_task_rejects_repeat_project_and_timezone`: exact 400 messages for `repeat`, `project_id`, and `timezone`.
- `test_this_task_rejects_deadline_on_recurring`: exact `Recurring tasks do not accept a deadline`.
- `test_this_task_on_completed_occurrence_cancels_deliveries_and_keeps_slots_empty`.
- `test_all_tasks_schedule_changes_future_virtuals_only`: materialized dates/timezones unchanged; watermark reset.
- `test_all_tasks_project_changes_all_tasks_and_template`.
- `test_stop_repeating_detaches_all_and_locks`: all non-deleted tasks detached, `overridden_fields=[]`, `recurrence_locked=True`, template soft-deleted, repeat gone.
- `test_one_off_to_recurring_attaches_first_occurrence`: `series_id` set, `original_occurrence_on=due_date`, `overridden_fields=[]`, `materialized_through=now`, completed state preserved.
- `test_locked_task_cannot_become_recurring`: exact `This task cannot be made recurring again`.
- `test_one_off_to_recurring_rejects_remaining_deadline`.
- `test_uncomplete_does_not_recreate_soft_deleted_series` and `test_locked_task_stays_one_off_after_uncomplete`.
- `test_delete_this_uses_original_occurrence_and_adds_exclusion`.
- `test_delete_this_moved_task_keeps_regular_14_11_instance`: deleting the moved 20.11 task does not hide the normal 14.11 occurrence.
- `test_delete_this_and_following_sets_permanent_cutoff_and_soft_deletes_selected_and_later`.
- `test_delete_this_and_following_first_occurrence_equals_all`.
- `test_delete_all_works_for_off_grid_and_excluded_dates`.
- `test_delete_this_and_following_off_grid_returns_exact_grid_error`.
- `test_delete_missing_scope_returns_exact_deletion_message`.
- `test_complete_open_persisted_row_sets_completed_at` (delegation assertion).

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_task_management_tasks.py tests/test_task_management_occurrences.py -q`
Expected: FAIL (old mutation semantics and missing override module/service).

- [ ] **Step 3: Implement overrides and mutations**

Field rules: `scope=this` permits content and `due_date`/`due_time`/`all_day`; rejects `repeat`, `project_id`, `timezone`, and `deadline_at` on series tasks with the exact messages. `scope=all` updates the template and all non-deleted materialized tasks, skipping each field in `overridden_fields`; content still applies to completed/overdue rows but schedules never move them; schedule/timezone/repeat affect future virtuals only; project affects all; `repeat=null` performs stop repeating. `This task` recalculates `due_at` in `tasks.timezone`, records overridden names, and rebuilds open reminder slots only when schedule/reminder fields changed. Delete uses `original_occurrence_on`; `this` adds an exclusion; `this_and_following` sets the minimum cutoff (first occurrence -> all); `all` soft-deletes history and template. Flush only; the request session commits.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_task_management_tasks.py tests/test_task_management_occurrences.py -q`
Expected: PASS for the targeted mutation/override tests.

- [ ] **Step 5: Commit**

```bash
git add src/backend/application/task_management/occurrence_overrides.py src/backend/application/task_management/task_mutations.py src/backend/application/task_management/series.py tests/test_task_management_tasks.py tests/test_task_management_occurrences.py
git commit -m "feat: apply this/all occurrence overrides and delete scopes"
```

---

### Task 10: Occurrence service and application endpoints

**Files:**
- Create: `src/backend/application/task_management/task_occurrences.py`
- Modify: `src/backend/application/ports/task_management.py` (only if the service needs a lookup helper)
- Test: `tests/test_task_management_occurrences.py`

**Interfaces:**
- `TaskOccurrenceService.get(user_id, series_id, occurrence_on) -> TaskDetail | VirtualTaskDetail`.
- `TaskOccurrenceService.complete(user_id, series_id, occurrence_on, now) -> TaskDetail`.
- `TaskOccurrenceService.update(user_id, series_id, occurrence_on, *, scope: EditScope | None, changes..., repeat=UNSET, now) -> TaskDetail`.
- `TaskOccurrenceService.delete(user_id, series_id, occurrence_on, *, scope: DeletionScope | None, now) -> None`.
- `TaskOccurrenceService.materialize(user_id, series_id, occurrence_on, *, now) -> Task` (open row; used by `This task` and `scope=all`).
- Consumes `OccurrenceMaterializer`, `TaskMutationService`, `OccurrenceOverrides`, `SeriesService`, `SeriesRepository`, `TaskRepository`.

- [ ] **Step 1: Write failing occurrence-service tests**

- `test_get_virtual_returns_occurrence_on_original_date`.
- `test_get_persisted_moved_task_by_original_date`: querying 20.11 returns the task whose `due_date` is 14.11; querying 14.11 returns the normal 14.11 occurrence.
- `test_get_excluded_or_off_grid_or_soft_deleted_returns_not_found`: exact `Task occurrence not found`.
- `test_complete_virtual_materializes_one_row` and `test_complete_persisted_open_row_completes_it`.
- `test_complete_is_idempotent`.
- `test_update_scope_this_on_virtual_materializes_one_row`: no sibling rows; response persisted.
- `test_update_scope_all_on_virtual_materializes_then_updates_series`: response is persisted even after a schedule change.
- `test_stop_repeating_on_virtual_materializes_selected_first`: `scope=all` + `repeat:null` detaches selected materialized task and the rest of history.
- `test_update_missing_scope_returns_exact_edit_scope_message`.
- `test_update_this_and_following_returns_422` (enum validation at API; service-level `ValueError`/`ValidationError` equivalent).
- `test_update_scope_this_rejects_repeat_project_timezone_exact_messages`.
- `test_delete_scope_this_virtual_adds_exclusion_and_returns_204_semantics` (service returns `None`; exclusion exists).
- `test_delete_scope_this_persisted_uses_original_date`.
- `test_delete_this_and_following_first_occurrence_equals_all`.
- `test_delete_this_and_following_off_grid_returns_grid_error`.
- `test_delete_all_works_for_any_date_including_excluded_and_off_grid`.
- `test_delete_missing_scope_returns_exact_deletion_scope_message`.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_task_management_occurrences.py -q`
Expected: FAIL (service missing).

- [ ] **Step 3: Implement the occurrence service**

Resolve persisted rows by `(series_id, original_occurrence_on)` first, including moved rows; otherwise validate the grid, exclusions, cutoff, repeat end, and active template. `scope=all` on a virtual occurrence materializes it before delegating series changes. Never look up by `due_date`. Delegate all mutation semantics to `TaskMutationService`/`SeriesService` and materialization to `OccurrenceMaterializer`; do not duplicate override logic.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_task_management_occurrences.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/backend/application/task_management/task_occurrences.py src/backend/application/ports/task_management.py tests/test_task_management_occurrences.py
git commit -m "feat: add task occurrence service"
```

---

### Task 11: Reminder integration

**Files:**
- Modify: `src/backend/application/task_management/reminders.py`
- Modify: `src/backend/application/task_management/project_reminders.py`
- Modify: `src/backend/application/task_management/occurrence_materializer.py` (single-shot snapshot hook only)
- Modify: `src/backend/infrastructure/persistence/sqlalchemy/reminder_repository.py`
- Test: `tests/test_task_management_reminders.py`

**Interfaces:**
- `build_instance_reminder(template, *, task_id, due_at, occurrence_on, timezone, repeat_rule, starts_on, all_day, now) -> TaskReminder | None`: instance reminders get `single_shot=True`; all-day `before_due` anchors at start-of-day; `scheduled` wall time uses the task timezone.
- `next_reminder_slot(...)` is the post-delivery advancement helper and returns `None` for `single_shot=True` (no automatic reschedule). `rebuild_reminder_slot(...)` remains the explicit arming helper used on resume/date changes and must still calculate a slot for an undelivered single-shot reminder.
- `ReminderDispatcher` after success/final failure sets `next_run_at=None` for single-shot (via the existing `update_reminder_next_run_at`).
- `ProjectReminderService.resume_project` calls `has_sent_delivery` and leaves delivered single-shot reminders at `next_run_at=None`.
- Cancellation on delete/truncate/detach covers template and materialized task reminders.
- Preserve `TaskReminder.interval_days` and the existing dispatcher delivery state machine.

- [ ] **Step 1: Write failing reminder tests**

- `test_instance_reminder_is_single_shot`: `build_instance_reminder(..., repeat_rule=daily)` yields `single_shot=True`, `next_run_at` calculated.
- `test_single_shot_reminder_does_not_reschedule_after_delivery`: after dispatch, `next_run_at is None`, not the next interval.
- `test_resume_does_not_rearm_delivered_single_shot`: `has_sent_delivery=True`; resume leaves `next_run_at=None`.
- `test_resume_rearms_undelivered_single_shot`: no sent delivery -> normal slot rebuild.
- `test_scheduled_reminder_uses_task_timezone_not_user_timezone`: task in `Europe/Moscow`, user in `UTC`; `next_run_at` matches Moscow wall time.
- `test_all_day_before_due_anchors_at_start_of_local_day`: `due_at` is end-of-day but the slot is `start_of_day - offset`.
- `test_all_day_scheduled_uses_local_start_of_day_wall_time`.
- `test_this_task_date_change_rebuilds_open_slots_from_new_due_at`.
- `test_this_task_title_change_does_not_rearm_delivered_single_shot`.
- `test_this_task_reminder_change_records_overrides_and_rebuilds_slots`.
- `test_all_tasks_reminders_skips_overridden_reminder_fields`.
- `test_all_tasks_title_only_does_not_rearm_delivered_single_shot`.
- `test_delete_truncate_detach_cancel_task_and_template_deliveries`.
- `test_outdated_materialization_keeps_future_scheduled_and_drops_past_before_due`.
- `test_completed_task_gets_no_active_deliveries`.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_task_management_reminders.py -q`
Expected: FAIL (old recurrence/reminder signatures, missing single-shot and timezone behavior).

- [ ] **Step 3: Implement reminder integration**

Route slot math through the recurrence policy; keep `before_due_time`/`next_scheduled_time` names where practical. For all-day, use start-of-day as the reminder anchor while sorting/overdue continues to use end-of-day `due_at`. Make dispatcher advancement single-shot-aware and resume idempotent for delivered deliveries. Do not rewrite delivery history during migration.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_task_management_reminders.py -q`
Expected: PASS for the targeted reminder tests.

- [ ] **Step 5: Commit**

```bash
git add src/backend/application/task_management/reminders.py src/backend/application/task_management/project_reminders.py src/backend/application/task_management/occurrence_materializer.py src/backend/infrastructure/persistence/sqlalchemy/reminder_repository.py tests/test_task_management_reminders.py
git commit -m "feat: align reminders with lazy occurrences"
```

---

### Task 12: API schemas, mappers, and cursor

**Files:**
- Modify: `src/backend/api/task_schemas.py`
- Modify: `src/backend/api/mappers/task_management.py`
- Modify: `src/backend/api/queries/tasks.py`
- Test: `tests/test_tasks_api.py` (schema/mapper/cursor portions)
- Test: `tests/test_task_series_api.py` (schema portions)

**Interfaces:**
- `RepeatEndSchema` discriminated union: `NeverRepeatEnd(type="never")`, `AfterCountRepeatEnd(type="after_count", count=1..99)`, `UntilRepeatEnd(type="until", date=...)`; `RepeatSchema(period, interval=1, end)`; `RepeatResponse` mirrors it.
- `TaskCreate`: `title`, `description`, `priority`, `due_date` required, `due_time`, `all_day=False`, `timezone`, `deadline_at`, `project_id`, `label_ids`, `reminders_enabled`, `reminders`, `repeat: RepeatSchema | None`.
- `TaskUpdate`: all optional; `repeat: RepeatSchema | None` supports explicit null; `timezone` and `project_id` present so the route/service can reject them under `scope=this` with exact 400s; use `model_fields_set` to distinguish omitted from null.
- `TaskResponse`: `id: int | None`, `series_id`, `occurrence_on`, `is_virtual`, `is_exception`, `project_id`, `title`, `description`, `priority`, `due_date`, `due_time`, `all_day`, `timezone`, `due_at`, `deadline_at`, `completed_at`, `reminders_enabled`, `recurrence_locked`, `repeat`, `labels`, `reminders`, `created_at`, `updated_at`.
- `SeriesUpdate`: content + schedule + `timezone` + `repeat`; `repeat:null` is `422`. `SeriesResponse` uses `repeat` and `truncated_before`; no `frequency`/`generated_through`.
- `TaskFiltersQuery` (the existing task-list query schema): `recurrence: all|one_off|recurring`, `repeat_period: RepeatPeriod | None`, plus existing date/project/priority/status/q/include_archived_projects/limit/cursor.
- `TaskUpdate` has no `scope` field; `scope` is query-only.
- `TaskListCursor` codec encodes `(due_date, all_day, due_time, source, task_id|series_id)` and a filter fingerprint.
- Mappers: `task_response(detail: TaskItem) -> TaskResponse` (persisted and virtual), `series_response`; persisted series tasks set `occurrence_on=task.original_occurrence_on` and `is_exception=bool(overridden_fields)`; `repeat` is read from the template including a soft-deleted template; virtual `id=None`, `created_at`/`updated_at` from the template.
- Validators use `require_supported_date`, `require_supported_datetime`, and aware-datetime checks; no Pydantic `input` leaks.

- [ ] **Step 1: Write failing schema/mapper/cursor tests**

- `test_task_create_schema_preserves_all_day_with_due_time_for_service_400`: schema accepts the payload; Task 7/13 assert the exact `400 All-day tasks must not include due_time`.
- `test_task_create_schema_preserves_timed_without_due_time_for_service_400`: schema accepts; service/route assert `400 Timed tasks require due_time`.
- `test_task_create_schema_preserves_recurring_deadline_for_service_400`: schema accepts; service/route assert `400 Recurring tasks do not accept a deadline`.
- `test_task_create_schema_preserves_deadline_before_due_for_service_400`: schema accepts; service/route assert `400 Deadline must not be before the task due time`.
- `test_repeat_interval_and_count_bounds`: 1 and 99 accepted; 0/100 rejected with 422.
- `test_until_before_due_date_is_rejected`: 422.
- `test_missing_due_date_is_422`.
- `test_virtual_task_response_has_null_id_occurrence_on_and_is_virtual`.
- `test_persisted_moved_task_response_uses_original_occurrence_on`: `due_date=2026-11-14`, `occurrence_on=2026-11-20`.
- `test_series_task_response_reads_repeat_from_soft_deleted_template`.
- `test_is_exception_true_when_overridden_fields_non_empty`.
- `test_task_response_all_day_end_of_day_due_at_and_none_due_time`.
- `test_one_off_deadline_and_recurrence_locked_mapping`.
- `test_series_response_exposes_repeat_and_truncated_before`.
- `test_series_response_has_no_frequency_or_generated_through`.
- `test_task_update_schema_has_no_scope_field`.
- `test_cursor_round_trips_task_and_series_sources`.
- `test_cursor_rejects_filter_fingerprint_mismatch`.
- `test_task_filters_query_accepts_recurrence_and_repeat_period`.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_tasks_api.py tests/test_task_series_api.py -q`
Expected: FAIL (old schemas/responses/cursor).

- [ ] **Step 3: Implement schemas, mappers, cursor**

Use Pydantic discriminated unions for `repeat.end`, `model_fields_set` for partial updates, and exact bounds. Keep cross-field schedule/deadline checks in the service so they produce the exact `400` messages instead of `422`; the schema only owns `due_date` presence, `due_time` range, repeat bounds, `until < due_date`, and scope/period enum validation. Map `due_at` from the task/occurrence, never from UTC midnight. Keep the error envelope validation shape; do not include raw request bodies in details. Cursor remains opaque and tenant/filter-bound.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_tasks_api.py tests/test_task_series_api.py -q`
Expected: PASS for schema/mapper/cursor tests.

- [ ] **Step 5: Commit**

```bash
git add src/backend/api/task_schemas.py src/backend/api/mappers/task_management.py src/backend/api/queries/tasks.py tests/test_tasks_api.py tests/test_task_series_api.py
git commit -m "feat: expose lazy recurrence API schemas"
```

---

### Task 13: Task API routes

**Files:**
- Modify: `src/backend/api/routes/tasks.py`
- Modify: `src/backend/api/deps.py`
- Test: `tests/test_tasks_api.py`
- Test: `tests/test_cross_user_access.py`

**Interfaces:**
- `POST /tasks` accepts `TaskCreate`; recurring returns `201` with a virtual `TaskResponse` (`id=null`, `series_id`, `occurrence_on=due_date`, `is_virtual=true`).
- `GET /tasks` accepts date/status/recurrence/repeat_period/cursor and returns merged persisted + virtual items.
- `PATCH /tasks/{task_id}` accepts `scope: EditScope | None` as a query parameter and never as a body field. Missing scope for a series occurrence -> 400 exact message; `this_and_following` -> 422; `timezone`/`project_id`/`repeat` under `this` -> exact 400s.
- `POST /tasks/{task_id}/complete` and `/uncomplete` keep their paths; responses use the new shape.
- `DELETE /tasks/{task_id}` accepts `scope: DeletionScope | None`; missing scope for a series occurrence -> 400; one-off `this_and_following|all` -> 422.
- New dependency `TaskOccurrenceServiceDep` if task routes need occurrence delegation; routes must not contain business logic.
- All cross-user accesses return 404 through the service.

- [ ] **Step 1: Write failing route tests**

- `test_create_recurring_task_returns_virtual_occurrence_without_rows` (201, id null, series_id, occurrence_on, is_virtual).
- `test_create_one_off_task_returns_persisted_task`.
- `test_create_invalid_all_day_time_deadline_returns_400_exact_messages`: all-day + time, timed without time, recurring deadline, and deadline before due each return the exact 400 row from the table.
- `test_create_missing_due_date_or_bad_repeat_returns_422_validation_error`.
- `test_patch_series_task_without_scope_returns_400_exact_message`.
- `test_patch_series_task_this_and_following_returns_422`.
- `test_patch_scope_this_rejects_timezone_project_repeat_with_exact_messages`.
- `test_patch_scope_all_accepts_timezone_and_repeat`.
- `test_patch_body_scope_does_not_satisfy_query_scope`: a body `{"scope":"all"}` without a query `scope` still returns 400 for a series occurrence.
- `test_patch_one_off_timezone_is_rejected_with_exact_message`: one-off timezone is fixed at creation; use the `Timezone can only be changed for all tasks` spec entry.
- `test_delete_series_task_without_scope_returns_400_exact_message`.
- `test_delete_scopes_this_this_and_following_all_delegate_exactly`.
- `test_delete_one_off_with_all_scope_returns_422`.
- `test_complete_open_persisted_row_route_returns_completed`.
- `test_uncomplete_soft_deleted_series_does_not_recreate_it`.
- `test_cross_user_get_patch_complete_uncomplete_delete_return_404`.
- `test_error_envelope_has_request_id_and_no_details_leak` for the new 400/404s.
- `test_list_filters_recurrence_and_repeat_period_from_query`.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_tasks_api.py tests/test_cross_user_access.py -q`
Expected: FAIL (old routes and response shape).

- [ ] **Step 3: Implement task routes**

Wire the new schemas and services, keep `scope` in the query signature, and rely on service validation for series vs one-off. Register response models and error docs via `StandardizedAPIRouter`. Do not map duplicate dates to 409.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_tasks_api.py tests/test_cross_user_access.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/backend/api/routes/tasks.py src/backend/api/deps.py tests/test_tasks_api.py tests/test_cross_user_access.py
git commit -m "feat: update task routes for lazy occurrences"
```

---

### Task 14: Series and occurrence routes, OpenAPI, and auth

**Files:**
- Modify: `src/backend/api/routes/task_series.py`
- Modify: `src/backend/api/deps.py`
- Test: `tests/test_task_series_api.py`
- Test: `tests/test_openapi_contract.py`
- Test: `tests/test_route_auth_matrix.py`

**Interfaces:**
- Remove `POST /task-series`; creation is only `POST /tasks`.
- Keep `GET /task-series`, `GET /task-series/{series_id}`, `PATCH /task-series/{series_id}`, `DELETE /task-series/{series_id}`.
- Add:
  - `GET /task-series/{series_id}/occurrences/{occurrence_on}`
  - `POST /task-series/{series_id}/occurrences/{occurrence_on}/complete`
  - `PATCH /task-series/{series_id}/occurrences/{occurrence_on}` with `scope: EditScope | None` query
  - `DELETE /task-series/{series_id}/occurrences/{occurrence_on}` with `scope: DeletionScope | None` query
- `PATCH /task-series/{id}` accepts content/schedule/`timezone`/`repeat`; `repeat:null` -> 422.
- `DELETE /task-series/{id}` is equivalent to delete-all.
- `occurrence_on` is the original grid date; `DELETE scope=all` accepts off-grid/excluded/after-end dates.
- All occurrence routes require bearer auth.
- Consumes `TaskOccurrenceService`, `SeriesService`, schemas, mappers.

- [ ] **Step 1: Write failing route/OpenAPI/auth tests**

- `test_create_series_collection_is_removed` (405 for POST).
- `test_get_virtual_occurrence_by_original_date`.
- `test_complete_virtual_occurrence_route_is_idempotent`.
- `test_patch_occurrence_scope_all_returns_persisted_task_after_schedule_change`.
- `test_patch_occurrence_missing_scope_returns_400`.
- `test_delete_occurrence_scope_all_works_for_off_grid_date`.
- `test_delete_occurrence_scope_this_and_following_off_grid_returns_grid_error`.
- `test_series_get_after_delete_all_returns_404` (template remains soft-deleted for audit).
- `test_series_patch_repeat_null_is_422`.
- `test_series_response_has_truncated_before_and_no_frequency`.
- `test_occurrence_routes_require_bearer` in `test_route_auth_matrix.py`.
- `test_openapi_expected_paths_include_occurrence_routes` and operation ids.
- `test_openapi_documents_400_404_422_500_503_without_409`.
- `test_cross_user_series_and_occurrence_return_404` (may live here or Task 13's matrix).

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_task_series_api.py tests/test_openapi_contract.py tests/test_route_auth_matrix.py -q`
Expected: FAIL (POST still present, occurrence routes missing, expected paths stale).

- [ ] **Step 3: Implement series/occurrence routes**

Register occurrence paths under the existing series router. Use `StandardizedAPIRouter`, explicit response models, `date` path parsing for `occurrence_on`, and query `scope` enums. `DELETE scope=all` must not validate the grid. Update `EXPECTED_PATHS`, operation ids, error statuses, and query parameter expectations. Remove `post /api/v1/task-series` from the expected contract.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_task_series_api.py tests/test_openapi_contract.py tests/test_route_auth_matrix.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/backend/api/routes/task_series.py src/backend/api/deps.py tests/test_task_series_api.py tests/test_openapi_contract.py tests/test_route_auth_matrix.py
git commit -m "feat: add series occurrence API routes"
```

---

### Task 15: Composition, Taskiq cleanup, and legacy removal

**Files:**
- Modify: `src/backend/composition/task_management.py`
- Modify: `src/backend/tasks/scheduler.py`
- Modify: `src/backend/tasks/broker.py`
- Delete: `src/backend/application/task_management/series_generation.py`
- Delete: `src/backend/application/task_management/series_materializer.py`
- Delete: `src/backend/application/task_management/series_reminders.py`
- Delete: `src/backend/tasks/generation.py`
- Delete/replace: `tests/test_series_materializer.py`, `tests/test_task_generation.py`, `tests/test_task_management_schedule.py`
- Modify: `src/backend/domain/enums.py` (remove `SeriesFrequency`, `TaskRecurrence`)
- Modify: `src/backend/domain/entities.py` (remove old `TaskSeries` fields)
- Modify: `tests/test_task_management_integration.py`
- Test: `tests/test_composition.py`
- Test: `tests/test_task_materialization.py`

**Interfaces:**
- `TaskManagementServices` exposes `occurrence_catalog`, `occurrence_materializer`, `task_occurrence_service`, and updated `task_service`, `task_mutation_service`, `series_service`; override merging stays a module helper, not a composed service.
- `build_task_management_services(session)` wires the new graph; `build_series_generation_service` is deleted.
- Scheduler imports `backend.tasks.materialization`, not `backend.tasks.generation`.
- Broker schedules `materialize_outdated_occurrences` and `materialize_due_occurrence_reminders` every minute plus reminder delivery; the 15-minute `generate_task_series` schedule is gone.
- No source or test imports the deleted modules/enums/fields.

- [ ] **Step 1: Write failing composition/cleanup tests**

- `test_composition_exposes_occurrence_services`: service graph has materializer, catalog, occurrence service, and the updated services.
- `test_composition_does_not_expose_series_generation`.
- `test_scheduler_loads_materialization_and_not_generation`: source contains `backend.tasks.materialization`, not `backend.tasks.generation`.
- `test_old_generation_modules_are_deleted`: `series_generation.py`, `series_materializer.py`, `series_reminders.py`, and `tasks/generation.py` do not exist.
- `test_no_legacy_enums_or_series_fields_remain`: `SeriesFrequency`/`TaskRecurrence` absent from `domain.enums`; `TaskSeries` has no `frequency`/`interval_days`/`ends_on`/`generated_through`.
- `test_no_generate_task_series_schedule`: broker/scheduler source has no such task.
- `test_end_to_end_lazy_lifecycle`: create recurring -> list virtual -> `This task` title/date -> duplicate date -> `All tasks` with overrides -> complete -> outdated job -> delete scopes -> stop repeating.
- `test_integration_moved_20_11_to_14_11_scenario`: 14.11 normal occurrence remains; 20.11 identity remains for the moved task.

- [ ] **Step 2: RED**

Run: `poetry run pytest tests/test_composition.py tests/test_task_materialization.py -q`
Expected: FAIL (old wiring/files).

- [ ] **Step 3: Implement composition and remove legacy code**

Update the composition root first, then delete old modules and imports. Replace obsolete tests with lazy coverage; do not preserve eager-generation assertions. Remove old enums and old entity fields. Run `rg "generated_through|SeriesFrequency|TaskRecurrence|SeriesMaterializer|SeriesGenerationService|generate_task_series|series_generation|series_materializer|series_reminders" src tests` and remove all remaining references. Keep `TaskReminder.interval_days`.

- [ ] **Step 4: GREEN**

Run: `poetry run pytest tests/test_composition.py tests/test_task_materialization.py -q`
Expected: PASS for the targeted tests.

- [ ] **Step 5: Commit**

```bash
git add src/backend/composition/task_management.py src/backend/tasks src/backend/domain src/backend/application/task_management tests
git commit -m "refactor: remove eager series generation"
```

---

### Task 16: Documentation, OpenAPI/error verification, and full suite

**Files:**
- Modify: `docs/api.md`
- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-11-13-lazy-recurring-tasks-design.md` (status only)
- Modify: `tests/test_openapi_contract.py` and `tests/test_openapi_errors.py` if final assertions remain
- Test: full suite

**Interfaces:**
- Docs describe the Google Tasks model: template, virtual occurrences, `This task`, `All tasks`, explicit completion, stop repeating, archived-project pause, 90-day read horizon, duplicate dates, `project_id`/`timezone` only via `scope=all`, and the absence of `This and following` editing.
- Docs remove stale `frequency`, `interval_days`, `ends_on`, `generated_through`, eager 90-day generation, `TaskRecurrence`, and `POST /task-series`.
- Docs document exact error messages and query scopes.
- OpenAPI tests match final paths, operation ids, error statuses (no 409), and query parameters.
- Final schema/model checks: no old series columns or enums; `single_shot` present; unique `(series_id, original_occurrence_on)`.

- [ ] **Step 1: Update docs and final OpenAPI/error assertions**

Write the API and README sections, mark the spec status, and adjust OpenAPI/error tests for the final surface. Keep `TaskReminder.interval_days` described as a reminder field.

- [ ] **Step 2: Run the full verification suite**

```bash
poetry run pytest -q
poetry run ruff check .
poetry run ruff format --check src tests
poetry run mypy src tests
graphify update .
```

Expected: all commands pass.

- [ ] **Step 3: Verify no stale symbols or schema**

```bash
rg "generated_through|SeriesFrequency|TaskRecurrence|SeriesMaterializer|SeriesGenerationService|generate_task_series|uq_tasks_series_id_due_date|A1|repeat_count.*truncate|series_reminders" src tests docs/api.md README.md
```

Expected: no matches (except intentional historical migration/downgrade text, which must be documented as such). Confirm `frequency`, `interval_days`, `ends_on`, `generated_through` are absent from `Base.metadata` for `task_series`; `TaskReminder.interval_days` remains.

- [ ] **Step 4: Final targeted check for the highest-risk scenarios**

Run the review-focus tests explicitly:

```bash
poetry run pytest -q tests/test_task_management_tasks.py tests/test_task_management_occurrences.py tests/test_task_management_reminders.py tests/test_task_materialization.py tests/test_task_management_integration.py
```

Expected: PASS, including moved identity, null override, >99 cutoff, single-shot delivery, all-day anchor, open-row completion, and concurrent idempotency.

- [ ] **Step 5: Commit**

```bash
git add docs/api.md README.md docs/superpowers/specs/2026-11-13-lazy-recurring-tasks-design.md tests/test_openapi_contract.py tests/test_openapi_errors.py
git commit -m "docs: document lazy recurring tasks"
```

---

## Final Verification

- [ ] `poetry run pytest -q`
- [ ] `poetry run ruff check .`
- [ ] `poetry run ruff format --check src tests`
- [ ] `poetry run mypy src tests`
- [ ] `graphify update .`
- [ ] `rg "generated_through|SeriesFrequency|TaskRecurrence|SeriesMaterializer|SeriesGenerationService|generate_task_series|uq_tasks_series_id_due_date|A1" src tests docs/api.md README.md` returns no unintended matches.
- [ ] Final `task_series` schema has only repeat/cutoff/all-day/materialized fields; final `tasks` schema has `original_occurrence_on`, `overridden_fields`, and the partial unique key.
- [ ] The implementation matches `docs/superpowers/specs/2026-11-13-lazy-recurring-tasks-design.md` sections 5-9.
