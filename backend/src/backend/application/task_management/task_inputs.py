from __future__ import annotations

from datetime import datetime

from backend.core.errors import BadRequestError
from backend.domain.task_management.policies import require_supported_datetime

_TITLE_REQUIRED = "Task title is required"
_INVALID_DUE_AT = "Task due time must include a timezone"

__all__ = [
    "normalize_task_title",
    "validate_task_due_at",
]


def normalize_task_title(title: str) -> str:
    """
    Trim a task title and reject an empty result.

    Purpose:
        Apply the shared task title rule before writes.

    Args:
        title: Candidate title.

    Returns:
        str: The trimmed title.

    Raises:
        BadRequestError: If the trimmed title is empty.

    Notes:
        - Pure function with no side effects.
    """
    normalized = title.strip()
    if not normalized:
        raise BadRequestError(_TITLE_REQUIRED)
    return normalized


def validate_task_due_at(due_at: datetime) -> None:
    """
    Require a timezone-aware task due instant inside the supported range.

    Purpose:
        Keep stored due times as unambiguous absolute instants that schedule
        arithmetic can process safely.

    Args:
        due_at: Candidate due instant.

    Returns:
        None: The due instant is aware and supported.

    Raises:
        BadRequestError: If the due instant is naive or outside the inclusive
            UTC bounds.

    Notes:
        - Pure function with no side effects.
    """
    try:
        require_supported_datetime(due_at)
    except ValueError as error:
        raise BadRequestError(_INVALID_DUE_AT) from error
