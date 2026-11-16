"""Task-list cursor parsing, encoding, and filter fingerprint policy."""

from __future__ import annotations

from datetime import date, time
from typing import Literal

from backend.api.pagination import (
    MAX_DB_ID,
    decode_cursor,
    encode_cursor,
    filter_fingerprint,
)
from backend.api.task_schemas import TaskFiltersQuery
from backend.core.errors import BadRequestError
from backend.domain.task_management.models import TaskListCursor
from backend.domain.task_management.policies import require_supported_date


def task_filter_fingerprint(filters: TaskFiltersQuery) -> str:
    """
    Build the canonical fingerprint of task-list filters.

    Purpose:
        Bind a pagination cursor to the exact filter set that produced it.

    Args:
        filters: Validated task-list query parameters.

    Returns:
        str: Stable digest of the canonical filter mapping.

    Notes:
        - ``project_ids`` and ``priorities`` are sorted; ``q`` is unchanged so
          whitespace and casing keep affecting the fingerprint.
        - ``recurrence`` and ``repeat_period`` participate so a cursor cannot
          be replayed with a different lazy recurrence filter.
    """
    return filter_fingerprint(
        {
            "date": filters.date.isoformat() if filters.date is not None else None,
            "include_archived_projects": filters.include_archived_projects,
            "priorities": sorted(priority.value for priority in filters.priorities),
            "project_ids": sorted(filters.project_ids),
            "q": filters.q,
            "recurrence": filters.recurrence,
            "repeat_period": (
                filters.repeat_period.value if filters.repeat_period is not None else None
            ),
            "status": filters.status,
        }
    )


def parse_task_cursor(
    cursor: str,
    *,
    user_id: int,
    filter_fingerprint: str,
) -> TaskListCursor:
    """
    Decode and validate the ordering key of a task-list cursor.

    Purpose:
        Restore the typed merged ordering key for the next page while rejecting
        malformed tokens, foreign owners, and changed filter sets.

    Args:
        cursor: Opaque token previously returned by
            :func:`encode_task_cursor`.
        user_id: Identifier of the authenticated user making the request.
        filter_fingerprint: Fingerprint of the task-list filters used for this
            request.

    Returns:
        TaskListCursor: The local due date, all-day flag, due time, source, and
            persisted task or series identifier of the last returned item.

    Raises:
        BadRequestError: If the token is invalid, belongs to another user or
            filter set, or does not contain a supported date, a boolean all-day
            flag, an optional naive time, a known source, and an identifier
            within the database range.

    Notes:
        - Every decode failure maps to one generic bad-request message so
          malformed tokens do not leak implementation details.
    """
    order_key = decode_cursor(
        cursor,
        user_id=user_id,
        filter_fingerprint=filter_fingerprint,
    )
    try:
        if len(order_key) != 5:
            raise ValueError
        due_date_value, all_day, due_time_value, source, identifier = order_key
        if (
            not isinstance(due_date_value, str)
            or type(all_day) is not bool
            or not isinstance(source, str)
        ):
            raise ValueError
        due_date = require_supported_date(date.fromisoformat(due_date_value))
        due_time = _parse_cursor_time(due_time_value)
        if source == "task":
            cursor_source: Literal["task", "series"] = "task"
        elif source == "series":
            cursor_source = "series"
        else:
            raise ValueError
        if type(identifier) is not int or not 1 <= identifier <= MAX_DB_ID:
            raise ValueError
    except (TypeError, ValueError):  # fmt: skip
        raise BadRequestError("Invalid pagination cursor") from None
    return TaskListCursor(
        due_date=due_date,
        all_day=all_day,
        due_time=due_time,
        source=cursor_source,
        task_id=identifier if cursor_source == "task" else None,
        series_id=identifier if cursor_source == "series" else None,
    )


def _parse_cursor_time(value: object) -> time | None:
    """
    Parse the optional wall-clock time component of a cursor.

    Purpose:
        Keep cursor validation in one place while rejecting timezone-aware or
        non-string components.

    Args:
        value: Serialized wall-clock time, or ``None`` for all-day entries.

    Returns:
        time | None: The parsed naive time or ``None``.

    Raises:
        ValueError: If the value is neither ``None`` nor a naive ISO-8601 time.
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError
    parsed = time.fromisoformat(value)
    if parsed.tzinfo is not None or parsed.utcoffset() is not None:
        raise ValueError
    return parsed


def encode_task_cursor(
    cursor: TaskListCursor,
    *,
    user_id: int,
    filter_fingerprint: str,
) -> str:
    """
    Encode a task cursor for the next page.

    Purpose:
        Produce an opaque token carrying the owner, filter binding, and merged
        ordering key of the last item on the current page.

    Args:
        cursor: Ordering key of the last persisted task or virtual occurrence
            on the current page.
        user_id: Identifier of the authenticated user the cursor belongs to.
        filter_fingerprint: Fingerprint of the task-list filters used for the
            page.

    Returns:
        str: URL-safe Base64 token without padding.

    Notes:
        - The ordering key stores ``(due_date, all_day, due_time, source,
          identifier)`` where the identifier reads from ``task_id`` for a
          persisted entry and ``series_id`` for a virtual entry.
        - No side effects; the token is not encrypted, only obfuscated.
    """
    identifier = cursor.task_id if cursor.source == "task" else cursor.series_id
    return encode_cursor(
        user_id=user_id,
        filter_fingerprint=filter_fingerprint,
        order_key=[
            cursor.due_date.isoformat(),
            cursor.all_day,
            cursor.due_time.isoformat() if cursor.due_time is not None else None,
            cursor.source,
            identifier,
        ],
    )
