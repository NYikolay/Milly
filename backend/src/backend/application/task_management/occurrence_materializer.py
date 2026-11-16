"""Materializes lazy recurring-task occurrences for completion, jobs, and reminders."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.application.ports.task_management import (
    ProjectRepository,
    ReminderRepository,
    SeriesRepository,
    TaskRepository,
)
from backend.application.task_management.error_descriptions import (
    OCCURRENCE_NOT_FOUND_DESCRIPTION,
)
from backend.application.task_management.reminders import build_instance_reminder
from backend.application.task_management.task_details import repeat_rule_from_series
from backend.core.errors import NotFoundError
from backend.domain.entities import Task, TaskReminder, TaskSeries
from backend.domain.enums import ReminderKind
from backend.domain.task_management.models import RepeatRule
from backend.domain.task_management.policies import (
    first_phase_scheduled_time,
    localize_wall_time,
)
from backend.domain.task_management.recurrence import (
    add_months_clamped,
    add_years_clamped,
    is_occurrence,
    next_occurrence,
    occurrence_dates_between,
    occurrence_index,
    occurrence_on_or_after,
)

ReminderMode = Literal["none", "future_scheduled", "due_window"]

_OCCURRENCE_NOT_FOUND = "Task occurrence not found"
_ONE_MICROSECOND = timedelta(microseconds=1)

__all__ = ["OccurrenceMaterializer", "ReminderMode"]


class OccurrenceMaterializer:
    """Creates, completes, and batches lazy task-series occurrences."""

    def __init__(
        self,
        series_repository: SeriesRepository,
        task_repository: TaskRepository,
        reminder_repository: ReminderRepository,
        project_repository: ProjectRepository,
    ) -> None:
        """
        Initialize the materializer with aggregate persistence ports.

        Purpose:
            Share one occurrence snapshot implementation between completion,
            the outdated job, the reminder-window job, and ``This task``.

        Args:
            series_repository: Series locks, snapshots, exclusions, and
                watermark writes.
            task_repository: Occurrence identity reads and idempotent inserts.
            reminder_repository: Template reminder reads and instance reminder
                writes.
            project_repository: Archived/deleted project gate for background
                jobs.

        Notes:
            - Every method flushes through the repositories but never commits;
              the caller owns the transaction boundary.
        """
        self._series_repository = series_repository
        self._task_repository = task_repository
        self._reminder_repository = reminder_repository
        self._project_repository = project_repository

    async def materialize_occurrence(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
        *,
        completed: bool,
        reminder_mode: ReminderMode,
        now: datetime,
    ) -> Task:
        """
        Materialize exactly one series occurrence snapshot.

        Purpose:
            Back completion, reminder-window materialization, outdated rows,
            and ``This task`` with one locked, idempotent snapshot path.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            occurrence_on: Original occurrence date on the series grid.
            completed: Whether the instance starts completed.
            reminder_mode: Reminder snapshot policy: no slots, future
                scheduled slots only, or slots for a due reminder window.
            now: Current instant used for completion and reminder slots.

        Returns:
            Task: The existing or newly created occurrence snapshot.

        Raises:
            NotFoundError: If the series is missing or soft-deleted, its
                project is archived or deleted, or the occurrence date is not
                materializable and no persisted occurrence row exists.

        Notes:
            - Locks the series row ``FOR UPDATE`` before checking the
              ``(series_id, original_occurrence_on)`` identity.
            - An existing completed row is returned unchanged; an existing
              open row is completed in place with deliveries cancelled, even
              when the owning project is inactive.
            - New rows are created only while the template and its project are
              active.
            - New rows snapshot labels and reminder rules; instance reminders
              are always single-shot.
            - Flushes but does not commit.
        """
        return await self._materialize_occurrence(
            user_id,
            series_id,
            occurrence_on,
            completed=completed,
            reminder_mode=reminder_mode,
            now=now,
            trigger_slots=None,
        )

    async def _materialize_occurrence(
        self,
        user_id: int,
        series_id: int,
        occurrence_on: date,
        *,
        completed: bool,
        reminder_mode: ReminderMode,
        now: datetime,
        trigger_slots: Mapping[int, datetime] | None,
    ) -> Task:
        """
        Materialize one occurrence with optional triggering reminder slots.

        Purpose:
            Let the reminder-window job pass the exact slot that selected an
            occurrence while the public path recomputes slots normally.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier.
            occurrence_on: Original occurrence date on the series grid.
            completed: Whether the instance starts completed.
            reminder_mode: Reminder snapshot policy.
            now: Current instant used for completion and reminder slots.
            trigger_slots: Reminder slots keyed by template reminder identifier
                that must be copied onto the new instance instead of being
                recomputed from the target occurrence.

        Returns:
            Task: The existing or newly created occurrence snapshot.

        Raises:
            NotFoundError: If the series is missing or soft-deleted, its
                project is archived or deleted, or the occurrence date is not
                materializable and no persisted occurrence row exists.

        Notes:
            - An existing persisted row is returned before the project gate so
              historical occurrences stay completable.
            - An insert-conflict result returns the winning row without writing
              labels or reminders against it.
            - Flushes but does not commit.
        """
        series = await self._series_repository.get_series(
            user_id,
            series_id,
            for_update=True,
            include_deleted=True,
        )
        if series is None:
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            )
        existing = await self._task_repository.get_task_by_series_occurrence(
            user_id,
            series_id,
            occurrence_on,
        )
        if existing is not None:
            if completed and existing.completed_at is None:
                existing.completed_at = now
                existing.updated_at = now
                await self._reminder_repository.cancel_task_reminders(user_id, existing.id)
                await self._task_repository.save_task(existing)
            return existing
        if series.deleted_at is not None:
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            )
        if not await self._project_is_active(series):
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            )

        try:
            rule = self._repeat_rule(series)
        except ValueError as error:
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            ) from error
        await self._validate_occurrence(series, rule, occurrence_on)
        try:
            due_at = self._due_at(series, occurrence_on)
        except (ValueError, OverflowError, ZoneInfoNotFoundError) as error:
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            ) from error
        task = Task(
            user_id=series.user_id,
            series_id=series.id,
            project_id=series.project_id,
            title=series.title,
            description=series.description,
            priority=series.priority,
            due_at=due_at,
            due_date=occurrence_on,
            due_time=None if series.all_day else series.time_of_day,
            all_day=series.all_day,
            timezone=series.timezone,
            deadline_at=None,
            recurrence_locked=False,
            original_occurrence_on=occurrence_on,
            overridden_fields=[],
            completed_at=now if completed else None,
            reminders_enabled=series.reminders_enabled,
            created_at=now,
            updated_at=now,
        )
        created, inserted = await self._task_repository.add_task_occurrence(task)
        if not inserted:
            return created

        labels = await self._series_repository.list_series_labels(series.user_id, series.id)
        if labels:
            await self._task_repository.add_task_labels(
                created.id,
                series.user_id,
                [label.id for label in labels],
            )
        templates = await self._reminder_repository.list_series_reminders(
            series.user_id,
            series.id,
        )
        reminders: list[TaskReminder] = []
        for template in templates:
            reminder = await self._instance_reminder(
                template,
                task=created,
                series=series,
                rule=rule,
                occurrence_on=occurrence_on,
                due_at=due_at,
                reminder_mode=reminder_mode,
                now=now,
                trigger_slot=(trigger_slots or {}).get(template.id),
            )
            if reminder is not None:
                reminders.append(reminder)
        if reminders:
            await self._reminder_repository.add_reminders(reminders)
        return created

    async def materialize_outdated(self, now: datetime, limit: int = 100) -> int:
        """
        Materialize outdated occurrences for one page of candidate series.

        Purpose:
            Provide the application entry point used by direct service tests;
            the scheduled job uses ``materialize_outdated_series`` per row so
            it can commit between series.

        Args:
            now: Current instant closing the outdated interval.
            limit: Maximum candidate series and occurrences per series.

        Returns:
            int: Number of newly created occurrence rows.

        Notes:
            - The candidate query locks rows with ``FOR UPDATE SKIP LOCKED``.
            - Flushes but does not commit; the caller owns the transaction.
        """
        candidates = await self._series_repository.list_materialization_candidates(now, limit)
        created = 0
        for user_id, series_id in candidates:
            created += await self.materialize_outdated_series(
                user_id,
                series_id,
                now,
                limit=limit,
            )
        return created

    async def materialize_outdated_series(
        self,
        user_id: int,
        series_id: int,
        now: datetime,
        *,
        limit: int = 100,
    ) -> int:
        """
        Materialize outdated occurrences for one series.

        Purpose:
            Let the job commit per series while resuming after the 100-row cap.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier selected by the candidate query.
            now: Current instant closing the outdated interval.
            limit: Maximum occurrences processed in this run.

        Returns:
            int: Number of newly created occurrence rows.

        Raises:
            ValueError: If persisted repeat fields no longer form a valid rule.

        Notes:
            - Locks and reloads the series before processing so a competing
              worker cannot process the same watermark.
            - Archived and deleted-project series advance the watermark to
              ``now`` without creating rows.
            - The watermark advances to the last processed occurrence when the
              cap is hit, otherwise to ``now``.
            - Flushes but does not commit.
        """
        series = await self._series_repository.get_series(
            user_id,
            series_id,
            for_update=True,
        )
        if series is None or series.materialized_through >= now:
            return 0
        if not await self._project_is_active(series):
            await self._series_repository.set_materialized_through(series, now)
            return 0

        rule = self._repeat_rule(series)
        occurrences, has_more = self._outdated_occurrences(
            series,
            rule,
            now,
            limit=limit,
        )
        created = 0
        for occurrence_on, _due_at in occurrences:
            existing = await self._task_repository.get_task_by_series_occurrence(
                user_id,
                series_id,
                occurrence_on,
            )
            if existing is not None:
                continue
            try:
                await self.materialize_occurrence(
                    user_id,
                    series_id,
                    occurrence_on,
                    completed=False,
                    reminder_mode="future_scheduled",
                    now=now,
                )
            except NotFoundError:
                continue
            created += 1
        watermark = occurrences[-1][1] if has_more and occurrences else now
        await self._series_repository.set_materialized_through(series, watermark)
        return created

    async def materialize_due_reminders(
        self,
        now: datetime,
        window_end: datetime,
        limit: int = 100,
    ) -> int:
        """
        Materialize occurrences with a reminder slot inside one dispatch window.

        Purpose:
            Provide the application entry point used by direct service tests;
            the scheduled job uses ``materialize_reminder_series`` per row so
            it can commit between series.

        Args:
            now: Inclusive start of the dispatch window.
            window_end: Exclusive end of the dispatch window.
            limit: Maximum candidate series per page.

        Returns:
            int: Number of newly created occurrence rows.

        Notes:
            - Candidate selection is drained by the job through keyset pages.
            - Flushes but does not commit; the caller owns the transaction.
        """
        if window_end <= now:
            return 0
        candidates = await self._series_repository.list_reminder_materialization_candidates(
            now,
            window_end,
            limit,
        )
        created = 0
        for user_id, series_id in candidates:
            created += await self.materialize_reminder_series(
                user_id,
                series_id,
                now,
                window_end,
            )
        return created

    async def materialize_reminder_series(
        self,
        user_id: int,
        series_id: int,
        now: datetime,
        window_end: datetime,
    ) -> int:
        """
        Materialize the occurrence whose reminder fires inside the window.

        Purpose:
            Create exactly the occurrence selected by the nearest reminder
            slot, without materializing future instances.

        Args:
            user_id: Owner identifier.
            series_id: Series identifier selected by the candidate query.
            now: Inclusive start of the dispatch window.
            window_end: Exclusive end of the dispatch window.

        Returns:
            int: Number of newly created occurrence rows (zero or one).

        Raises:
            ValueError: If persisted repeat fields no longer form a valid rule.

        Notes:
            - Locks and reloads the series row before computing reminder slots.
            - Skips archived/deleted-project series, cut-off dates, excluded
              dates, and dates with an existing persisted occurrence.
            - Flushes but does not commit.
        """
        if window_end <= now:
            return 0
        series = await self._series_repository.get_series(
            user_id,
            series_id,
            for_update=True,
        )
        if series is None or not series.reminders_enabled:
            return 0
        if not await self._project_is_active(series):
            return 0
        templates = [
            reminder
            for reminder in await self._reminder_repository.list_series_reminders(
                user_id,
                series_id,
            )
            if reminder.enabled
        ]
        if not templates:
            return 0

        rule = self._repeat_rule(series)
        targets = await self._reminder_targets(
            series,
            rule,
            templates,
            now,
            window_end,
        )
        created = 0
        for occurrence_on, trigger_slots in sorted(targets.items()):
            if series.repeat_cutoff_on is not None and occurrence_on >= series.repeat_cutoff_on:
                continue
            if await self._series_repository.has_exclusion(user_id, series_id, occurrence_on):
                continue
            existing = await self._task_repository.get_task_by_series_occurrence(
                user_id,
                series_id,
                occurrence_on,
            )
            if existing is not None:
                continue
            try:
                await self._materialize_occurrence(
                    user_id,
                    series_id,
                    occurrence_on,
                    completed=False,
                    reminder_mode="due_window",
                    now=now,
                    trigger_slots=trigger_slots,
                )
            except NotFoundError:
                continue
            created += 1
        return created

    async def _reminder_targets(
        self,
        series: TaskSeries,
        rule: RepeatRule,
        templates: list[TaskReminder],
        now: datetime,
        window_end: datetime,
    ) -> dict[date, dict[int, datetime]]:
        """
        Select occurrence dates and triggering slots inside the window.

        Purpose:
            Invert both before-due offsets and scheduled phase shifts so the
            job can carry the exact slot that caused materialization onto the
            new instance.

        Args:
            series: Locked series template.
            rule: Recurrence rule recovered from the template.
            templates: Enabled template reminders.
            now: Inclusive start of the dispatch window.
            window_end: Exclusive end of the dispatch window.

        Returns:
            dict[date, dict[int, datetime]]: Triggering reminder slots keyed by
                template reminder identifier for every target occurrence date.

        Notes:
            - Scheduled reminders also inspect the previous occurrence so a
              slot moved forward onto the next occurrence is still detected.
            - Dates outside the supported grid are ignored.
            - An unresolvable stored series timezone yields no targets.
            - Performs no writes.
        """
        try:
            zone = ZoneInfo(series.timezone)
        except ZoneInfoNotFoundError:
            return {}
        dates: set[date] = set()
        window_start_date = now.astimezone(zone).date()
        window_end_date = window_end.astimezone(zone).date()
        for template in templates:
            if template.kind == ReminderKind.BEFORE_DUE.value:
                offset = timedelta(minutes=template.offset_minutes or 0)
                start_date = (now + offset).astimezone(zone).date()
                end_date = (window_end + offset).astimezone(zone).date()
                dates.update(
                    self._occurrences_between(rule, series.starts_on, start_date, end_date)
                )
                continue
            dates.update(
                self._occurrences_between(
                    rule,
                    series.starts_on,
                    window_start_date,
                    window_end_date,
                )
            )
            previous = self._previous_occurrence(rule, series.starts_on, window_start_date)
            if previous is not None:
                dates.add(previous)

        targets: dict[date, dict[int, datetime]] = {}
        for occurrence_on in dates:
            if series.repeat_cutoff_on is not None and occurrence_on >= series.repeat_cutoff_on:
                continue
            try:
                occurrence_anchor = self._occurrence_anchor(series, occurrence_on)
                occurrence_day_start = localize_wall_time(occurrence_on, time.min, zone)
            except ValueError, OverflowError, ZoneInfoNotFoundError:
                continue
            for template in templates:
                lower_bound = (
                    occurrence_anchor
                    if template.kind == ReminderKind.BEFORE_DUE.value
                    else occurrence_day_start
                ) - _ONE_MICROSECOND
                slot = await self._reminder_slot(
                    template,
                    series,
                    rule,
                    occurrence_on,
                    lower_bound=lower_bound,
                )
                if slot is None or not now <= slot < window_end:
                    continue
                if template.kind == ReminderKind.BEFORE_DUE.value:
                    target_on = occurrence_on
                else:
                    target_on = slot.astimezone(zone).date()
                    if not is_occurrence(rule, series.starts_on, target_on):
                        continue
                targets.setdefault(target_on, {}).setdefault(template.id, slot)
        return targets

    def _outdated_occurrences(
        self,
        series: TaskSeries,
        rule: RepeatRule,
        now: datetime,
        *,
        limit: int,
    ) -> tuple[list[tuple[date, datetime]], bool]:
        """
        Collect occurrences whose due instant is in ``(watermark, now]``.

        Purpose:
            Bound one series run to at most ``limit`` late occurrences while
            reporting whether another run must continue from the watermark.

        Args:
            series: Series whose watermark bounds the interval.
            rule: Recurrence rule recovered from the template.
            now: Current instant closing the interval.
            limit: Maximum occurrences to collect.

        Returns:
            tuple[list[tuple[date, datetime]], bool]: Occurrence dates with
                due instants, and whether more due occurrences remain.

        Notes:
            - Excluded and existing dates stay in the collected list so they
              count toward the cap and the watermark still advances past them.
            - An unresolvable stored series timezone yields no occurrences.
            - Performs no writes.
        """
        try:
            zone = ZoneInfo(series.timezone)
        except ZoneInfoNotFoundError:
            return [], False
        start_date = series.materialized_through.astimezone(zone).date()
        end_date = now.astimezone(zone).date()
        current = occurrence_on_or_after(rule, series.starts_on, start_date)
        occurrences: list[tuple[date, datetime]] = []
        while current is not None and current <= end_date and len(occurrences) < limit:
            if series.repeat_cutoff_on is not None and current >= series.repeat_cutoff_on:
                current = None
                break
            try:
                due_at = self._due_at(series, current)
            except ValueError, OverflowError, ZoneInfoNotFoundError:
                current = next_occurrence(rule, series.starts_on, current)
                continue
            if series.materialized_through < due_at <= now:
                occurrences.append((current, due_at))
            current = next_occurrence(rule, series.starts_on, current)

        has_more = False
        if len(occurrences) == limit and current is not None and current <= end_date:
            try:
                has_more = self._due_at(series, current) <= now
            except ValueError, OverflowError, ZoneInfoNotFoundError:
                has_more = False
        return occurrences, has_more

    async def _instance_reminder(
        self,
        template: TaskReminder,
        *,
        task: Task,
        series: TaskSeries,
        rule: RepeatRule,
        occurrence_on: date,
        due_at: datetime,
        reminder_mode: ReminderMode,
        now: datetime,
        trigger_slot: datetime | None = None,
    ) -> TaskReminder | None:
        """
        Build one single-shot instance reminder from a template rule.

        Purpose:
            Apply completion, outdated, and due-window slot policies in one
            place so every materialization path snapshots reminders the same way.

        Args:
            template: Series template reminder.
            task: Newly created occurrence task.
            series: Series template.
            rule: Recurrence rule recovered from the template.
            occurrence_on: Original occurrence date.
            due_at: Absolute occurrence due instant.
            reminder_mode: Slot policy for the snapshot.
            now: Current instant used as the future lower bound.
            trigger_slot: Exact slot that selected the occurrence in the
                reminder window, or ``None`` to recompute the slot.

        Returns:
            TaskReminder | None: The instance reminder, or ``None`` when the
                remaining slot is already in the past or not armable.

        Notes:
            - ``none`` creates rules without active slots, used by completion.
            - A disabled rule or series reminder toggle keeps the rule stored
              with ``next_run_at=None`` instead of deleting it.
            - ``future_scheduled`` drops past before-due slots and advances
              scheduled rules to their next future slot.
            - Background modes keep a slot that falls in the current minute, so
              a job that starts after ``:00`` does not drop a minute-aligned
              reminder.
            - ``due_window`` keeps the deterministic slot that caused the
              occurrence to materialize, including a moved scheduled slot
              carried by ``trigger_slot``.
            - A provided trigger slot takes precedence over recomputation and
              is trusted because window selection already bounded it to
              the materialization window.
            - Performs no writes.
        """
        if reminder_mode == "none" or task.completed_at is not None:
            return self._instance_reminder_row(template, task, series, next_run_at=None)
        if not template.enabled or not series.reminders_enabled:
            return self._instance_reminder_row(template, task, series, next_run_at=None)
        if trigger_slot is not None:
            return self._instance_reminder_row(
                template,
                task,
                series,
                next_run_at=trigger_slot,
            )
        minute_start = now.replace(second=0, microsecond=0)
        lower_bound = (
            minute_start - _ONE_MICROSECOND
            if reminder_mode == "future_scheduled" or template.kind != ReminderKind.SCHEDULED.value
            else self._occurrence_anchor(series, occurrence_on) - _ONE_MICROSECOND
        )
        reminder = build_instance_reminder(
            template,
            task_id=task.id,
            due_at=due_at,
            occurrence_on=occurrence_on,
            timezone=series.timezone,
            repeat_rule=rule,
            starts_on=series.starts_on,
            all_day=series.all_day,
            now=lower_bound,
        )
        if reminder is None or reminder.next_run_at is None:
            return None
        if reminder.next_run_at < minute_start:
            return None
        if template.kind == ReminderKind.SCHEDULED.value:
            zone = ZoneInfo(series.timezone)
            slot_date = reminder.next_run_at.astimezone(zone).date()
            if series.repeat_cutoff_on is not None and slot_date >= series.repeat_cutoff_on:
                return None
            if await self._series_repository.has_exclusion(
                series.user_id,
                series.id,
                slot_date,
            ):
                return None
        return reminder

    def _instance_reminder_row(
        self,
        template: TaskReminder,
        task: Task,
        series: TaskSeries,
        *,
        next_run_at: datetime | None,
    ) -> TaskReminder:
        """
        Build one single-shot instance reminder row without an armed slot.

        Purpose:
            Preserve inactive, disabled, completed, and trigger-selected rules
            with the task timezone while sharing the instance snapshot shape.

        Args:
            template: Series template reminder.
            task: Materialized occurrence task.
            series: Series template providing the task timezone.
            next_run_at: Armed slot, or ``None`` for an unarmed rule.

        Returns:
            TaskReminder: The transient single-shot instance reminder.

        Notes:
            - Performs no writes.
        """
        return TaskReminder(
            user_id=series.user_id,
            task_id=task.id,
            kind=template.kind,
            enabled=template.enabled,
            single_shot=True,
            offset_minutes=template.offset_minutes,
            interval_days=template.interval_days,
            time_of_day=template.time_of_day,
            timezone=series.timezone,
            next_run_at=next_run_at,
        )

    async def _reminder_slot(
        self,
        template: TaskReminder,
        series: TaskSeries,
        rule: RepeatRule,
        occurrence_on: date,
        *,
        lower_bound: datetime,
    ) -> datetime | None:
        """
        Compute the deterministic slot of one reminder for one occurrence.

        Purpose:
            Share before-due anchoring and scheduled phase-shift rules between
            window selection and instance snapshotting.

        Args:
            template: Template reminder.
            series: Series template.
            rule: Recurrence rule recovered from the template.
            occurrence_on: Original occurrence date.
            lower_bound: Earliest instant the slot may use.

        Returns:
            datetime | None: The reminder slot, or ``None`` when the schedule
                has no armable occurrence.

        Notes:
            - Before-due slots anchor at ``due_at`` for timed tasks and at the
              local start of day for all-day tasks.
            - Scheduled slots use the occurrence date as their phase anchor and
              move off-grid slots to the next occurrence date.
            - Performs no writes.
        """
        if template.kind == ReminderKind.BEFORE_DUE.value:
            return self._occurrence_anchor(series, occurrence_on) - timedelta(
                minutes=template.offset_minutes or 0
            )
        return await self._scheduled_slot(
            template,
            series,
            rule,
            occurrence_on,
            lower_bound=lower_bound,
        )

    async def _scheduled_slot(
        self,
        template: TaskReminder,
        series: TaskSeries,
        rule: RepeatRule,
        occurrence_on: date,
        *,
        lower_bound: datetime,
    ) -> datetime | None:
        """
        Compute a scheduled reminder slot on the recurrence grid.

        Purpose:
            Advance scheduled wall time from the occurrence date and move
            off-grid slots to the next occurrence.

        Args:
            template: Template reminder with scheduled wall time and interval.
            series: Series template.
            rule: Recurrence rule recovered from the template.
            occurrence_on: Original occurrence date.
            lower_bound: Earliest instant the scheduled phase may use.

        Returns:
            datetime | None: The effective slot, or ``None`` when the series
                has no armable later occurrence.

        Notes:
            - Uses the series/task timezone for scheduled wall time.
            - The occurrence date is the phase anchor, so a wall time earlier
              than the due time stays on that occurrence date.
            - The effective slot date must be before ``repeat_cutoff_on`` and
              must not be excluded; otherwise no reminder is armed.
            - Queries exclusions through the series repository but performs no
              writes.
        """
        wall_time = template.time_of_day or time(0, 0)
        try:
            zone = ZoneInfo(series.timezone)
            slot = first_phase_scheduled_time(
                starts_on=occurrence_on,
                time_of_day=wall_time,
                timezone=zone,
                interval_days=template.interval_days or 1,
                now=lower_bound,
            )
            slot_date = slot.astimezone(zone).date()
            effective_on = slot_date
            if not is_occurrence(rule, series.starts_on, slot_date):
                next_on = occurrence_on_or_after(rule, series.starts_on, slot_date)
                if next_on is None:
                    return None
                effective_on = next_on
                slot = localize_wall_time(effective_on, wall_time, zone)
        except ValueError, OverflowError, ZoneInfoNotFoundError:
            return None
        if series.repeat_cutoff_on is not None and effective_on >= series.repeat_cutoff_on:
            return None
        if await self._series_repository.has_exclusion(series.user_id, series.id, effective_on):
            return None
        return slot

    def _occurrence_anchor(self, series: TaskSeries, occurrence_on: date) -> datetime:
        """
        Return the reminder anchor of an occurrence.

        Purpose:
            Use ``due_at`` for timed occurrences and the local start of day for
            all-day occurrences.

        Args:
            series: Series template.
            occurrence_on: Original occurrence date.

        Returns:
            datetime: Aware UTC anchor instant.

        Notes:
            - The all-day anchor differs from the stored end-of-day ``due_at``
              so before-due offsets do not collapse to the end of the day.
            - Performs no writes.
        """
        if not series.all_day:
            return self._due_at(series, occurrence_on)
        return localize_wall_time(occurrence_on, time.min, ZoneInfo(series.timezone))

    def _due_at(self, series: TaskSeries, occurrence_on: date) -> datetime:
        """
        Resolve one occurrence date to an aware UTC due instant.

        Purpose:
            Keep all-day end-of-day and timed wall-time resolution in one
            helper.

        Args:
            series: Series template.
            occurrence_on: Original occurrence date.

        Returns:
            datetime: Aware UTC due instant.

        Raises:
            ValueError: If the date is outside the supported range or the
                series schedule is inconsistent.
            OverflowError: If the localized instant overflows.

        Notes:
            - Delegates DST handling to the recurrence policy.
            - Performs no writes.
        """
        if series.all_day:
            return localize_wall_time(
                occurrence_on, time(23, 59, 59, 999999), ZoneInfo(series.timezone)
            )
        if series.time_of_day is None:
            raise ValueError("Timed occurrences require a time of day")
        return localize_wall_time(
            occurrence_on,
            series.time_of_day,
            ZoneInfo(series.timezone),
        )

    async def _validate_occurrence(
        self,
        series: TaskSeries,
        rule: RepeatRule,
        occurrence_on: date,
    ) -> None:
        """
        Validate that a date is a materializable series occurrence.

        Purpose:
            Reject off-grid, ended, cut-off, and excluded dates before creating
            a snapshot.

        Args:
            series: Series template.
            rule: Recurrence rule recovered from the template.
            occurrence_on: Candidate original occurrence date.

        Raises:
            NotFoundError: If the date is not a valid materializable occurrence.

        Notes:
            - An existing persisted row bypasses this check in
              ``materialize_occurrence``.
            - Performs no writes.
        """
        try:
            valid = is_occurrence(rule, series.starts_on, occurrence_on)
        except ValueError, OverflowError:
            valid = False
        if not valid:
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            )
        if series.repeat_cutoff_on is not None and occurrence_on >= series.repeat_cutoff_on:
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            )
        if await self._series_repository.has_exclusion(
            series.user_id,
            series.id,
            occurrence_on,
        ):
            raise NotFoundError(
                _OCCURRENCE_NOT_FOUND,
                description=OCCURRENCE_NOT_FOUND_DESCRIPTION,
            )

    async def _project_is_active(self, series: TaskSeries) -> bool:
        """
        Check whether the series project may materialize occurrences.

        Purpose:
            Pause materialization for archived and deleted projects while still
            letting the outdated job advance its watermark.

        Args:
            series: Series template.

        Returns:
            bool: ``True`` when the series has no project or its project is
                non-deleted and unarchived.

        Notes:
            - Performs no writes.
        """
        if series.project_id is None:
            return True
        return await self._project_repository.project_is_active(
            series.user_id,
            series.project_id,
        )

    def _repeat_rule(self, series: TaskSeries) -> RepeatRule:
        """
        Recover a validated repeat rule from the series template.

        Purpose:
            Fail a single series instead of silently materializing wrong dates
            when persisted repeat columns are invalid.

        Args:
            series: Series template.

        Returns:
            RepeatRule: The equivalent immutable rule.

        Raises:
            ValueError: If persisted repeat values are unsupported.

        Notes:
            - Performs no writes.
        """
        try:
            return repeat_rule_from_series(series)
        except (KeyError, ValueError) as error:
            raise ValueError("Series repeat rule is invalid") from error

    def _occurrences_between(
        self,
        rule: RepeatRule,
        starts_on: date,
        start_on: date,
        end_on: date,
    ) -> tuple[date, ...]:
        """
        List grid dates in a bounded date range without raising.

        Purpose:
            Keep reminder window selection resilient to invalid or overflowing
            stored rules.

        Args:
            rule: Recurrence rule.
            starts_on: Series anchor date.
            start_on: Inclusive lower local date.
            end_on: Inclusive upper local date.

        Returns:
            tuple[date, ...]: Grid dates in the range, or an empty tuple when
                the rule is invalid.

        Notes:
            - Performs no writes.
        """
        try:
            return occurrence_dates_between(rule, starts_on, start_on, end_on)
        except ValueError, OverflowError:
            return ()

    def _previous_occurrence(
        self,
        rule: RepeatRule,
        starts_on: date,
        target: date,
    ) -> date | None:
        """
        Find the grid occurrence immediately before a target date.

        Purpose:
            Let scheduled reminder selection catch slots moved forward onto the
            next occurrence.

        Args:
            rule: Recurrence rule.
            starts_on: Series anchor date.
            target: Date whose previous occurrence is required.

        Returns:
            date | None: The previous supported occurrence, or ``None`` when
                the series starts at or after ``target``.

        Notes:
            - Uses the grid index and inverse period arithmetic, so the lookup
              does not scan the whole history.
            - Performs no writes.
        """
        try:
            candidate = occurrence_on_or_after(rule, starts_on, target)
            if candidate is None:
                return None
            index = occurrence_index(rule, starts_on, candidate)
            if index is None or index == 0:
                return None
            return self._occurrence_at_index(rule, starts_on, index - 1)
        except ValueError, OverflowError:
            return None

    def _occurrence_at_index(
        self,
        rule: RepeatRule,
        starts_on: date,
        index: int,
    ) -> date | None:
        """
        Resolve a recurrence grid index back to a date.

        Purpose:
            Compute the previous occurrence without walking every elapsed date.

        Args:
            rule: Recurrence rule.
            starts_on: Series anchor date.
            index: Zero-based occurrence index.

        Returns:
            date | None: The grid date, or ``None`` when it overflows the
                supported range.

        Notes:
            - Month and year grids reuse the clamped arithmetic of the
              recurrence policy.
            - Performs no writes.
        """
        try:
            match rule.period.value:
                case "day":
                    return starts_on + timedelta(days=index * rule.interval)
                case "week":
                    return starts_on + timedelta(days=index * rule.interval * 7)
                case "month":
                    return add_months_clamped(starts_on, index * rule.interval)
                case "year":
                    return add_years_clamped(starts_on, index * rule.interval)
                case _:
                    return None
        except OverflowError:
            return None
