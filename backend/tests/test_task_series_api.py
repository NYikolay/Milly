"""Schema tests for the lazy recurrence series API."""

from __future__ import annotations

from datetime import date, time

import pytest
from pydantic import ValidationError

from backend.api.task_schemas import AfterCountRepeatEnd, SeriesUpdate, UntilRepeatEnd


def test_series_update_repeat_null_is_422() -> None:
    """Reject an explicit repeat null on the series update schema."""
    with pytest.raises(ValidationError) as error:
        SeriesUpdate.model_validate({"repeat": None})

    assert any(item["loc"] == ("repeat",) for item in error.value.errors())


def test_series_update_accepts_schedule_content_and_repeat() -> None:
    """Accept content, schedule, timezone, and a replacement repeat rule."""
    payload = SeriesUpdate.model_validate(
        {
            "title": "New title",
            "description": "Updated",
            "priority": "important_not_urgent",
            "due_date": "2026-11-20",
            "due_time": "09:00:00",
            "all_day": False,
            "timezone": "Europe/Moscow",
            "project_id": 12,
            "label_ids": [3],
            "reminders_enabled": True,
            "repeat": {
                "period": "week",
                "interval": 1,
                "end": {"type": "after_count", "count": 10},
            },
        }
    )

    assert payload.due_date == date(2026, 11, 20)
    assert payload.due_time == time(9, 0)
    assert payload.all_day is False
    assert payload.timezone == "Europe/Moscow"
    assert payload.repeat is not None
    end = payload.repeat.end
    assert isinstance(end, AfterCountRepeatEnd)
    assert end.count == 10


def test_series_update_allows_all_day_without_due_time() -> None:
    """Accept an all-day schedule update without a due time."""
    payload = SeriesUpdate.model_validate({"due_date": "2026-11-20", "all_day": True})

    assert payload.all_day is True
    assert payload.due_time is None


def test_series_update_omitted_repeat_keeps_current_rule() -> None:
    """Distinguish an omitted repeat from an explicit null."""
    payload = SeriesUpdate.model_validate({"title": "Renamed"})

    assert "repeat" not in payload.model_fields_set
    assert payload.repeat is None


def test_series_update_rejects_until_before_due_date() -> None:
    """Reject a repeat end before the supplied schedule anchor."""
    with pytest.raises(ValidationError):
        SeriesUpdate.model_validate(
            {
                "due_date": "2026-11-20",
                "repeat": {
                    "period": "week",
                    "interval": 1,
                    "end": {"type": "until", "date": "2026-11-19"},
                },
            }
        )

    payload = SeriesUpdate.model_validate(
        {
            "due_date": "2026-11-20",
            "repeat": {
                "period": "week",
                "interval": 1,
                "end": {"type": "until", "date": "2026-11-20"},
            },
        }
    )
    assert payload.repeat is not None
    end = payload.repeat.end
    assert isinstance(end, UntilRepeatEnd)


def test_series_update_has_no_legacy_schedule_fields() -> None:
    """Expose only due_date/due_time/all_day/repeat schedule fields."""
    fields = set(SeriesUpdate.model_fields)

    assert "due_date" in fields
    assert "due_time" in fields
    assert "all_day" in fields
    assert "timezone" in fields
    assert "repeat" in fields
    assert "frequency" not in fields
    assert "interval_days" not in fields
    assert "starts_on" not in fields
    assert "ends_on" not in fields


def test_series_update_rejects_invalid_timezone() -> None:
    """Reject an unknown IANA timezone at the request boundary."""
    with pytest.raises(ValidationError):
        SeriesUpdate.model_validate({"timezone": "Mars/Olympus"})
