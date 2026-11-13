"""Domain enumerations shared by entities, policies, and adapters."""

from __future__ import annotations

from enum import StrEnum


class Priority(StrEnum):
    """Task and series priority values persisted as strings."""

    URGENT_IMPORTANT = "urgent_important"
    IMPORTANT_NOT_URGENT = "important_not_urgent"
    URGENT_NOT_IMPORTANT = "urgent_not_important"
    NEITHER = "neither"


class SeriesFrequency(StrEnum):
    """Supported recurring-series frequencies."""

    DAILY = "daily"
    PERIODIC = "periodic"


class TaskRecurrence(StrEnum):
    """Task recurrence modes persisted as strings."""

    ONE_OFF = "one_off"
    REGULAR = "regular"
    PERIODIC = "periodic"


class RepeatPeriod(StrEnum):
    """Calendar units used by lazy repeat rules."""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


class RepeatEndType(StrEnum):
    """Supported ways a repeat rule stops."""

    NEVER = "never"
    AFTER_COUNT = "after_count"
    UNTIL = "until"


class EditScope(StrEnum):
    """Scopes available when editing a recurring task occurrence."""

    THIS = "this"
    ALL = "all"


class DeletionScope(StrEnum):
    """Scopes available when deleting a recurring task occurrence."""

    THIS = "this"
    THIS_AND_FOLLOWING = "this_and_following"
    ALL = "all"


class ReminderKind(StrEnum):
    """Supported task and series reminder kinds."""

    BEFORE_DUE = "before_due"
    SCHEDULED = "scheduled"


class DeliveryStatus(StrEnum):
    """Lifecycle states of a reminder delivery."""

    PENDING = "pending"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    CANCELLED = "cancelled"
