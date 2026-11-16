from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from typing import cast
from zoneinfo import ZoneInfo

from backend.application.ports.collaborators import ProjectReader
from backend.application.ports.task_management import (
    ProjectRepository,
    ReminderRepository,
    SeriesRepository,
    TaskRepository,
)
from backend.application.ports.unit_of_work import UnitOfWork
from backend.application.task_management.error_descriptions import (
    ALL_DAY_WITH_TIME_DESCRIPTION,
    DEADLINE_BEFORE_DUE_DESCRIPTION,
    RECURRING_WITH_DEADLINE_DESCRIPTION,
    TIMED_WITHOUT_TIME_DESCRIPTION,
)
from backend.application.task_management.occurrence_catalog import (
    OCCURRENCE_READ_HORIZON_DAYS,
    OccurrenceCatalog,
)
from backend.application.task_management.occurrence_materializer import (
    OccurrenceMaterializer,
)
from backend.application.task_management.series import SeriesService
from backend.application.task_management.task_details import TaskDetails
from backend.application.task_management.task_inputs import (
    normalize_task_title,
    validate_task_due_at,
)
from backend.application.task_management.task_references import TaskReferences
from backend.core.errors import BadRequestError, NotFoundError
from backend.domain.entities import Task
from backend.domain.enums import Priority
from backend.domain.task_management.errors import ReminderConfigurationError
from backend.domain.task_management.models import (
    ReminderInput,
    RepeatRule,
    TaskDetail,
    TaskFilters,
    TaskListCursor,
    TaskPage,
    VirtualTaskDetail,
)
from backend.domain.task_management.policies import (
    build_task_reminder,
    localize_wall_time,
    require_supported_datetime,
    validate_reminder_inputs,
)
from backend.domain.task_management.recurrence import localize_occurrence

_TASK_NOT_FOUND = "Task not found"
_INVALID_DATE_RANGE = "Date range is out of bounds"
_ALL_DAY_WITH_TIME = "All-day tasks must not include due_time"
_TIMED_WITHOUT_TIME = "Timed tasks require due_time"
_RECURRING_WITH_DEADLINE = "Recurring tasks do not accept a deadline"
_DEADLINE_BEFORE_DUE = "Deadline must not be before the task due time"
_TIME_OF_DAY_AWARE = "Time of day must be timezone-naive"

_RawTaskItem = Task | VirtualTaskDetail

__all__ = ["TaskDetail", "TaskFilters", "TaskListCursor", "TaskPage", "TaskService"]


class TaskService:
    """Coordinates task creation, merged occurrence listing, and progress."""

    def __init__(
        self,
        repository: TaskRepository,
        reminder_repository: ReminderRepository,
        project_reader: ProjectReader,
        references: TaskReferences,
        details: TaskDetails,
        unit_of_work: UnitOfWork,
        clock: Callable[[], datetime] | None = None,
        *,
        series_repository: SeriesRepository | None = None,
        series_service: SeriesService | None = None,
        occurrence_materializer: OccurrenceMaterializer | None = None,
        occurrence_catalog: OccurrenceCatalog | None = None,
    ) -> None:
        """
        Initialize the service with persistence, collaborators, and time ports.

        Purpose:
            Keep task rules independent of request handling and make
            timestamps deterministic through an injectable clock.

        Args:
            repository: Persistence operations for tasks and task-label rows.
            reminder_repository: Persistence operations for task reminders.
            project_reader: Project ownership, lifecycle validation, and the
                today progress aggregate.
            references: Project, label, and timezone reference validation.
            details: Shared task-detail assembly.
            unit_of_work: Transaction boundary owned by the caller.
            clock: Current-time provider. Defaults to the current UTC time.
            series_repository: Series reads for virtual projection; defaults to
                the aggregate task repository for compatibility with test
                doubles.
            series_service: Series template creation for recurring tasks.
            occurrence_materializer: Completion primitive for materialized
                series occurrences; defaults to a materializer over the supplied
                ports.
            occurrence_catalog: Virtual occurrence projection shared with the
                occurrence service; defaults to a catalog over the supplied
                ports.

        Notes:
            - The service never commits; the request unit of work owns the
              transaction boundary.
        """
        self._repository = repository
        self._reminder_repository = reminder_repository
        self._project_reader = project_reader
        self._references = references
        self._details = details
        self._unit_of_work = unit_of_work
        self._clock = clock if clock is not None else lambda: datetime.now(UTC)
        resolved_series_repository: SeriesRepository = (
            series_repository
            if series_repository is not None
            else cast(SeriesRepository, repository)
        )
        self._catalog = (
            occurrence_catalog
            if occurrence_catalog is not None
            else OccurrenceCatalog(
                resolved_series_repository,
                repository,
                project_reader,
                details,
            )
        )
        self._series_service = series_service
        self._materializer = (
            occurrence_materializer
            if occurrence_materializer is not None
            else OccurrenceMaterializer(
                resolved_series_repository,
                repository,
                reminder_repository,
                cast(ProjectRepository, project_reader),
            )
        )

    async def list(
        self,
        user_id: int,
        filters: TaskFilters,
        *,
        limit: int,
        after: TaskListCursor | None = None,
    ) -> TaskPage:
        """
        List one merged page of persisted tasks and virtual occurrences.

        Purpose:
            Return one page ordered by local due date, all-day first, due time,
            and source key, with virtual series occurrences merged in memory.

        Args:
            user_id: Owner identifier.
            filters: Date, project, priority, status, recurrence,
                repeat-period, text, and archive filters.
            limit: Maximum number of task items to return.
            after: Optional ordering key of the last item on the previous page.

        Returns:
            TaskPage: Matching persisted details and virtual occurrences with
                the cursor for the next page, or ``None`` on the last page.

        Raises:
            BadRequestError: If the stored user timezone is invalid or a local
                day bound overflows the supported calendar range.

        Notes:
            - An explicit date projects that exact local date, even outside the
              read horizon; without a date the range is today through today
              plus 90 local days.
            - No UTC day bounds are used for filtering.
            - Persisted and virtual items are deduplicated by series occurrence
              identity.
            - The repository is queried for ``limit + 1`` persisted rows so the
              extra row only signals another page.
            - Performs no writes and does not commit.
        """
        now = self._clock()
        if filters.date is not None:
            start_on = filters.date
            end_on = filters.date
        else:
            zone = await self._references.user_timezone(user_id)
            start_on = now.astimezone(zone).date()
            end_on = start_on + timedelta(days=OCCURRENCE_READ_HORIZON_DAYS)
        persisted = await self._repository.list_tasks_in_due_date_range(
            user_id,
            start_on,
            end_on,
            now=now,
            after=after,
            limit=limit + 1,
            filters=filters,
        )
        virtual = await self._catalog.list_virtual(
            user_id,
            start_on=start_on,
            end_on=end_on,
            filters=filters,
            now=now,
        )
        merged = self._merge_items(persisted, virtual)
        if after is not None:
            cursor_key = self._cursor_key(after)
            merged = [item for item in merged if self._item_key(item) > cursor_key]
        page_items = merged[:limit]
        next_cursor = (
            self._cursor_for(page_items[-1]) if len(merged) > limit and page_items else None
        )
        page_tasks = tuple(item for item in page_items if isinstance(item, Task))
        details_by_id = {
            detail.task.id: detail for detail in await self._details.details(user_id, page_tasks)
        }
        return TaskPage(
            items=[
                details_by_id[item.id] if isinstance(item, Task) else item for item in page_items
            ],
            next_cursor=next_cursor,
        )

    async def today_progress(self, user_id: int) -> tuple[int, int]:
        """
        Count the user's tasks due today and how many are completed.

        Purpose:
            Build the dashboard "today" progress summary from the user's local
            calendar day, including open virtual series occurrences.

        Args:
            user_id: Owner identifier.

        Returns:
            tuple[int, int]: Persisted total plus open virtual occurrences due
                today, and the persisted completed subset.

        Raises:
            BadRequestError: If the stored user timezone is invalid or the day
                bounds overflow the supported calendar range.

        Notes:
            - The current instant comes from the service clock and is converted
              to the user's timezone to derive the local date.
            - Completed counts only persisted tasks; virtual occurrences are
              open by definition.
            - Performs no writes and does not commit.
        """
        now = self._clock()
        zone = await self._references.user_timezone(user_id)
        local_date = now.astimezone(zone).date()
        start, end = self._local_day_bounds(zone, local_date)
        persisted_total, persisted_completed = await self._project_reader.today_progress(
            user_id,
            start,
            end,
        )
        virtual = await self._catalog.list_virtual(
            user_id,
            start_on=local_date,
            end_on=local_date,
            filters=TaskFilters(status="open"),
            now=now,
        )
        return persisted_total + len(virtual), persisted_completed

    async def get(self, user_id: int, task_id: int) -> TaskDetail:
        """
        Load one owned task detail.

        Purpose:
            Resolve a task for a detail response.

        Args:
            user_id: Owner identifier.
            task_id: Task identifier.

        Returns:
            TaskDetail: The matching task with labels, reminders, project,
                series, and repeat rule.

        Raises:
            NotFoundError: If the task does not exist for this user.

        Notes:
            - Performs no writes and does not commit.
        """
        return await self._details.detail(user_id, await self._require_task(user_id, task_id))

    async def create(
        self,
        user_id: int,
        *,
        title: str,
        description: str | None,
        priority: Priority,
        due_date: date,
        due_time: time | None,
        all_day: bool,
        timezone: str | None,
        deadline_at: datetime | None,
        project_id: int | None,
        label_ids: Sequence[int],
        reminders_enabled: bool,
        reminders: Sequence[ReminderInput],
        repeat: RepeatRule | None,
    ) -> TaskDetail | VirtualTaskDetail:
        """
        Create a one-off task or a recurring-series template.

        Purpose:
            Persist a task snapshot with its schedule, deadline, labels, and
            reminders, or create only a template and return its first virtual
            occurrence for recurring input.

        Args:
            user_id: Owner identifier.
            title: Task title; surrounding whitespace is removed.
            description: Optional description.
            priority: Task priority.
            due_date: Local due date and first occurrence date.
            due_time: Naive local wall-clock time, or ``None`` for all-day
                tasks.
            all_day: Whether the task occupies the whole local day.
            timezone: Optional IANA timezone; defaults to the user timezone.
            deadline_at: Optional aware deadline for one-off tasks.
            project_id: Optional owned project.
            label_ids: Owned label identifiers.
            reminders_enabled: Master reminder toggle.
            reminders: Reminder rules.
            repeat: Repeat rule for a recurring task, or ``None`` for one-off.

        Returns:
            TaskDetail | VirtualTaskDetail: The persisted one-off task detail,
                or the first virtual occurrence of the created template.

        Raises:
            BadRequestError: If the title is empty, the schedule or timezone is
                invalid, a recurring task carries a deadline, a deadline is
                before the due moment, or a reminder rule is invalid.
            NotFoundError: If the project or a label does not exist for this
                user.
            RuntimeError: If recurring creation is requested without a series
                service.

        Notes:
            - Recurring creation writes only a series template and no ``tasks``
              rows.
            - One-off all-day tasks store the last microsecond of the local day
              as ``due_at`` and a ``None`` due time.
            - Past before-due reminder moments are skipped.
            - Flushes through the unit of work but does not commit.
        """
        normalized_title = normalize_task_title(title)
        self._validate_schedule(all_day=all_day, time_of_day=due_time)
        if repeat is not None:
            if deadline_at is not None:
                raise BadRequestError(
                    _RECURRING_WITH_DEADLINE,
                    description=RECURRING_WITH_DEADLINE_DESCRIPTION,
                )
            if self._series_service is None:
                raise RuntimeError("Recurring task creation requires a series service")
            zone = await self._resolve_timezone(user_id, timezone)
            series = await self._series_service.create(
                user_id,
                title=normalized_title,
                description=description,
                priority=priority,
                due_date=due_date,
                due_time=due_time,
                all_day=all_day,
                timezone=zone.key,
                repeat=repeat,
                project_id=project_id,
                label_ids=label_ids,
                reminders_enabled=reminders_enabled,
                reminders=reminders,
                now=self._clock(),
            )
            return await self._details.detail_virtual(user_id, series, due_date)
        await self._references.validate_project(user_id, project_id)
        owned_label_ids = await self._references.validate_labels(user_id, label_ids)
        try:
            validated_reminders = validate_reminder_inputs(reminders)
        except ReminderConfigurationError as error:
            raise BadRequestError(str(error)) from error
        zone = await self._resolve_timezone(user_id, timezone)
        try:
            due_at = localize_occurrence(
                due_date,
                due_time,
                zone.key,
                all_day=all_day,
            )
        except (ValueError, OverflowError) as error:
            raise BadRequestError(str(error)) from error
        validate_task_due_at(due_at)
        self._validate_deadline(deadline_at, due_date, due_at, zone, all_day=all_day)
        now = self._clock()
        reminder_anchor = due_at if not all_day else localize_wall_time(due_date, time.min, zone)
        task = Task(
            user_id=user_id,
            series_id=None,
            project_id=project_id,
            title=normalized_title,
            description=description,
            priority=priority.value,
            due_at=due_at,
            due_date=due_date,
            due_time=None if all_day else due_time,
            all_day=all_day,
            timezone=zone.key,
            deadline_at=deadline_at,
            recurrence_locked=False,
            original_occurrence_on=None,
            completed_at=None,
            reminders_enabled=reminders_enabled,
        )
        task = await self._repository.add_task(task)
        await self._repository.add_task_labels(task.id, user_id, owned_label_ids)
        for reminder in validated_reminders:
            try:
                row = build_task_reminder(
                    reminder,
                    user_id=user_id,
                    task_id=task.id,
                    due_at=reminder_anchor,
                    timezone_name=zone.key,
                    now=now,
                )
            except ReminderConfigurationError as error:
                raise BadRequestError(str(error)) from error
            if row is not None:
                await self._reminder_repository.add_reminder(row)
        await self._unit_of_work.flush()
        return await self._details.detail(user_id, task)

    async def complete(self, user_id: int, task_id: int) -> TaskDetail:
        """
        Mark a task as completed and stop its deliveries.

        Purpose:
            Record completion while letting an owning series continue.

        Args:
            user_id: Owner identifier.
            task_id: Task identifier.

        Returns:
            TaskDetail: The completed task detail.

        Raises:
            NotFoundError: If the task does not exist for this user.

        Notes:
            - A materialized series occurrence is completed through
              ``OccurrenceMaterializer`` so the series row is locked before the
              occurrence row and repeated calls are idempotent.
            - A one-off task is already completed idempotently in place.
            - Clears reminder slots and cancels pending, failed, and sending
              deliveries for this task only.
            - Locks the series row before the occurrence row for materialized
              series tasks; one-off completion locks only the task row.
            - Does not commit.
        """
        task = await self._require_task(user_id, task_id)
        now = self._clock()
        if task.series_id is not None and task.original_occurrence_on is not None:
            completed = await self._materializer.materialize_occurrence(
                user_id,
                task.series_id,
                task.original_occurrence_on,
                completed=True,
                reminder_mode="none",
                now=now,
            )
            return await self._details.detail(user_id, completed)
        task = await self._require_task(user_id, task_id, for_update=True)
        if task.completed_at is None:
            task.completed_at = now
            task.updated_at = now
            await self._reminder_repository.cancel_task_reminders(user_id, task.id)
            await self._repository.save_task(task)
        await self._unit_of_work.flush()
        return await self._details.detail(user_id, task)

    async def _require_task(
        self,
        user_id: int,
        task_id: int,
        *,
        for_update: bool = False,
    ) -> Task:
        """
        Load a task or raise a not-found error.

        Purpose:
            Treat missing tasks and another user's tasks identically.

        Args:
            user_id: Owner identifier.
            task_id: Task identifier.
            for_update: Whether to lock the row until the transaction ends.

        Returns:
            Task: The matching non-deleted task.

        Raises:
            NotFoundError: If no task matches the user and identifier.

        Notes:
            - Performs no writes and does not commit.
        """
        task = await self._repository.get_task(
            user_id,
            task_id,
            for_update=for_update,
        )
        if task is None:
            raise NotFoundError(_TASK_NOT_FOUND)
        return task

    def _merge_items(
        self,
        persisted: Sequence[Task],
        virtual: Sequence[VirtualTaskDetail],
    ) -> Sequence[_RawTaskItem]:
        """
        Merge and sort persisted tasks with virtual occurrences.

        Purpose:
            Produce one deterministic page stream with series identities before
            task identities at equal ordering keys.

        Args:
            persisted: Persisted task rows from the repository.
            virtual: Virtual occurrences from the catalog.

        Returns:
            list[Task | VirtualTaskDetail]: Deduplicated items in merged order.

        Notes:
            - Deduplicates by ``(series_id, original_occurrence_on)`` and
              ``(series_id, occurrence_on)`` so a materialized occurrence
              suppresses its virtual twin.
            - Performs no writes and does not commit.
        """
        merged: list[_RawTaskItem] = sorted(
            [*persisted, *virtual],
            key=self._item_key,
        )
        persisted_identities = {
            identity
            for item in merged
            if isinstance(item, Task)
            if (identity := self._occurrence_identity(item)) is not None
        }
        seen: set[tuple[int, date]] = set()
        unique: list[_RawTaskItem] = []
        for item in merged:
            identity = self._occurrence_identity(item)
            if identity is not None:
                if isinstance(item, VirtualTaskDetail):
                    if identity in persisted_identities or identity in seen:
                        continue
                elif identity in seen:
                    continue
                seen.add(identity)
            unique.append(item)
        return unique

    def _item_key(self, item: _RawTaskItem) -> tuple[date, int, time, int, int]:
        """
        Build the merged ordering key for one list item.

        Purpose:
            Sort by local due date, all-day first, due time, source rank, and
            identifier.

        Args:
            item: Persisted task or virtual occurrence.

        Returns:
            tuple[date, int, time, int, int]: Sortable ordering key.

        Notes:
            - Series entries sort before task entries at equal schedule keys,
              matching the repository cursor contract.
            - Performs no writes and does not commit.
        """
        if isinstance(item, VirtualTaskDetail):
            return (
                item.occurrence_on,
                0 if item.series.all_day else 1,
                item.series.time_of_day or time.min,
                0,
                item.series.id,
            )
        return (
            item.due_date,
            0 if item.all_day else 1,
            item.due_time or time.min,
            1,
            item.id,
        )

    def _cursor_key(self, cursor: TaskListCursor) -> tuple[date, int, time, int, int]:
        """
        Convert a merged-list cursor into its ordering key.

        Purpose:
            Filter the merged stream consistently with persisted repository
            cursor semantics.

        Args:
            cursor: Cursor from the previous page.

        Returns:
            tuple[date, int, time, int, int]: Sortable cursor key.

        Notes:
            - A series cursor sorts before tasks sharing its key, so those
              tasks remain on the next page.
            - Performs no writes and does not commit.
        """
        identifier = cursor.series_id if cursor.source == "series" else cursor.task_id
        return (
            cursor.due_date,
            0 if cursor.all_day else 1,
            cursor.due_time or time.min,
            0 if cursor.source == "series" else 1,
            identifier or 0,
        )

    def _cursor_for(self, item: _RawTaskItem) -> TaskListCursor:
        """
        Build the next-page cursor from the last item on a page.

        Purpose:
            Encode the exact merged ordering key for the following request.

        Args:
            item: Last item included on the page.

        Returns:
            TaskListCursor: Cursor describing that item.

        Notes:
            - Performs no writes and does not commit.
        """
        if isinstance(item, VirtualTaskDetail):
            return TaskListCursor(
                due_date=item.occurrence_on,
                all_day=item.series.all_day,
                due_time=item.series.time_of_day,
                source="series",
                task_id=None,
                series_id=item.series.id,
            )
        return TaskListCursor(
            due_date=item.due_date,
            all_day=item.all_day,
            due_time=item.due_time,
            source="task",
            task_id=item.id,
            series_id=None,
        )

    def _occurrence_identity(self, item: _RawTaskItem) -> tuple[int, date] | None:
        """
        Return the series occurrence identity of a list item.

        Purpose:
            Suppress a virtual twin when a persisted occurrence already exists.

        Args:
            item: Persisted task or virtual occurrence.

        Returns:
            tuple[int, date] | None: ``(series_id, occurrence_on)`` when the
                item belongs to a series, otherwise ``None``.

        Notes:
            - Performs no writes and does not commit.
        """
        if isinstance(item, VirtualTaskDetail):
            return (item.series.id, item.occurrence_on)
        if item.series_id is None or item.original_occurrence_on is None:
            return None
        return (item.series_id, item.original_occurrence_on)

    def _validate_schedule(self, *, all_day: bool, time_of_day: time | None) -> None:
        """
        Validate the mutual exclusion of all-day mode and a wall-clock time.

        Purpose:
            Enforce the task schedule invariant before persistence.

        Args:
            all_day: Whether the task spans whole local days.
            time_of_day: Optional naive local wall-clock time.

        Returns:
            None: The schedule is valid.

        Raises:
            BadRequestError: If a timed value carries timezone information, an
                all-day task has a time, or a timed task lacks one.
        """
        if time_of_day is not None and (
            time_of_day.tzinfo is not None or time_of_day.utcoffset() is not None
        ):
            raise BadRequestError(_TIME_OF_DAY_AWARE)
        if all_day and time_of_day is not None:
            raise BadRequestError(
                _ALL_DAY_WITH_TIME,
                description=ALL_DAY_WITH_TIME_DESCRIPTION,
            )
        if not all_day and time_of_day is None:
            raise BadRequestError(
                _TIMED_WITHOUT_TIME,
                description=TIMED_WITHOUT_TIME_DESCRIPTION,
            )

    async def _resolve_timezone(self, user_id: int, timezone: str | None) -> ZoneInfo:
        """
        Resolve the request timezone or fall back to the user timezone.

        Purpose:
            Freeze the task timezone at creation so later date edits do not
            depend on the current user setting.

        Args:
            user_id: Owner identifier.
            timezone: Optional IANA timezone from the request.

        Returns:
            ZoneInfo: The resolved timezone.

        Raises:
            BadRequestError: If the name is invalid or the stored user timezone
                is invalid.

        Notes:
            - Performs no writes and does not commit.
        """
        if timezone is not None:
            return self._references.named_timezone(timezone)
        return await self._references.user_timezone(user_id)

    def _validate_deadline(
        self,
        deadline_at: datetime | None,
        due_date: date,
        due_at: datetime,
        zone: ZoneInfo,
        *,
        all_day: bool,
    ) -> None:
        """
        Validate an optional one-off deadline against the task due moment.

        Purpose:
            Reject deadlines earlier than the task schedule before writing.

        Args:
            deadline_at: Optional aware deadline.
            due_date: Local due date.
            due_at: Localized due instant; the end of the day for all-day
                tasks.
            zone: Task timezone.
            all_day: Whether the task spans the whole local day.

        Returns:
            None: The deadline is valid or absent.

        Raises:
            BadRequestError: If the deadline is naive, out of range, or earlier
                than the due anchor.

        Notes:
            - The due anchor is ``due_at`` for timed tasks and the start of the
              local day for all-day tasks.
            - Performs no writes and does not commit.
        """
        if deadline_at is None:
            return
        try:
            require_supported_datetime(deadline_at)
        except ValueError as error:
            raise BadRequestError(str(error)) from error
        anchor = due_at if not all_day else localize_wall_time(due_date, time.min, zone)
        if deadline_at < anchor:
            raise BadRequestError(
                _DEADLINE_BEFORE_DUE,
                description=DEADLINE_BEFORE_DUE_DESCRIPTION,
            )

    def _local_day_bounds(
        self,
        zone: ZoneInfo,
        local_date: date,
    ) -> tuple[datetime, datetime]:
        """
        Convert a local calendar date into UTC day bounds.

        Purpose:
            Share the user's local-day window with the "today" progress
            summary.

        Args:
            zone: User's timezone used to localize midnight.
            local_date: Local calendar date.

        Returns:
            tuple[datetime, datetime]: The inclusive start instant and the
                exclusive end instant of the local day, expressed in UTC.

        Raises:
            BadRequestError: If either local midnight overflows the supported
                calendar range.

        Notes:
            - Both bounds resolve local midnight in ``zone``, so daylight-saving
              transitions keep a 23- or 25-hour local day.
            - Performs no writes and does not commit.
        """
        try:
            start = localize_wall_time(local_date, time(0, 0), zone)
            end = localize_wall_time(local_date + timedelta(days=1), time(0, 0), zone)
        except OverflowError as error:
            raise BadRequestError(_INVALID_DATE_RANGE) from error
        return start, end
