"""Shared repeat-rule classification for task and series updates."""

from __future__ import annotations

from datetime import date

from backend.core.errors import AppError, ErrorCode
from backend.domain.task_management.models import RepeatRule, UnsetType

__all__ = ["require_repeat_until_anchor"]


def require_repeat_until_anchor(
    repeat: RepeatRule | None | UnsetType,
    anchor: date,
) -> None:
    """
    Reject a repeat end before the effective schedule anchor.

    Purpose:
        Classify an update ``repeat.end.until`` before the stored due date as
        a validation error even when the request omits ``due_date`` and the
        anchor comes from the persisted task or series template.

    Args:
        repeat: Supplied repeat rule, explicit ``None``, or ``UNSET``.
        anchor: Effective local anchor: the new due date when supplied,
            otherwise the stored task or series anchor.

    Returns:
        None: The rule is absent, stops repeating, or its inclusive end is
            not before the anchor.

    Raises:
        AppError: With ``ErrorCode.VALIDATION_ERROR`` when the until date
            precedes ``anchor``.

    Notes:
        - Performs no writes and does not commit.
        - Other repeat rule checks remain owned by the calling service.
    """
    if not isinstance(repeat, RepeatRule):
        return
    until = repeat.end.until
    if until is not None and until < anchor:
        raise AppError(ErrorCode.VALIDATION_ERROR)
