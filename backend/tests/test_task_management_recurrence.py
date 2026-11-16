"""Tests for the lazy recurrence policy and repeat DTOs."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from backend.domain.enums import (
    DeletionScope,
    EditScope,
    RepeatEndType,
    RepeatPeriod,
)
from backend.domain.task_management.models import RepeatEnd, RepeatInput, RepeatRule
from backend.domain.task_management.policies import (
    MAX_SUPPORTED_DATE,
    MIN_SUPPORTED_DATE,
)
from backend.domain.task_management.recurrence import (
    add_months_clamped,
    add_years_clamped,
    is_occurrence,
    localize_occurrence,
    next_occurrence,
    occurrence_dates_between,
    occurrence_index,
    occurrence_on_or_after,
    validate_repeat_rule,
)

BERLIN = ZoneInfo("Europe/Berlin")
MOSCOW = ZoneInfo("Europe/Moscow")


def test_monthly_clamps_without_accumulated_drift() -> None:
    """Clamp each month from the original anchor instead of the previous date."""
    rule = RepeatRule(RepeatPeriod.MONTH)

    occurrences = occurrence_dates_between(
        rule,
        date(2026, 1, 31),
        date(2026, 1, 1),
        date(2026, 5, 1),
    )

    assert occurrences == (
        date(2026, 1, 31),
        date(2026, 2, 28),
        date(2026, 3, 31),
        date(2026, 4, 30),
    )
    assert add_months_clamped(date(2028, 2, 29), 12) == date(2029, 2, 28)


def test_yearly_leap_day_clamps_and_recovers() -> None:
    """Clamp 29 February in non-leap years and recover it in leap years."""
    rule = RepeatRule(RepeatPeriod.YEAR)

    occurrences = occurrence_dates_between(
        rule,
        date(2028, 2, 29),
        date(2028, 1, 1),
        date(2033, 1, 1),
    )

    assert occurrences == (
        date(2028, 2, 29),
        date(2029, 2, 28),
        date(2030, 2, 28),
        date(2031, 2, 28),
        date(2032, 2, 29),
    )
    assert add_years_clamped(date(2028, 2, 29), 1) == date(2029, 2, 28)
    assert add_years_clamped(date(2028, 2, 29), 4) == date(2032, 2, 29)


def test_day_week_month_year_intervals_one_and_99() -> None:
    """Keep interval arithmetic anchored for every period and accept 99."""
    daily = RepeatRule(RepeatPeriod.DAY, interval=1)
    assert occurrence_dates_between(
        daily,
        date(2026, 1, 1),
        date(2026, 1, 1),
        date(2026, 1, 3),
    ) == (date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3))

    weekly = RepeatRule(RepeatPeriod.WEEK, interval=2)
    weekly_occurrences = occurrence_dates_between(
        weekly,
        date(2026, 1, 5),
        date(2026, 1, 1),
        date(2026, 1, 20),
    )
    assert weekly_occurrences == (date(2026, 1, 5), date(2026, 1, 19))
    assert all(occurrence.weekday() == 0 for occurrence in weekly_occurrences)

    daily_99 = RepeatRule(RepeatPeriod.DAY, interval=99)
    assert occurrence_dates_between(
        daily_99,
        date(2026, 1, 1),
        date(2026, 1, 1),
        date(2026, 8, 1),
    ) == (date(2026, 1, 1), date(2026, 4, 10), date(2026, 7, 18))

    monthly_99 = RepeatRule(RepeatPeriod.MONTH, interval=99)
    assert occurrence_dates_between(
        monthly_99,
        date(2026, 1, 15),
        date(2026, 1, 1),
        date(2035, 1, 1),
    ) == (date(2026, 1, 15), date(2034, 4, 15))

    yearly = RepeatRule(RepeatPeriod.YEAR, interval=1)
    assert occurrence_dates_between(
        yearly,
        date(2026, 1, 15),
        date(2026, 1, 1),
        date(2029, 1, 20),
    ) == (
        date(2026, 1, 15),
        date(2027, 1, 15),
        date(2028, 1, 15),
        date(2029, 1, 15),
    )

    validate_repeat_rule(RepeatRule(RepeatPeriod.DAY, interval=99), date(2026, 1, 1))
    validate_repeat_rule(
        RepeatRule(
            RepeatPeriod.DAY,
            interval=99,
            end=RepeatEnd(RepeatEndType.AFTER_COUNT, count=99),
        ),
        date(2026, 1, 1),
    )


def test_occurrence_index_for_each_period() -> None:
    """Compute zero-based indices for daily, weekly, monthly, and yearly grids."""
    cases: tuple[tuple[RepeatRule, date, date, int], ...] = (
        (RepeatRule(RepeatPeriod.DAY, interval=3), date(2026, 1, 1), date(2026, 1, 10), 3),
        (RepeatRule(RepeatPeriod.WEEK, interval=2), date(2026, 1, 5), date(2026, 2, 2), 2),
        (RepeatRule(RepeatPeriod.MONTH), date(2026, 1, 31), date(2026, 3, 31), 2),
        (RepeatRule(RepeatPeriod.YEAR), date(2028, 2, 29), date(2031, 2, 28), 3),
    )

    for rule, starts_on, occurrence_on, expected_index in cases:
        assert occurrence_index(rule, starts_on, occurrence_on) == expected_index


def test_after_count_includes_first_occurrence() -> None:
    """Count every occurrence including the first and reject later grid dates."""
    rule = RepeatRule(
        RepeatPeriod.DAY,
        interval=1,
        end=RepeatEnd(RepeatEndType.AFTER_COUNT, count=3),
    )
    starts_on = date(2026, 9, 10)

    occurrences = occurrence_dates_between(
        rule,
        starts_on,
        date(2026, 9, 1),
        date(2026, 10, 1),
    )

    assert occurrences == (date(2026, 9, 10), date(2026, 9, 11), date(2026, 9, 12))
    assert occurrence_index(rule, starts_on, occurrences[2]) == 2
    assert is_occurrence(rule, starts_on, occurrences[2]) is True
    assert occurrence_index(rule, starts_on, date(2026, 9, 13)) is None
    assert occurrence_on_or_after(rule, starts_on, date(2026, 9, 13)) is None
    assert next_occurrence(rule, starts_on, date(2026, 9, 12)) is None

    single = RepeatRule(
        RepeatPeriod.DAY,
        end=RepeatEnd(RepeatEndType.AFTER_COUNT, count=1),
    )
    assert occurrence_dates_between(
        single,
        starts_on,
        date(2026, 9, 1),
        date(2026, 10, 1),
    ) == (starts_on,)
    assert next_occurrence(single, starts_on, starts_on) is None


def test_until_is_inclusive() -> None:
    """Include the until date and stop on the next grid date."""
    rule = RepeatRule(
        RepeatPeriod.DAY,
        interval=5,
        end=RepeatEnd(RepeatEndType.UNTIL, until=date(2026, 9, 20)),
    )
    starts_on = date(2026, 9, 11)

    assert occurrence_dates_between(
        rule,
        starts_on,
        date(2026, 9, 1),
        date(2026, 10, 1),
    ) == (date(2026, 9, 11), date(2026, 9, 16))
    assert is_occurrence(rule, starts_on, date(2026, 9, 16)) is True
    assert is_occurrence(rule, starts_on, date(2026, 9, 21)) is False
    assert occurrence_on_or_after(rule, starts_on, date(2026, 9, 17)) is None

    until_starts = RepeatRule(
        RepeatPeriod.DAY,
        end=RepeatEnd(RepeatEndType.UNTIL, until=starts_on),
    )
    assert occurrence_dates_between(
        until_starts,
        starts_on,
        date(2026, 9, 1),
        date(2026, 10, 1),
    ) == (starts_on,)


def test_until_before_starts_on_is_rejected() -> None:
    """Reject an until bound that precedes the first occurrence."""
    rule = RepeatRule(
        RepeatPeriod.DAY,
        end=RepeatEnd(RepeatEndType.UNTIL, until=date(2026, 9, 10)),
    )

    with pytest.raises(ValueError):
        validate_repeat_rule(rule, date(2026, 9, 11))


def test_interval_and_count_bounds() -> None:
    """Reject interval and after-count values outside 1..99."""
    for interval in (0, 100):
        with pytest.raises(ValueError):
            validate_repeat_rule(
                RepeatRule(RepeatPeriod.DAY, interval=interval),
                date(2026, 1, 1),
            )

    for count in (0, 100):
        with pytest.raises(ValueError):
            validate_repeat_rule(
                RepeatRule(
                    RepeatPeriod.DAY,
                    end=RepeatEnd(RepeatEndType.AFTER_COUNT, count=count),
                ),
                date(2026, 1, 1),
            )


def test_end_type_consistency_is_enforced() -> None:
    """Reject repeat ends whose type does not match count or until."""
    invalid_ends = (
        RepeatEnd(RepeatEndType.NEVER, count=1),
        RepeatEnd(RepeatEndType.NEVER, until=date(2026, 1, 2)),
        RepeatEnd(RepeatEndType.AFTER_COUNT),
        RepeatEnd(RepeatEndType.AFTER_COUNT, count=1, until=date(2026, 1, 2)),
        RepeatEnd(RepeatEndType.UNTIL),
        RepeatEnd(RepeatEndType.UNTIL, count=1, until=date(2026, 1, 2)),
    )

    for end in invalid_ends:
        with pytest.raises(ValueError):
            validate_repeat_rule(
                RepeatRule(RepeatPeriod.DAY, end=end),
                date(2026, 1, 1),
            )


def test_occurrence_on_or_after_next_occurrence_and_is_occurrence() -> None:
    """Find grid dates at or after a bound and treat clamped dates as occurrences."""
    rule = RepeatRule(RepeatPeriod.MONTH)
    starts_on = date(2026, 1, 31)

    assert occurrence_on_or_after(rule, starts_on, date(2026, 2, 10)) == date(2026, 2, 28)
    assert occurrence_on_or_after(rule, starts_on, date(2026, 2, 28)) == date(2026, 2, 28)
    assert next_occurrence(rule, starts_on, date(2026, 2, 28)) == date(2026, 3, 31)
    assert next_occurrence(rule, starts_on, date(2026, 1, 30)) == date(2026, 1, 31)
    assert is_occurrence(rule, starts_on, date(2026, 2, 28)) is True
    assert is_occurrence(rule, starts_on, date(2026, 3, 30)) is False
    assert occurrence_index(rule, starts_on, date(2026, 2, 28)) == 1
    assert occurrence_index(rule, starts_on, date(2026, 3, 31)) == 2


def test_dst_gap_and_fold_use_localize_wall_time() -> None:
    """Resolve spring-forward gaps and autumn folds through the shared policy."""
    gap = localize_occurrence(
        date(2026, 3, 29),
        time(2, 30),
        "Europe/Berlin",
        all_day=False,
    )
    fold = localize_occurrence(
        date(2026, 10, 25),
        time(2, 30),
        "Europe/Berlin",
        all_day=False,
    )

    assert gap == datetime(2026, 3, 29, 1, 0, tzinfo=UTC)
    assert fold == datetime(2026, 10, 25, 0, 30, tzinfo=UTC)
    assert fold.astimezone(BERLIN).fold == 0


def test_all_day_due_at_is_end_of_local_day() -> None:
    """Localize an all-day occurrence at the end of its local day."""
    due_at = localize_occurrence(
        date(2026, 11, 15),
        None,
        "Europe/Moscow",
        all_day=True,
    )

    assert due_at.astimezone(MOSCOW).time() == time(23, 59, 59, 999999)
    assert due_at == datetime(2026, 11, 15, 20, 59, 59, 999999, tzinfo=UTC)


def test_localize_occurrence_rejects_inconsistent_time() -> None:
    """Reject missing timed times, all-day times, and unsupported dates."""
    with pytest.raises(ValueError):
        localize_occurrence(date(2026, 11, 15), None, "UTC", all_day=False)
    with pytest.raises(ValueError):
        localize_occurrence(date(2026, 11, 15), time(9, 0), "UTC", all_day=True)
    with pytest.raises(ValueError):
        localize_occurrence(
            MAX_SUPPORTED_DATE + timedelta(days=1),
            time(9, 0),
            "UTC",
            all_day=False,
        )


def test_supported_date_bounds_and_overflow() -> None:
    """Stay inside the supported date range and stop instead of overflowing."""
    daily = RepeatRule(RepeatPeriod.DAY)

    assert occurrence_dates_between(
        daily,
        MIN_SUPPORTED_DATE,
        MIN_SUPPORTED_DATE,
        MIN_SUPPORTED_DATE + timedelta(days=1),
    ) == (MIN_SUPPORTED_DATE, MIN_SUPPORTED_DATE + timedelta(days=1))
    assert (
        occurrence_on_or_after(
            daily,
            MAX_SUPPORTED_DATE,
            MAX_SUPPORTED_DATE,
        )
        == MAX_SUPPORTED_DATE
    )
    assert next_occurrence(daily, MAX_SUPPORTED_DATE, MAX_SUPPORTED_DATE) is None
    assert occurrence_dates_between(
        daily,
        MAX_SUPPORTED_DATE,
        MAX_SUPPORTED_DATE,
        date(2101, 1, 2),
    ) == (MAX_SUPPORTED_DATE,)

    overflowing = RepeatRule(RepeatPeriod.MONTH, interval=99)
    assert occurrence_dates_between(
        overflowing,
        date(2100, 1, 31),
        date(2100, 1, 1),
        date(2200, 1, 1),
    ) == (date(2100, 1, 31),)


def test_repeat_dtos_default_and_alias() -> None:
    """Expose repeat defaults and the documented RepeatInput alias."""
    rule = RepeatRule(RepeatPeriod.WEEK)

    assert rule.interval == 1
    assert rule.end == RepeatEnd(RepeatEndType.NEVER)
    assert RepeatInput is RepeatRule
    assert RepeatRule(
        RepeatPeriod.DAY,
        2,
        RepeatEnd(RepeatEndType.AFTER_COUNT, count=3),
    ) == RepeatRule(
        period=RepeatPeriod.DAY,
        interval=2,
        end=RepeatEnd(RepeatEndType.AFTER_COUNT, count=3),
    )


def test_scope_enums_match_api_contract() -> None:
    """Keep edit and deletion scopes aligned with the API contract."""
    assert {scope.value for scope in EditScope} == {"this", "all"}
    assert {scope.value for scope in DeletionScope} == {
        "this",
        "this_and_following",
        "all",
    }
    assert {period.value for period in RepeatPeriod} == {"day", "week", "month", "year"}
    assert {end_type.value for end_type in RepeatEndType} == {
        "never",
        "after_count",
        "until",
    }
