"""Schema and route tests for the lazy recurrence series API."""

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
    get_series_service,
    get_task_occurrence_service,
)
from backend.api.task_schemas import AfterCountRepeatEnd, SeriesUpdate, UntilRepeatEnd
from backend.application.task_management.occurrence_catalog import OccurrenceCatalog
from backend.application.task_management.occurrence_materializer import (
    OccurrenceMaterializer,
)
from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_mutations import TaskMutationService
from backend.application.task_management.task_occurrences import TaskOccurrenceService
from backend.application.task_management.task_references import TaskReferences
from backend.domain.auth.models import AccessTokenClaims
from backend.domain.entities import Task, TaskSeries
from tests.task_management_fakes import (
    FakeTaskManagementRepository,
    fixed_now,
    make_series,
    make_task,
)

USER_ID = 1
FOREIGN_USER_ID = 2


def _claims(user_id: int = USER_ID) -> AccessTokenClaims:
    """Build verified access claims for the requesting user."""
    moment = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)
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


def _occurrence_service(repository: FakeTaskManagementRepository) -> TaskOccurrenceService:
    """Build the real occurrence service over the in-memory repository."""
    details = TaskDetails(repository, repository, repository, repository)
    materializer = OccurrenceMaterializer(repository, repository, repository, repository)
    catalog = OccurrenceCatalog(repository, repository, repository, details)
    return TaskOccurrenceService(
        repository,
        repository,
        materializer,
        _mutation_service(repository),
        _series_service(repository),
        catalog,
        details,
        clock=fixed_now,
    )


def _seed_series(
    repository: FakeTaskManagementRepository,
    *,
    series_id: int = 1,
    user_id: int = USER_ID,
    starts_on: date = date(2026, 11, 5),
    repeat_period: str = "day",
    repeat_interval: int = 1,
    repeat_cutoff_on: date | None = None,
    deleted_at: datetime | None = None,
) -> TaskSeries:
    """Insert one series template without materializing any occurrence rows."""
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
                repeat_interval=repeat_interval,
                repeat_end_type="never",
                repeat_cutoff_on=repeat_cutoff_on,
                materialized_through=fixed_now(),
                deleted_at=deleted_at,
            )
        ),
    )


def _seed_occurrence(
    repository: FakeTaskManagementRepository,
    series: TaskSeries,
    occurrence_on: date,
    *,
    task_id: int = 1,
    due_date: date | None = None,
) -> Task:
    """Insert one materialized occurrence addressable by its original date."""
    resolved_due_date = due_date if due_date is not None else occurrence_on
    return cast(
        Task,
        repository.insert_task(
            make_task(
                task_id=task_id,
                user_id=series.user_id,
                series_id=series.id,
                title=series.title,
                due_date=resolved_due_date,
                due_time=series.time_of_day,
                due_at=datetime(
                    resolved_due_date.year,
                    resolved_due_date.month,
                    resolved_due_date.day,
                    9,
                    0,
                    tzinfo=UTC,
                ),
                timezone=series.timezone,
                original_occurrence_on=occurrence_on,
            )
        ),
    )


@pytest.fixture
def repository() -> FakeTaskManagementRepository:
    """Build an empty repository with known user timezones."""
    repository = FakeTaskManagementRepository()
    repository.user_timezones[USER_ID] = "UTC"
    repository.user_timezones[FOREIGN_USER_ID] = "UTC"
    return repository


@pytest.fixture
async def series_client(
    app: FastAPI,
    repository: FakeTaskManagementRepository,
) -> AsyncIterator[AsyncClient]:
    """Yield a client authenticated as the owner against real fake-backed services."""
    app.dependency_overrides[get_current_access] = lambda: _claims()
    app.dependency_overrides[get_series_service] = lambda: _series_service(repository)
    app.dependency_overrides[get_task_occurrence_service] = lambda: _occurrence_service(repository)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


def test_series_update_repeat_null_is_422() -> None:
    """Reject an explicit repeat null on the series update schema."""
    with pytest.raises(ValidationError) as error:
        SeriesUpdate.model_validate({"repeat": None})

    assert any(item["loc"] == ("repeat",) for item in error.value.errors())


def test_series_update_accepts_schedule_content_and_repeat() -> None:
    """Accept content, schedule, timezone, and a replacement repeat rule."""
    payload = SeriesUpdate.model_validate(
        {
            "title": "New title",
            "description": "Updated",
            "priority": "important_not_urgent",
            "due_date": "2026-11-20",
            "due_time": "09:00:00",
            "all_day": False,
            "timezone": "Europe/Moscow",
            "project_id": 12,
            "label_ids": [3],
            "reminders_enabled": True,
            "repeat": {
                "period": "week",
                "interval": 1,
                "end": {"type": "after_count", "count": 10},
            },
        }
    )

    assert payload.due_date == date(2026, 11, 20)
    assert payload.due_time == time(9, 0)
    assert payload.all_day is False
    assert payload.timezone == "Europe/Moscow"
    assert payload.repeat is not None
    end = payload.repeat.end
    assert isinstance(end, AfterCountRepeatEnd)
    assert end.count == 10


def test_series_update_allows_all_day_without_due_time() -> None:
    """Accept an all-day schedule update without a due time."""
    payload = SeriesUpdate.model_validate({"due_date": "2026-11-20", "all_day": True})

    assert payload.all_day is True
    assert payload.due_time is None


def test_series_update_omitted_repeat_keeps_current_rule() -> None:
    """Distinguish an omitted repeat from an explicit null."""
    payload = SeriesUpdate.model_validate({"title": "Renamed"})

    assert "repeat" not in payload.model_fields_set
    assert payload.repeat is None


def test_series_update_rejects_until_before_due_date() -> None:
    """Reject a repeat end before the supplied schedule anchor."""
    with pytest.raises(ValidationError):
        SeriesUpdate.model_validate(
            {
                "due_date": "2026-11-20",
                "repeat": {
                    "period": "week",
                    "interval": 1,
                    "end": {"type": "until", "date": "2026-11-19"},
                },
            }
        )

    payload = SeriesUpdate.model_validate(
        {
            "due_date": "2026-11-20",
            "repeat": {
                "period": "week",
                "interval": 1,
                "end": {"type": "until", "date": "2026-11-20"},
            },
        }
    )
    assert payload.repeat is not None
    end = payload.repeat.end
    assert isinstance(end, UntilRepeatEnd)


def test_series_update_has_no_legacy_schedule_fields() -> None:
    """Expose only due_date/due_time/all_day/repeat schedule fields."""
    fields = set(SeriesUpdate.model_fields)

    assert "due_date" in fields
    assert "due_time" in fields
    assert "all_day" in fields
    assert "timezone" in fields
    assert "repeat" in fields
    assert "frequency" not in fields
    assert "interval_days" not in fields
    assert "starts_on" not in fields
    assert "ends_on" not in fields


def test_series_update_rejects_invalid_timezone() -> None:
    """Reject an unknown IANA timezone at the request boundary."""
    with pytest.raises(ValidationError):
        SeriesUpdate.model_validate({"timezone": "Mars/Olympus"})


async def test_create_series_collection_is_removed(series_client: AsyncClient) -> None:
    """Reject the removed series creation route with a method error."""
    response = await series_client.post(
        "/api/v1/task-series",
        json={"title": "Series", "time_of_day": "09:00:00"},
    )

    assert response.status_code == 405
    body = response.json()
    assert body["code"] == "method_not_allowed"
    assert body["request_id"] == response.headers["x-request-id"]


async def test_get_virtual_occurrence_by_original_date(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Return a virtual occurrence addressable by its original grid date."""
    _seed_series(repository, starts_on=date(2026, 11, 5))

    response = await series_client.get("/api/v1/task-series/1/occurrences/2026-11-06")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] is None
    assert body["series_id"] == 1
    assert body["occurrence_on"] == "2026-11-06"
    assert body["due_date"] == "2026-11-06"
    assert body["is_virtual"] is True
    assert repository.tasks == {}


async def test_get_moved_occurrence_by_original_date(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Resolve a moved row by its original occurrence date, not its due date."""
    series = _seed_series(repository, starts_on=date(2026, 11, 5))
    _seed_occurrence(
        repository,
        series,
        date(2026, 11, 5),
        due_date=date(2026, 11, 20),
    )

    response = await series_client.get("/api/v1/task-series/1/occurrences/2026-11-05")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == 1
    assert body["occurrence_on"] == "2026-11-05"
    assert body["due_date"] == "2026-11-20"
    assert body["is_virtual"] is False


async def test_complete_virtual_occurrence_route_is_idempotent(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Complete one virtual occurrence and return the same row on repeat."""
    _seed_series(repository, starts_on=date(2026, 11, 5))

    first = await series_client.post("/api/v1/task-series/1/occurrences/2026-11-06/complete")
    second = await series_client.post("/api/v1/task-series/1/occurrences/2026-11-06/complete")

    assert first.status_code == 200
    assert second.status_code == 200
    first_body = first.json()
    second_body = second.json()
    assert first_body["id"] == second_body["id"]
    assert first_body["completed_at"] is not None
    assert second_body["completed_at"] == first_body["completed_at"]
    assert len(repository.tasks) == 1


async def test_patch_occurrence_scope_all_returns_persisted_task_after_schedule_change(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Materialize the selected virtual row and keep it in the all-scope response."""
    _seed_series(repository, starts_on=date(2026, 11, 5))

    response = await series_client.patch(
        "/api/v1/task-series/1/occurrences/2026-11-10",
        params={"scope": "all"},
        json={"due_date": "2026-12-01"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] is not None
    assert body["series_id"] == 1
    assert body["occurrence_on"] == "2026-11-10"
    assert body["is_virtual"] is False
    assert repository.series[1].starts_on == date(2026, 12, 1)


async def test_patch_occurrence_missing_scope_returns_400(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Require the edit scope query parameter before materializing a row."""
    _seed_series(repository, starts_on=date(2026, 11, 5))

    response = await series_client.patch(
        "/api/v1/task-series/1/occurrences/2026-11-06",
        json={"title": "Renamed"},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "bad_request"
    assert body["message"] == "Edit scope is required for recurring task occurrences"
    assert body["description"] == "Укажите область изменения повторяющейся задачи."
    assert body["request_id"] == response.headers["x-request-id"]
    assert repository.tasks == {}


async def test_delete_occurrence_missing_scope_returns_400(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Require the deletion scope query parameter for an occurrence."""
    _seed_series(repository, starts_on=date(2026, 11, 5))

    response = await series_client.delete("/api/v1/task-series/1/occurrences/2026-11-06")

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "bad_request"
    assert body["message"] == "Deletion scope is required for recurring task occurrences"
    assert body["description"] == "Укажите область удаления повторяющейся задачи."
    assert body["request_id"] == response.headers["x-request-id"]


async def test_delete_occurrence_scope_all_works_for_off_grid_date(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Delete the whole series from an off-grid original date without validation."""
    _seed_series(
        repository,
        starts_on=date(2026, 11, 4),
        repeat_period="week",
    )

    response = await series_client.delete(
        "/api/v1/task-series/1/occurrences/2026-11-06",
        params={"scope": "all"},
    )

    assert response.status_code == 204
    assert repository.series[1].deleted_at == fixed_now()


async def test_delete_occurrence_scope_this_and_following_off_grid_returns_grid_error(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Reject truncation at a persisted original date outside the grid."""
    series = _seed_series(
        repository,
        starts_on=date(2026, 11, 10),
        repeat_interval=2,
    )
    _seed_occurrence(repository, series, date(2026, 11, 11))

    response = await series_client.delete(
        "/api/v1/task-series/1/occurrences/2026-11-11",
        params={"scope": "this_and_following"},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "bad_request"
    assert body["message"] == "Series occurrence date is not on the recurrence grid"
    assert body["description"] == "Эту дату нельзя использовать для усечения серии."
    assert body["request_id"] == response.headers["x-request-id"]
    assert repository.series[1].repeat_cutoff_on is None


async def test_occurrence_get_missing_date_uses_occurrence_description(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Use the shared occurrence-not-found message and description."""
    _seed_series(
        repository,
        starts_on=date(2026, 11, 4),
        repeat_period="week",
    )

    response = await series_client.get("/api/v1/task-series/1/occurrences/2026-11-06")

    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "not_found"
    assert body["message"] == "Task occurrence not found"
    assert body["description"] == "Экземпляр повторяющейся задачи не найден."
    assert body["request_id"] == response.headers["x-request-id"]
    assert body.get("details") is None


async def test_series_patch_updates_schedule_content_and_repeat(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Map series update content, schedule, timezone, and repeat onto the service."""
    _seed_series(repository, starts_on=date(2026, 11, 5))

    response = await series_client.patch(
        "/api/v1/task-series/1",
        json={
            "title": "Renamed",
            "due_date": "2026-11-20",
            "due_time": "10:00:00",
            "all_day": False,
            "timezone": "Europe/Moscow",
            "repeat": {
                "period": "week",
                "interval": 2,
                "end": {"type": "after_count", "count": 10},
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Renamed"
    assert body["due_date"] == "2026-11-20"
    assert body["due_time"] == "10:00:00"
    assert body["timezone"] == "Europe/Moscow"
    assert body["repeat"]["period"] == "week"
    assert body["repeat"]["interval"] == 2
    assert body["repeat"]["end"] == {"type": "after_count", "count": 10}
    assert repository.series[1].starts_on == date(2026, 11, 20)
    assert repository.series[1].updated_at == fixed_now()


async def test_series_patch_repeat_null_is_422(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Reject an explicit repeat null on the series route as validation."""
    _seed_series(repository, starts_on=date(2026, 11, 5))

    response = await series_client.patch("/api/v1/task-series/1", json={"repeat": None})

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["description"] == "Проверьте правильность заполнения полей"
    assert body["request_id"] == response.headers["x-request-id"]


async def test_series_patch_out_of_range_until_is_422(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Reject a repeat until outside the supported calendar range on series update."""
    _seed_series(repository, starts_on=date(2026, 11, 5))

    response = await series_client.patch(
        "/api/v1/task-series/1",
        json={
            "repeat": {
                "period": "week",
                "interval": 1,
                "end": {"type": "until", "date": "2101-01-01"},
            }
        },
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["description"] == "Проверьте правильность заполнения полей"
    assert body["request_id"] == response.headers["x-request-id"]
    assert repository.series[1].repeat_end_type == "never"


async def test_series_patch_until_before_stored_anchor_is_422_without_due_date(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Classify an until before the stored anchor as validation, not bad request."""
    _seed_series(repository, starts_on=date(2026, 11, 10))

    response = await series_client.patch(
        "/api/v1/task-series/1",
        json={
            "repeat": {
                "period": "week",
                "interval": 1,
                "end": {"type": "until", "date": "2026-11-09"},
            }
        },
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["description"] == "Проверьте правильность заполнения полей"
    assert body["request_id"] == response.headers["x-request-id"]
    assert repository.series[1].starts_on == date(2026, 11, 10)


async def test_series_response_has_truncated_before_and_no_frequency(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Expose the exclusive cutoff and omit the removed frequency field."""
    _seed_series(
        repository,
        starts_on=date(2026, 11, 5),
        repeat_cutoff_on=date(2026, 11, 20),
    )

    response = await series_client.get("/api/v1/task-series/1")

    assert response.status_code == 200
    body = response.json()
    assert body["truncated_before"] == "2026-11-20"
    assert "frequency" not in body
    assert body["repeat"]["period"] == "day"


async def test_delete_series_route_soft_deletes_and_hides_template(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Delete all series tasks and keep the template as a hidden audit row."""
    _seed_series(repository, starts_on=date(2026, 11, 5))

    response = await series_client.delete("/api/v1/task-series/1")

    assert response.status_code == 204
    assert repository.series[1].deleted_at == fixed_now()

    read = await series_client.get("/api/v1/task-series/1")
    assert read.status_code == 404
    occurrence = await series_client.get("/api/v1/task-series/1/occurrences/2026-11-06")
    assert occurrence.status_code == 404


async def test_cross_user_series_and_occurrence_routes_return_404(
    series_client: AsyncClient,
    repository: FakeTaskManagementRepository,
) -> None:
    """Hide another user's series and occurrences from every route."""
    series = _seed_series(
        repository,
        series_id=99,
        user_id=FOREIGN_USER_ID,
        starts_on=date(2026, 11, 5),
    )
    foreign_task = _seed_occurrence(
        repository,
        series,
        date(2026, 11, 5),
        task_id=99,
    )

    requests = [
        series_client.get("/api/v1/task-series/99"),
        series_client.patch("/api/v1/task-series/99", json={"title": "Changed"}),
        series_client.delete("/api/v1/task-series/99"),
        series_client.get("/api/v1/task-series/99/occurrences/2026-11-05"),
        series_client.post("/api/v1/task-series/99/occurrences/2026-11-05/complete"),
        series_client.patch(
            "/api/v1/task-series/99/occurrences/2026-11-05",
            params={"scope": "all"},
            json={"title": "Changed"},
        ),
        series_client.delete(
            "/api/v1/task-series/99/occurrences/2026-11-05",
            params={"scope": "all"},
        ),
    ]
    responses = [await request for request in requests]

    for response in responses:
        assert response.status_code == 404
        body = response.json()
        assert body["code"] == "not_found"
        assert body["request_id"] == response.headers["x-request-id"]
    assert repository.series[99].deleted_at is None
    assert repository.series[99].title == "Series"
    assert foreign_task.deleted_at is None
    assert foreign_task.completed_at is None
