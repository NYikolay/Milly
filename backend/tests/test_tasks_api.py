"""Schema, mapper, cursor, and route tests for the lazy recurrence task API."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, time
from typing import cast

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from backend.api.deps import (
    get_current_access,
    get_task_mutation_service,
    get_task_service,
)
from backend.api.mappers.task_management import series_response, task_response
from backend.api.queries.tasks import (
    encode_task_cursor,
    parse_task_cursor,
    task_filter_fingerprint,
)
from backend.api.task_schemas import (
    AfterCountRepeatEnd,
    NeverRepeatEnd,
    RepeatResponse,
    RepeatSchema,
    SeriesResponse,
    TaskCreate,
    TaskFiltersQuery,
    TaskUpdate,
    UntilRepeatEnd,
)
from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_mutations import TaskMutationService
from backend.application.task_management.task_references import TaskReferences
from backend.application.task_management.tasks import TaskService
from backend.core.errors import BadRequestError
from backend.domain.auth.models import AccessTokenClaims
from backend.domain.entities import Label, Task, TaskSeries
from backend.domain.enums import DeletionScope, Priority, RepeatEndType, RepeatPeriod
from backend.domain.task_management.models import (
    RepeatEnd,
    RepeatRule,
    SeriesDetail,
    TaskDetail,
    TaskListCursor,
    VirtualTaskDetail,
)
from tests.task_management_fakes import (
    FakeTaskManagementRepository,
    fixed_now,
    make_series,
    make_task,
)

NOW = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)
DUE_DATE = date(2026, 11, 15)
USER_ID = 1


def _repeat_rule(
    *,
    period: RepeatPeriod = RepeatPeriod.WEEK,
    interval: int = 2,
    end: RepeatEnd | None = None,
) -> RepeatRule:
    """Build a deterministic repeat rule anchored to the shared due date."""
    return RepeatRule(
        period=period,
        interval=interval,
        end=end or RepeatEnd(RepeatEndType.AFTER_COUNT, count=5),
    )


def _series(
    *,
    series_id: int = 7,
    deleted_at: datetime | None = None,
    all_day: bool = False,
    repeat_cutoff_on: date | None = None,
) -> TaskSeries:
    """Build a recurring-series template with lazy repeat fields."""
    return TaskSeries(
        id=series_id,
        user_id=1,
        project_id=12,
        title="Series title",
        description="Repeats",
        priority=Priority.URGENT_IMPORTANT.value,
        time_of_day=None if all_day else time(9, 0),
        timezone="Europe/Moscow",
        starts_on=DUE_DATE,
        materialized_through=NOW,
        all_day=all_day,
        repeat_period=RepeatPeriod.WEEK.value,
        repeat_interval=2,
        repeat_end_type=RepeatEndType.AFTER_COUNT.value,
        repeat_count=5,
        repeat_cutoff_on=repeat_cutoff_on,
        reminders_enabled=True,
        deleted_at=deleted_at,
        created_at=NOW,
        updated_at=NOW,
    )


def _task(
    *,
    task_id: int = 1,
    series_id: int | None = None,
    due_date: date = date(2026, 11, 14),
    due_time: time | None = time(18, 0),
    all_day: bool = False,
    original_occurrence_on: date | None = None,
    overridden_fields: list[str] | None = None,
    deadline_at: datetime | None = None,
    recurrence_locked: bool = False,
    completed_at: datetime | None = None,
) -> Task:
    """Build a persisted task with deterministic schedule metadata."""
    due_at = (
        datetime(due_date.year, due_date.month, due_date.day, 23, 59, 59, 999999, tzinfo=UTC)
        if all_day
        else datetime(
            due_date.year,
            due_date.month,
            due_date.day,
            15,
            0,
            tzinfo=UTC,
        )
    )
    return Task(
        id=task_id,
        user_id=1,
        series_id=series_id,
        project_id=12,
        title="Task title",
        description="Description",
        priority=Priority.URGENT_IMPORTANT.value,
        due_at=due_at,
        due_date=due_date,
        due_time=due_time,
        all_day=all_day,
        timezone="Europe/Moscow",
        deadline_at=deadline_at,
        recurrence_locked=recurrence_locked,
        original_occurrence_on=original_occurrence_on,
        overridden_fields=list(overridden_fields or []),
        completed_at=completed_at,
        reminders_enabled=True,
        created_at=NOW,
        updated_at=NOW,
    )


def _labels() -> list[Label]:
    """Build one deterministic embedded label."""
    return [Label(id=3, user_id=1, name="Home", color_id=1)]


def _detail(
    *,
    task: Task | None = None,
    series: TaskSeries | None = None,
    repeat: RepeatRule | None = None,
) -> TaskDetail:
    """Build a persisted task detail with one label and no reminders."""
    return TaskDetail(
        task=task or _task(),
        labels=_labels(),
        reminders=[],
        project=None,
        series=series,
        repeat=repeat,
    )


def _pending_cursors() -> list[TaskListCursor]:
    """Build one persisted and one virtual cursor source."""
    return [
        TaskListCursor(
            due_date=date(2026, 11, 14),
            all_day=False,
            due_time=time(18, 0),
            source="task",
            task_id=42,
            series_id=None,
        ),
        TaskListCursor(
            due_date=date(2026, 11, 15),
            all_day=True,
            due_time=None,
            source="series",
            task_id=None,
            series_id=7,
        ),
    ]


def test_task_create_schema_preserves_all_day_with_due_time_for_service_400() -> None:
    """Accept all-day plus due time so the service can raise the exact 400."""
    payload = TaskCreate.model_validate(
        {
            "title": "All day",
            "due_date": "2026-11-15",
            "all_day": True,
            "due_time": "18:00:00",
        }
    )

    assert payload.all_day is True
    assert payload.due_time == time(18, 0)


def test_task_create_schema_preserves_timed_without_due_time_for_service_400() -> None:
    """Accept a timed task without due time so the service can raise the exact 400."""
    payload = TaskCreate.model_validate({"title": "Timed", "due_date": "2026-11-15"})

    assert payload.all_day is False
    assert payload.due_time is None


def test_task_create_schema_preserves_recurring_deadline_for_service_400() -> None:
    """Accept repeat plus deadline so the service can raise the exact 400."""
    payload = TaskCreate.model_validate(
        {
            "title": "Recurring",
            "due_date": "2026-11-15",
            "due_time": "18:00:00",
            "deadline_at": "2026-11-16T18:00:00+03:00",
            "repeat": {"period": "day", "interval": 1, "end": {"type": "never"}},
        }
    )

    assert payload.repeat is not None
    assert payload.deadline_at is not None


def test_task_create_schema_preserves_deadline_before_due_for_service_400() -> None:
    """Accept a deadline before the due moment so the service can reject it."""
    payload = TaskCreate.model_validate(
        {
            "title": "Early deadline",
            "due_date": "2026-11-15",
            "due_time": "18:00:00",
            "deadline_at": "2026-11-14T09:00:00Z",
        }
    )

    assert payload.deadline_at is not None


def test_repeat_interval_and_count_bounds() -> None:
    """Accept repeat bounds 1 and 99 and reject 0 and 100."""
    for value in (1, 99):
        payload = TaskCreate.model_validate(
            {
                "title": "Bounded",
                "due_date": "2026-11-15",
                "repeat": {
                    "period": "day",
                    "interval": value,
                    "end": {"type": "after_count", "count": value},
                },
            }
        )
        assert payload.repeat is not None
        assert payload.repeat.interval == value
        end = payload.repeat.end
        assert isinstance(end, AfterCountRepeatEnd)
        assert end.count == value

    for value in (0, 100):
        with pytest.raises(ValidationError):
            TaskCreate.model_validate(
                {
                    "title": "Out of bounds",
                    "due_date": "2026-11-15",
                    "repeat": {
                        "period": "day",
                        "interval": value,
                        "end": {"type": "never"},
                    },
                }
            )
        with pytest.raises(ValidationError):
            TaskCreate.model_validate(
                {
                    "title": "Out of bounds",
                    "due_date": "2026-11-15",
                    "repeat": {
                        "period": "day",
                        "interval": 1,
                        "end": {"type": "after_count", "count": value},
                    },
                }
            )


def test_repeat_defaults_to_never_end_and_interval_one() -> None:
    """Fill an omitted end with never and an omitted interval with one."""
    payload = TaskCreate.model_validate(
        {
            "title": "Defaults",
            "due_date": "2026-11-15",
            "repeat": {"period": "month"},
        }
    )

    assert payload.repeat is not None
    assert payload.repeat.interval == 1
    assert isinstance(payload.repeat.end, NeverRepeatEnd)


def test_until_before_due_date_is_rejected() -> None:
    """Reject an until end date before the task due date."""
    with pytest.raises(ValidationError):
        TaskCreate.model_validate(
            {
                "title": "Until",
                "due_date": "2026-11-15",
                "repeat": {
                    "period": "day",
                    "interval": 1,
                    "end": {"type": "until", "date": "2026-11-14"},
                },
            }
        )

    payload = TaskCreate.model_validate(
        {
            "title": "Until",
            "due_date": "2026-11-15",
            "repeat": {
                "period": "day",
                "interval": 1,
                "end": {"type": "until", "date": "2026-11-15"},
            },
        }
    )
    assert payload.repeat is not None
    end = payload.repeat.end
    assert isinstance(end, UntilRepeatEnd)
    assert end.date == DUE_DATE


@pytest.mark.parametrize("until", [date(2024, 12, 31), date(2101, 1, 1)])
def test_until_repeat_end_rejects_out_of_range_dates(until: date) -> None:
    """Keep repeat until dates inside the shared supported calendar range."""
    with pytest.raises(ValidationError):
        UntilRepeatEnd(date=until)

    with pytest.raises(ValidationError):
        TaskCreate.model_validate(
            {
                "title": "Out of range",
                "due_date": "2026-11-15",
                "repeat": {
                    "period": "day",
                    "interval": 1,
                    "end": {"type": "until", "date": until.isoformat()},
                },
            }
        )


def test_missing_due_date_is_422() -> None:
    """Require due date on task creation."""
    with pytest.raises(ValidationError) as error:
        TaskCreate.model_validate({"title": "No date", "due_time": "18:00:00"})

    assert any(item["loc"] == ("due_date",) for item in error.value.errors())


def test_task_update_schema_supports_explicit_null_repeat() -> None:
    """Keep an explicit repeat null distinguishable from an omitted repeat."""
    payload = TaskUpdate.model_validate({"repeat": None})

    assert "repeat" in payload.model_fields_set
    assert payload.repeat is None


def test_task_update_schema_has_no_scope_field() -> None:
    """Keep the edit scope out of the update request body."""
    assert "scope" not in TaskUpdate.model_fields


def test_virtual_task_response_has_null_id_occurrence_on_and_is_virtual() -> None:
    """Map a virtual occurrence with no row identifier or exception state."""
    series = _series()
    rule = _repeat_rule()
    response = task_response(
        VirtualTaskDetail(
            series=series,
            labels=_labels(),
            reminders=[],
            project=None,
            occurrence_on=date(2026, 11, 16),
            due_at=datetime(2026, 11, 16, 6, 0, tzinfo=UTC),
            repeat=rule,
        )
    )

    assert response.id is None
    assert response.series_id == series.id
    assert response.occurrence_on == date(2026, 11, 16)
    assert response.is_virtual is True
    assert response.is_exception is False
    assert response.due_date == date(2026, 11, 16)
    assert response.due_time == time(9, 0)
    assert response.all_day is False
    assert response.timezone == "Europe/Moscow"
    assert response.due_at == datetime(2026, 11, 16, 6, 0, tzinfo=UTC)
    assert response.created_at == series.created_at
    assert response.updated_at == series.updated_at
    assert response.labels[0].id == 3
    assert response.repeat is not None
    assert response.repeat.period is RepeatPeriod.WEEK
    assert response.repeat.interval == 2


def test_persisted_moved_task_response_uses_original_occurrence_on() -> None:
    """Report the original grid date even when the task due date moved."""
    task = _task(
        series_id=7,
        due_date=date(2026, 11, 14),
        original_occurrence_on=date(2026, 11, 20),
    )
    response = task_response(_detail(task=task, series=_series(), repeat=_repeat_rule()))

    assert response.id == task.id
    assert response.due_date == date(2026, 11, 14)
    assert response.occurrence_on == date(2026, 11, 20)
    assert response.is_virtual is False
    assert response.is_exception is False


def test_series_task_response_reads_repeat_from_soft_deleted_template() -> None:
    """Keep the repeat rule for history after the template is soft-deleted."""
    series = _series(deleted_at=NOW)
    task = _task(series_id=series.id, original_occurrence_on=DUE_DATE)
    response = task_response(_detail(task=task, series=series, repeat=_repeat_rule()))

    assert response.series_id == series.id
    assert response.repeat is not None
    assert response.repeat.period is RepeatPeriod.WEEK
    assert response.repeat.interval == 2


def test_is_exception_true_when_overridden_fields_non_empty() -> None:
    """Derive exception state from the persisted override list."""
    task = _task(
        series_id=7,
        original_occurrence_on=DUE_DATE,
        overridden_fields=["title"],
    )
    response = task_response(_detail(task=task, series=_series(), repeat=_repeat_rule()))

    assert response.is_exception is True


def test_task_response_all_day_end_of_day_due_at_and_none_due_time() -> None:
    """Map an all-day task end-of-day due instant without inventing a time."""
    task = _task(all_day=True, due_time=None)
    response = task_response(_detail(task=task))

    assert response.all_day is True
    assert response.due_time is None
    assert response.due_at == task.due_at


def test_one_off_deadline_and_recurrence_locked_mapping() -> None:
    """Map one-off deadline and locked recurrence fields directly."""
    deadline_at = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)
    task = _task(deadline_at=deadline_at, recurrence_locked=True)
    response = task_response(_detail(task=task))

    assert response.series_id is None
    assert response.occurrence_on is None
    assert response.repeat is None
    assert response.deadline_at == deadline_at
    assert response.recurrence_locked is True


def test_series_response_exposes_repeat_and_truncated_before() -> None:
    """Map the template repeat rule and truncation date to the response."""
    cutoff = date(2026, 11, 20)
    series = _series(repeat_cutoff_on=cutoff)
    response = series_response(SeriesDetail(series=series, labels=_labels(), reminders=[]))

    assert response.id == series.id
    assert response.project_id == 12
    assert response.due_date == series.starts_on
    assert response.due_time == series.time_of_day
    assert response.all_day is False
    assert response.timezone == "Europe/Moscow"
    assert response.truncated_before == cutoff
    assert response.repeat.period is RepeatPeriod.WEEK
    assert response.repeat.interval == 2
    end = response.repeat.end
    assert isinstance(end, AfterCountRepeatEnd)
    assert end.count == 5


def test_series_response_has_no_frequency_or_generated_through() -> None:
    """Expose only the lazy repeat response fields, not legacy generation fields."""
    assert "frequency" not in SeriesResponse.model_fields
    assert "generated_through" not in SeriesResponse.model_fields
    assert "repeat" in SeriesResponse.model_fields
    assert "truncated_before" in SeriesResponse.model_fields


def test_cursor_round_trips_task_and_series_sources() -> None:
    """Encode and decode both persisted and virtual ordering keys."""
    fingerprint = task_filter_fingerprint(TaskFiltersQuery())

    for cursor in _pending_cursors():
        token = encode_task_cursor(cursor, user_id=1, filter_fingerprint=fingerprint)
        assert parse_task_cursor(token, user_id=1, filter_fingerprint=fingerprint) == cursor


def test_cursor_rejects_filter_fingerprint_mismatch() -> None:
    """Reject a cursor issued for a different filter set."""
    cursor = _pending_cursors()[0]
    token = encode_task_cursor(
        cursor,
        user_id=1,
        filter_fingerprint=task_filter_fingerprint(TaskFiltersQuery()),
    )

    with pytest.raises(BadRequestError) as error:
        parse_task_cursor(
            token,
            user_id=1,
            filter_fingerprint=task_filter_fingerprint(TaskFiltersQuery(recurrence="recurring")),
        )

    assert error.value.message == "Invalid pagination cursor"


def test_task_filters_query_accepts_recurrence_and_repeat_period() -> None:
    """Translate lazy recurrence filters into service filters."""
    query = TaskFiltersQuery(recurrence="recurring", repeat_period="week")
    filters = query.to_filters()

    assert filters.recurrence == "recurring"
    assert filters.repeat_period is RepeatPeriod.WEEK


def test_repeat_schema_to_input_maps_discriminated_ends() -> None:
    """Convert request repeat schemas into domain repeat rules."""
    schema = RepeatSchema.model_validate(
        {
            "period": "month",
            "interval": 3,
            "end": {"type": "until", "date": "2026-12-31"},
        }
    )

    rule = schema.to_input()

    assert rule.period is RepeatPeriod.MONTH
    assert rule.interval == 3
    assert rule.end.type is RepeatEndType.UNTIL
    assert rule.end.until == date(2026, 12, 31)


def test_repeat_response_and_schema_share_the_wire_shape() -> None:
    """Keep request and response repeat models aligned."""
    schema = RepeatSchema.model_validate(
        {"period": "year", "interval": 4, "end": {"type": "never"}}
    )
    response = RepeatResponse(
        period=schema.period,
        interval=schema.interval,
        end=schema.end,
    )

    assert response.model_dump(mode="json") == {
        "period": "year",
        "interval": 4,
        "end": {"type": "never"},
    }


def _claims(user_id: int = USER_ID) -> AccessTokenClaims:
    """Build verified access claims for the requesting user."""
    moment = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)
    return AccessTokenClaims(
        user_id=user_id,
        session_id=77,
        telegram_id=123,
        jti="test-jti",
        issued_at=moment,
        expires_at=moment.replace(hour=12, minute=15),
    )


def _references(repository: FakeTaskManagementRepository) -> TaskReferences:
    """Build task references over the in-memory repository ports."""
    return TaskReferences(repository, repository, repository)


def _series_service(repository: FakeTaskManagementRepository) -> SeriesService:
    """Build the real series service over the in-memory repository."""
    return SeriesService(
        repository,
        repository,
        repository,
        _references(repository),
        repository,
        clock=fixed_now,
    )


def _task_service(repository: FakeTaskManagementRepository) -> TaskService:
    """Build the real task service over the in-memory repository."""
    return TaskService(
        repository,
        repository,
        repository,
        _references(repository),
        TaskDetails(repository, repository, repository, repository),
        repository,
        series_service=_series_service(repository),
        clock=fixed_now,
    )


def _mutation_service(repository: FakeTaskManagementRepository) -> TaskMutationService:
    """Build the real task mutation service over the in-memory repository."""
    return TaskMutationService(
        repository,
        repository,
        repository,
        _references(repository),
        TaskDetails(repository, repository, repository, repository),
        _series_service(repository),
        repository,
        clock=fixed_now,
    )


def _seed_series_task(
    repository: FakeTaskManagementRepository,
    *,
    task_id: int = 1,
    series_id: int = 1,
    user_id: int = USER_ID,
    due_date: date = date(2026, 11, 4),
    starts_on: date = date(2026, 11, 4),
    repeat_period: str = "week",
    original_occurrence_on: date | None = None,
    series_deleted_at: datetime | None = None,
    completed_at: datetime | None = None,
) -> tuple[TaskSeries, Task]:
    """Insert one series template and its materialized occurrence."""
    series = repository.insert_series(
        make_series(
            series_id=series_id,
            user_id=user_id,
            title="Series",
            time_of_day=time(9, 0),
            timezone="UTC",
            starts_on=starts_on,
            repeat_period=repeat_period,
            repeat_interval=1,
            repeat_end_type="never",
            materialized_through=fixed_now(),
            deleted_at=series_deleted_at,
        )
    )
    task = repository.insert_task(
        make_task(
            task_id=task_id,
            user_id=user_id,
            series_id=series.id,
            title="Series occurrence",
            due_at=datetime(due_date.year, due_date.month, due_date.day, 9, 0, tzinfo=UTC),
            due_date=due_date,
            due_time=time(9, 0),
            timezone="UTC",
            original_occurrence_on=(
                original_occurrence_on if original_occurrence_on is not None else starts_on
            ),
            completed_at=completed_at,
        )
    )
    return series, task


def _seed_series(
    repository: FakeTaskManagementRepository,
    *,
    series_id: int = 1,
    user_id: int = USER_ID,
    starts_on: date = date(2026, 11, 4),
    repeat_period: str = "week",
) -> TaskSeries:
    """Insert a series template without materializing any occurrence rows."""
    return cast(
        TaskSeries,
        repository.insert_series(
            make_series(
                series_id=series_id,
                user_id=user_id,
                title="Series",
                time_of_day=time(9, 0),
                timezone="UTC",
                starts_on=starts_on,
                repeat_period=repeat_period,
                repeat_interval=1,
                repeat_end_type="never",
                materialized_through=fixed_now(),
            )
        ),
    )


@pytest.fixture
def repository() -> FakeTaskManagementRepository:
    """Build an empty repository with a known user timezone."""
    repository = FakeTaskManagementRepository()
    repository.user_timezones[USER_ID] = "UTC"
    repository.user_timezones[2] = "UTC"
    return repository


@pytest.fixture
async def task_client(
    app: FastAPI,
    repository: FakeTaskManagementRepository,
) -> AsyncIterator[AsyncClient]:
    """Yield a client authenticated as the owner against real fake-backed services."""
    app.dependency_overrides[get_current_access] = lambda: _claims()
    app.dependency_overrides[get_task_service] = lambda: _task_service(repository)
    app.dependency_overrides[get_task_mutation_service] = lambda: _mutation_service(repository)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def test_create_recurring_task_returns_virtual_occurrence_without_rows(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Create only a template and return its first virtual occurrence."""
    response = await task_client.post(
        "/api/v1/tasks",
        json={
            "title": "Weekly review",
            "due_date": "2026-11-05",
            "due_time": "09:00:00",
            "timezone": "UTC",
            "repeat": {
                "period": "week",
                "interval": 2,
                "end": {"type": "never"},
            },
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["id"] is None
    assert body["series_id"] == 1
    assert body["occurrence_on"] == "2026-11-05"
    assert body["due_date"] == "2026-11-05"
    assert body["is_virtual"] is True
    assert body["is_exception"] is False
    assert body["repeat"] == {
        "period": "week",
        "interval": 2,
        "end": {"type": "never"},
    }
    assert repository.tasks == {}
    assert len(repository.series) == 1


async def test_create_one_off_task_returns_persisted_task(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Persist and return one non-virtual one-off task."""
    response = await task_client.post(
        "/api/v1/tasks",
        json={
            "title": "Write report",
            "due_date": "2026-11-05",
            "due_time": "18:00:00",
            "timezone": "UTC",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["series_id"] is None
    assert body["occurrence_on"] is None
    assert body["is_virtual"] is False
    assert body["is_exception"] is False
    assert body["repeat"] is None
    assert body["due_date"] == "2026-11-05"
    assert body["due_time"] == "18:00:00"
    assert len(repository.tasks) == 1
    assert repository.series == {}


async def test_create_all_day_task_returns_end_of_day_due_at(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Persist an all-day one-off task with a null due time."""
    response = await task_client.post(
        "/api/v1/tasks",
        json={
            "title": "All day",
            "due_date": "2026-11-05",
            "all_day": True,
            "timezone": "UTC",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["all_day"] is True
    assert body["due_time"] is None
    assert body["due_at"].endswith("2026-11-05T23:59:59.999999Z")
    assert repository.tasks[1].due_time is None


@pytest.mark.parametrize(
    ("payload", "message", "description"),
    [
        (
            {
                "title": "All day",
                "due_date": "2026-11-05",
                "all_day": True,
                "due_time": "09:00:00",
            },
            "All-day tasks must not include due_time",
            "Для задачи на весь день нельзя указывать время.",
        ),
        (
            {"title": "Timed", "due_date": "2026-11-05"},
            "Timed tasks require due_time",
            "Укажите время задачи или отметьте её как задачу на весь день.",
        ),
        (
            {
                "title": "Recurring",
                "due_date": "2026-11-05",
                "due_time": "09:00:00",
                "deadline_at": "2026-11-06T09:00:00Z",
                "repeat": {"period": "day", "interval": 1, "end": {"type": "never"}},
            },
            "Recurring tasks do not accept a deadline",
            "У повторяющихся задач не может быть дедлайна.",
        ),
        (
            {
                "title": "Early deadline",
                "due_date": "2026-11-05",
                "due_time": "18:00:00",
                "deadline_at": "2026-11-04T09:00:00Z",
            },
            "Deadline must not be before the task due time",
            "Дедлайн не может быть раньше срока задачи.",
        ),
    ],
)
async def test_create_invalid_all_day_time_deadline_returns_400_exact_messages(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
    payload: dict[str, object],
    message: str,
    description: str,
) -> None:
    """Return the exact bad-request message and description for invalid schedules."""
    response = await task_client.post("/api/v1/tasks", json=payload)

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "bad_request"
    assert body["message"] == message
    assert body["description"] == description
    assert body["request_id"] == response.headers["x-request-id"]
    assert repository.tasks == {}
    assert repository.series == {}


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "Missing date", "due_time": "09:00:00"},
        {
            "title": "Bad interval",
            "due_date": "2026-11-05",
            "due_time": "09:00:00",
            "repeat": {"period": "day", "interval": 0, "end": {"type": "never"}},
        },
        {
            "title": "Bad until",
            "due_date": "2026-11-05",
            "due_time": "09:00:00",
            "repeat": {
                "period": "day",
                "interval": 1,
                "end": {"type": "until", "date": "2026-11-04"},
            },
        },
    ],
)
async def test_create_missing_due_date_or_bad_repeat_returns_422_validation_error(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
    payload: dict[str, object],
) -> None:
    """Classify missing dates and invalid repeat rules as validation errors."""
    response = await task_client.post("/api/v1/tasks", json=payload)

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["request_id"] == response.headers["x-request-id"]
    assert repository.tasks == {}
    assert repository.series == {}


async def test_create_out_of_range_repeat_until_returns_422_validation_error(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Reject an until date outside the supported calendar range on creation."""
    response = await task_client.post(
        "/api/v1/tasks",
        json={
            "title": "Out of range",
            "due_date": "2026-11-05",
            "due_time": "09:00:00",
            "repeat": {
                "period": "day",
                "interval": 1,
                "end": {"type": "until", "date": "2101-01-01"},
            },
        },
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["request_id"] == response.headers["x-request-id"]
    assert repository.tasks == {}
    assert repository.series == {}


async def test_update_out_of_range_repeat_until_returns_422_validation_error(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Reject an until date outside the supported calendar range on update."""
    repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            due_date=date(2026, 11, 5),
            due_time=time(9, 0),
            timezone="UTC",
        )
    )

    response = await task_client.patch(
        "/api/v1/tasks/1",
        json={
            "repeat": {
                "period": "day",
                "interval": 1,
                "end": {"type": "until", "date": "2101-01-01"},
            }
        },
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["request_id"] == response.headers["x-request-id"]
    assert repository.series == {}


async def test_patch_series_task_without_scope_returns_400_exact_message(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Require a query scope for every series occurrence edit."""
    _seed_series_task(repository)

    response = await task_client.patch("/api/v1/tasks/1", json={"title": "Renamed"})

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "bad_request"
    assert body["message"] == "Edit scope is required for recurring task occurrences"
    assert body["description"] == "Укажите область изменения повторяющейся задачи."


async def test_patch_series_task_this_and_following_returns_422(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Reject the unsupported this-and-following edit scope as validation."""
    _seed_series_task(repository)

    response = await task_client.patch(
        "/api/v1/tasks/1",
        params={"scope": "this_and_following"},
        json={"title": "Renamed"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


@pytest.mark.parametrize(
    ("payload", "message", "description"),
    [
        (
            {"timezone": "Europe/Moscow"},
            "Timezone can only be changed for all tasks",
            "Часовой пояс задачи меняется для всех задач серии.",
        ),
        (
            {"project_id": 2},
            "Project can only be changed for all tasks",
            "Проект задачи меняется для всех задач серии.",
        ),
        (
            {"repeat": {"period": "day", "interval": 2, "end": {"type": "never"}}},
            "Recurrence can only be changed for all tasks",
            "Повторение задачи меняется для всех задач серии.",
        ),
    ],
)
async def test_patch_scope_this_rejects_timezone_project_repeat_with_exact_messages(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
    payload: dict[str, object],
    message: str,
    description: str,
) -> None:
    """Reject series-wide fields on a local This-task edit."""
    _seed_series_task(repository)

    response = await task_client.patch(
        "/api/v1/tasks/1",
        params={"scope": "this"},
        json=payload,
    )

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "bad_request"
    assert body["message"] == message
    assert body["description"] == description


async def test_patch_scope_all_accepts_timezone_and_repeat(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Apply a timezone and repeat rule to the whole series."""
    series, _task = _seed_series_task(repository)

    response = await task_client.patch(
        "/api/v1/tasks/1",
        params={"scope": "all"},
        json={
            "timezone": "Europe/Moscow",
            "repeat": {
                "period": "day",
                "interval": 2,
                "end": {"type": "after_count", "count": 5},
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["timezone"] == "UTC"
    assert body["repeat"] == {
        "period": "day",
        "interval": 2,
        "end": {"type": "after_count", "count": 5},
    }
    stored = repository.series[series.id]
    assert stored.timezone == "Europe/Moscow"
    assert stored.repeat_period == "day"
    assert stored.repeat_interval == 2
    assert stored.repeat_end_type == "after_count"
    assert stored.repeat_count == 5


async def test_patch_body_scope_does_not_satisfy_query_scope(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Ignore an unsupported body scope and still require the query parameter."""
    _seed_series_task(repository)

    response = await task_client.patch(
        "/api/v1/tasks/1",
        json={"title": "Renamed", "scope": "all"},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["message"] == "Edit scope is required for recurring task occurrences"


async def test_patch_one_off_timezone_is_rejected_with_exact_message(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Keep a one-off timezone fixed at creation time."""
    repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            due_date=date(2026, 11, 5),
            due_time=time(9, 0),
            timezone="UTC",
        )
    )

    response = await task_client.patch(
        "/api/v1/tasks/1",
        json={"timezone": "Europe/Moscow"},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["message"] == "Timezone can only be changed for all tasks"
    assert body["description"] == "Часовой пояс задачи меняется для всех задач серии."


async def test_patch_one_off_updates_updated_at(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Editing a one-off task bumps the persisted updated timestamp."""
    repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            due_date=date(2026, 11, 5),
            due_time=time(9, 0),
            timezone="UTC",
        )
    )
    previous = repository.tasks[1].updated_at

    response = await task_client.patch("/api/v1/tasks/1", json={"title": "Renamed"})

    assert response.status_code == 200
    assert repository.tasks[1].title == "Renamed"
    assert repository.tasks[1].updated_at == fixed_now()
    assert repository.tasks[1].updated_at != previous


async def test_update_repeat_until_without_due_date_uses_stored_anchor_returns_422(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Classify an until bound behind the stored one-off anchor as validation."""
    repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            due_date=date(2026, 11, 10),
            due_time=time(9, 0),
            timezone="UTC",
        )
    )

    response = await task_client.patch(
        "/api/v1/tasks/1",
        json={
            "repeat": {
                "period": "day",
                "interval": 1,
                "end": {"type": "until", "date": "2026-11-09"},
            }
        },
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["request_id"] == response.headers["x-request-id"]
    assert repository.series == {}


async def test_update_series_repeat_until_without_due_date_uses_stored_anchor_422(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Classify an until bound behind the stored series anchor as validation."""
    _seed_series_task(repository, starts_on=date(2026, 11, 10), due_date=date(2026, 11, 10))

    response = await task_client.patch(
        "/api/v1/tasks/1",
        params={"scope": "all"},
        json={
            "repeat": {
                "period": "day",
                "interval": 1,
                "end": {"type": "until", "date": "2026-11-09"},
            }
        },
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert repository.series[1].repeat_end_type == "never"


async def test_patch_locked_one_off_repeat_returns_400_exact_description(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Reject recurring conversion of a locked detached task."""
    repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            due_date=date(2026, 11, 5),
            due_time=time(9, 0),
            timezone="UTC",
            recurrence_locked=True,
        )
    )

    response = await task_client.patch(
        "/api/v1/tasks/1",
        json={"repeat": {"period": "day", "interval": 1, "end": {"type": "never"}}},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "bad_request"
    assert body["message"] == "This task cannot be made recurring again"
    assert body["description"] == "Эту задачу нельзя снова сделать повторяющейся."
    assert body["request_id"] == response.headers["x-request-id"]


async def test_delete_off_grid_series_task_returns_grid_400_exact_description(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Return the exact truncation-grid error for an off-grid occurrence."""
    _seed_series_task(
        repository,
        due_date=date(2026, 11, 5),
        starts_on=date(2026, 11, 4),
        repeat_period="week",
        original_occurrence_on=date(2026, 11, 5),
    )

    response = await task_client.delete(
        "/api/v1/tasks/1",
        params={"scope": "this_and_following"},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "bad_request"
    assert body["message"] == "Series occurrence date is not on the recurrence grid"
    assert body["description"] == "Эту дату нельзя использовать для усечения серии."
    assert body["request_id"] == response.headers["x-request-id"]


async def test_delete_series_task_without_scope_returns_400_exact_message(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Require a query scope for every series occurrence deletion."""
    _seed_series_task(repository)

    response = await task_client.delete("/api/v1/tasks/1")

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "bad_request"
    assert body["message"] == "Deletion scope is required for recurring task occurrences"
    assert body["description"] == "Укажите область удаления повторяющейся задачи."
    assert repository.tasks[1].deleted_at is None


async def test_delete_scopes_this_this_and_following_all_delegate_exactly() -> None:
    """Forward the exact deletion scope enum from the query parameter."""

    class RecordingMutationService:
        """Record deletion scopes without touching persistence."""

        def __init__(self) -> None:
            """Initialize an empty call log."""
            self.deleted: list[tuple[int, DeletionScope | None]] = []

        async def delete(
            self,
            user_id: int,
            task_id: int,
            *,
            scope: DeletionScope | None = None,
            now: datetime | None = None,
        ) -> None:
            """Record one deletion call."""
            self.deleted.append((task_id, scope))

    service = RecordingMutationService()
    app = FastAPI()
    from backend.api.routes import tasks as task_routes

    app.include_router(task_routes.router, prefix="/api/v1")
    app.dependency_overrides[get_current_access] = lambda: _claims()
    app.dependency_overrides[get_task_mutation_service] = lambda: service
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for scope in ("this", "this_and_following", "all"):
            response = await client.delete("/api/v1/tasks/1", params={"scope": scope})
            assert response.status_code == 204

    assert service.deleted == [
        (1, DeletionScope.THIS),
        (1, DeletionScope.THIS_AND_FOLLOWING),
        (1, DeletionScope.ALL),
    ]


@pytest.mark.parametrize("scope", ["this_and_following", "all"])
async def test_delete_one_off_with_series_scope_returns_422(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
    scope: str,
) -> None:
    """Reject series deletion scopes for a one-off task as validation."""
    repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            due_date=date(2026, 11, 5),
            due_time=time(9, 0),
            timezone="UTC",
        )
    )

    response = await task_client.delete("/api/v1/tasks/1", params={"scope": scope})

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["description"] == "Проверьте правильность заполнения полей"
    assert body["request_id"] == response.headers["x-request-id"]
    assert repository.tasks[1].deleted_at is None


async def test_delete_one_off_with_this_scope_returns_204(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Accept the explicit this scope for a one-off task deletion."""
    repository.insert_task(
        make_task(
            task_id=1,
            user_id=USER_ID,
            due_date=date(2026, 11, 5),
            due_time=time(9, 0),
            timezone="UTC",
        )
    )

    response = await task_client.delete("/api/v1/tasks/1", params={"scope": "this"})

    assert response.status_code == 204
    assert repository.tasks[1].deleted_at is not None


async def test_complete_open_persisted_row_route_returns_completed(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Complete an already materialized open series occurrence in place."""
    _seed_series_task(repository)

    response = await task_client.post("/api/v1/tasks/1/complete")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == 1
    assert body["completed_at"] is not None
    assert body["is_virtual"] is False
    assert repository.tasks[1].completed_at is not None
    assert repository.tasks[1].updated_at == fixed_now()


async def test_uncomplete_soft_deleted_series_does_not_recreate_it(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Reopen historical task state without reviving a deleted template."""
    _seed_series_task(
        repository,
        due_date=date(2026, 11, 5),
        starts_on=date(2026, 11, 5),
        series_deleted_at=fixed_now(),
        completed_at=fixed_now(),
    )

    response = await task_client.post("/api/v1/tasks/1/uncomplete")

    assert response.status_code == 200
    assert response.json()["completed_at"] is None
    assert repository.tasks[1].completed_at is None
    assert repository.tasks[1].updated_at == fixed_now()
    assert repository.series[1].deleted_at is not None
    assert len(repository.series) == 1


async def test_cross_user_get_patch_complete_uncomplete_delete_return_404(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Hide another user's task behind the not-found envelope on every route."""
    repository.insert_task(
        make_task(
            task_id=99,
            user_id=2,
            due_date=date(2026, 11, 5),
            due_time=time(9, 0),
            timezone="UTC",
        )
    )

    requests = [
        task_client.get("/api/v1/tasks/99"),
        task_client.patch("/api/v1/tasks/99", json={"title": "Changed"}),
        task_client.post("/api/v1/tasks/99/complete"),
        task_client.post("/api/v1/tasks/99/uncomplete"),
        task_client.delete("/api/v1/tasks/99"),
    ]
    responses = [await request for request in requests]

    for response in responses:
        assert response.status_code == 404
        body = response.json()
        assert body["code"] == "not_found"
        assert body["request_id"] == response.headers["x-request-id"]
    assert repository.tasks[99].title != "Changed"
    assert repository.tasks[99].deleted_at is None
    assert repository.tasks[99].completed_at is None


async def test_error_envelope_has_request_id_and_no_details_leak(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Keep request ids and hide request bodies from validation details."""
    _seed_series_task(repository)

    bad_request = await task_client.patch("/api/v1/tasks/1", json={"title": "Secret"})
    validation = await task_client.post(
        "/api/v1/tasks",
        json={"title": "Leaky title", "due_time": "09:00:00"},
    )
    not_found = await task_client.get("/api/v1/tasks/404")

    for response in (bad_request, validation, not_found):
        body = response.json()
        assert body["error"] is True
        assert body["request_id"] == response.headers["x-request-id"]

    bad_body = bad_request.json()
    assert bad_body["code"] == "bad_request"
    assert bad_body["description"] == "Укажите область изменения повторяющейся задачи."
    assert bad_body.get("details") is None
    validation_body = validation.json()
    assert validation_body["code"] == "validation_error"
    assert "Leaky title" not in validation.text
    assert not_found.json().get("details") is None


async def test_list_filters_recurrence_and_repeat_period_from_query(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Translate recurrence and repeat-period filters and return virtual items."""
    _seed_series(
        repository,
        starts_on=date(2026, 11, 4),
        repeat_period="week",
    )
    repository.insert_task(
        make_task(
            task_id=2,
            user_id=USER_ID,
            title="One off",
            due_date=date(2026, 11, 4),
            due_time=time(10, 0),
            timezone="UTC",
        )
    )

    response = await task_client.get(
        "/api/v1/tasks",
        params={
            "date": "2026-11-04",
            "recurrence": "recurring",
            "repeat_period": "week",
        },
    )

    assert response.status_code == 200
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["series_id"] == 1
    assert items[0]["repeat"]["period"] == "week"


async def test_list_merges_persisted_and_virtual_items(
    task_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Return persisted rows and virtual occurrences from the same merged list."""
    _seed_series(
        repository,
        starts_on=date(2026, 11, 5),
        repeat_period="day",
    )
    repository.insert_task(
        make_task(
            task_id=2,
            user_id=USER_ID,
            title="One off",
            due_date=date(2026, 11, 5),
            due_time=time(10, 0),
            timezone="UTC",
        )
    )

    response = await task_client.get("/api/v1/tasks", params={"date": "2026-11-05"})

    assert response.status_code == 200
    items = response.json()["items"]
    assert [(item["id"], item["is_virtual"]) for item in items] == [
        (None, True),
        (2, False),
    ]
