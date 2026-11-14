from __future__ import annotations

from datetime import date as Date
from datetime import datetime, time
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.api.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from backend.domain.enums import (
    Priority,
    ReminderKind,
    RepeatEndType,
    RepeatPeriod,
    SeriesFrequency,
)
from backend.domain.task_management.models import (
    ReminderInput,
    RepeatEnd,
    RepeatRule,
    TaskFilters,
)
from backend.domain.task_management.policies import (
    require_supported_date,
    require_supported_datetime,
)


class ColorResponse(BaseModel):
    """Palette color exposed to clients."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    hex: str


class ColorPaletteResponse(BaseModel):
    """Selectable palette colors in display order."""

    items: list[ColorResponse]


class ProjectCreate(BaseModel):
    """Fields accepted when creating a project."""

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    color_id: int | None = Field(default=None, gt=0)
    icon: str | None = Field(default=None, max_length=32)

    @field_validator("name")
    @classmethod
    def _normalize_name(cls, value: str) -> str:
        """
        Trim a project name and reject an empty result.

        Purpose:
            Apply the shared project name rule at the request boundary.

        Args:
            value: Candidate project name.

        Returns:
            str: The trimmed name.

        Raises:
            ValueError: If the trimmed name is empty.
        """
        normalized = value.strip()
        if not normalized:
            raise ValueError("Project name must not be empty")
        return normalized


class ProjectUpdate(BaseModel):
    """Optional fields accepted when updating a project."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    color_id: int | None = Field(default=None, gt=0)
    icon: str | None = Field(default=None, max_length=32)

    @field_validator("name")
    @classmethod
    def _normalize_name(cls, value: str | None) -> str | None:
        """
        Trim an optional project name and reject an empty result.

        Purpose:
            Apply the shared project name rule while preserving omitted fields.

        Args:
            value: Candidate project name, or ``None``.

        Returns:
            str | None: The trimmed name or ``None``.

        Raises:
            ValueError: If the trimmed name is empty.
        """
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Project name must not be empty")
        return normalized


class ProjectProgressResponse(BaseModel):
    """Task completion counters for one project."""

    total: int
    completed: int
    remaining: int


class ProjectResponse(BaseModel):
    """Project with its palette color and progress counters."""

    id: int
    name: str
    description: str | None
    icon: str | None
    color: ColorResponse
    progress: ProjectProgressResponse
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ProjectListResponse(BaseModel):
    """Projects visible to the authenticated user with a next-page cursor."""

    items: list[ProjectResponse]
    next_cursor: str | None = None


class LabelCreate(BaseModel):
    """Fields accepted when creating a label."""

    name: str = Field(min_length=1, max_length=60)
    color_id: int | None = Field(default=None, gt=0)

    @field_validator("name")
    @classmethod
    def _normalize_name(cls, value: str) -> str:
        """
        Trim a label name and reject an empty result.

        Purpose:
            Apply the shared label name rule at the request boundary.

        Args:
            value: Candidate label name.

        Returns:
            str: The trimmed name.

        Raises:
            ValueError: If the trimmed name is empty.
        """
        normalized = value.strip()
        if not normalized:
            raise ValueError("Label name must not be empty")
        return normalized


class LabelUpdate(BaseModel):
    """Optional fields accepted when updating a label."""

    name: str | None = Field(default=None, min_length=1, max_length=60)
    color_id: int | None = Field(default=None, gt=0)

    @field_validator("name")
    @classmethod
    def _normalize_name(cls, value: str | None) -> str | None:
        """
        Trim an optional label name and reject an empty result.

        Purpose:
            Apply the shared label name rule while preserving omitted fields.

        Args:
            value: Candidate label name, or ``None``.

        Returns:
            str | None: The trimmed name or ``None``.

        Raises:
            ValueError: If the trimmed name is empty.
        """
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("Label name must not be empty")
        return normalized


class LabelResponse(BaseModel):
    """Label with its resolved palette color."""

    id: int
    name: str
    color: ColorResponse
    created_at: datetime
    updated_at: datetime


class LabelListResponse(BaseModel):
    """Labels owned by the authenticated user."""

    items: list[LabelResponse]


def _require_aware(value: datetime | None) -> datetime | None:
    """
    Require an optional due instant to include a timezone.

    Purpose:
        Keep API due times as unambiguous absolute instants before they reach
        the task service.

    Args:
        value: Candidate due instant, or ``None``.

    Returns:
        datetime | None: The unchanged aware instant or ``None``.

    Raises:
        ValueError: If the instant is naive.
    """
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        raise ValueError("Due time must include a timezone")
    return value


def _require_naive_time(value: time | None) -> time | None:
    """
    Require an optional wall-clock time to be timezone-naive.

    Purpose:
        Keep ``time_of_day`` a local series value so the service can resolve it
        through the series timezone instead of receiving an ambiguous mixed
        value.

    Args:
        value: Candidate wall-clock time, or ``None``.

    Returns:
        time | None: The unchanged naive time or ``None``.

    Raises:
        ValueError: If the value carries timezone information.
    """
    if value is not None and (value.tzinfo is not None or value.utcoffset() is not None):
        raise ValueError("Time of day must not include a timezone")
    return value


def _require_iana_timezone(value: str | None) -> str | None:
    """
    Require an optional timezone name to resolve as an IANA zone.

    Purpose:
        Reject unknown zones at the request boundary so clients receive the
        standard validation envelope.

    Args:
        value: Candidate IANA timezone name, or ``None``.

    Returns:
        str | None: The unchanged valid name or ``None``.

    Raises:
        ValueError: If the name cannot be resolved by ``ZoneInfo``.
    """
    if value is None:
        return None
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValueError("Invalid timezone") from error
    return value


def _validate_repeat_until(repeat: RepeatSchema | None, due_date: Date | None) -> None:
    """
    Reject a repeat end date before the anchored due date.

    Purpose:
        Keep the inclusive ``until`` boundary at or after the schedule anchor
        while leaving all other repeat checks to the service.

    Args:
        repeat: Candidate repeat rule, or ``None`` when omitted.
        due_date: Anchor due date supplied in the same request, or ``None``
            when the request does not change it.

    Raises:
        ValueError: If the repeat end is ``until`` and its date is before the
            supplied due date.
    """
    if repeat is None or due_date is None:
        return
    end = repeat.end
    if isinstance(end, UntilRepeatEnd) and end.date < due_date:
        raise ValueError("Repeat end date must not be before the due date")


def _require_unique_reminder_kinds(
    reminders: list[ReminderInputSchema] | None,
) -> list[ReminderInputSchema] | None:
    """
    Reject duplicate reminder kinds in a request selection.

    Purpose:
        Match the partial unique index that allows at most one reminder per
        kind on a task or series.

    Args:
        reminders: Reminder rules, or ``None`` when unchanged.

    Returns:
        list[ReminderInputSchema] | None: The unchanged rules or ``None``.

    Raises:
        ValueError: If two rules share the same kind.
    """
    if reminders is None:
        return None
    kinds = [reminder.kind for reminder in reminders]
    if len(kinds) != len(set(kinds)):
        raise ValueError("Duplicate reminder kind")
    return reminders


class ReminderInputSchema(BaseModel):
    """Reminder rule accepted when creating or updating tasks and series."""

    kind: Literal["before_due", "scheduled"]
    enabled: bool = True
    offset_minutes: int | None = Field(default=None, ge=0, le=525_600)
    interval_days: int | None = Field(default=None, ge=1, le=32_767)
    time_of_day: time | None = None

    @field_validator("time_of_day")
    @classmethod
    def _validate_time_of_day(cls, value: time | None) -> time | None:
        """
        Reject a timezone-aware reminder wall-clock time.

        Purpose:
            Keep reminder slots resolvable through the stored timezone.

        Args:
            value: Candidate wall-clock time, or ``None``.

        Returns:
            time | None: The unchanged naive time or ``None``.

        Raises:
            ValueError: If the value carries timezone information.
        """
        return _require_naive_time(value)

    @model_validator(mode="after")
    def _validate_rule(self) -> Self:
        """
        Enforce the reminder kind and parameter invariants.

        Purpose:
            Apply the same rule shape as the database checks and the reminder
            service before any write is attempted.

        Returns:
            Self: The validated reminder rule.

        Raises:
            ValueError: If required parameters are missing or incompatible
                fields are supplied for the kind.
        """
        if self.kind == "before_due":
            if self.offset_minutes is None:
                raise ValueError("before_due reminders require offset_minutes")
            if self.interval_days is not None or self.time_of_day is not None:
                raise ValueError("before_due reminders accept only offset_minutes")
        else:
            if self.interval_days is None:
                raise ValueError("scheduled reminders require interval_days")
            if self.time_of_day is None:
                raise ValueError("scheduled reminders require time_of_day")
            if self.offset_minutes is not None:
                raise ValueError("scheduled reminders do not accept offset_minutes")
        return self

    def to_input(self) -> ReminderInput:
        """
        Convert the request schema into a service reminder rule.

        Purpose:
            Keep the API and service layers decoupled while sharing one
            validated reminder shape.

        Returns:
            ReminderInput: The equivalent service-level reminder input.
        """
        return ReminderInput(
            kind=ReminderKind(self.kind),
            enabled=self.enabled,
            offset_minutes=self.offset_minutes,
            interval_days=self.interval_days,
            time_of_day=self.time_of_day,
        )


class ReminderResponse(BaseModel):
    """Reminder rule and its next computed delivery slot."""

    id: int
    kind: Literal["before_due", "scheduled"]
    enabled: bool
    offset_minutes: int | None
    interval_days: int | None
    time_of_day: time | None
    timezone: str | None
    next_run_at: datetime | None


class NeverRepeatEnd(BaseModel):
    """Repeat end that leaves the series open-ended."""

    type: Literal["never"] = "never"


class AfterCountRepeatEnd(BaseModel):
    """Repeat end after a fixed total number of occurrences."""

    type: Literal["after_count"] = "after_count"
    count: int = Field(ge=1, le=99)


class UntilRepeatEnd(BaseModel):
    """Repeat end on the last included local calendar date."""

    type: Literal["until"] = "until"
    date: Date


type RepeatEndSchema = Annotated[
    NeverRepeatEnd | AfterCountRepeatEnd | UntilRepeatEnd,
    Field(discriminator="type"),
]


class RepeatSchema(BaseModel):
    """Repeat rule accepted when creating or updating tasks and series."""

    period: RepeatPeriod
    interval: int = Field(default=1, ge=1, le=99)
    end: RepeatEndSchema = Field(default_factory=NeverRepeatEnd)

    def to_input(self) -> RepeatRule:
        """
        Convert the request rule into a service repeat rule.

        Purpose:
            Keep the transport shape separate from the application DTO while
            sharing one validated rule representation.

        Returns:
            RepeatRule: The equivalent domain repeat rule.

        Notes:
            - A missing end was already normalized to ``never`` during
              validation.
        """
        end = self.end
        if isinstance(end, AfterCountRepeatEnd):
            domain_end = RepeatEnd(type=RepeatEndType.AFTER_COUNT, count=end.count)
        elif isinstance(end, UntilRepeatEnd):
            domain_end = RepeatEnd(type=RepeatEndType.UNTIL, until=end.date)
        else:
            domain_end = RepeatEnd(type=RepeatEndType.NEVER)
        return RepeatRule(period=self.period, interval=self.interval, end=domain_end)


class RepeatResponse(BaseModel):
    """Repeat rule serialized in task and series responses."""

    period: RepeatPeriod
    interval: int
    end: RepeatEndSchema


class TaskLabelResponse(BaseModel):
    """Label reference embedded in a task or series response."""

    id: int
    name: str


class TaskCreate(BaseModel):
    """Fields accepted when creating a one-off or recurring task."""

    title: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    priority: Priority = Priority.NEITHER
    due_date: Date
    due_time: time | None = None
    all_day: bool = False
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    deadline_at: datetime | None = None
    project_id: int | None = Field(default=None, gt=0)
    label_ids: list[int] = Field(default_factory=list, max_length=100)
    reminders_enabled: bool = False
    reminders: list[ReminderInputSchema] = Field(default_factory=list)
    repeat: RepeatSchema | None = None

    @field_validator("due_date")
    @classmethod
    def _validate_due_date(cls, value: Date) -> Date:
        """
        Require the task due date inside the supported calendar range.

        Purpose:
            Reject dates whose local bounds could overflow schedule arithmetic
            before the service normalizes the task.

        Args:
            value: Candidate due date.

        Returns:
            Date: The unchanged supported date.

        Raises:
            ValueError: If the date is outside the inclusive supported range.
        """
        return require_supported_date(value)

    @field_validator("due_time")
    @classmethod
    def _validate_due_time(cls, value: time | None) -> time | None:
        """
        Reject a timezone-aware task wall-clock time.

        Purpose:
            Keep the due time local to the task timezone before the service
            resolves it to an absolute instant.

        Args:
            value: Candidate wall-clock time, or ``None`` for all-day tasks.

        Returns:
            time | None: The unchanged naive time or ``None``.

        Raises:
            ValueError: If the value carries timezone information.
        """
        return _require_naive_time(value)

    @field_validator("timezone")
    @classmethod
    def _validate_timezone(cls, value: str | None) -> str | None:
        """
        Require an optional valid IANA timezone name.

        Purpose:
            Reject unknown task zones before the service resolves the schedule.

        Args:
            value: Candidate IANA timezone name, or ``None`` to use the user
                timezone.

        Returns:
            str | None: The unchanged valid name or ``None``.

        Raises:
            ValueError: If the name cannot be resolved by ``ZoneInfo``.
        """
        return _require_iana_timezone(value)

    @field_validator("deadline_at")
    @classmethod
    def _validate_deadline_at(cls, value: datetime | None) -> datetime | None:
        """
        Require an optional aware deadline inside the supported range.

        Purpose:
            Keep deadlines as unambiguous absolute instants before the service
            compares them with the task due time.

        Args:
            value: Candidate deadline instant, or ``None``.

        Returns:
            datetime | None: The unchanged supported instant or ``None``.

        Raises:
            ValueError: If the instant is naive or outside the inclusive UTC
                bounds.
        """
        aware = _require_aware(value)
        if aware is not None:
            require_supported_datetime(aware)
        return aware

    @field_validator("reminders")
    @classmethod
    def _validate_reminders(
        cls,
        value: list[ReminderInputSchema],
    ) -> list[ReminderInputSchema]:
        """
        Reject duplicate reminder kinds.

        Purpose:
            Keep the create selection compatible with the per-kind uniqueness
            rule.

        Args:
            value: Reminder rules from the request.

        Returns:
            list[ReminderInputSchema]: The unchanged unique rules.

        Raises:
            ValueError: If two rules share the same kind.
        """
        return _require_unique_reminder_kinds(value) or []

    @model_validator(mode="after")
    def _validate_repeat_end(self) -> Self:
        """
        Enforce the inclusive repeat end boundary against the due date.

        Purpose:
            Reject an ``until`` repeat end before the anchor at the request
            boundary while leaving schedule and deadline anomalies to the
            service for the exact ``400`` messages.

        Returns:
            Self: The validated creation payload.

        Raises:
            ValueError: If the repeat end date is before the due date.
        """
        _validate_repeat_until(self.repeat, self.due_date)
        return self


class TaskUpdate(BaseModel):
    """Optional fields accepted when updating a one-off task or occurrence."""

    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    priority: Priority | None = None
    due_date: Date | None = None
    due_time: time | None = None
    all_day: bool | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    deadline_at: datetime | None = None
    project_id: int | None = Field(default=None, gt=0)
    label_ids: list[int] | None = Field(default=None, max_length=100)
    reminders_enabled: bool | None = None
    reminders: list[ReminderInputSchema] | None = None
    repeat: RepeatSchema | None = None

    @field_validator("due_date")
    @classmethod
    def _validate_due_date(cls, value: Date | None) -> Date | None:
        """
        Require an optional updated due date inside the supported range.

        Purpose:
            Reject out-of-range schedule edits while preserving omission.

        Args:
            value: Candidate due date, or ``None``.

        Returns:
            Date | None: The unchanged supported date or ``None``.

        Raises:
            ValueError: If the date is outside the inclusive supported range.
        """
        if value is None:
            return None
        return require_supported_date(value)

    @field_validator("due_time")
    @classmethod
    def _validate_due_time(cls, value: time | None) -> time | None:
        """
        Reject a timezone-aware updated task wall-clock time.

        Purpose:
            Keep the due time local to the task timezone while preserving an
            explicit ``null`` for all-day tasks.

        Args:
            value: Candidate wall-clock time, or ``None``.

        Returns:
            time | None: The unchanged naive time or ``None``.

        Raises:
            ValueError: If the value carries timezone information.
        """
        return _require_naive_time(value)

    @field_validator("timezone")
    @classmethod
    def _validate_timezone(cls, value: str | None) -> str | None:
        """
        Require an optional valid IANA timezone name.

        Purpose:
            Reject unknown zones while preserving omission.

        Args:
            value: Candidate IANA timezone name, or ``None``.

        Returns:
            str | None: The unchanged valid name or ``None``.

        Raises:
            ValueError: If the name cannot be resolved by ``ZoneInfo``.
        """
        return _require_iana_timezone(value)

    @field_validator("deadline_at")
    @classmethod
    def _validate_deadline_at(cls, value: datetime | None) -> datetime | None:
        """
        Require an optional aware deadline inside the supported range.

        Purpose:
            Reject invalid deadline edits while preserving omission and an
            explicit ``None``.

        Args:
            value: Candidate deadline instant, or ``None``.

        Returns:
            datetime | None: The unchanged supported instant or ``None``.

        Raises:
            ValueError: If the instant is naive or outside the inclusive UTC
                bounds.
        """
        aware = _require_aware(value)
        if aware is not None:
            require_supported_datetime(aware)
        return aware

    @field_validator("reminders")
    @classmethod
    def _validate_reminders(
        cls,
        value: list[ReminderInputSchema] | None,
    ) -> list[ReminderInputSchema] | None:
        """
        Reject duplicate reminder kinds while preserving omission.

        Purpose:
            Keep the update selection compatible with the per-kind uniqueness
            rule.

        Args:
            value: Reminder rules from the request, or ``None``.

        Returns:
            list[ReminderInputSchema] | None: The unchanged unique rules or
                ``None``.

        Raises:
            ValueError: If two rules share the same kind.
        """
        return _require_unique_reminder_kinds(value)

    @model_validator(mode="after")
    def _validate_repeat_end(self) -> Self:
        """
        Enforce the inclusive repeat end boundary when a due date is supplied.

        Purpose:
            Reject an ``until`` repeat end before an updated anchor while
            leaving target-series checks to the task service.

        Returns:
            Self: The validated update payload.

        Raises:
            ValueError: If both fields are supplied and the repeat end date is
                before the due date.

        Notes:
            - ``model_fields_set`` distinguishes an omitted field from an
              explicit ``null``; an explicit ``null`` repeat stops repeating.
        """
        _validate_repeat_until(self.repeat, self.due_date)
        return self


class TaskResponse(BaseModel):
    """Task or virtual occurrence detail returned by task endpoints."""

    id: int | None
    series_id: int | None
    occurrence_on: Date | None
    is_virtual: bool
    is_exception: bool
    project_id: int | None
    title: str
    description: str | None
    priority: Priority
    due_date: Date
    due_time: time | None
    all_day: bool
    timezone: str
    due_at: datetime
    deadline_at: datetime | None
    completed_at: datetime | None
    reminders_enabled: bool
    recurrence_locked: bool
    repeat: RepeatResponse | None
    labels: list[TaskLabelResponse]
    reminders: list[ReminderResponse]
    created_at: datetime
    updated_at: datetime


class TaskListResponse(BaseModel):
    """Filtered tasks visible to the authenticated user with a next-page cursor."""

    items: list[TaskResponse]
    next_cursor: str | None = None


class TodayProgressResponse(BaseModel):
    """Task counts for the user's local day."""

    total: int
    completed: int
    remaining: int


class TaskFiltersQuery(BaseModel):
    """Query parameters accepted by the task list endpoint."""

    date: Date | None = None
    project_ids: list[int] = Field(default_factory=list)
    priorities: list[Priority] = Field(default_factory=list)
    status: Literal["all", "open", "completed", "overdue"] = "all"
    recurrence: Literal["all", "one_off", "recurring"] = "all"
    repeat_period: RepeatPeriod | None = None
    q: str | None = None
    include_archived_projects: bool = False

    @field_validator("date")
    @classmethod
    def _validate_supported_date(cls, value: Date | None) -> Date | None:
        """
        Require the optional date filter to fall inside the supported range.

        Purpose:
            Reject dates whose local-day bounds could overflow schedule
            arithmetic before the service is called.

        Args:
            value: Candidate filter date, or ``None`` when unfiltered.

        Returns:
            Date | None: The unchanged supported date or ``None``.

        Raises:
            ValueError: If the date is outside the inclusive supported range.
        """
        if value is None:
            return None
        return require_supported_date(value)

    def to_filters(self) -> TaskFilters:
        """
        Convert query parameters into service filters.

        Purpose:
            Keep the transport query model separate from the service filter
            dataclass.

        Returns:
            TaskFilters: The equivalent service-level filters.
        """
        return TaskFilters(
            date=self.date,
            project_ids=tuple(self.project_ids),
            priorities=tuple(self.priorities),
            status=self.status,
            recurrence=self.recurrence,
            repeat_period=self.repeat_period,
            query=self.q,
            include_archived_projects=self.include_archived_projects,
        )


class TaskListQuery(TaskFiltersQuery):
    """Task-list filters plus pagination parameters accepted by the endpoint."""

    limit: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)
    cursor: str | None = None


class SeriesCreate(BaseModel):
    """Fields accepted when creating a daily or periodic recurring series."""

    title: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    priority: Priority = Priority.NEITHER
    frequency: SeriesFrequency = SeriesFrequency.DAILY
    interval_days: int | None = Field(default=None, ge=1, le=32_767)
    time_of_day: time
    timezone: str = Field(min_length=1, max_length=64)
    starts_on: Date
    ends_on: Date | None = None
    project_id: int | None = Field(default=None, gt=0)
    label_ids: list[int] = Field(default_factory=list, max_length=100)
    reminders_enabled: bool = False
    reminders: list[ReminderInputSchema] = Field(default_factory=list)

    @field_validator("time_of_day")
    @classmethod
    def _validate_time_of_day(cls, value: time) -> time:
        """
        Reject a timezone-aware series wall-clock time.

        Purpose:
            Keep ``time_of_day`` local to the series timezone before generation.

        Args:
            value: Candidate wall-clock time.

        Returns:
            time: The unchanged naive time.

        Raises:
            ValueError: If the value carries timezone information.
        """
        validated = _require_naive_time(value)
        if validated is None:
            raise ValueError("Time of day is required")
        return validated

    @field_validator("timezone")
    @classmethod
    def _validate_timezone(cls, value: str) -> str:
        """
        Require a valid IANA timezone name.

        Purpose:
            Reject unknown series zones before the service computes local
            occurrence times.

        Args:
            value: Candidate IANA timezone name.

        Returns:
            str: The unchanged valid name.

        Raises:
            ValueError: If the name cannot be resolved by ``ZoneInfo``.
        """
        validated = _require_iana_timezone(value)
        if validated is None:
            raise ValueError("Invalid timezone")
        return validated

    @field_validator("starts_on", "ends_on")
    @classmethod
    def _validate_supported_date(cls, value: Date | None) -> Date | None:
        """
        Require series calendar dates to fall inside the supported range.

        Purpose:
            Reject starts and ends that would make generation arithmetic walk
            over an unsupported span.

        Args:
            value: Candidate start or end date, or ``None`` for an open-ended
                series.

        Returns:
            Date | None: The unchanged supported date or ``None``.

        Raises:
            ValueError: If the date is outside the inclusive supported range.
        """
        if value is None:
            return None
        return require_supported_date(value)

    @field_validator("reminders")
    @classmethod
    def _validate_reminders(
        cls,
        value: list[ReminderInputSchema],
    ) -> list[ReminderInputSchema]:
        """
        Reject duplicate reminder kinds.

        Purpose:
            Keep the create selection compatible with the per-kind uniqueness
            rule.

        Args:
            value: Reminder rules from the request.

        Returns:
            list[ReminderInputSchema]: The unchanged unique rules.

        Raises:
            ValueError: If two rules share the same kind.
        """
        return _require_unique_reminder_kinds(value) or []

    @model_validator(mode="after")
    def _validate_frequency_interval(self) -> Self:
        """
        Enforce the series frequency and interval compatibility matrix.

        Purpose:
            Reject impossible series schedules before the service persists or
            regenerates occurrences.

        Returns:
            Self: The validated creation payload.

        Raises:
            ValueError: If a daily series requests an interval other than
                ``None`` or ``1``, or a periodic series lacks an interval of at
                least ``2``.

        Notes:
            - Daily series default to an omitted interval and store ``1``.
        """
        if self.frequency is SeriesFrequency.DAILY:
            if self.interval_days not in (None, 1):
                raise ValueError("daily series accept only interval_days 1")
        elif self.interval_days is None or self.interval_days < 2:
            raise ValueError("periodic series require interval_days >= 2")
        return self


class SeriesUpdate(BaseModel):
    """Optional fields accepted when updating a recurring series."""

    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    priority: Priority | None = None
    due_date: Date | None = None
    due_time: time | None = None
    all_day: bool | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    repeat: RepeatSchema | None = None
    project_id: int | None = Field(default=None, gt=0)
    label_ids: list[int] | None = Field(default=None, max_length=100)
    reminders_enabled: bool | None = None
    reminders: list[ReminderInputSchema] | None = None

    @field_validator("due_date")
    @classmethod
    def _validate_due_date(cls, value: Date | None) -> Date | None:
        """
        Require an optional updated series anchor inside the supported range.

        Purpose:
            Reject out-of-range schedule edits while preserving omission.

        Args:
            value: Candidate due date, or ``None``.

        Returns:
            Date | None: The unchanged supported date or ``None``.

        Raises:
            ValueError: If the date is outside the inclusive supported range.
        """
        if value is None:
            return None
        return require_supported_date(value)

    @field_validator("due_time")
    @classmethod
    def _validate_due_time(cls, value: time | None) -> time | None:
        """
        Reject a timezone-aware series wall-clock time while preserving omission.

        Purpose:
            Keep updated series times local to the configured timezone.

        Args:
            value: Candidate wall-clock time, or ``None``.

        Returns:
            time | None: The unchanged naive time or ``None``.

        Raises:
            ValueError: If the value carries timezone information.
        """
        return _require_naive_time(value)

    @field_validator("timezone")
    @classmethod
    def _validate_timezone(cls, value: str | None) -> str | None:
        """
        Require an optional valid IANA timezone name.

        Purpose:
            Reject unknown series zones while preserving omitted fields.

        Args:
            value: Candidate IANA timezone name, or ``None``.

        Returns:
            str | None: The unchanged valid name or ``None``.

        Raises:
            ValueError: If the name cannot be resolved by ``ZoneInfo``.
        """
        return _require_iana_timezone(value)

    @field_validator("reminders")
    @classmethod
    def _validate_reminders(
        cls,
        value: list[ReminderInputSchema] | None,
    ) -> list[ReminderInputSchema] | None:
        """
        Reject duplicate reminder kinds while preserving omission.

        Purpose:
            Keep the update selection compatible with the per-kind uniqueness
            rule.

        Args:
            value: Reminder rules from the request, or ``None``.

        Returns:
            list[ReminderInputSchema] | None: The unchanged unique rules or
                ``None``.

        Raises:
            ValueError: If two rules share the same kind.
        """
        return _require_unique_reminder_kinds(value)

    @field_validator("repeat")
    @classmethod
    def _validate_repeat_not_null(cls, value: RepeatSchema | None) -> RepeatSchema:
        """
        Reject an explicit repeat null on a series update.

        Purpose:
            Keep stopping repetition exclusive to task and occurrence edits
            with ``scope=all``.

        Args:
            value: Supplied repeat rule.

        Returns:
            RepeatSchema: The unchanged replacement rule.

        Raises:
            ValueError: If the supplied value is ``None``.

        Notes:
            - Pydantic does not run this validator when the field is omitted,
              so omission still keeps the current rule.
        """
        if value is None:
            raise ValueError("Repeat cannot be null on a series update")
        return value

    @model_validator(mode="after")
    def _validate_repeat_update(self) -> Self:
        """
        Enforce the inclusive repeat end boundary against a supplied due date.

        Purpose:
            Reject an ``until`` repeat end before the schedule anchor while
            leaving stored-series checks to the service.

        Returns:
            Self: The validated update payload.

        Raises:
            ValueError: If both fields are supplied and the repeat end date is
                before the due date.

        Notes:
            - An omitted ``repeat`` keeps the current series rule.
        """
        _validate_repeat_until(self.repeat, self.due_date)
        return self


class SeriesResponse(BaseModel):
    """Recurring series detail returned by series endpoints."""

    id: int
    project_id: int | None
    title: str
    description: str | None
    priority: Priority
    due_date: Date
    due_time: time | None
    all_day: bool
    timezone: str
    repeat: RepeatResponse
    truncated_before: Date | None
    reminders_enabled: bool
    labels: list[TaskLabelResponse]
    reminders: list[ReminderResponse]
    created_at: datetime
    updated_at: datetime


class SeriesListResponse(BaseModel):
    """Recurring series owned by the authenticated user."""

    items: list[SeriesResponse]
