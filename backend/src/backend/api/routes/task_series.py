from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import Query, Response, status

from backend.api.deps import (
    CurrentAccessDep,
    SeriesServiceDep,
    TaskOccurrenceServiceDep,
)
from backend.api.errors.openapi import StandardizedAPIRouter, document_errors
from backend.api.mappers.task_management import series_response, task_response
from backend.api.task_schemas import (
    SeriesListResponse,
    SeriesResponse,
    SeriesUpdate,
    TaskResponse,
    TaskUpdate,
)
from backend.core.errors import ErrorCode
from backend.domain.enums import DeletionScope, EditScope

router = StandardizedAPIRouter(prefix="/task-series", tags=["task-series"])

_ERRORS = {
    ErrorCode.NOT_FOUND: "The series, project, or label does not exist for the user.",
    ErrorCode.BAD_REQUEST: "A series field or reminder rule is invalid.",
    ErrorCode.UNAUTHORIZED: "The bearer token is missing or invalid.",
}

_OCCURRENCE_ERRORS = {
    ErrorCode.NOT_FOUND: (
        "The series occurrence does not exist, is off the recurrence grid, "
        "or belongs to another user."
    ),
    ErrorCode.BAD_REQUEST: ("The occurrence date, edit scope, or deletion scope is invalid."),
    ErrorCode.UNAUTHORIZED: "The bearer token is missing or invalid.",
}


def _series_changes(payload: SeriesUpdate) -> dict[str, Any]:
    """
    Build service update arguments from a partial request.

    Purpose:
        Preserve omitted fields while mapping the transport schedule names
        onto the series service, and convert reminder and repeat schemas into
        service inputs.

    Args:
        payload: Partial series update fields.

    Returns:
        dict[str, Any]: Keyword arguments accepted by
            ``SeriesService.update``.

    Notes:
        - ``due_date`` maps to ``starts_on`` and ``due_time`` maps to
          ``time_of_day``.
        - An omitted ``repeat`` stays absent so the service keeps the current
          rule; an explicit ``null`` is rejected by the request schema.
    """
    changes = payload.model_dump(exclude_unset=True)
    if "due_date" in changes:
        changes["starts_on"] = changes.pop("due_date")
    if "due_time" in changes:
        changes["time_of_day"] = changes.pop("due_time")
    if "reminders" in changes:
        reminders = payload.reminders
        changes["reminders"] = (
            None if reminders is None else tuple(reminder.to_input() for reminder in reminders)
        )
    if "repeat" in changes:
        changes["repeat"] = payload.repeat.to_input() if payload.repeat is not None else None
    return changes


def _occurrence_changes(payload: TaskUpdate) -> dict[str, Any]:
    """
    Build occurrence update arguments from a partial request.

    Purpose:
        Preserve omitted fields while converting reminder and repeat schemas
        into service inputs for the occurrence mutation service.

    Args:
        payload: Partial occurrence update fields.

    Returns:
        dict[str, Any]: Keyword arguments accepted by
            ``TaskOccurrenceService.update``.

    Notes:
        - An explicit ``repeat = null`` is preserved so ``scope=all`` can stop
          repeating; an omitted repeat stays absent from the mapping.
    """
    changes = payload.model_dump(exclude_unset=True)
    if "reminders" in changes:
        reminders = payload.reminders
        changes["reminders"] = (
            None if reminders is None else tuple(reminder.to_input() for reminder in reminders)
        )
    if "repeat" in changes:
        repeat = payload.repeat
        changes["repeat"] = None if repeat is None else repeat.to_input()
    return changes


@router.get(
    "",
    response_model=SeriesListResponse,
    responses=document_errors(_ERRORS),
)
async def list_series(
    claims: CurrentAccessDep,
    service: SeriesServiceDep,
) -> SeriesListResponse:
    """
    List the authenticated user's recurring series.

    Purpose:
        Return every non-deleted series with its schedule, labels, and template
        reminders.

    Args:
        claims: Verified access-token claims.
        service: Series service resolving details.

    Returns:
        SeriesListResponse: Series details in repository order.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.

    Notes:
        - Performs no writes.
    """
    details = await service.list_details(claims.user_id)
    return SeriesListResponse(items=[series_response(detail) for detail in details])


@router.get(
    "/{series_id}",
    response_model=SeriesResponse,
    responses=document_errors(_ERRORS),
)
async def read_series(
    series_id: int,
    claims: CurrentAccessDep,
    service: SeriesServiceDep,
) -> SeriesResponse:
    """
    Return one owned recurring series.

    Purpose:
        Load a series with its schedule, labels, and template reminders.

    Args:
        series_id: Series identifier.
        claims: Verified access-token claims.
        service: Series service resolving the detail.

    Returns:
        SeriesResponse: The requested series detail.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the series does not exist for this user.

    Notes:
        - Another user's series is reported as not found.
    """
    return series_response(await service.get_detail(claims.user_id, series_id))


@router.patch(
    "/{series_id}",
    response_model=SeriesResponse,
    responses=document_errors(_ERRORS),
)
async def update_series(
    series_id: int,
    payload: SeriesUpdate,
    claims: CurrentAccessDep,
    service: SeriesServiceDep,
) -> SeriesResponse:
    """
    Update an owned recurring series.

    Purpose:
        Apply only the provided content, schedule, timezone, and repeat fields
        to the template and return the refreshed series.

    Args:
        series_id: Series identifier.
        payload: Partial series update fields.
        claims: Verified access-token claims.
        service: Series service performing the update.

    Returns:
        SeriesResponse: The updated series detail.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the series, project, or label does not
            exist for this user.
        BadRequestError (HTTP 400): If a series field or reminder rule is
            invalid.
        ValidationError (HTTP 422): If ``repeat`` is explicitly ``null`` or an
            ``until`` end falls before the effective series anchor.

    Notes:
        - An omitted ``repeat`` keeps the current rule; an explicit ``null``
          is rejected because stopping repetition belongs to occurrence or
          task edits with ``scope=all``.
        - Past and completed instances keep their snapshots.
        - An explicit ``null`` clears description or project.
        - ``truncated_before`` is not changed by a repeat update.
    """
    await service.update(claims.user_id, series_id, **_series_changes(payload))
    return series_response(await service.get_detail(claims.user_id, series_id))


@router.delete(
    "/{series_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=document_errors(_ERRORS),
)
async def delete_series(
    series_id: int,
    claims: CurrentAccessDep,
    service: SeriesServiceDep,
) -> Response:
    """
    Delete an owned recurring series.

    Purpose:
        Stop generation and delivery, physically remove future incomplete
        instances, and preserve completed and past task history.

    Args:
        series_id: Series identifier.
        claims: Verified access-token claims.
        service: Series service performing the deletion.

    Returns:
        Response: Empty 204 response.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the series does not exist for this user.

    Notes:
        - Equivalent to deleting every task of the series with ``scope=all``.
        - Future incomplete instances are physically deleted.
        - Completed and past instances are soft-deleted from history.
        - The template remains as a soft-deleted audit row.
        - The deletion is committed by the request-scoped session.
    """
    await service.delete(claims.user_id, series_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{series_id}/occurrences/{occurrence_on}",
    response_model=TaskResponse,
    responses=document_errors(_OCCURRENCE_ERRORS),
)
async def read_occurrence(
    series_id: int,
    occurrence_on: date,
    claims: CurrentAccessDep,
    service: TaskOccurrenceServiceDep,
) -> TaskResponse:
    """
    Return one series occurrence by its original grid date.

    Purpose:
        Resolve a persisted occurrence, including a row moved to another due
        date, and otherwise project the virtual occurrence for the date.

    Args:
        series_id: Series identifier.
        occurrence_on: Original occurrence date on the recurrence grid.
        claims: Verified access-token claims.
        service: Occurrence service resolving the detail.

    Returns:
        TaskResponse: The persisted or virtual occurrence detail.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the occurrence does not exist, is
            excluded, off the grid, cut off, or belongs to another user.

    Notes:
        - The lookup never uses the current ``due_date``.
        - Performs no writes and does not commit.
    """
    detail = await service.get(claims.user_id, series_id, occurrence_on)
    return task_response(detail)


@router.post(
    "/{series_id}/occurrences/{occurrence_on}/complete",
    response_model=TaskResponse,
    responses=document_errors(_OCCURRENCE_ERRORS),
)
async def complete_occurrence(
    series_id: int,
    occurrence_on: date,
    claims: CurrentAccessDep,
    service: TaskOccurrenceServiceDep,
) -> TaskResponse:
    """
    Complete a virtual or persisted series occurrence.

    Purpose:
        Materialize and complete one occurrence snapshot, or complete an
        existing open row, and return the persisted result.

    Args:
        series_id: Series identifier.
        occurrence_on: Original occurrence date on the recurrence grid.
        claims: Verified access-token claims.
        service: Occurrence service performing completion.

    Returns:
        TaskResponse: The completed persisted occurrence detail.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the occurrence cannot be resolved or
            belongs to another user.

    Notes:
        - Completion is idempotent and returns the existing row on repeat.
        - The request-scoped session commits after the response is built.
    """
    detail = await service.complete(claims.user_id, series_id, occurrence_on)
    return task_response(detail)


@router.patch(
    "/{series_id}/occurrences/{occurrence_on}",
    response_model=TaskResponse,
    responses=document_errors(_OCCURRENCE_ERRORS),
)
async def update_occurrence(
    series_id: int,
    occurrence_on: date,
    payload: TaskUpdate,
    claims: CurrentAccessDep,
    service: TaskOccurrenceServiceDep,
    scope: Annotated[EditScope | None, Query()] = None,
) -> TaskResponse:
    """
    Update one series occurrence with ``This task`` or ``All tasks`` semantics.

    Purpose:
        Apply only the provided fields using the query edit scope and return
        the selected persisted occurrence after the edit.

    Args:
        series_id: Series identifier.
        occurrence_on: Original occurrence date on the recurrence grid.
        payload: Partial occurrence update fields.
        claims: Verified access-token claims.
        service: Occurrence service performing the update.
        scope: Edit scope query parameter; required for every occurrence.

    Returns:
        TaskResponse: The updated persisted occurrence detail.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the occurrence, project, label, or series
            does not exist for this user.
        BadRequestError (HTTP 400): If the scope is missing or a series-only
            field is supplied for ``This task``.
        ValidationError (HTTP 422): If the scope value is unknown, a
            ``this_and_following`` edit is requested, or an ``until`` repeat
            end falls before the effective anchor.

    Notes:
        - ``scope=all`` materializes a virtual occurrence first and always
          returns that persisted row, even when the schedule changes.
        - ``repeat`` and ``timezone`` require ``scope=all``.
        - ``deadline_at`` is not accepted for series occurrences.
    """
    detail = await service.update(
        claims.user_id,
        series_id,
        occurrence_on,
        scope=scope,
        **_occurrence_changes(payload),
    )
    return task_response(detail)


@router.delete(
    "/{series_id}/occurrences/{occurrence_on}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=document_errors(_OCCURRENCE_ERRORS),
)
async def delete_occurrence(
    series_id: int,
    occurrence_on: date,
    claims: CurrentAccessDep,
    service: TaskOccurrenceServiceDep,
    scope: Annotated[DeletionScope | None, Query()] = None,
) -> Response:
    """
    Delete one occurrence, its remainder, or the whole series.

    Purpose:
        Apply the query deletion scope to an occurrence identified by its
        original grid date.

    Args:
        series_id: Series identifier.
        occurrence_on: Original occurrence date on the recurrence grid.
        claims: Verified access-token claims.
        service: Occurrence service performing the deletion.
        scope: Deletion scope query parameter; required for every occurrence.

    Returns:
        Response: Empty 204 response.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the occurrence or series does not exist
            for this user.
        BadRequestError (HTTP 400): If the scope is missing or a truncation
            date is off the recurrence grid.
        ValidationError (HTTP 422): If the scope value is unknown.

    Notes:
        - ``this`` excludes the original date and never touches a moved row's
          new due date.
        - ``this_and_following`` truncates at the original date.
        - ``all`` deletes the whole series and accepts off-grid, excluded, and
          after-end dates without grid validation.
        - The deletion is committed by the request-scoped session.
    """
    await service.delete(claims.user_id, series_id, occurrence_on, scope=scope)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
