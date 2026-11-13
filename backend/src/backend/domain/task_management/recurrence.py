"""Anchored calendar recurrence policy for lazy task series occurrences."""

from __future__ import annotations

import calendar
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from backend.domain.enums import RepeatEndType, RepeatPeriod
from backend.domain.task_management.models import RepeatRule
from backend.domain.task_management.policies import (
    MAX_SUPPORTED_DATE,
    MIN_SUPPORTED_DATE,
    localize_wall_time,
)

_DAYS_PER_WEEK = 7
_LAST_SECOND_OF_DAY = time(23, 59, 59, 999999)


def validate_repeat_rule(rule: RepeatRule, starts_on: date) -> None:
    """
    Validate the numeric bounds and end condition of a repeat rule.

    Purpose:
        Reject malformed rules before they reach persistence or occurrence
        arithmetic.

    Args:
        rule: Repeat rule to validate.
        starts_on: Local date of the first occurrence, used as the anchor.

    Raises:
        ValueError: If ``interval`` is outside 1..99, if the end condition is
            inconsistent with its type, if an after-count is outside 1..99, or
            if an until date precedes ``starts_on``.

    Notes:
        - The rule period is typed as ``RepeatPeriod`` and is not re-validated.
        - No supported-range check is applied to ``starts_on``; generation
          clamps emitted dates to the supported range.
    """
    if not 1 <= rule.interval <= 99:
        raise ValueError("Repeat interval must be between 1 and 99")

    end = rule.end
    match end.type:
        case RepeatEndType.NEVER:
            if end.count is not None or end.until is not None:
                raise ValueError("Repeat end type never must not carry bounds")
        case RepeatEndType.AFTER_COUNT:
            if end.count is None or not 1 <= end.count <= 99:
                raise ValueError("Repeat end count must be between 1 and 99")
            if end.until is not None:
                raise ValueError("Repeat end type after_count must not carry until")
        case RepeatEndType.UNTIL:
            if end.until is None:
                raise ValueError("Repeat end type until requires a date")
            if end.count is not None:
                raise ValueError("Repeat end type until must not carry count")
            if end.until < starts_on:
                raise ValueError("Repeat until must not be before the first occurrence")
        case _:
            raise ValueError("Unsupported repeat end type")


def add_months_clamped(value: date, months: int) -> date:
    """
    Add calendar months to a date, clamping the day to the target month.

    Purpose:
        Build monthly and yearly grids from the original anchor without
        accumulating drift from short months.

    Args:
        value: Anchor date.
        months: Number of calendar months to add; may be negative.

    Returns:
        date: The shifted date, with the day clamped to the last day of the
            target month.

    Raises:
        OverflowError: If the target year falls outside 1..9999.

    Examples:
        >>> add_months_clamped(date(2026, 1, 31), 1)
        datetime.date(2026, 2, 28)

    Notes:
        - The day is clamped independently on every call, so a 31 January
          anchor produces 28/29 February, then 31 March, then 30 April.
    """
    if months == 0:
        return value

    month_index = value.year * 12 + (value.month - 1) + months
    year, month_zero = divmod(month_index, 12)
    if not 1 <= year <= 9999:
        raise OverflowError("Date is out of the supported calendar range")
    month = month_zero + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def add_years_clamped(value: date, years: int) -> date:
    """
    Add calendar years to a date, clamping 29 February in non-leap years.

    Purpose:
        Build yearly grids from the original anchor while keeping leap-day
        series recoverable in later leap years.

    Args:
        value: Anchor date.
        years: Number of calendar years to add; may be negative.

    Returns:
        date: The shifted date, with 29 February clamped to 28 February when
            the target year is not a leap year.

    Raises:
        OverflowError: If the target year falls outside 1..9999.

    Examples:
        >>> add_years_clamped(date(2028, 2, 29), 1)
        datetime.date(2029, 2, 28)
    """
    return add_months_clamped(value, years * 12)


def occurrence_dates_between(
    rule: RepeatRule,
    starts_on: date,
    start_on: date,
    end_on: date,
) -> tuple[date, ...]:
    """
    List grid occurrence dates inside inclusive local bounds.

    Purpose:
        Feed virtual task listing and series catalog computations without
        persisting occurrences.

    Args:
        rule: Repeat rule describing the grid.
        starts_on: Local date of the first occurrence and the grid anchor.
        start_on: Inclusive lower local date bound.
        end_on: Inclusive upper local date bound.

    Returns:
        tuple[date, ...]: Supported grid dates in ascending order. The result
            is empty when the bounds do not intersect the grid or the rule has
            already ended.

    Raises:
        ValueError: If the rule is invalid.

    Notes:
        - ``after_count`` counts from the first occurrence, so index ``count``
          and later are excluded.
        - ``until`` is inclusive.
        - Emitted dates never exceed ``MAX_SUPPORTED_DATE``.
    """
    validate_repeat_rule(rule, starts_on)

    upper = min(end_on, MAX_SUPPORTED_DATE)
    lower = max(start_on, starts_on, MIN_SUPPORTED_DATE)
    if upper < lower:
        return ()

    first = occurrence_on_or_after(rule, starts_on, lower)
    if first is None or first > upper:
        return ()

    index = occurrence_index(rule, starts_on, first)
    if index is None:
        return ()

    occurrences: list[date] = []
    candidate: date | None = first
    while candidate is not None and candidate <= upper:
        occurrences.append(candidate)
        index += 1
        candidate = _shift_occurrence(rule, starts_on, index)
        if candidate is not None and not _within_end(rule, index, candidate):
            candidate = None
    return tuple(occurrences)


def occurrence_on_or_after(
    rule: RepeatRule,
    starts_on: date,
    lower_bound: date,
) -> date | None:
    """
    Find the first grid occurrence on or after a lower bound.

    Purpose:
        Resume generation or lookup from an arbitrary date without walking
        every elapsed occurrence.

    Args:
        rule: Repeat rule describing the grid.
        starts_on: Local date of the first occurrence and the grid anchor.
        lower_bound: Inclusive local date lower bound.

    Returns:
        date | None: The first supported grid date at or after
            ``lower_bound``, or ``None`` when the rule has ended or the bound
            lies beyond the supported range.

    Raises:
        ValueError: If the rule is invalid.

    Notes:
        - The returned date is never before ``MIN_SUPPORTED_DATE``.
        - The search uses an arithmetic index estimate followed by forward
          correction for clamped month and year grids.
    """
    validate_repeat_rule(rule, starts_on)

    if starts_on > MAX_SUPPORTED_DATE:
        return None
    effective_lower = max(lower_bound, MIN_SUPPORTED_DATE)
    if effective_lower > MAX_SUPPORTED_DATE:
        return None

    if starts_on >= effective_lower:
        index = 0
        candidate: date | None = starts_on
    else:
        index = max(0, _estimate_index(rule, starts_on, effective_lower) - 1)
        candidate = _shift_occurrence(rule, starts_on, index)
        while candidate is not None and candidate < effective_lower:
            index += 1
            candidate = _shift_occurrence(rule, starts_on, index)

    if candidate is None or not _within_end(rule, index, candidate):
        return None
    return candidate


def occurrence_index(
    rule: RepeatRule,
    starts_on: date,
    occurrence_on: date,
) -> int | None:
    """
    Return the zero-based grid index of an occurrence date.

    Purpose:
        Identify occurrences and enforce count-based endings without
        materializing the grid.

    Args:
        rule: Repeat rule describing the grid.
        starts_on: Local date of the first occurrence and the grid anchor.
        occurrence_on: Candidate occurrence date.

    Returns:
        int | None: Zero-based index when ``occurrence_on`` is a supported
            grid date inside the configured end, otherwise ``None``.

    Raises:
        ValueError: If the rule is invalid.

    Notes:
        - Month and year grids are matched with an arithmetic estimate followed
          by backward and forward correction, so clamped dates compare by
          calendar date rather than by an idealized interval.
    """
    validate_repeat_rule(rule, starts_on)

    if (
        occurrence_on < starts_on
        or occurrence_on < MIN_SUPPORTED_DATE
        or occurrence_on > MAX_SUPPORTED_DATE
    ):
        return None

    index = _estimate_index(rule, starts_on, occurrence_on)
    candidate = _shift_occurrence(rule, starts_on, index)
    while candidate is not None and candidate < occurrence_on:
        index += 1
        candidate = _shift_occurrence(rule, starts_on, index)
    if candidate is None:
        return None

    while index > 0:
        previous = _shift_occurrence(rule, starts_on, index - 1)
        if previous is None or previous < occurrence_on:
            break
        index -= 1
        candidate = previous

    if candidate != occurrence_on or not _within_end(rule, index, candidate):
        return None
    return index


def next_occurrence(
    rule: RepeatRule,
    starts_on: date,
    after: date,
) -> date | None:
    """
    Find the first occurrence strictly after a date.

    Purpose:
        Advance a series past a completed or skipped occurrence.

    Args:
        rule: Repeat rule describing the grid.
        starts_on: Local date of the first occurrence and the grid anchor.
        after: Local date that must be strictly exceeded.

    Returns:
        date | None: The next supported grid date, or ``None`` when the rule
            has ended or ``after`` has reached the supported upper bound.

    Raises:
        ValueError: If the rule is invalid.
    """
    validate_repeat_rule(rule, starts_on)

    if after < starts_on:
        return occurrence_on_or_after(
            rule,
            starts_on,
            max(starts_on, MIN_SUPPORTED_DATE),
        )
    if after >= MAX_SUPPORTED_DATE:
        return None
    return occurrence_on_or_after(rule, starts_on, after + timedelta(days=1))


def is_occurrence(
    rule: RepeatRule,
    starts_on: date,
    occurrence_on: date,
) -> bool:
    """
    Report whether a date is a supported occurrence of a repeat rule.

    Purpose:
        Validate occurrence endpoints and exclusions against the series grid.

    Args:
        rule: Repeat rule describing the grid.
        starts_on: Local date of the first occurrence and the grid anchor.
        occurrence_on: Candidate occurrence date.

    Returns:
        bool: ``True`` when the date is an in-range grid occurrence inside the
            configured end, otherwise ``False``.

    Raises:
        ValueError: If the rule is invalid.
    """
    return occurrence_index(rule, starts_on, occurrence_on) is not None


def localize_occurrence(
    occurrence_on: date,
    time_of_day: time | None,
    timezone: str,
    *,
    all_day: bool,
) -> datetime:
    """
    Resolve an occurrence date to an aware UTC instant.

    Purpose:
        Convert virtual local occurrence dates into deliverable due instants,
        including daylight-saving gaps and folds.

    Args:
        occurrence_on: Local date of the occurrence.
        time_of_day: Naive local wall-clock time for timed occurrences, or
            ``None`` for all-day occurrences.
        timezone: IANA timezone used to interpret the wall-clock values.
        all_day: Whether the occurrence spans the whole local day.

    Returns:
        datetime: Aware UTC instant. All-day occurrences resolve to the last
            microsecond of the local day.

    Raises:
        ValueError: If the date is outside the supported range, if an all-day
            occurrence carries a time, or if a timed occurrence lacks one.
        OverflowError: If the localized instant falls outside the supported
            datetime range.

    Notes:
        - Delegates DST handling to ``localize_wall_time``: gaps clamp to the
          first valid instant and folds use ``fold=0``.
    """
    if occurrence_on < MIN_SUPPORTED_DATE or occurrence_on > MAX_SUPPORTED_DATE:
        raise ValueError("Occurrence date is out of the supported range")

    timezone_info = ZoneInfo(timezone)
    if all_day:
        if time_of_day is not None:
            raise ValueError("All-day occurrences must not include a time of day")
        return localize_wall_time(occurrence_on, _LAST_SECOND_OF_DAY, timezone_info)
    if time_of_day is None:
        raise ValueError("Timed occurrences require a time of day")
    return localize_wall_time(occurrence_on, time_of_day, timezone_info)


def _shift_occurrence(
    rule: RepeatRule,
    starts_on: date,
    index: int,
) -> date | None:
    """
    Compute the occurrence date for one zero-based grid index.

    Purpose:
        Centralize anchored interval arithmetic for every repeat period.

    Args:
        rule: Repeat rule describing the grid.
        starts_on: Local date of the first occurrence and the grid anchor.
        index: Zero-based occurrence index.

    Returns:
        date | None: The grid date, or ``None`` when it exceeds
            ``MAX_SUPPORTED_DATE`` or overflows the calendar range.
    """
    if index < 0:
        raise ValueError("Occurrence index must not be negative")

    try:
        match rule.period:
            case RepeatPeriod.DAY:
                candidate = starts_on + timedelta(days=index * rule.interval)
            case RepeatPeriod.WEEK:
                candidate = starts_on + timedelta(days=index * rule.interval * _DAYS_PER_WEEK)
            case RepeatPeriod.MONTH:
                candidate = add_months_clamped(starts_on, index * rule.interval)
            case RepeatPeriod.YEAR:
                candidate = add_years_clamped(starts_on, index * rule.interval)
            case _:
                raise ValueError("Unsupported repeat period")
    except OverflowError:
        return None

    if candidate > MAX_SUPPORTED_DATE:
        return None
    return candidate


def _estimate_index(rule: RepeatRule, starts_on: date, target: date) -> int:
    """
    Estimate the zero-based index of a grid date.

    Purpose:
        Jump close to a target date without walking the whole grid.

    Args:
        rule: Repeat rule describing the grid.
        starts_on: Local date of the first occurrence and the grid anchor.
        target: Date whose approximate index is required.

    Returns:
        int: A non-negative index estimate that is corrected by the caller
            when calendar clamping shifts the grid.
    """
    if target <= starts_on:
        return 0

    match rule.period:
        case RepeatPeriod.DAY:
            return max(0, (target - starts_on).days // rule.interval)
        case RepeatPeriod.WEEK:
            return max(0, (target - starts_on).days // (rule.interval * _DAYS_PER_WEEK))
        case RepeatPeriod.MONTH:
            months = (target.year - starts_on.year) * 12 + target.month - starts_on.month
            return max(0, months // rule.interval)
        case RepeatPeriod.YEAR:
            return max(0, (target.year - starts_on.year) // rule.interval)
        case _:
            raise ValueError("Unsupported repeat period")


def _within_end(rule: RepeatRule, index: int, occurrence_on: date) -> bool:
    """
    Report whether an indexed occurrence is inside the configured rule end.

    Purpose:
        Apply never, after-count, and until endings consistently across all
        recurrence queries.

    Args:
        rule: Repeat rule carrying the end condition.
        index: Zero-based occurrence index.
        occurrence_on: Occurrence date to compare with an until bound.

    Returns:
        bool: ``True`` when the occurrence is allowed by the end condition.
    """
    match rule.end.type:
        case RepeatEndType.NEVER:
            return True
        case RepeatEndType.AFTER_COUNT:
            return index < (rule.end.count or 0)
        case RepeatEndType.UNTIL:
            return rule.end.until is not None and occurrence_on <= rule.end.until
        case _:
            raise ValueError("Unsupported repeat end type")
