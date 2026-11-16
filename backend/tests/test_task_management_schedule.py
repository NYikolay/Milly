from __future__ import annotations

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from backend.domain.enums import DeliveryStatus, Priority, ReminderKind
from backend.domain.task_management.models import ReminderInput
from backend.domain.task_management.policies import (
    before_due_time,
    build_task_reminder,
    first_phase_scheduled_time,
    localize_wall_time,
    next_daily_time,
    next_scheduled_time,
    rebuild_reminder_slot,
)
from tests.task_management_fakes import make_reminder

MOSCOW = ZoneInfo("Europe/Moscow")
BERLIN = ZoneInfo("Europe/Berlin")


def test_localize_wall_time_spring_forward_clamps_to_gap_end() -> None:
    """Clamp a nonexistent wall time to the first valid instant after the gap."""
    assert localize_wall_time(date(2026, 3, 29), time(2, 30), BERLIN) == datetime(
        2026, 3, 29, 1, 0, tzinfo=UTC
    )


def test_localize_wall_time_rejects_aware_time_of_day() -> None:
    """Reject a time_of_day that already carries timezone information."""
    with pytest.raises(ValueError, match="timezone-naive"):
        localize_wall_time(date(2026, 11, 4), time(9, 0, tzinfo=UTC), MOSCOW)


def test_localize_wall_time_fall_back_uses_fold_zero() -> None:
    """Resolve an ambiguous wall time to its first occurrence."""
    assert localize_wall_time(date(2026, 10, 25), time(2, 30), BERLIN) == datetime(
        2026, 10, 25, 0, 30, tzinfo=UTC
    )


def test_next_daily_time_advances_one_local_day() -> None:
    """Advance to the same wall-clock time on the following local day."""
    current = datetime(2026, 11, 4, 6, 0, tzinfo=UTC)
    assert next_daily_time(
        current=current,
        time_of_day=time(9, 0),
        timezone=MOSCOW,
    ) == datetime(2026, 11, 5, 6, 0, tzinfo=UTC)


def test_before_due_time_subtracts_offset() -> None:
    """Compute the reminder instant before the due time."""
    due_at = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)
    assert before_due_time(due_at=due_at, offset_minutes=30) == datetime(
        2026, 11, 4, 11, 30, tzinfo=UTC
    )


def test_first_phase_scheduled_time_uses_next_local_slot() -> None:
    """Start scheduled reminders at the first local slot after now."""
    now = datetime(2026, 11, 4, 10, 0, tzinfo=UTC)
    result = first_phase_scheduled_time(
        starts_on=date(2026, 11, 4),
        time_of_day=time(9, 0),
        timezone=MOSCOW,
        interval_days=1,
        now=now,
    )
    assert result == datetime(2026, 11, 5, 6, 0, tzinfo=UTC)


def test_first_phase_scheduled_time_keeps_slot_on_anchor_date_when_ahead() -> None:
    """Keep the anchor date's slot when the wall time is still ahead of now."""
    now = datetime(2026, 11, 4, 1, 0, tzinfo=UTC)
    result = first_phase_scheduled_time(
        starts_on=date(2026, 11, 4),
        time_of_day=time(9, 0),
        timezone=MOSCOW,
        interval_days=2,
        now=now,
    )
    assert result == datetime(2026, 11, 4, 6, 0, tzinfo=UTC)


def test_first_phase_scheduled_time_respects_interval() -> None:
    """Advance phase dates by whole intervals until after now."""
    now = datetime(2026, 11, 10, 10, 0, tzinfo=UTC)
    result = first_phase_scheduled_time(
        starts_on=date(2026, 11, 4),
        time_of_day=time(9, 0),
        timezone=MOSCOW,
        interval_days=3,
        now=now,
    )
    assert result == datetime(2026, 11, 13, 6, 0, tzinfo=UTC)


@pytest.mark.parametrize("interval_days", [0, -1])
def test_first_phase_scheduled_time_rejects_non_positive_interval(interval_days: int) -> None:
    """Reject a zero or negative interval before searching for a slot."""
    with pytest.raises(ValueError, match="at least 1"):
        first_phase_scheduled_time(
            starts_on=date(2026, 11, 4),
            time_of_day=time(9, 0),
            timezone=MOSCOW,
            interval_days=interval_days,
            now=datetime(2026, 11, 4, 10, 0, tzinfo=UTC),
        )


def test_first_phase_scheduled_time_jumps_over_many_intervals() -> None:
    """Skip stale intervals arithmetically instead of advancing one by one."""
    result = first_phase_scheduled_time(
        starts_on=date(2025, 1, 1),
        time_of_day=time(9, 0),
        timezone=ZoneInfo("UTC"),
        interval_days=7,
        now=datetime(2100, 12, 1, tzinfo=UTC),
    )
    assert result > datetime(2100, 12, 1, tzinfo=UTC)


def test_first_phase_scheduled_time_keeps_a_future_phase_anchor() -> None:
    """Keep a future phase anchor as the first candidate."""
    result = first_phase_scheduled_time(
        starts_on=date(2099, 12, 1),
        time_of_day=time(9, 0),
        timezone=ZoneInfo("UTC"),
        interval_days=7,
        now=datetime(2025, 1, 1, tzinfo=UTC),
    )
    assert result == datetime(2099, 12, 1, 9, 0, tzinfo=UTC)


def test_next_scheduled_time_advances_by_interval() -> None:
    """Advance to the next interval slot at the configured wall time."""
    current = datetime(2026, 11, 5, 6, 0, tzinfo=UTC)
    assert next_scheduled_time(
        current=current,
        time_of_day=time(9, 0),
        timezone=MOSCOW,
        interval_days=2,
    ) == datetime(2026, 11, 7, 6, 0, tzinfo=UTC)


def test_rebuild_reminder_slot_starts_from_now_for_a_future_due_task() -> None:
    """A scheduled reminder rebuild uses the next wall-clock slot from now."""
    reminder = make_reminder(
        reminder_id=1,
        task_id=1,
        kind=ReminderKind.SCHEDULED,
        interval_days=1,
        time_of_day=time(14, 0),
        timezone="UTC",
    )
    now = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)

    assert rebuild_reminder_slot(
        reminder,
        due_at=datetime(2026, 11, 6, 18, 0, tzinfo=UTC),
        now=now,
    ) == datetime(2026, 11, 4, 14, 0, tzinfo=UTC)


def test_scheduled_task_reminder_ignores_interval_for_the_first_slot() -> None:
    """The first scheduled slot is the nearest wall time; the interval applies afterwards."""
    now = datetime(2026, 11, 4, 15, 0, tzinfo=UTC)
    row = build_task_reminder(
        ReminderInput(
            kind=ReminderKind.SCHEDULED,
            interval_days=3,
            time_of_day=time(14, 0),
        ),
        user_id=1,
        task_id=1,
        due_at=datetime(2026, 11, 6, 18, 0, tzinfo=UTC),
        timezone_name="UTC",
        now=now,
    )

    assert row is not None
    assert row.next_run_at == datetime(2026, 11, 5, 14, 0, tzinfo=UTC)


@pytest.mark.parametrize("interval_days", [0, -1])
def test_next_scheduled_time_rejects_non_positive_interval(interval_days: int) -> None:
    """Reject a zero or negative interval before advancing a slot."""
    with pytest.raises(ValueError, match="at least 1"):
        next_scheduled_time(
            current=datetime(2026, 11, 5, 6, 0, tzinfo=UTC),
            time_of_day=time(9, 0),
            timezone=MOSCOW,
            interval_days=interval_days,
        )


def test_enum_values_match_database_contract() -> None:
    """Keep enum string values aligned with the database CHECK constraints."""
    assert {item.value for item in Priority} == {
        "urgent_important",
        "important_not_urgent",
        "urgent_not_important",
        "neither",
    }
    assert {item.value for item in ReminderKind} == {"before_due", "scheduled"}
    assert {item.value for item in DeliveryStatus} == {
        "pending",
        "sending",
        "sent",
        "failed",
        "cancelled",
    }
