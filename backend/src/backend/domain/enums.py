"""Domain enumerations shared by entities, policies, and adapters."""

from __future__ import annotations

from enum import IntEnum, StrEnum


class Priority(StrEnum):
    """Task and series priority values persisted as strings."""

    URGENT_IMPORTANT = "urgent_important"
    IMPORTANT_NOT_URGENT = "important_not_urgent"
    URGENT_NOT_IMPORTANT = "urgent_not_important"
    NEITHER = "neither"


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


class TopicName(StrEnum):
    """Fixed Telegram forum topic names for a user."""

    REMINDER = "reminder"
    FINANCE = "finance"
    SUPPORT = "support"
    TASKS = "tasks"
    WORKSPACES = "workspaces"


class TopicIconColor(IntEnum):
    """Allowed Telegram forum topic icon colors from the Bot API."""

    BLUE = 7322096
    YELLOW = 16766590
    PURPLE = 13338331
    GREEN = 9367192
    PINK = 16749490
    RED = 16478047
