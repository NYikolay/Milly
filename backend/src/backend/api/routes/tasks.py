from __future__ import annotations

from typing import Annotated, Any

from fastapi import Query, Response, status

from backend.api.deps import CurrentAccessDep, TaskMutationServiceDep, TaskServiceDep
from backend.api.errors.openapi import StandardizedAPIRouter, document_errors
from backend.api.mappers.task_management import task_list_response, task_response
from backend.api.queries.tasks import (
    encode_task_cursor,
    parse_task_cursor,
    task_filter_fingerprint,
)
from backend.api.task_schemas import (
    TaskCreate,
    TaskListQuery,
    TaskListResponse,
    TaskResponse,
    TaskUpdate,
    TodayProgressResponse,
)
from backend.core.errors import ErrorCode
from backend.domain.enums import DeletionScope, EditScope

router = StandardizedAPIRouter(prefix="/tasks", tags=["tasks"])

_ERRORS = {
    ErrorCode.NOT_FOUND: "The task, project, label, or series does not exist for the user.",
    ErrorCode.BAD_REQUEST: (
        "A task field, reminder rule, pagination cursor, edit or deletion scope, "
        "or requested state transition is invalid."
    ),
    ErrorCode.UNAUTHORIZED: "The bearer token is missing or invalid.",
}


def _task_changes(payload: TaskUpdate) -> dict[str, Any]:
    """
    Build service update arguments from a partial request.

    Purpose:
        Preserve omitted fields while converting reminder and repeat schemas
        into service inputs.

    Args:
        payload: Partial task update fields.

    Returns:
        dict[str, Any]: Keyword arguments accepted by
            ``TaskMutationService.update``.

    Notes:
        - An explicit ``repeat = null`` is preserved so the service can stop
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
    response_model=TaskListResponse,
    responses=document_errors(_ERRORS),
)
async def list_tasks(
    claims: CurrentAccessDep,
    service: TaskServiceDep,
    filters: Annotated[TaskListQuery, Query()],
) -> TaskListResponse:
    """
    List one page of the authenticated user's tasks.

    Purpose:
        Return one merged page of persisted tasks and virtual series
        occurrences filtered by local date, project, priority, status,
        recurrence, repeat period, and text.

    Args:
        claims: Verified access-token claims.
        service: Task service resolving filtered details.
        filters: Task-list filters plus ``limit`` and ``cursor`` pagination
            parameters.

    Returns:
        TaskListResponse: Matching persisted and virtual items in
            ``(due_date, all-day first, due_time, source)`` order and the
            cursor for the next page, or ``None`` on the last page.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        BadRequestError (HTTP 400): If the stored user timezone is invalid or
            the cursor is malformed, overlong, belongs to another user, or was
            issued for different filters.

    Notes:
        - The date filter is a local calendar date; without it, virtual
          occurrences are projected for the next 90 local days.
        - The client must resend the same filters together with ``cursor``.
        - ``limit`` is validated from 1 to 100 with a default of 50.
        - ``cursor`` length is enforced by the cursor decoder so an overlong
          token is a bad request rather than a validation error.
    """
    fingerprint = task_filter_fingerprint(filters)
    after = (
        parse_task_cursor(
            filters.cursor,
            user_id=claims.user_id,
            filter_fingerprint=fingerprint,
        )
        if filters.cursor is not None
        else None
    )
    page = await service.list(
        claims.user_id,
        filters.to_filters(),
        limit=filters.limit,
        after=after,
    )
    next_cursor = (
        encode_task_cursor(
            page.next_cursor,
            user_id=claims.user_id,
            filter_fingerprint=fingerprint,
        )
        if page.next_cursor is not None
        else None
    )
    return task_list_response(page, next_cursor=next_cursor)


@router.get(
    "/today/progress",
    response_model=TodayProgressResponse,
    responses=document_errors(_ERRORS),
)
async def read_today_progress(
    claims: CurrentAccessDep,
    service: TaskServiceDep,
) -> TodayProgressResponse:
    """
    Return the authenticated user's task progress for today.

    Purpose:
        Summarize how many tasks are due in the user's local day and how many
        of them are already completed.

    Args:
        claims: Verified access-token claims.
        service: Task service resolving today's counts.

    Returns:
        TodayProgressResponse: Total, completed, and remaining tasks due today.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        BadRequestError (HTTP 400): If the stored user timezone is invalid.

    Notes:
        - "Today" is the user's local calendar day ``[00:00, next 00:00)``
          converted to UTC; an unset timezone defaults to UTC.
        - ``remaining`` is computed as ``total - completed``.
        - Performs no writes and does not commit.
    """
    total, completed = await service.today_progress(claims.user_id)
    return TodayProgressResponse(
        total=total,
        completed=completed,
        remaining=total - completed,
    )


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    responses=document_errors(_ERRORS),
)
async def create_task(
    payload: TaskCreate,
    claims: CurrentAccessDep,
    service: TaskServiceDep,
) -> TaskResponse:
    """
    Create a one-off task or a recurring-series template.

    Purpose:
        Persist a one-off task with its labels and reminder rules, or create
        only a recurring template and return its first virtual occurrence.

    Args:
        payload: Task creation fields, including optional repeat.
        claims: Verified access-token claims.
        service: Task service performing creation.

    Returns:
        TaskResponse: The persisted one-off task or the virtual first
            occurrence with ``id = None``, ``series_id`` set,
            ``occurrence_on = due_date``, and ``is_virtual = true``.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        BadRequestError (HTTP 400): If a task field, deadline, schedule, or
            reminder rule is invalid.
        NotFoundError (HTTP 404): If the project or a label does not exist for
            this user.

    Notes:
        - Recurring creation writes only a series template and no task rows.
        - The request-scoped session commits after the response is built.
    """
    detail = await service.create(
        claims.user_id,
        title=payload.title,
        description=payload.description,
        priority=payload.priority,
        due_date=payload.due_date,
        due_time=payload.due_time,
        all_day=payload.all_day,
        timezone=payload.timezone,
        deadline_at=payload.deadline_at,
        project_id=payload.project_id,
        label_ids=tuple(payload.label_ids),
        reminders_enabled=payload.reminders_enabled,
        reminders=tuple(reminder.to_input() for reminder in payload.reminders),
        repeat=payload.repeat.to_input() if payload.repeat is not None else None,
    )
    return task_response(detail)


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
    responses=document_errors(_ERRORS),
)
async def read_task(
    task_id: int,
    claims: CurrentAccessDep,
    service: TaskServiceDep,
) -> TaskResponse:
    """
    Return one owned task.

    Purpose:
        Load a task together with its labels, reminders, and project data.

    Args:
        task_id: Task identifier.
        claims: Verified access-token claims.
        service: Task service resolving the task.

    Returns:
        TaskResponse: The requested task detail.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the task does not exist for this user.

    Notes:
        - Another user's task is reported as not found.
    """
    return task_response(await service.get(claims.user_id, task_id))


@router.patch(
    "/{task_id}",
    response_model=TaskResponse,
    responses=document_errors(_ERRORS),
)
async def update_task(
    task_id: int,
    payload: TaskUpdate,
    claims: CurrentAccessDep,
    service: TaskMutationServiceDep,
    scope: Annotated[EditScope | None, Query()] = None,
) -> TaskResponse:
    """
    Update an owned one-off task or one recurring-series occurrence.

    Purpose:
        Apply only the provided fields using the query scope for series tasks:
        ``this`` changes the selected occurrence and ``all`` updates the
        template and its materialized history.

    Args:
        task_id: Task identifier.
        payload: Partial task update fields.
        claims: Verified access-token claims.
        service: Task mutation service performing the update.
        scope: Edit scope query parameter; required for a series occurrence
            and never read from the request body.

    Returns:
        TaskResponse: The updated task or occurrence detail.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the task, project, label, or series does
            not exist for this user.
        BadRequestError (HTTP 400): If a scope, task field, deadline, project,
            timezone, recurrence, or reminder rule is invalid.
        ValidationError (HTTP 422): If the scope value is unknown, a
            ``this_and_following`` edit is requested, or an ``until`` repeat
            end falls before the effective anchor.

    Notes:
        - Omitted fields keep their current values; an explicit ``null``
          clears nullable fields or stops repeating with ``scope=all``.
        - ``timezone``, ``project_id``, and ``repeat`` require ``scope=all``.
        - ``deadline_at`` is not accepted for series tasks.
        - A one-off timezone is fixed at creation.
    """
    detail = await service.update(claims.user_id, task_id, scope=scope, **_task_changes(payload))
    return task_response(detail)


@router.post(
    "/{task_id}/complete",
    response_model=TaskResponse,
    responses=document_errors(_ERRORS),
)
async def complete_task(
    task_id: int,
    claims: CurrentAccessDep,
    service: TaskServiceDep,
) -> TaskResponse:
    """
    Mark an owned task as completed.

    Purpose:
        Record completion and stop pending reminder deliveries for the
        selected persisted task.

    Args:
        task_id: Task identifier.
        claims: Verified access-token claims.
        service: Task service performing completion.

    Returns:
        TaskResponse: The completed persisted task detail.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the task does not exist for this user.

    Notes:
        - Completing a series occurrence does not change its original
          occurrence date, overrides, or the series rule.
        - Repeated completion of an already completed row is a no-op.
    """
    return task_response(await service.complete(claims.user_id, task_id))


@router.post(
    "/{task_id}/uncomplete",
    response_model=TaskResponse,
    responses=document_errors(_ERRORS),
)
async def uncomplete_task(
    task_id: int,
    claims: CurrentAccessDep,
    service: TaskMutationServiceDep,
) -> TaskResponse:
    """
    Reopen an owned task.

    Purpose:
        Clear completion and rebuild reminder slots from the current time
        without reviving a soft-deleted series or a detached task.

    Args:
        task_id: Task identifier.
        claims: Verified access-token claims.
        service: Task mutation service performing the reopen.

    Returns:
        TaskResponse: The reopened task detail.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the task does not exist for this user.
        BadRequestError (HTTP 400): If the task was completed and its due
            moment is at or before the current instant.

    Notes:
        - Missed reminder slots are not backfilled.
        - A completed task of a soft-deleted series remains historical; no
          future occurrences are recreated.
        - A detached one-off keeps ``recurrence_locked`` and stays one-off.
    """
    return task_response(await service.uncomplete(claims.user_id, task_id))


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=document_errors(_ERRORS),
)
async def delete_task(
    task_id: int,
    claims: CurrentAccessDep,
    service: TaskMutationServiceDep,
    scope: Annotated[DeletionScope | None, Query()] = None,
) -> Response:
    """
    Delete an owned one-off task, occurrence, remainder, or whole series.

    Purpose:
        Apply the query deletion scope without returning the deleted entity;
        one-off tasks accept no scope or ``this``.

    Args:
        task_id: Task identifier.
        claims: Verified access-token claims.
        service: Task mutation service performing the deletion.
        scope: Deletion scope query parameter; required for a series
            occurrence.

    Returns:
        Response: Empty 204 response.

    Raises:
        UnauthorizedError (HTTP 401): If the bearer token is missing or
            invalid.
        NotFoundError (HTTP 404): If the task or its series does not exist for
            this user.
        BadRequestError (HTTP 400): If a series occurrence is deleted without
            a scope.
        ValidationError (HTTP 422): If the scope value is unknown or a
            one-off task is deleted with a series scope.

    Notes:
        - ``this`` hides the selected occurrence by its original date.
        - ``this_and_following`` truncates the series at that original date.
        - ``all`` removes the whole series.
        - The deletion is committed by the request-scoped session.
    """
    await service.delete(claims.user_id, task_id, scope=scope)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
