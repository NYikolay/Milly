from collections.abc import Iterable
from dataclasses import MISSING, fields
from datetime import date
from typing import Any, cast

import pytest
from sqlalchemy import inspect

from backend.domain.entities import (
    AuthSession,
    ColorPalette,
    Label,
    Project,
    ReminderDelivery,
    Task,
    TaskReminder,
    TaskSeries,
    TelegramProfile,
    User,
    UserTopic,
)
from backend.models.auth_session import AuthSession as AuthSessionRow
from backend.models.color_palette import ColorPalette as ColorPaletteRow
from backend.models.label import Label as LabelRow
from backend.models.project import Project as ProjectRow
from backend.models.reminder_delivery import ReminderDelivery as ReminderDeliveryRow
from backend.models.task import Task as TaskRow
from backend.models.task_reminder import TaskReminder as TaskReminderRow
from backend.models.task_series import TaskSeries as TaskSeriesRow
from backend.models.telegram_profile import TelegramProfile as TelegramProfileRow
from backend.models.user import User as UserRow
from backend.models.user_topic import UserTopic as UserTopicRow
from tests.task_management_fakes import (
    FakeTaskManagementRepository,
    fixed_now,
    make_exclusion,
    make_series,
    make_task,
)


def test_task_exposes_all_day_deadline_and_override_fields() -> None:
    """Task carries all-day, deadline, timezone, and override state."""
    task = make_task(all_day=True, due_time=None)
    assert (task.all_day, task.due_time, task.timezone) == (True, None, "UTC")
    assert task.deadline_at is None and task.recurrence_locked is False
    assert task.overridden_fields == []


def test_task_due_time_is_required() -> None:
    """A task must supply due_time so timed and all-day rules stay explicit."""
    due_time_field = next(item for item in fields(Task) if item.name == "due_time")
    assert due_time_field.default is MISSING
    assert due_time_field.default_factory is MISSING


def test_task_series_exposes_repeat_cutoff_and_materialized_through() -> None:
    """Series exposes repeat defaults, nullable time, and materialization watermark."""
    series = make_series(series_id=7)
    assert (
        series.repeat_period,
        series.repeat_interval,
        series.repeat_end_type,
    ) == ("day", 1, "never")
    assert series.time_of_day is None
    assert series.repeat_count is None and series.repeat_until is None
    assert series.repeat_cutoff_on is None
    assert series.materialized_through == fixed_now()


def test_fake_repository_round_trips_exclusions() -> None:
    """Exclusions are stored once per series and occurrence date."""
    repository = FakeTaskManagementRepository()
    first = repository.insert_exclusion(
        make_exclusion(series_id=7, occurrence_on=date(2026, 11, 5))
    )
    duplicate = repository.insert_exclusion(
        make_exclusion(series_id=7, occurrence_on=date(2026, 11, 5))
    )
    other = repository.insert_exclusion(
        make_exclusion(series_id=7, occurrence_on=date(2026, 11, 6))
    )
    assert duplicate is first
    assert len(repository.exclusions) == 2
    assert other.id != first.id


@pytest.mark.parametrize(
    ("entity", "row"),
    [
        (User, UserRow),
        (TelegramProfile, TelegramProfileRow),
        (AuthSession, AuthSessionRow),
        (ColorPalette, ColorPaletteRow),
        (Label, LabelRow),
        (Project, ProjectRow),
        (TaskSeries, TaskSeriesRow),
        (Task, TaskRow),
        (TaskReminder, TaskReminderRow),
        (ReminderDelivery, ReminderDeliveryRow),
        (UserTopic, UserTopicRow),
    ],
)
def test_domain_entity_has_every_orm_column(entity: type, row: type) -> None:
    """Every persisted column has a matching domain field."""
    domain_fields = {item.name for item in fields(entity)}
    columns = cast(Iterable[Any], inspect(row).columns)
    column_fields = {column.key for column in columns}
    assert column_fields <= domain_fields
